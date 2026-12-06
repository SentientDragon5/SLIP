"""
SLIP SDF Group Layer: a group whose shape children merge into one shape.

Each Rect, Shape or Polygon child contributes its signed distance; the distances
are smooth-unioned (`smoothness` pixels of blending where shapes meet) and the
result is filled like a single shape: `color`, `border_width`, `border_color`
and `feather`. Only the children's geometry counts (size, transform, shape
properties); their own colors are not drawn, and children that are not shapes
add nothing.

GPU: slip/core/render_graph.py compiles it to `shape_field` nodes (one per
shape, bottom to top) and a `shape_fill` node using shaders/filled_shape.glsl.
"""

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from slip.layers.filled_shape_layer import FilledShapeLayer
from slip.layers.group_layer import GroupLayer
from slip.layers.properties import Prop
from slip.ui.inspector_widgets import inspector_header, inspector_property_rows, inspector_row
from slip.ui.theme import COLOR_TEXT_SECONDARY


class SdfGroupLayer(GroupLayer):
    """A group that merges its shape children into one smooth shape."""

    LAYER_TYPE = "SDF Group"
    ICON_NAME = "layer_sdf_group"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 4a5 5 0 0 0-1.6 9.7 5.5 5.5 0 1 0 9.9-4.2A5 5 0 0 0 9 4z"/></svg>'
    CLI_FLAG = "--add_sdf_group"
    MENU_PARENT = ("&Layer",)
    MENU_LABEL = "&SDF Group Layer"
    MENU_SHORTCUT = None
    PROPERTIES = (
        Prop("smoothness", "float", 16.0, "How far, in pixels, shapes blend into each other where they meet (0: a sharp union).",
             min=0.0, max=10000.0, step=1.0, suffix=" px"),
        *FilledShapeLayer.PROPERTIES,
    )

    def __init__(self, name: str = "SDF Group"):
        super().__init__(name=name)
        self.smoothness = 16.0
        self.color = QColor("#FFFFFF")
        self.border_width = 0.0
        self.border_color = QColor("#000000")
        self.feather = 0.0

    @classmethod
    def create_layer(cls, parent_widget=None):
        return cls()

    def create_inspector_widget(self, parent=None) -> QWidget:
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(inspector_header(self.LAYER_TYPE))

        shape_count = sum(isinstance(child, FilledShapeLayer) for child in self.layers)
        ignored = len(self.layers) - shape_count
        contents = f"{shape_count} shape(s)" + (f", {ignored} other layer(s) not drawn" if ignored else "")
        count_lbl = QLabel(contents)
        count_lbl.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 11px;")
        layout.addWidget(inspector_row("Contents", count_lbl, tooltip="Rect, Shape and Polygon children merge into one shape."))

        transform_names = {spec.name for spec in GroupLayer.property_specs()}
        own_specs = tuple(spec for spec in self.property_specs() if spec.name not in transform_names)
        layout.addWidget(inspector_property_rows(self, own_specs, widget))
        layout.addWidget(super(GroupLayer, self).create_inspector_widget(parent=widget))
        return widget

    def __repr__(self) -> str:
        return f"<SdfGroupLayer '{self.name}' count={len(self.layers)}>"
