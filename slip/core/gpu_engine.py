"""
SLIP GPU Engine: OpenGL compositing (ModernGL) of a compiled render graph.

`render(spec)` compiles the spec into a graph (slip.core.render_graph) and runs
one executor per node, each writing its own texture from a size-keyed pool. Must
be created, used, and released on a single thread (the render thread, or the GUI
thread's own instance from `gui_thread_renderer()` for exports and actions).

Node cache: a node's key is its kind, size and the exact values its executor
binds or reads, plus its inputs' keys, so a key changes exactly when the node's
output would. Results stay cached (least recently used first out) within the
renderer's byte budget, and a frame runs only the nodes whose key is not cached:
editing the top layer re-runs only that layer's nodes. A result still to be read
in the current frame is never evicted, so with a budget of 0 a texture goes back
to the pool as soon as its last reader has run.

Intermediate textures are RGBA32F: quantization happens once, when a result is
read back (`render` for display, `render_final` in the output's declared format).
Every color pass writes valid premultiplied color (channels in [0, 1], color at
most alpha); a `shape_field` pass writes a signed distance instead.

Blend semantics: `place` nodes blend with the W3C compositing spec formulas on
straight-alpha colors, calibrated to match QPainter exactly (including partial
alphas and painter opacity). Textures hold
premultiplied logical RGBA; uploaded QImage bytes (BGRA) are swizzled by the
texture itself.
"""

import os
import re
import sys
from collections import Counter, OrderedDict

import numpy as np
import moderngl
from PySide6.QtCore import QRectF
from PySide6.QtGui import QImage, QColor, QTransform

from slip import gl_backend
from slip.core.render_graph import Node, compile_output, execution_order
from slip.core.render_spec import RenderSpec
from slip.core.texture_format import TextureFormat, encode_output
from slip.layers.blend import BLEND_MODES
from slip.layers.filled_shape_layer import FilledShapeLayer
from slip.layers.procedural_layer import UNBOUNDED
from slip.layers.transform_layer import WRAP_MODES

SHADER_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "layers", "shaders"
)

# Fullscreen triangle covering clip space; a static VBO shared by all passes.
_FULLSCREEN_VERTICES = np.array([-1.0, -1.0, 3.0, -1.0, -1.0, 3.0], dtype=np.float32)

_QUAD_VERTEX_SHADER = """
#version 330
in vec2 in_position;
void main() {
    gl_Position = vec4(in_position, 0.0, 1.0);
}
"""

# u_blend_mode index: the order of slip.layers.blend.BLEND_MODES.
_BLEND_MODE_IDS = {name: index for index, name in enumerate(BLEND_MODES)}
# u_wrap_mode index (shaders/frame_wrap.glsl): the wrap choices, then "Unbounded".
_WRAP_MODE_IDS = {name: index for index, name in enumerate((*WRAP_MODES, UNBOUNDED))}

# Every pass writes through this: channels in [0, 1] and color at most alpha.
_VALID_PREMULTIPLIED = """
vec4 valid_premultiplied(vec4 color) {
    color = clamp(color, 0.0, 1.0);
    return vec4(min(color.rgb, vec3(color.a)), color.a);
}
"""

# Place pass: preceded by "#version 330", blend.glsl and frame_wrap.glsl.
# The display readback: the root texture as 8-bit premultiplied BGRA (QImage's byte order),
# top row first, so the bytes read back are the QImage's own.
_DISPLAY_FRAGMENT = """
#version 330
uniform sampler2D u_source;
out vec4 frag_color;
void main() {
    ivec2 size = textureSize(u_source, 0);
    frag_color = texelFetch(u_source, ivec2(int(gl_FragCoord.x), size.y - 1 - int(gl_FragCoord.y)), 0).bgra;
}
"""

_PLACE_FRAGMENT_MAIN = _VALID_PREMULTIPLIED + """
uniform sampler2D u_texture;        // content
uniform sampler2D u_dst;            // everything below
uniform mat3 u_inverse_transform;   // fragment coords -> content-local pixel coords (top-down)
uniform vec4 u_image_rect;          // where the content sits in local pixels (x, y, w, h): usually the frame
uniform float u_opacity;
uniform bool u_source_premultiplied;
uniform bool u_source_bottom_up;    // rendered textures start at their bottom row, uploaded images at their top
uniform int u_blend_mode;           // index in slip.layers.blend.BLEND_MODES
uniform int u_wrap_mode;            // frame_wrap.glsl; Repeat samples with GL_REPEAT
out vec4 frag_color;

void main() {
    vec4 dst = texture(u_dst, gl_FragCoord.xy / vec2(textureSize(u_dst, 0)));

    vec2 local = (u_inverse_transform * vec3(gl_FragCoord.xy, 1.0)).xy - u_image_rect.xy;
    vec2 size = u_image_rect.zw;
    vec2 uv = (u_wrap_mode == WRAP_MIRROR ? wrap_local(local, size, WRAP_MIRROR) : local) / size;
    if (u_source_bottom_up) {
        uv.y = 1.0 - uv.y;
    }
    vec4 src = vec4(0.0);  // clipped outside the content: transparent source
    if (u_wrap_mode != WRAP_CLIP || inside_frame(local, size)) {
        src = texture(u_texture, uv);
        if (!u_source_premultiplied) {
            src.rgb *= src.a;
        }
        src *= u_opacity;
    }
    frag_color = valid_premultiplied(blend_layer(src, dst, u_blend_mode, u_opacity));
}
"""

# Generator pass (slip.layers.procedural_layer): "#version 330", blend.glsl, frame_wrap.glsl, this
# head, the layer's GENERATOR_LIBRARY and GENERATOR_SHADER (together they define
# `vec4 generate(vec2 local, vec2 frame_size)`, premultiplied RGBA), then main.
# It writes the layer's content in parent space; a place pass blends it.
# u_<name> uniforms the shaders declare are bound from the layer's PROPERTIES.
_GENERATOR_HEAD = """
uniform mat3 u_inverse_transform;   // fragment coords -> layer-local pixel coords
uniform vec2 u_frame_size;
uniform float u_pixels_per_unit;    // canvas pixels per layer pixel
uniform int u_wrap_mode;            // frame_wrap.glsl
out vec4 frag_color;
"""

_GENERATOR_MAIN = _VALID_PREMULTIPLIED + """
void main() {
    vec2 local = (u_inverse_transform * vec3(gl_FragCoord.xy, 1.0)).xy;
    vec4 color = vec4(0.0);
    if (u_wrap_mode != WRAP_CLIP || inside_frame(local, u_frame_size)) {
        color = generate(wrap_local(local, u_frame_size, u_wrap_mode), u_frame_size);
    }
    frag_color = valid_premultiplied(color);
}
"""

# Shape field pass (SDF group child): "#version 330", blend.glsl, frame_wrap.glsl,
# _GENERATOR_HEAD and the shape's GENERATOR_SHADER (its shape_distance), then this.
# Writes the signed distance in the group's pixels to red, smooth-unioned with the
# field of the shapes below (u_field) when there is one.
_SHAPE_FIELD_MAIN = """
uniform sampler2D u_field;
uniform bool u_has_field;
uniform float u_union_radius;

float smooth_union(float a, float b, float radius) {
    if (radius <= 0.0) return min(a, b);
    float h = max(radius - abs(a - b), 0.0) / radius;
    return min(a, b) - h * h * radius * 0.25;
}

void main() {
    vec2 local = (u_inverse_transform * vec3(gl_FragCoord.xy, 1.0)).xy;
    float distance = 1e20;  // outside a clipped frame: no shape
    if (u_wrap_mode != WRAP_CLIP || inside_frame(local, u_frame_size)) {
        distance = shape_distance(wrap_local(local, u_frame_size, u_wrap_mode), u_frame_size) * u_pixels_per_unit;
    }
    if (u_has_field) {
        distance = smooth_union(texelFetch(u_field, ivec2(gl_FragCoord.xy), 0).r, distance, u_union_radius);
    }
    frag_color = vec4(distance, 0.0, 0.0, 1.0);
}
"""

# Shape fill pass (SDF group): filled_shape.glsl colors the merged field, like a single shape.
_SHAPE_FILL_HEAD = """
uniform float u_pixels_per_unit;    // canvas pixels per group pixel
uniform sampler2D u_field;
out vec4 frag_color;
"""

_SHAPE_FILL_MAIN = _VALID_PREMULTIPLIED + """
float shape_distance(vec2 local, vec2 frame_size) {
    return texelFetch(u_field, ivec2(gl_FragCoord.xy), 0).r;
}

void main() {
    frag_color = valid_premultiplied(generate(gl_FragCoord.xy, vec2(textureSize(u_field, 0))));
}
"""

_ADJUST_FRAGMENT_HARNESS = _VALID_PREMULTIPLIED + """
void main() {
    vec2 uv = frag_uv();
    frag_color = valid_premultiplied(output_stored(process(source_rgba(), uv)));
}
"""

_MAX_TEXTURE_CACHE = 32


def _image_bytes(image: QImage) -> bytes:
    """Tightly packed BGRA rows of a 32-bit QImage."""
    rows = np.frombuffer(image.constBits(), dtype=np.uint8, count=image.sizeInBytes())
    return rows.reshape(image.height(), image.bytesPerLine())[:, : image.width() * 4].copy().tobytes()


def _compile_error(log: str) -> str:
    """The first error of a GLSL compiler log as 'line N: message' (NVIDIA writes
    '0(12) : error C0000: ...', Mesa '0:12(5): error: ...')."""
    for line in log.splitlines():
        match = re.search(r"\b0[:(](\d+)\)?(?:\(\d+\))?\s*:\s*error\s*\w*\s*:?\s*(.*)", line)
        if match:
            return f"line {match.group(1)}: {match.group(2).strip()}"
    errors = [line.strip() for line in log.splitlines() if "error" in line.lower()]
    return errors[0] if errors else log.strip().splitlines()[-1]


def _property_values(view) -> tuple:
    """Every Prop value of a layer, hashable (part of a node key)."""
    return tuple((spec.name, _hashable(getattr(view, spec.name))) for spec in view.property_specs())


def _hashable(value):
    if isinstance(value, QColor):
        return value.getRgbF()
    if isinstance(value, (list, tuple)):
        return tuple(_hashable(item) for item in value)
    if isinstance(value, dict):
        return tuple(sorted((key, _hashable(item)) for key, item in value.items()))
    return value


def _rect_key(rect: QRectF) -> tuple[float, float, float, float]:
    return rect.x(), rect.y(), rect.width(), rect.height()


def _gl_matrix(transform: QTransform) -> tuple[float, ...]:
    """A QTransform as a column-major GL mat3. QTransform applies x' = m11*x + m21*y + dx,
    so each GL column is one QTransform row."""
    return (
        transform.m11(), transform.m12(), transform.m13(),
        transform.m21(), transform.m22(), transform.m23(),
        transform.m31(), transform.m32(), transform.m33(),
    )


def _fragment_to_parent(height: int) -> QTransform:
    """gl_FragCoord (bottom-up) -> top-down parent pixel coords."""
    return QTransform().translate(0.0, height).scale(1.0, -1.0)


def _straight(premultiplied: np.ndarray) -> np.ndarray:
    """Premultiplied float RGBA with its color divided by alpha (transparent pixels stay zero)."""
    straight = premultiplied.copy()
    alpha = premultiplied[..., 3:4]
    np.divide(premultiplied[..., :3], alpha, out=straight[..., :3], where=alpha > 0.0)
    return np.clip(straight, 0.0, 1.0)


class GpuUnavailableError(Exception):
    """Raised when no usable OpenGL context can be created."""


class ShaderBindingError(Exception):
    """A shader's declared uniforms were not fully bound: engine wiring bug, fail fast."""


_WINDOWS_GPU_PREF_KEY = r"Software\Microsoft\DirectX\UserGpuPreferences"


def _ensure_high_performance_gpu_preference() -> bool:
    """Windows hybrid graphics: route this executable to the high-performance GPU.

    ModernGL's standalone context binds to the OS default adapter, which is the
    integrated GPU on hybrid laptops — shared-memory OOM crashes on large
    documents follow. The per-executable Windows graphics preference
    ("GpuPreference=2", what Settings > Graphics > High performance writes)
    reroutes the OpenGL driver to the discrete GPU. It applies from the next
    process launch onward. Returns True when the preference was newly written
    this call.
    """
    if sys.platform != "win32":
        return False
    import winreg

    exe = sys.executable  # python.exe during development, slip.exe when frozen
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _WINDOWS_GPU_PREF_KEY) as key:
            try:
                existing, _ = winreg.QueryValueEx(key, exe)
                if "GpuPreference" in str(existing):
                    return False
            except FileNotFoundError:
                pass
            winreg.SetValueEx(key, exe, 0, winreg.REG_SZ, "GpuPreference=2;")
            return True
    except OSError:
        return False  # no registry access: OS default adapter is used


NODE_CACHE_BUDGET_BYTES = 1 << 30  # the canvas renderer's node cache (1 GiB of RGBA32F textures)


def _texture_bytes(texture: moderngl.Texture) -> int:
    width, height = texture.size
    return width * height * 16  # RGBA32F


class GpuRenderer:
    """GPU compositor: runs the render graph of a RenderSpec."""

    def __init__(self, cache_budget_bytes: int = 0):
        # Route to the discrete GPU on hybrid-graphics Windows systems before
        # the context binds to the default (usually integrated) adapter.
        self.gpu_preference_newly_set = _ensure_high_performance_gpu_preference()
        try:
            self._ctx = gl_backend.create_context()
        except Exception as e:
            raise GpuUnavailableError(f"OpenGL context creation failed: {e}") from e
        self.renderer_name = str(self._ctx.info.get("GL_RENDERER", "unknown"))
        if gl_backend.is_software():
            self.renderer_name += " (software)"

        self._texture_cache: OrderedDict[tuple, moderngl.Texture] = OrderedDict()
        self._programs: dict[str, tuple[moderngl.Program, moderngl.VertexArray]] = {}
        # Render targets: every node writes its own pooled texture.
        self._target_fbos: dict[int, moderngl.Framebuffer] = {}  # id(texture) -> its framebuffer
        self._free_targets: dict[tuple[int, int], list[moderngl.Texture]] = {}
        self._sizes_in_use: set[tuple[int, int]] = set()
        # Node results by key, least recently used first (see the module docstring).
        self._node_cache: OrderedDict[tuple, moderngl.Texture] = OrderedDict()
        self._frame_texture_keys: dict[int, tuple] = {}  # id(image) -> upload key, for one frame
        self._display_target: tuple[moderngl.Texture, moderngl.Framebuffer] | None = None  # RGBA8, for readback
        self._node_cache_bytes = 0
        self.cache_budget_bytes = cache_budget_bytes

        self._common_source = self._load_shader("common.glsl")
        self._shared_source = self._load_shader("blend.glsl") + self._load_shader("frame_wrap.glsl")
        self._tri_buffer = self._ctx.buffer(_FULLSCREEN_VERTICES.tobytes())
        self._place_program, self._place_vao = self._program(
            "place", lambda: f"#version 330\n{self._shared_source}{_PLACE_FRAGMENT_MAIN}")

    # ------------------------------------------------------------------
    # Frame rendering
    # ------------------------------------------------------------------

    def render(self, spec: RenderSpec, include_background: bool = False, apply_output_crop: bool = False) -> QImage:
        """Composite a spec into an 8-bit ARGB32_Premultiplied QImage for display."""
        if spec.width <= 0 or spec.height <= 0:
            return QImage()
        return self._render(compile_output(spec, include_background, apply_output_crop), self._read_display)

    def render_final(self, spec: RenderSpec, include_background: bool = True, apply_output_crop: bool = True) -> QImage:
        """Composite a spec as exported, in its declared storage format (an 8-bit RGBA
        output stays ARGB32_Premultiplied, like the display image)."""
        if spec.width <= 0 or spec.height <= 0:
            return QImage()
        root = compile_output(spec, include_background, apply_output_crop)
        if spec.format == TextureFormat():
            return self._render(root, self._read_display)
        return encode_output(_straight(self._render(root, self._read_pixels)), spec.format)

    def render_coverage(self, spec: RenderSpec) -> np.ndarray:
        """A spec's float alpha (0..1, top row first, no background): what SVG export traces."""
        if spec.width <= 0 or spec.height <= 0:
            raise ValueError(f"Cannot render a {spec.width}x{spec.height} output")
        root = compile_output(spec, False, True)
        return self._render(root, self._read_pixels)[..., 3].copy()

    def _render(self, root: Node, read):
        """Run a graph and return `read(root texture)`. The context is made current first:
        a thread may hold several (tests do)."""
        with self._ctx:
            self._sizes_in_use = set()
            self._frame_texture_keys = {}
            keys: dict[int, tuple] = {}
            self._node_key(root, keys)
            try:
                return read(self._run_graph(root, keys))
            finally:
                self._evict(pinned=set())
                self._trim_free_targets()

    def _run_graph(self, root: Node, keys: dict[int, tuple]) -> moderngl.Texture:
        """Run the nodes whose results are not cached, inputs first, and return the root's texture.
        Render targets go into the node cache; uploaded images live for this frame only."""
        uploaded: dict[tuple, moderngl.Texture] = {}

        def texture_of(key: tuple) -> moderngl.Texture:
            return self._node_cache[key] if key in self._node_cache else uploaded[key]

        to_run = self._uncached_nodes(root, keys)
        remaining_reads = Counter(keys[id(upstream)] for node in to_run for upstream in node.inputs)
        root_key = keys[id(root)]
        for node in to_run:
            key = keys[id(node)]
            if key in self._node_cache or key in uploaded:  # an equal node earlier in this frame
                continue
            texture = _EXECUTORS[node.kind](self, node, *(texture_of(keys[id(upstream)]) for upstream in node.inputs))
            if id(texture) in self._target_fbos:
                self._node_cache[key] = texture
                self._node_cache_bytes += _texture_bytes(texture)
            else:
                uploaded[key] = texture
            for upstream in node.inputs:
                remaining_reads[keys[id(upstream)]] -= 1
            self._evict(pinned={root_key} | {k for k, reads in remaining_reads.items() if reads > 0})
        return texture_of(root_key)

    def _uncached_nodes(self, root: Node, keys: dict[int, tuple]) -> list[Node]:
        """The nodes a frame must run, each after its inputs, stopping at cached results."""
        to_run, wanted = [], {keys[id(root)]}
        for node in reversed(execution_order(root)):  # consumers before their inputs
            key = keys[id(node)]
            if key not in wanted:
                continue  # only cached results read it
            if key in self._node_cache:
                self._node_cache.move_to_end(key)  # used this frame
                continue
            to_run.append(node)
            wanted.update(keys[id(upstream)] for upstream in node.inputs)
        return to_run[::-1]

    def _evict(self, pinned: set[tuple]):
        """Drop least recently used results, never a pinned one, until the cache fits its budget;
        a dropped texture goes back to the pool."""
        for key in list(self._node_cache):
            if self._node_cache_bytes <= self.cache_budget_bytes:
                return
            if key in pinned:
                continue
            texture = self._node_cache.pop(key)
            self._node_cache_bytes -= _texture_bytes(texture)
            self._free_targets.setdefault(texture.size, []).append(texture)

    # ------------------------------------------------------------------
    # Node keys: everything an executor reads, so equal keys mean equal results
    # ------------------------------------------------------------------

    def _node_key(self, node: Node, keys: dict[int, tuple]) -> tuple:
        key = keys.get(id(node))
        if key is None:
            input_keys = tuple(self._node_key(upstream, keys) for upstream in node.inputs)
            key = (node.kind, node.size, _KEY_PARTS[node.kind](self, node), input_keys)
            keys[id(node)] = key
        return key

    def _empty_key(self, node: Node) -> tuple:
        return node.fill

    def _raster_key(self, node: Node) -> tuple:
        return (self._texture_key(node.view, node.image), node.image.format() == QImage.Format_ARGB32_Premultiplied)

    def _generator_key(self, node: Node) -> tuple:
        view = node.view
        return (view.GENERATOR_LIBRARY, view.GENERATOR_SHADER, tuple(self._generator_values(view, node.size).items()),
                _property_values(view))

    def _filter_key(self, node: Node) -> tuple:
        view = node.view
        return (view.SHADER_FILE, getattr(view, "SHADER_DIGEST", ""), _property_values(view), float(view.opacity))

    def _place_key(self, node: Node) -> tuple:
        placement = node.placement
        return (_gl_matrix(placement.to_local), _rect_key(placement.rect), placement.opacity,
                placement.blend_mode, placement.wrap, placement.nearest)

    def _shape_field_key(self, node: Node) -> tuple:
        view = node.view
        return (view.GENERATOR_SHADER, tuple(self._generator_values(view, node.size).items()),
                _property_values(view), node.union_radius)

    def _shape_fill_key(self, node: Node) -> tuple:
        return (_property_values(node.view), node.view.pixels_per_unit(*node.size))

    def _python_key(self, node: Node) -> tuple:
        return (type(node.view), _property_values(node.view), float(node.view.opacity))

    # ------------------------------------------------------------------
    # Executors: one per node kind, each returning the node's texture
    # ------------------------------------------------------------------

    def _run_empty(self, node: Node) -> moderngl.Texture:
        texture = self._acquire_target(node.size)
        self._target_fbos[id(texture)].clear(*node.fill)
        return texture

    def _run_raster(self, node: Node) -> moderngl.Texture:
        return self._texture_for_image(node.view, node.image)

    def _run_generator(self, node: Node) -> moderngl.Texture:
        """The layer's premultiplied color in parent space, computed in layer-local coordinates."""
        view = node.view
        width, height = node.size
        frame_w, frame_h = view.frame_size(width, height)
        library_file, shader_file = view.GENERATOR_LIBRARY, view.GENERATOR_SHADER
        program, vao = self._program(f"generator:{library_file}:{shader_file}", lambda: (
            f"#version 330\n{self._shared_source}{_GENERATOR_HEAD}"
            f"{self._load_shader(library_file) if library_file else ''}"
            f"{self._load_shader(shader_file)}{_GENERATOR_MAIN}"
        ))
        engine_values = self._generator_values(view, node.size)
        for name, value in engine_values.items():
            if program.get(name, None) is not None:  # the compiler drops uniforms a layer does not use
                program[name].value = value
        bound = set(engine_values) | self._bind_properties(program, view)
        self._check_uniforms_bound(program, bound, shader_file)
        return self._draw_into(node.size, vao)

    def _generator_values(self, view, size: tuple[int, int]) -> dict:
        """The uniforms a generator pass gets from the engine (the layer's transform and frame)."""
        width, height = size
        frame_w, frame_h = view.frame_size(width, height)
        return {
            "u_inverse_transform": self._fragment_to_image_transform(view, width, height),
            "u_frame_size": (float(frame_w), float(frame_h)),
            "u_pixels_per_unit": view.pixels_per_unit(width, height),
            "u_wrap_mode": _WRAP_MODE_IDS[view.frame_wrap()],
        }

    def _run_filter(self, node: Node, source: moderngl.Texture) -> moderngl.Texture:
        """Full-frame adjustment pass reading `source`, its uniforms bound from the layer's Props."""
        view = node.view
        shader_file = view.SHADER_FILE
        program, vao = self._program(f"filter:{shader_file}:{getattr(view, 'SHADER_DIGEST', '')}",
                                     lambda: self._filter_source(shader_file))
        bound = {"u_source"} | self._bind_properties(program, view)
        if program.get("u_opacity", None) is not None:
            program["u_opacity"].value = float(view.opacity)
            bound.add("u_opacity")
        self._check_uniforms_bound(program, bound, shader_file)
        source.use(0)
        program["u_source"].value = 0
        return self._draw_into(node.size, vao)

    def _filter_source(self, shader_file: str) -> str:
        """An adjustment shader with the common preamble and the pass harness. `#line 1` makes
        compile errors give line numbers in the layer's own file."""
        # The concatenated shader carries no #version of its own; without this directive
        # NVIDIA compiles it as GLSL 1.10 and rejects texture()/textureSize()/out varyings.
        return f"#version 330\n{self._common_source}#line 1\n{self._load_shader(shader_file)}\n{_ADJUST_FRAGMENT_HARNESS}"

    def filter_shader_problem(self, shader_file: str, property_uniforms: set[str]) -> str | None:
        """Why an adjustment shader cannot run, or None: a compile error (with its line in
        `shader_file`) or a uniform that no property binds."""
        with self._ctx:
            try:
                program = self._ctx.program(vertex_shader=_QUAD_VERTEX_SHADER,
                                            fragment_shader=self._filter_source(shader_file))
            except moderngl.Error as e:
                return f"does not compile: {_compile_error(str(e))}"
            unbound = sorted(name for name in program if isinstance(program[name], moderngl.Uniform)
                             and name not in property_uniforms | {"u_source", "u_opacity"})
            program.release()
        return f"no @prop for {', '.join(unbound)}" if unbound else None

    def _run_place(self, node: Node, below: moderngl.Texture, content: moderngl.Texture) -> moderngl.Texture:
        """Blend `content` over `below` as the node's Placement says."""
        placement = node.placement
        content_node = node.inputs[1]
        rendered = content_node.kind != "raster"  # a render target, not an uploaded image
        stretched = not placement.to_local.isIdentity() or (placement.rect.width(), placement.rect.height()) != content_node.size
        content.filter = (moderngl.LINEAR, moderngl.LINEAR) if stretched and not placement.nearest else (moderngl.NEAREST, moderngl.NEAREST)
        content.repeat_x = content.repeat_y = placement.wrap == "Repeat"
        content.use(0)
        below.use(1)
        rect = placement.rect
        program = self._place_program
        program["u_texture"].value = 0
        program["u_dst"].value = 1
        program["u_inverse_transform"].value = _gl_matrix(_fragment_to_parent(node.size[1]) * placement.to_local)
        program["u_image_rect"].value = (rect.x(), rect.y(), rect.width(), rect.height())
        program["u_opacity"].value = placement.opacity
        program["u_source_premultiplied"].value = rendered or content_node.image.format() == QImage.Format_ARGB32_Premultiplied
        program["u_source_bottom_up"].value = rendered
        program["u_blend_mode"].value = _BLEND_MODE_IDS[placement.blend_mode]
        program["u_wrap_mode"].value = _WRAP_MODE_IDS[placement.wrap]
        return self._draw_into(node.size, self._place_vao)

    def _run_shape_field(self, node: Node, field: moderngl.Texture | None = None) -> moderngl.Texture:
        """A shape child's signed distance in its SDF group's pixels, merged with `field`."""
        view = node.view
        shader_file = view.GENERATOR_SHADER
        program, vao = self._program(f"shape_field:{shader_file}", lambda: (
            f"#version 330\n{self._shared_source}{_GENERATOR_HEAD}"
            f"{self._load_shader(shader_file)}{_SHAPE_FIELD_MAIN}"
        ))
        engine_values = {**self._generator_values(view, node.size),
                         "u_has_field": field is not None, "u_union_radius": node.union_radius, "u_field": 0}
        for name, value in engine_values.items():
            if program.get(name, None) is not None:
                program[name].value = value
        bound = set(engine_values) | self._bind_properties(program, view)
        self._check_uniforms_bound(program, bound, shader_file)
        if field is not None:
            field.use(0)
        return self._draw_into(node.size, vao)

    def _run_shape_fill(self, node: Node, field: moderngl.Texture) -> moderngl.Texture:
        """The SDF group's merged field filled like one shape (color, border, feather)."""
        program, vao = self._program("shape_fill", lambda: (
            f"#version 330\n{_SHAPE_FILL_HEAD}{self._load_shader(FilledShapeLayer.GENERATOR_LIBRARY)}{_SHAPE_FILL_MAIN}"
        ))
        program["u_pixels_per_unit"].value = node.view.pixels_per_unit(*node.size)
        program["u_field"].value = 0
        bound = {"u_pixels_per_unit", "u_field"} | self._bind_properties(program, node.view)
        self._check_uniforms_bound(program, bound, FilledShapeLayer.GENERATOR_LIBRARY)
        field.use(0)
        return self._draw_into(node.size, vao)

    def _run_python(self, node: Node, source: moderngl.Texture) -> moderngl.Texture:
        """Read the texture below, run the custom layer's process() on it and upload the result."""
        result = node.view.process_premultiplied(self._read_pixels(source))
        texture = self._acquire_target(node.size)
        texture.write(np.ascontiguousarray(result[::-1], dtype=np.float32).tobytes())  # GL rows start at the bottom
        return texture

    @staticmethod
    def _fragment_to_image_transform(view, doc_width: int, doc_height: int) -> tuple[float, ...]:
        """Mat3 mapping gl_FragCoord space -> layer-local pixel coords: the same
        layer's local_to_parent, folded with the framebuffer y-flip."""
        to_doc = view.local_to_parent(doc_width, doc_height)
        # QTransform composition applies the left factor first: flip fragcoords
        # into top-down doc space, then map doc -> layer-local pixels.
        return _gl_matrix(_fragment_to_parent(doc_height) * to_doc.inverted()[0])

    def _draw_into(self, size: tuple[int, int], vao: moderngl.VertexArray) -> moderngl.Texture:
        """Run a fullscreen pass into a fresh target of `size` (every fragment is written: no clear)."""
        texture = self._acquire_target(size)
        self._target_fbos[id(texture)].use()
        vao.render()
        return texture

    def _program(self, key: str, fragment_source) -> tuple[moderngl.Program, moderngl.VertexArray]:
        """Compile (once per key) a fullscreen-triangle program from `fragment_source()`."""
        entry = self._programs.get(key)
        if entry is None:
            program = self._ctx.program(vertex_shader=_QUAD_VERTEX_SHADER, fragment_shader=fragment_source())
            entry = (program, self._ctx.vertex_array(program, [(self._tri_buffer, "2f", "in_position")]))
            self._programs[key] = entry
        return entry

    @staticmethod
    def _bind_properties(program: moderngl.Program, view) -> set[str]:
        """Bind every `u_<name>` uniform the shader declares from the layer's Prop `name`.
        A color binds to a vec4 (RGBA) or a vec3 (RGB). A list of [x, y] pairs binds to a
        `vec2 u_<name>[N]` array plus `int u_<name>_count`."""
        bound = set()
        for spec in view.property_specs():
            uniform_name = f"u_{spec.name}"
            if program.get(uniform_name, None) is None:
                continue
            value = getattr(view, spec.name)
            if spec.kind == "color":
                color = QColor(value)
                rgba = (color.redF(), color.greenF(), color.blueF(), color.alphaF())
                program[uniform_name].value = rgba[: program[uniform_name].dimension]
            elif spec.kind == "choice":
                program[uniform_name].value = spec.choices.index(value)
            elif spec.kind == "vector2":
                program[uniform_name].value = (float(value[0]), float(value[1]))
            elif spec.kind == "list":
                array = program[uniform_name]
                if len(value) > array.array_length:
                    raise ShaderBindingError(f"{uniform_name}: {len(value)} items, the shader holds {array.array_length}")
                padded = np.zeros((array.array_length, 2), dtype=np.float32)
                padded[: len(value)] = value
                array.write(padded.tobytes())
                program[f"{uniform_name}_count"].value = len(value)
                bound.add(f"{uniform_name}_count")
            elif spec.kind in ("float", "int", "bool"):
                program[uniform_name].value = value
            else:
                raise ShaderBindingError(f"{uniform_name}: Prop kind {spec.kind!r} has no uniform binding")
            bound.add(uniform_name)
        return bound

    def _check_uniforms_bound(self, program: moderngl.Program, bound: set[str], shader_file: str):
        """Fail fast when a declared shader uniform has no binder (wiring bug)."""
        missing = [
            name for name in program
            if isinstance(program[name], moderngl.Uniform)
            and name not in bound
        ]
        if missing:
            raise ShaderBindingError(f"{shader_file}: unbound uniforms {missing}")

    # ------------------------------------------------------------------
    # Textures and render targets
    # ------------------------------------------------------------------

    def _texture_key(self, view, image: QImage) -> tuple:
        """The upload cache key of a layer image (worked out once per frame)."""
        texture_key = self._frame_texture_keys.get(id(image))
        if texture_key is None:
            texture_key = getattr(view, "texture_key", None)  # layers that know when their pixels change
            if texture_key is None:
                file_path = getattr(view, "file_path", "") or ""
                texture_key = self._image_cache_key(_image_bytes(image), file_path, image.width(), image.height())
            self._frame_texture_keys[id(image)] = texture_key
        return texture_key

    def _texture_for_image(self, view, image: QImage) -> moderngl.Texture:
        """Upload (or reuse) the layer image as an RGBA8 texture."""
        texture_key = self._texture_key(view, image)
        cached = self._texture_cache.get(texture_key)
        if cached is None:
            cached = self._upload_texture(image, texture_key)
        return cached

    def _upload_texture(self, image: QImage, key) -> moderngl.Texture:
        texture = self._ctx.texture((image.width(), image.height()), 4, _image_bytes(image), dtype="f1")
        texture.swizzle = "BGRA"  # QImage bytes are BGRA: sample logical RGBA
        if len(self._texture_cache) >= _MAX_TEXTURE_CACHE:
            self._texture_cache.popitem(last=False)[1].release()
        self._texture_cache[key] = texture
        return texture

    @staticmethod
    def _image_cache_key(raw_bytes: bytes, file_path: str, width: int, height: int) -> tuple:
        """Cache key: path + mtime is authoritative for file-backed images.

        Path-less images (tests, clipboard) key on their actual bytes; object
        identity is unsafe because freed QImage addresses get reused.
        """
        if file_path and os.path.isfile(file_path):
            try:
                mtime = os.path.getmtime(file_path)
            except OSError:
                mtime = 0.0
            return ("file", os.path.abspath(file_path), mtime, width, height)
        return ("bytes", hash(raw_bytes), width, height)

    def _acquire_target(self, size: tuple[int, int]) -> moderngl.Texture:
        """A render target texture of `size` from the pool (a new one when none is free)."""
        self._sizes_in_use.add(size)
        free = self._free_targets.get(size)
        if free:
            texture = free.pop()
        else:
            texture = self._ctx.texture(size, 4, dtype="f4")
            self._target_fbos[id(texture)] = self._ctx.framebuffer(color_attachments=[texture])
        # NEAREST: full-frame passes sample at exact texel centers, so filtering
        # must never mix neighboring texels.
        texture.filter = (moderngl.NEAREST, moderngl.NEAREST)
        texture.repeat_x = texture.repeat_y = False
        return texture

    def _trim_free_targets(self):
        """Release pooled targets of sizes the last frame did not use."""
        for size in [size for size in self._free_targets if size not in self._sizes_in_use]:
            for texture in self._free_targets.pop(size):
                self._target_fbos.pop(id(texture)).release()
                texture.release()

    def _read_display(self, texture: moderngl.Texture) -> QImage:
        """A render target as an 8-bit ARGB32_Premultiplied QImage, quantized on the GPU."""
        width, height = texture.size
        if self._display_target is None or self._display_target[0].size != texture.size:
            if self._display_target is not None:
                for resource in reversed(self._display_target):
                    resource.release()
            target = self._ctx.texture(texture.size, 4, dtype="f1")
            self._display_target = (target, self._ctx.framebuffer(color_attachments=[target]))
        target, framebuffer = self._display_target
        program, vao = self._program("display", lambda: _DISPLAY_FRAGMENT)
        texture.use(0)
        program["u_source"].value = 0
        framebuffer.use()
        vao.render()
        return QImage(framebuffer.read(components=4), width, height, width * 4,
                      QImage.Format_ARGB32_Premultiplied).copy()

    @staticmethod
    def _read_pixels(texture: moderngl.Texture) -> np.ndarray:
        """A render target's premultiplied float32 RGBA, top row first (GL rows start at the bottom)."""
        width, height = texture.size
        return np.frombuffer(texture.read(), dtype=np.float32).reshape(height, width, 4)[::-1]

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def release(self):
        """Free all GPU resources; the instance is unusable afterwards."""
        with self._ctx:
            self.cache_budget_bytes = 0
            self._evict(pinned=set())
            self._sizes_in_use = set()
            self._trim_free_targets()
            if self._display_target is not None:
                for resource in reversed(self._display_target):
                    resource.release()
            for texture in self._texture_cache.values():
                texture.release()
            self._texture_cache.clear()
            for program, vao in self._programs.values():
                vao.release()
                program.release()
            self._programs.clear()
            self._tri_buffer.release()
        self._ctx.release()

    @staticmethod
    def _load_shader(filename: str) -> str:
        path = os.path.join(SHADER_DIR, filename)
        with open(path, "r", encoding="utf-8") as f:
            return f.read()


_KEY_PARTS = {
    "empty": GpuRenderer._empty_key,
    "raster": GpuRenderer._raster_key,
    "generator": GpuRenderer._generator_key,
    "filter": GpuRenderer._filter_key,
    "place": GpuRenderer._place_key,
    "python": GpuRenderer._python_key,
    "shape_field": GpuRenderer._shape_field_key,
    "shape_fill": GpuRenderer._shape_fill_key,
}


_EXECUTORS = {
    "empty": GpuRenderer._run_empty,
    "raster": GpuRenderer._run_raster,
    "generator": GpuRenderer._run_generator,
    "filter": GpuRenderer._run_filter,
    "place": GpuRenderer._run_place,
    "python": GpuRenderer._run_python,
    "shape_field": GpuRenderer._run_shape_field,
    "shape_fill": GpuRenderer._run_shape_fill,
}


_gui_thread_renderer: GpuRenderer | None = None


def gui_thread_renderer() -> GpuRenderer:
    """The GUI thread's own renderer, for exports and layer actions (created on first use).
    Raises GpuUnavailableError when OpenGL cannot start."""
    global _gui_thread_renderer
    if _gui_thread_renderer is None:
        _gui_thread_renderer = GpuRenderer()
    return _gui_thread_renderer
