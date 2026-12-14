"""
SLIP Render Graph: a frame as a directed acyclic graph of nodes.

Each node turns its input textures into exactly one output texture; the GPU
engine runs one executor per node kind. A layer stack compiles to a chain:

    empty -> place(below, content) -> filter(below) -> ...

- An adjustment layer is a `filter` node over everything below it.
- A content layer is a content node (`raster` pixels in layer space, or a
  `generator` evaluated in parent space) feeding a `place` node that applies
  the layer's transform, opacity and blend mode over everything below. Inputs
  run in order, so everything below is done before a layer's content.
- A group's content is its children's chain, compiled at the parent's size.
- An SDF group's content is a `shape_fill` of a chain of `shape_field` nodes:
  each shape child's signed distance (in the red channel), smooth-unioned with
  the field of the shapes below it.
- A Render Texture layer's content is the root node of the referenced output's
  own graph, compiled at that output's size.
- A Horizon rotation places everything below, rotated, over a transparent node.
- As exported (`compile_output` with `apply_output_crop`), the stack also changes size as it
  goes: the first visible Crop or Horizon cuts everything below it to its window, and an
  Upscale resamples everything below it to a larger (or smaller) texture. Layers above see
  the new size as their canvas. The viewport keeps the document size throughout.
- A Python custom layer is a `python` node: the engine reads the texture below,
  runs the script's process() and uploads the result.

Separating content from placement is what the node graph editor will build on:
a content node can later feed several places, a mask or another node.
"""

from dataclasses import dataclass

from PySide6.QtCore import QRectF
from PySide6.QtGui import QTransform

from slip.core.render_spec import RenderSpec
from slip.layers.crop_layer import CropLayer
from slip.layers.filled_shape_layer import FilledShapeLayer

NODE_KINDS = ("empty", "raster", "generator", "filter", "place", "python", "shape_field", "shape_fill")


@dataclass(frozen=True)
class Placement:
    """How a `place` node lays its content over what is below it."""

    to_local: QTransform  # parent pixels -> content-local pixels
    rect: QRectF          # where the content sits in local pixels (it is stretched over it)
    opacity: float = 1.0
    blend_mode: str = "Normal"
    wrap: str = "Clip"
    nearest: bool = False  # sample hard pixels even when the content is stretched

    @classmethod
    def parent_space(cls, size: tuple[int, int], opacity: float = 1.0, blend_mode: str = "Normal") -> "Placement":
        """Content that already covers the parent pixel for pixel."""
        return cls(QTransform(), QRectF(0.0, 0.0, *size), opacity, blend_mode)

    @classmethod
    def of_layer(cls, view, parent_size: tuple[int, int], content_size: tuple[int, int]) -> "Placement | None":
        """Content of `content_size` drawn over a transform layer's frame; None when it covers nothing."""
        width, height = parent_size
        rect = view.placed_image_rect(width, height, content_size)
        if rect.width() <= 0 or rect.height() <= 0:
            return None
        to_parent = view.local_to_parent(width, height)
        return cls(to_parent.inverted()[0], rect, float(view.opacity), str(view.blend_mode), getattr(view, "wrap", "Clip"))


@dataclass(frozen=True, eq=False)
class Node:
    """One step of a frame: `kind` names the executor, `view` the layer whose values it reads."""

    kind: str
    size: tuple[int, int]  # output texture width, height
    inputs: tuple["Node", ...] = ()
    view: object = None
    image: object = None  # raster content (QImage)
    placement: Placement | None = None  # place nodes: inputs are (below, content)
    fill: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)  # empty nodes: premultiplied RGBA
    union_radius: float = 0.0  # shape_field nodes: smooth-union radius with the input field, in pixels

    def __post_init__(self):
        if self.kind not in NODE_KINDS:
            raise ValueError(f"Unknown node kind {self.kind!r}")


def iter_composite_layers(views):
    """Yield renderable layers in compositing order: normal stack then always-on-top.

    Single source of truth for layer ordering and visibility/opacity gating,
    used by the graph compiler.
    """
    normal_views = [v for v in views if not getattr(v, "always_on_top", False)]
    top_views = [v for v in views if getattr(v, "always_on_top", False)]
    for view in list(reversed(normal_views)) + list(reversed(top_views)):
        if getattr(view, "visible", True) and getattr(view, "opacity", 1.0) > 0.0:
            yield view


def compile_spec(spec: RenderSpec) -> Node:
    """The graph of one output: its layer stack as a chain at the output's size."""
    return compile_stack([snapshot.materialize() for snapshot in spec.layers], (spec.width, spec.height))


def first_visible_crop(views):
    """The Crop or Horizon whose window the output is cut to: the first visible one, or None."""
    return next((view for view in views if isinstance(view, CropLayer) and view.visible and view.opacity > 0.0), None)


def resampled_size(size: tuple[int, int], upscale) -> tuple[int, int]:
    """`size` after an Upscale layer's scale."""
    return max(1, round(size[0] * upscale.scale_x)), max(1, round(size[1] * upscale.scale_y))


def exported_size(views, size: tuple[int, int]) -> tuple[int, int]:
    """The size of the output as exported: `size` carried up the stack, each Upscale resampling
    it and the first visible Crop or Horizon cutting it to its window."""
    crop = first_visible_crop(views)
    for view in iter_composite_layers(views):
        if getattr(view, "LAYER_TYPE", "") == "Upscale":
            size = resampled_size(size, view)
        if view is crop:
            size = crop.crop_transform(*size)[1]
    return size


def compile_output(spec: RenderSpec, include_background: bool, apply_output_crop: bool) -> Node:
    """The graph of an output: its layer stack over its background color (when it has one and
    `include_background`). With `apply_output_crop` it is the output as exported: Crop and
    Upscale layers resize the stack in place (see the module docstring)."""
    views = [snapshot.materialize() for snapshot in spec.layers]
    size = (spec.width, spec.height)
    fill = (0.0, 0.0, 0.0, 0.0)
    if include_background and spec.bg_color is not None:
        alpha = spec.bg_color.alphaF()
        fill = (spec.bg_color.redF() * alpha, spec.bg_color.greenF() * alpha, spec.bg_color.blueF() * alpha, alpha)
    return compile_stack(views, size, fill, resizing=apply_output_crop)


def compile_stack(views, size: tuple[int, int], fill: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0),
                  resizing: bool = False) -> Node:
    """Chain the visible layers bottom to top over an `empty` node (transparent, or `fill`).
    `resizing` lets the stack's Crop and Upscale layers change the size of what is above them."""
    below = Node("empty", size, fill=fill)
    crop = first_visible_crop(views) if resizing else None
    for view in iter_composite_layers(views):
        if resizing and getattr(view, "LAYER_TYPE", "") == "Upscale":
            below = _resample(view, below)
            continue
        below = _compile_layer(view, below)
        if view is crop:
            to_output, output_size = crop.crop_transform(*below.size)
            window = Placement(to_output.inverted()[0], QRectF(0.0, 0.0, *below.size))
            below = Node("place", output_size, (Node("empty", output_size), below), crop, placement=window)
    return below


def _resample(upscale, below: Node) -> Node:
    """Everything below, stretched to the Upscale layer's scale over a texture of the scaled size."""
    size = resampled_size(below.size, upscale)
    to_local = QTransform.fromScale(below.size[0] / size[0], below.size[1] / size[1])
    placement = Placement(to_local, QRectF(0.0, 0.0, *below.size), float(upscale.opacity), nearest=upscale.filter == "Nearest")
    return Node("place", size, (Node("empty", size), below), upscale, placement=placement)


def _place(view, below: Node, content: Node, placement: Placement | None) -> Node:
    if placement is None:
        return below
    return Node("place", below.size, (below, content), view, placement=placement)


def _compile_layer(view, below: Node) -> Node:
    """The node a layer adds on top of `below` (`below` itself when the layer draws nothing)."""
    width, height = below.size
    layer_type = getattr(view, "LAYER_TYPE", "")
    if getattr(view, "GENERATOR_SHADER", None):
        frame_w, frame_h = view.frame_size(width, height)
        if frame_w <= 0 or frame_h <= 0:
            return below
        content = Node("generator", below.size, view=view)
        return _place(view, below, content, Placement.parent_space(below.size, float(view.opacity), str(view.blend_mode)))

    frame_image = getattr(view, "frame_image", None)
    image = frame_image(width, height) if frame_image is not None else None
    if image is not None:
        if image.isNull():
            return below
        content = Node("raster", (image.width(), image.height()), view=view, image=image)
        return _place(view, below, content, Placement.of_layer(view, below.size, content.size))

    if getattr(view, "SHADER_FILE", None):
        return Node("filter", below.size, (below,), view)

    if getattr(view, "PROBLEM", None) is not None:
        return below  # a custom layer whose script cannot run yet changes nothing

    if callable(getattr(view, "process", None)):
        return Node("python", below.size, (below,), view)

    parent_image = getattr(view, "parent_image", None)
    if parent_image is not None:  # drawn over the whole parent, its opacity included
        content = Node("raster", below.size, view=view, image=parent_image(width, height))
        return _place(view, below, content, Placement.parent_space(below.size))

    if layer_type == "SDF Group":
        content = _compile_shape_field(view, below.size)
        if content is None:
            return below
        return _place(view, below, content, Placement.of_layer(view, below.size, content.size))

    if layer_type == "Group":
        content = compile_stack(view.layers, below.size)
        return _place(view, below, content, Placement.of_layer(view, below.size, content.size))

    if layer_type == "Horizon":
        if abs(view.angle) <= 1e-4:
            return below  # its window is cut in compile_stack, as exported
        center_x, center_y = width / 2.0, height / 2.0
        rotation = QTransform().translate(center_x, center_y).rotate(view.angle).translate(-center_x, -center_y)
        rotated = Placement(rotation.inverted()[0], QRectF(0.0, 0.0, width, height))
        return Node("place", below.size, (Node("empty", below.size), below), view, placement=rotated)

    if layer_type == "Crop":
        return below  # its window is cut in compile_stack, as exported

    if layer_type == "Render Texture":
        nested_spec = getattr(view, "nested_spec", None)
        if nested_spec is None or not nested_spec.layers:
            return below  # missing or cyclic target: transparent
        content = compile_spec(nested_spec)
        return _place(view, below, content, Placement.of_layer(view, below.size, content.size))

    raise ValueError(f"Layer type '{layer_type}' has no render node")


def _compile_shape_field(view, size: tuple[int, int]) -> Node | None:
    """An SDF group's shape children merged into one field and filled; None without shapes.
    Children that are not shapes add nothing."""
    field = None
    for child in iter_composite_layers(view.layers):
        if not isinstance(child, FilledShapeLayer):
            continue
        frame_w, frame_h = child.frame_size(*size)
        if frame_w <= 0 or frame_h <= 0:
            continue
        field = Node("shape_field", size, (field,) if field else (), child, union_radius=float(view.smoothness))
    return Node("shape_fill", size, (field,), view) if field else None


def execution_order(root: Node) -> list[Node]:
    """Every node reachable from `root`, each after all of its inputs."""
    order, seen = [], set()
    stack = [(root, False)]
    while stack:
        node, inputs_done = stack.pop()
        if inputs_done:
            order.append(node)
            continue
        if id(node) in seen:
            continue
        seen.add(id(node))
        stack.append((node, True))
        stack.extend((upstream, False) for upstream in reversed(node.inputs) if id(upstream) not in seen)
    return order
