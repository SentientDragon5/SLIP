"""
SLIP GPU Engine: Experimental OpenGL compositing backend (ModernGL).

Renders a RenderSpec with the same contract as SlipRenderer, using fragment
shaders for adjustment layers and textured-quad passes for raster layers. Must
be created, used, and released on a single thread (the render thread).

All-or-nothing fallback: any layer type without a shader port raises
UnsupportedLayerError for the whole frame and the caller renders on CPU.

Blend semantics: raster quads are blended with the W3C compositing spec
formulas on straight-alpha colors, calibrated to match QPainter exactly
(including partial alphas and painter opacity; see history.md, Phase 3).
The accumulation buffer stays premultiplied.
"""

import os
import sys
from collections import OrderedDict

import numpy as np
import moderngl
from PySide6.QtGui import QImage, QColor, QTransform

from slip.core.render_spec import RenderSpec
from slip.layers.blend import BLEND_MODES
from slip.layers.procedural_layer import UNBOUNDED
from slip.layers.transform_layer import WRAP_MODES
from slip.core.renderer import iter_composite_layers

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

# Image quad pass: preceded by "#version 330", blend.glsl and frame_wrap.glsl.
_QUAD_FRAGMENT_MAIN = """
uniform sampler2D u_texture;        // source quad
uniform sampler2D u_dst;            // accumulated buffer, premultiplied BGRA
uniform mat3 u_inverse_transform;   // fragment coords -> layer-local pixel coords
uniform vec4 u_image_rect;          // where the image sits in layer pixels (x, y, w, h): usually the frame
uniform float u_opacity;
uniform bool u_source_premultiplied;
uniform int u_blend_mode;           // index in slip.layers.blend.BLEND_MODES
uniform int u_wrap_mode;            // frame_wrap.glsl; Repeat samples with GL_REPEAT
out vec4 frag_color;

void main() {
    // The accumulation attachment holds logical RGBA (shaders write logical),
    // so u_dst needs no swizzle. Layer textures are stored-BGRA and do.
    vec2 dst_uv = gl_FragCoord.xy / vec2(textureSize(u_dst, 0));
    vec4 dst = texture(u_dst, dst_uv);

    vec2 local = (u_inverse_transform * vec3(gl_FragCoord.xy, 1.0)).xy - u_image_rect.xy;
    vec2 size = u_image_rect.zw;
    vec2 uv = (u_wrap_mode == WRAP_MIRROR ? wrap_local(local, size, WRAP_MIRROR) : local) / size;
    vec4 src = vec4(0.0);  // clipped outside the image: transparent source
    if (u_wrap_mode != WRAP_CLIP || inside_frame(local, size)) {
        src = texture(u_texture, uv).bgra;  // logical RGBA
        if (!u_source_premultiplied) {
            src.rgb *= src.a;  // premultiply straight-alpha sources
        }
        src *= u_opacity;
    }
    frag_color = blend_layer(src, dst, u_blend_mode, u_opacity);  // logical RGBA; framebuffer stores BGRA
}
"""

# Generator pass (slip.layers.procedural_layer): "#version 330", blend.glsl, frame_wrap.glsl, this
# head, the layer's GENERATOR_LIBRARY and GENERATOR_SHADER (together they define
# `vec4 generate(vec2 local, vec2 frame_size)`, premultiplied RGBA), then main.
# u_<name> uniforms the shaders declare are bound from the layer's PROPERTIES.
_GENERATOR_HEAD = """
uniform sampler2D u_dst;
uniform mat3 u_inverse_transform;   // fragment coords -> layer-local pixel coords
uniform vec2 u_frame_size;
uniform float u_pixels_per_unit;    // canvas pixels per layer pixel
uniform float u_opacity;
uniform int u_blend_mode;
uniform int u_wrap_mode;            // frame_wrap.glsl
out vec4 frag_color;
"""

_GENERATOR_MAIN = """
void main() {
    vec4 dst = texture(u_dst, gl_FragCoord.xy / vec2(textureSize(u_dst, 0)));
    vec2 local = (u_inverse_transform * vec3(gl_FragCoord.xy, 1.0)).xy;
    vec4 color = vec4(0.0);
    if (u_wrap_mode != WRAP_CLIP || inside_frame(local, u_frame_size)) {
        color = generate(wrap_local(local, u_frame_size, u_wrap_mode), u_frame_size);
    }
    frag_color = blend_layer(color * u_opacity, dst, u_blend_mode, u_opacity);
}
"""

_ADJUST_FRAGMENT_HARNESS = """
void main() {
    vec2 uv = frag_uv();
    frag_color = output_stored(process(source_rgba(), uv));
}
"""

_MAX_TEXTURE_CACHE = 32


def _image_bytes(image: QImage) -> bytes:
    """Tightly packed BGRA rows of a 32-bit QImage."""
    rows = np.frombuffer(image.constBits(), dtype=np.uint8, count=image.sizeInBytes())
    return rows.reshape(image.height(), image.bytesPerLine())[:, : image.width() * 4].copy().tobytes()
_MAX_LUT_CACHE = 8


class GpuUnavailableError(Exception):
    """Raised when no usable OpenGL context can be created."""


class UnsupportedLayerError(Exception):
    """Raised when a frame contains layers without shader ports (per-frame CPU fallback)."""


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


class GpuRenderer:
    """Experimental GPU compositor mirroring SlipRenderer.render semantics."""

    def __init__(self):
        # Route to the discrete GPU on hybrid-graphics Windows systems before
        # the context binds to the default (usually integrated) adapter.
        self.gpu_preference_newly_set = _ensure_high_performance_gpu_preference()
        try:
            self._ctx = moderngl.create_context(standalone=True)
        except Exception as e:
            raise GpuUnavailableError(f"OpenGL context creation failed: {e}") from e
        self.renderer_name = str(self._ctx.info.get("GL_RENDERER", "unknown"))

        self._texture_cache: OrderedDict[tuple, moderngl.Texture] = OrderedDict()
        self._lut_cache: OrderedDict[tuple, moderngl.Texture] = OrderedDict()
        self._adjust_programs: dict[str, tuple[moderngl.Program, moderngl.VertexArray]] = {}
        self._fbo_a: moderngl.Framebuffer | None = None
        self._fbo_b: moderngl.Framebuffer | None = None
        self._fbo_size: tuple[int, int] = (0, 0)
        self._fbo_pool: dict[tuple[int, int], tuple] = {}

        self._common_source = self._load_shader("common.glsl")
        self._shared_source = self._load_shader("blend.glsl") + self._load_shader("frame_wrap.glsl")
        self._tri_buffer = self._ctx.buffer(_FULLSCREEN_VERTICES.tobytes())
        self._quad_program = self._ctx.program(
            vertex_shader=_QUAD_VERTEX_SHADER,
            fragment_shader=f"#version 330\n{self._shared_source}{_QUAD_FRAGMENT_MAIN}",
        )
        self._quad_vao = self._ctx.vertex_array(
            self._quad_program,
            [(self._tri_buffer, "2f", "in_position")],
        )

    # ------------------------------------------------------------------
    # Frame rendering
    # ------------------------------------------------------------------

    def render(self, spec: RenderSpec) -> QImage:
        """Composite a spec bottom-to-top on the GPU and return an ARGB32_Premultiplied QImage."""
        if spec.width <= 0 or spec.height <= 0:
            return QImage()
        return self._readback(self._composite_spec(spec))

    def _composite_spec(self, spec: RenderSpec) -> moderngl.Framebuffer:
        """Composite a spec into this context and return its accumulated framebuffer."""
        self._ensure_framebuffers(spec.width, spec.height)
        views = [snapshot.materialize() for snapshot in spec.layers]

        self._fbo_a.clear(0.0, 0.0, 0.0, 0.0)
        accumulated = self._fbo_a
        for view in iter_composite_layers(views):
            accumulated = self._render_view(view, accumulated)
        return accumulated

    def _render_view(self, view, accumulated: moderngl.Framebuffer) -> moderngl.Framebuffer:
        layer_type = getattr(view, "LAYER_TYPE", "")
        generator_shader = getattr(view, "GENERATOR_SHADER", None)
        if generator_shader:
            return self._render_generator(view, generator_shader, accumulated)
        frame_image = getattr(view, "frame_image", None)
        image = frame_image(*accumulated.viewport[2:4]) if frame_image is not None else None
        if image is not None:
            if image.isNull():
                return accumulated  # QPainter drawImage of a null image is a no-op
            return self._draw_quad(view, image, accumulated)

        shader_file = getattr(view, "SHADER_FILE", None)
        if shader_file:
            return self._render_adjustment(view, shader_file, accumulated)

        if layer_type == "Horizon" and abs(getattr(view, "angle", 0.0)) > 1e-4:
            raise UnsupportedLayerError("Horizon rotation has no shader port")
        if layer_type in ("Crop", "Horizon"):
            return accumulated  # output-boundary crops (CPU no-op too)

        if layer_type == "Render Texture":
            nested_spec = getattr(view, "nested_spec", None)
            if nested_spec is None or not nested_spec.layers:
                return accumulated  # missing / cyclic target renders transparent
            # Render the referenced output at its own dimensions in this same GL
            # context, then restore this frame's ping-pong pair before drawing.
            saved = (self._fbo_a, self._fbo_b, self._fbo_size)
            try:
                nested_img = self._readback(self._composite_spec(nested_spec))
            finally:
                self._fbo_a, self._fbo_b, self._fbo_size = saved
            if nested_img.isNull():
                return accumulated
            return self._draw_quad(view, nested_img, accumulated)

        raise UnsupportedLayerError(f"Layer type '{layer_type}' has no shader port")

    # ------------------------------------------------------------------
    # Raster quad pass (shader-based W3C blending, ping-pong safe)
    # ------------------------------------------------------------------

    def _draw_quad(self, view, image: QImage, target: moderngl.Framebuffer) -> moderngl.Framebuffer:
        """Draw a transformed, opacity-scaled image quad blended over the target."""
        texture = self._texture_for_image(view, image)
        width, height = target.viewport[2], target.viewport[3]
        inverse = self._fragment_to_image_transform(view, width, height)

        # The blend shader samples the destination it writes, so the pass
        # ping-pongs into the other framebuffer (no feedback loop). The
        # fullscreen triangle overwrites every fragment, so no clear needed.
        other = self._other_fbo(target)

        texture.use(0)
        target.color_attachments[0].use(1)
        self._quad_program["u_texture"].value = 0
        self._quad_program["u_dst"].value = 1
        self._quad_program["u_inverse_transform"].value = inverse
        image_rect = view.placed_image_rect(width, height, image)
        if image_rect.width() <= 0 or image_rect.height() <= 0:
            return target
        self._quad_program["u_image_rect"].value = (
            image_rect.x(), image_rect.y(), image_rect.width(), image_rect.height())
        self._quad_program["u_opacity"].value = float(view.opacity)
        self._quad_program["u_source_premultiplied"].value = (
            image.format() == QImage.Format_ARGB32_Premultiplied
        )
        self._quad_program["u_blend_mode"].value = _BLEND_MODE_IDS.get(
            str(getattr(view, "blend_mode", "Normal")), 0
        )
        wrap = getattr(view, "wrap", "Clip")
        self._quad_program["u_wrap_mode"].value = _WRAP_MODE_IDS[wrap]
        texture.repeat_x = texture.repeat_y = wrap == "Repeat"

        other.use()
        self._quad_vao.render()
        return other

    @staticmethod
    def _fragment_to_image_transform(view, doc_width: int, doc_height: int) -> tuple[float, ...]:
        """Mat3 mapping gl_FragCoord space -> image-local pixel coords.

        The same local_to_parent the CPU renderer draws with, folded with the
        framebuffer y-flip.
        """
        to_doc = view.local_to_parent(doc_width, doc_height)
        fragment_to_doc = QTransform().translate(0.0, doc_height).scale(1.0, -1.0)
        # QTransform composition applies the left factor first: flip fragcoords
        # into top-down doc space, then map doc -> image-local pixels.
        inverse = fragment_to_doc * to_doc.inverted()[0]
        # GL mat3 is column-major; QTransform applies x' = m11*x + m21*y + dx,
        # so each GL column is one QTransform row.
        return (
            inverse.m11(), inverse.m12(), inverse.m13(),
            inverse.m21(), inverse.m22(), inverse.m23(),
            inverse.m31(), inverse.m32(), inverse.m33(),
        )

    # ------------------------------------------------------------------
    # Generator pass (procedural layers)
    # ------------------------------------------------------------------

    def _render_generator(self, view, shader_file: str, accumulated: moderngl.Framebuffer) -> moderngl.Framebuffer:
        """Full-screen pass computing the layer's color in layer-local coordinates
        and blending it over the accumulated buffer, ping-ponging."""
        width, height = accumulated.viewport[2], accumulated.viewport[3]
        frame_w, frame_h = view.frame_size(width, height)
        if frame_w <= 0 or frame_h <= 0:
            return accumulated
        program, vao = self._generator_program(view.GENERATOR_LIBRARY, shader_file)

        accumulated.color_attachments[0].use(0)
        engine_values = {
            "u_dst": 0,
            "u_inverse_transform": self._fragment_to_image_transform(view, width, height),
            "u_frame_size": (float(frame_w), float(frame_h)),
            "u_pixels_per_unit": view.pixels_per_unit(width, height),
            "u_opacity": float(view.opacity),
            "u_blend_mode": _BLEND_MODE_IDS[view.blend_mode],
            "u_wrap_mode": _WRAP_MODE_IDS[view.frame_wrap()],
        }
        for name, value in engine_values.items():
            if program.get(name, None) is not None:  # the compiler drops uniforms a layer does not use
                program[name].value = value
        bound = set(engine_values) | self._bind_properties(program, view)
        self._check_uniforms_bound(program, bound, shader_file)

        other = self._other_fbo(accumulated)
        other.use()
        vao.render()
        return other

    @staticmethod
    def _bind_properties(program: moderngl.Program, view) -> set[str]:
        """Bind every `u_<name>` uniform the shader declares from the layer's Prop `name`.
        A list of [x, y] pairs binds to a `vec2 u_<name>[N]` array plus `int u_<name>_count`."""
        bound = set()
        for spec in view.property_specs():
            uniform_name = f"u_{spec.name}"
            if program.get(uniform_name, None) is None:
                continue
            value = getattr(view, spec.name)
            if spec.kind == "color":
                color = QColor(value)
                program[uniform_name].value = (color.redF(), color.greenF(), color.blueF(), color.alphaF())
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

    def _generator_program(self, library_file: str, shader_file: str) -> tuple[moderngl.Program, moderngl.VertexArray]:
        """Compile (lazily) and return the program/VAO pair for one generator shader."""
        key = f"generator:{library_file}:{shader_file}"
        entry = self._adjust_programs.get(key)
        if entry is None:
            library = self._load_shader(library_file) if library_file else ""
            program = self._ctx.program(
                vertex_shader=_QUAD_VERTEX_SHADER,
                fragment_shader=(
                    f"#version 330\n{self._shared_source}{_GENERATOR_HEAD}"
                    f"{library}{self._load_shader(shader_file)}{_GENERATOR_MAIN}"
                ),
            )
            vao = self._ctx.vertex_array(program, [(self._tri_buffer, "2f", "in_position")])
            entry = (program, vao)
            self._adjust_programs[key] = entry
        return entry

    # ------------------------------------------------------------------
    # Adjustment passes
    # ------------------------------------------------------------------

    def _render_adjustment(self, view, shader_file: str, accumulated: moderngl.Framebuffer) -> moderngl.Framebuffer:
        """Full-screen adjustment pass reading the accumulated buffer, ping-ponging."""
        layer_type = getattr(view, "LAYER_TYPE", "")
        binder = _UNIFORM_BINDERS.get(layer_type, GpuRenderer._bind_generic)

        program, vao = self._adjust_program(shader_file)
        width, height = accumulated.viewport[2], accumulated.viewport[3]
        bound = binder(self, program, view, (width, height))
        if bound is None:
            return accumulated  # CPU-equivalent no-op: skip the pass entirely
        self._check_uniforms_bound(program, bound, shader_file)

        accumulated.color_attachments[0].use(0)
        program["u_source"].value = 0

        other = self._other_fbo(accumulated)
        other.use()
        vao.render()
        return other

    def _adjust_program(self, shader_file: str) -> tuple[moderngl.Program, moderngl.VertexArray]:
        """Compile (lazily) and return the program/VAO pair for one layer shader."""
        entry = self._adjust_programs.get(shader_file)
        if entry is None:
            # The concatenated adjustment shader carries no #version of its own;
            # without this directive NVIDIA compiles it as GLSL 1.10 and rejects
            # texture()/textureSize()/out varyings (AMD silently defaults to 330).
            program = self._ctx.program(
                vertex_shader=_QUAD_VERTEX_SHADER,
                fragment_shader=f"#version 330\n{self._common_source}{self._load_shader(shader_file)}{_ADJUST_FRAGMENT_HARNESS}",
            )
            vao = self._ctx.vertex_array(
                program,
                [(self._tri_buffer, "2f", "in_position")],
            )
            entry = (program, vao)
            self._adjust_programs[shader_file] = entry
        return entry

    def _check_uniforms_bound(self, program: moderngl.Program, bound: set[str], shader_file: str):
        """Fail fast when a declared shader uniform has no binder (wiring bug)."""
        missing = [
            name for name in program
            if isinstance(program[name], moderngl.Uniform)
            and name not in bound
            and name != "u_source"  # bound by _render_adjustment, not the binder
        ]
        if missing:
            raise ShaderBindingError(f"{shader_file}: unbound uniforms {missing}")

    @staticmethod
    def _normalized_color(color: QColor) -> tuple[float, float, float]:
        return (color.red() / 255.0, color.green() / 255.0, color.blue() / 255.0)

    def _lut_texture(self, kind: str, lut_u8: np.ndarray) -> moderngl.Texture:
        """Upload (or reuse) a 256x1 R8 LUT computed on the CPU for exact parity."""
        key = (kind, lut_u8.tobytes())
        texture = self._lut_cache.get(key)
        if texture is None:
            texture = self._ctx.texture((256, 1), 1, lut_u8.tobytes(), dtype="f1")
            texture.filter = (moderngl.NEAREST, moderngl.NEAREST)
            if len(self._lut_cache) >= _MAX_LUT_CACHE:
                self._lut_cache.popitem(last=False)
            self._lut_cache[key] = texture
        return texture

    def _bind_lut_uniform(self, program, kind: str, lut_u8: np.ndarray) -> str:
        self._lut_texture(kind, lut_u8).use(1)
        program["u_lut"].value = 1
        return "u_lut"

    # Per-layer uniform binders. Each returns the set of bound uniform names,
    # or None to skip the pass (mirroring a CPU-side no-op early return).
    def _bind_exposure(self, program, view, size) -> set[str] | None:
        from slip.layers.exposure_layer import ExposureLayer

        lut_u8 = ExposureLayer.compute_lut_u8(view.exposure, view.offset, view.gamma, view.opacity)
        return {self._bind_lut_uniform(program, "exposure", lut_u8)}

    def _bind_brightness_contrast(self, program, view, size) -> set[str] | None:
        from slip.layers.brightness_contrast_layer import BrightnessContrastLayer

        if abs(view.brightness) < 1e-4 and abs(view.contrast) < 1e-4:
            return None
        lut_u8 = BrightnessContrastLayer.compute_lut_u8(view.brightness, view.contrast, view.opacity)
        return {self._bind_lut_uniform(program, "brightness_contrast", lut_u8)}

    def _bind_black_point(self, program, view, size) -> set[str] | None:
        from slip.layers.black_point_layer import BlackPointLayer

        if abs(view.black_point) < 1e-4 and abs(view.lift) < 1e-4:
            return None
        lut_u8 = BlackPointLayer.compute_lut_u8(view.black_point, view.lift, view.opacity)
        return {self._bind_lut_uniform(program, "black_point", lut_u8)}

    def _bind_saturation(self, program, view, size) -> set[str] | None:
        if abs(view.saturation - 1.0) < 1e-4:
            return None
        program["u_saturation"].value = float(view.saturation)
        program["u_opacity"].value = float(view.opacity)
        return {"u_saturation", "u_opacity"}

    def _bind_vibrance(self, program, view, size) -> set[str] | None:
        from slip.layers import vibrance_layer

        if abs(view.vibrance) < 1e-4:
            return None
        program["u_amount"].value = float(view.vibrance) / 100.0 * float(view.opacity)
        program["u_skin_hue"].value = vibrance_layer.SKIN_HUE
        program["u_skin_half_width"].value = vibrance_layer.SKIN_HUE_HALF_WIDTH
        program["u_skin_protection"].value = vibrance_layer.SKIN_PROTECTION
        return {"u_amount", "u_skin_hue", "u_skin_half_width", "u_skin_protection"}

    def _bind_colorize(self, program, view, size) -> set[str] | None:
        if view.strength <= 0.0:
            return None
        program["u_color"].value = self._normalized_color(view.color)
        program["u_strength"].value = float(view.strength)
        program["u_opacity"].value = float(view.opacity)
        return {"u_color", "u_strength", "u_opacity"}

    def _bind_tint(self, program, view, size) -> set[str] | None:
        if view.strength <= 0.0:
            return None
        program["u_color"].value = self._normalized_color(view.color)
        program["u_strength"].value = float(view.strength)
        program["u_opacity"].value = float(view.opacity)
        program["u_preserve_luminosity"].value = bool(view.preserve_luminosity)
        return {"u_color", "u_strength", "u_opacity", "u_preserve_luminosity"}

    def _bind_color_grading(self, program, view, size) -> set[str] | None:
        has_shadow_tint = view.shadows_tint != QColor("#000000")
        has_high_tint = view.highlights_tint != QColor("#FFFFFF")
        is_default = (
            abs(view.lift) < 1e-4
            and abs(view.gamma - 1.0) < 1e-4
            and abs(view.gain - 1.0) < 1e-4
            and abs(view.temperature) < 1e-4
            and not has_shadow_tint
            and not has_high_tint
        )
        if is_default:
            return None
        program["u_lift"].value = float(view.lift)
        program["u_gamma"].value = float(view.gamma)
        program["u_gain"].value = float(view.gain)
        program["u_temperature"].value = float(view.temperature)
        program["u_shadows_tint"].value = self._normalized_color(view.shadows_tint)
        program["u_highlights_tint"].value = self._normalized_color(view.highlights_tint)
        program["u_has_shadow_tint"].value = has_shadow_tint
        program["u_has_high_tint"].value = has_high_tint
        program["u_opacity"].value = float(view.opacity)
        return {
            "u_lift", "u_gamma", "u_gain", "u_temperature",
            "u_shadows_tint", "u_highlights_tint",
            "u_has_shadow_tint", "u_has_high_tint", "u_opacity",
        }

    def _bind_generic(self, program, view, size) -> set[str]:
        """Layers without a binder of their own: `u_<prop>` from their Props, plus `u_opacity`."""
        program["u_opacity"].value = float(view.opacity)
        return self._bind_properties(program, view) | {"u_opacity"}

    def _bind_invert(self, program, view, size) -> set[str] | None:
        if view.strength <= 0.0 or not (view.invert_r or view.invert_g or view.invert_b):
            return None
        program["u_strength"].value = float(view.strength)
        program["u_opacity"].value = float(view.opacity)
        program["u_invert_r"].value = bool(view.invert_r)
        program["u_invert_g"].value = bool(view.invert_g)
        program["u_invert_b"].value = bool(view.invert_b)
        return {"u_strength", "u_opacity", "u_invert_r", "u_invert_g", "u_invert_b"}

    def _bind_vignette(self, program, view, size) -> set[str] | None:
        if abs(view.amount) < 1e-4:
            return None
        program["u_amount"].value = float(view.amount)
        program["u_radius"].value = float(view.radius)
        program["u_softness"].value = float(view.softness)
        program["u_roundness"].value = float(view.roundness)
        program["u_feather"].value = float(view.feather)
        program["u_color"].value = self._normalized_color(view.color)
        program["u_opacity"].value = float(view.opacity)
        return {"u_amount", "u_radius", "u_softness", "u_roundness", "u_feather", "u_color", "u_opacity"}

    def _bind_remove_background(self, program, view, size) -> set[str] | None:
        if view.tolerance <= 0.0:
            return None
        program["u_key_color"].value = self._normalized_color(view.key_color)
        program["u_tolerance"].value = float(view.tolerance)
        program["u_feather"].value = float(view.feather)
        program["u_opacity"].value = float(view.opacity)
        return {"u_key_color", "u_tolerance", "u_feather", "u_opacity"}

    def _bind_heightmap(self, program, view, size) -> set[str] | None:
        program["u_strength"].value = float(view.strength)
        program["u_invert"].value = bool(view.invert)
        program["u_opacity"].value = float(view.opacity)
        return {"u_strength", "u_invert", "u_opacity"}

    def _bind_skin_tone(self, program, view, size) -> set[str] | None:
        if (
            not getattr(view, "visible", True) or float(view.opacity) <= 0.0
            or float(view.strength) <= 0.0
            or (abs(float(view.saturation)) < 1e-4 and abs(float(view.warmth)) < 1e-4)
        ):
            return None  # mirrors SkinToneLayer._is_noop()
        program["u_hue_center"].value = float(view.hue_center)
        program["u_hue_range"].value = max(1.0, float(view.hue_range))
        program["u_min_saturation"].value = max(0.0, float(view.min_saturation))
        program["u_saturation"].value = float(view.saturation)
        program["u_warmth"].value = float(view.warmth)
        program["u_strength"].value = float(view.strength)
        program["u_opacity"].value = float(view.opacity)
        return {
            "u_hue_center", "u_hue_range", "u_min_saturation", "u_saturation",
            "u_warmth", "u_strength", "u_opacity",
        }

    def _bind_upscale(self, program, view, size) -> set[str] | None:
        if abs(view.scale_x - 1.0) <= 1e-6 and abs(view.scale_y - 1.0) <= 1e-6:
            return None  # CPU UpscaleLayer.render() no-op at identity scale
        program["u_scale"].value = (float(view.scale_x), float(view.scale_y))
        program["u_nearest"].value = str(view.filter) == "Nearest"
        program["u_opacity"].value = float(view.opacity)
        return {"u_scale", "u_nearest", "u_opacity"}

    def _bind_normal_map(self, program, view, size) -> set[str] | None:
        if size[0] <= 1 or size[1] <= 1:
            return None  # CPU early-return on degenerate buffers
        program["u_strength"].value = float(view.strength)
        program["u_invert_x"].value = bool(view.invert_x)
        program["u_invert_y"].value = bool(view.invert_y)
        program["u_opacity"].value = float(view.opacity)
        return {"u_strength", "u_invert_x", "u_invert_y", "u_opacity"}

    # ------------------------------------------------------------------
    # Textures and framebuffers
    # ------------------------------------------------------------------

    def _texture_for_image(self, view, image: QImage) -> moderngl.Texture:
        """Upload (or reuse) the layer image as an RGBA8 texture with BGRA component order."""
        width, height = image.width(), image.height()
        texture_key = getattr(view, "texture_key", None)  # layers that know when their pixels change
        if texture_key is not None:
            cached = self._texture_cache.get(texture_key)
            if cached is None:
                cached = self._upload_texture(image, texture_key)
            return cached
        file_path = getattr(view, "file_path", "") or ""
        key = self._image_cache_key(_image_bytes(image), file_path, width, height)
        cached = self._texture_cache.get(key)
        if cached is not None:
            return cached
        return self._upload_texture(image, key)

    def _upload_texture(self, image: QImage, key) -> moderngl.Texture:
        texture = self._ctx.texture((image.width(), image.height()), 4, _image_bytes(image), dtype="f1")
        texture.filter = (moderngl.LINEAR, moderngl.LINEAR)
        texture.repeat_x = False
        texture.repeat_y = False
        if len(self._texture_cache) >= _MAX_TEXTURE_CACHE:
            self._texture_cache.popitem(last=False)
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

    def _other_fbo(self, fbo: moderngl.Framebuffer) -> moderngl.Framebuffer:
        return self._fbo_b if fbo is self._fbo_a else self._fbo_a

    def _ensure_framebuffers(self, width: int, height: int):
        key = (width, height)
        if self._fbo_size == key and self._fbo_a is not None:
            return
        # Pool by size so nested Render Texture specs can composite at their own
        # dimensions without disturbing the in-flight frame's ping-pong pair.
        pair = self._fbo_pool.get(key)
        if pair is None:
            textures = []
            for _ in range(2):
                # NEAREST: adjustment and blend passes sample at exact texel
                # centers, so filtering must never mix neighboring texels.
                texture = self._ctx.texture((width, height), 4, dtype="f1")
                texture.filter = (moderngl.NEAREST, moderngl.NEAREST)
                textures.append(texture)
            pair = (
                self._ctx.framebuffer(color_attachments=[textures[0]]),
                self._ctx.framebuffer(color_attachments=[textures[1]]),
            )
            self._fbo_pool[key] = pair
            if len(self._fbo_pool) > 8:
                stale_key, stale = next(iter(self._fbo_pool.items()))
                if stale_key != self._fbo_size:
                    for fbo in stale:
                        fbo.color_attachments[0].release()
                        fbo.release()
                    del self._fbo_pool[stale_key]
        self._fbo_a, self._fbo_b = pair
        self._fbo_size = key

    def _release_framebuffers(self):
        for pair in self._fbo_pool.values():
            for fbo in pair:
                fbo.color_attachments[0].release()
                fbo.release()
        self._fbo_pool.clear()
        self._fbo_a = self._fbo_b = None
        self._fbo_size = (0, 0)

    def _readback(self, fbo: moderngl.Framebuffer) -> QImage:
        """Read the framebuffer into a top-down ARGB32_Premultiplied QImage."""
        width, height = fbo.viewport[2], fbo.viewport[3]
        data = np.frombuffer(fbo.read(components=4), dtype=np.uint8).reshape(height, width, 4)
        data = data[::-1]  # GL origin is bottom-left; QImage is top-down

        bgra = np.empty((height, width, 4), dtype=np.uint8)
        bgra[:, :, 0] = data[:, :, 2]  # B
        bgra[:, :, 1] = data[:, :, 1]  # G
        bgra[:, :, 2] = data[:, :, 0]  # R
        bgra[:, :, 3] = data[:, :, 3]  # A
        return QImage(bgra.tobytes(), width, height, width * 4, QImage.Format_ARGB32_Premultiplied).copy()

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def release(self):
        """Free all GPU resources; the instance is unusable afterwards."""
        self._release_framebuffers()
        for texture in self._texture_cache.values():
            texture.release()
        self._texture_cache.clear()
        for texture in self._lut_cache.values():
            texture.release()
        self._lut_cache.clear()
        for program, vao in self._adjust_programs.values():
            vao.release()
            program.release()
        self._adjust_programs.clear()
        if self._quad_vao is not None:
            self._quad_vao.release()
            self._quad_program.release()
        self._tri_buffer.release()
        self._ctx.release()

    @staticmethod
    def _load_shader(filename: str) -> str:
        path = os.path.join(SHADER_DIR, filename)
        with open(path, "r", encoding="utf-8") as f:
            return f.read()


# LAYER_TYPE -> binder method registry (engine wiring; shaders live on the classes)
_UNIFORM_BINDERS = {
    "Exposure": GpuRenderer._bind_exposure,
    "Brightness Contrast": GpuRenderer._bind_brightness_contrast,
    "BlackPoint": GpuRenderer._bind_black_point,
    "Saturation": GpuRenderer._bind_saturation,
    "Vibrance": GpuRenderer._bind_vibrance,
    "Colorize": GpuRenderer._bind_colorize,
    "Tint": GpuRenderer._bind_tint,
    "Color Grading": GpuRenderer._bind_color_grading,
    "Invert": GpuRenderer._bind_invert,
    "Vignette": GpuRenderer._bind_vignette,
    "Remove Background": GpuRenderer._bind_remove_background,
    "Heightmap": GpuRenderer._bind_heightmap,
    "Normal Map": GpuRenderer._bind_normal_map,
    "Upscale": GpuRenderer._bind_upscale,
    "Skin Tone": GpuRenderer._bind_skin_tone,
}
