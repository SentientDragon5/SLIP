"""
SLIP Procedural Layer: a layer computed per pixel from layer-local coordinates.

A subclass gives its color as `vec4 generate(vec2 local, vec2 frame_size)` in
its GENERATOR_SHADER (after its GENERATOR_LIBRARY, if any). The GPU evaluates it
at each canvas pixel through the layer's transform, so rotation and scale stay
sharp. FilledShapeLayer builds shapes on top of this.

GPU: slip/core/gpu_engine.py (_GENERATOR_HEAD / _GENERATOR_MAIN) binds every
`u_<name>` uniform the shaders declare from the Prop `name`.
"""

from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from slip.layers.properties import Prop
from slip.layers.transform_layer import TransformLayer
from slip.ui.theme import COLOR_TEXT_SECONDARY
from slip.ui.inspector_widgets import inspector_header, inspector_property_rows


UNBOUNDED = "Unbounded"  # frame_wrap() of a layer generated everywhere (no clip, no tiling)


class ProceduralLayer(TransformLayer):
    """A layer generated from layer-local coordinates; its size defaults to the parent frame (the canvas)."""

    GENERATOR_LIBRARY = ""  # optional shader file placed before GENERATOR_SHADER (shared by a family of layers)
    GENERATOR_SHADER = ""  # file in slip/layers/shaders/ defining generate(local, frame_size), or what the library needs

    PAIR_FIELDS = {**TransformLayer.PAIR_FIELDS, "size": ("width", "height")}
    YAML_FIELDS = (
        Prop("size", "vector2", [0, 0], "Size in pixels as [w, h]; 0 on an axis uses the parent's size (the canvas)."),
    )

    def __init__(self, name: str = "Procedural"):
        super().__init__(name=name)

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------

    def frame_size(self, parent_w: float, parent_h: float) -> tuple[float, float]:
        if not self.has_frame():
            return float(parent_w), float(parent_h)
        return float(self.width or parent_w), float(self.height or parent_h)

    def frame_wrap(self) -> str:
        """The wrap actually applied: `wrap`, or UNBOUNDED when there is no frame."""
        return self.wrap if self.has_frame() else UNBOUNDED

    def frame_image(self, parent_w: float, parent_h: float) -> None:
        """Generated per canvas pixel, not drawn from a frame image."""
        return None

    # ------------------------------------------------------------------
    # Inspector
    # ------------------------------------------------------------------

    def create_inspector_widget(self, parent=None) -> QWidget:
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(inspector_header(self.LAYER_TYPE))

        layout.addWidget(self.frame_size_row(widget))
        transform_names = {spec.name for spec in TransformLayer.property_specs()}
        shape_specs = tuple(spec for spec in self.property_specs() if spec.name not in transform_names)
        for spec in shape_specs:
            if spec.kind == "list":
                layout.addWidget(self.list_property_editor(spec, widget))
        layout.addWidget(inspector_property_rows(self, tuple(s for s in shape_specs if s.kind != "list"), widget))
        layout.addWidget(super().create_inspector_widget(parent=widget, show_size=False))
        return widget

    def list_property_editor(self, spec: Prop, parent: QWidget) -> QWidget:
        """The inspector widget for a list Prop; by default a note pointing at the canvas."""
        note = QLabel(f"{spec.display_label}: {spec.description}", parent)
        note.setWordWrap(True)
        note.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 11px;")
        return note

    # ------------------------------------------------------------------
    # Serialization (size is the frame: 0 on an axis follows the parent)
    # ------------------------------------------------------------------

    def clone(self) -> "ProceduralLayer":
        new_l = super().clone()
        new_l.width, new_l.height = self.width, self.height
        return new_l

    def to_dict(self) -> dict:
        d = super().to_dict()
        if self.width or self.height:
            d["size"] = [self.width, self.height]
        return d

    def update_from_dict(self, d: dict) -> bool:
        changed = super().update_from_dict(d)
        size = d.get("size", [0, 0])
        width, height = (size, size) if isinstance(size, (int, float)) else size
        if (int(width), int(height)) != (self.width, self.height):
            self.width, self.height = int(width), int(height)
            changed = True
            self.changed.emit()
        return changed


