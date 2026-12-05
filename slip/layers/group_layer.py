"""
SLIP Group Layer: Container layer acting as a folder for organizing and compositing child layers.
"""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel
from slip.layers.base_layer import BaseLayer, layer_dict
from slip.layers.transform_layer import TransformLayer
from slip.ui.inspector_widgets import inspector_header, inspector_row
from slip.layers.properties import Prop
from slip.ui.theme import COLOR_TEXT_SECONDARY


class GroupLayer(TransformLayer):
    """Container layer acting as a folder for child layers, inheriting spatial transforms."""

    LAYER_TYPE = "Group"
    FRAME_RESIZABLE = False  # the frame is the parent's: the handles scale the group
    YAML_FIELDS = (
        Prop("layers", "list", [], "Child layers, topmost first, in the same format as an output's layers."),
        Prop("expanded", "bool", True, "Whether the group is unfolded in the Layer Hierarchy."),
        Prop("is_expanded", "bool", True, "Older spelling of 'expanded'."),
    )
    ICON_NAME = "layer_group"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg>'
    CLI_FLAG = "--add_group"
    MENU_PARENT = ("&Layer",)
    MENU_LABEL = "&Group Layer"
    MENU_SHORTCUT = None

    def __init__(self, name: str = "Group"):
        super().__init__(name=name)
        self.layers: list[BaseLayer] = []
        self.is_expanded: bool = True

    def frame_size(self, parent_w: float, parent_h: float) -> tuple[float, float]:
        """A group's frame is its parent's: children anchor to the same canvas (or
        enclosing group frame), and the group's transform moves the whole frame."""
        return float(parent_w), float(parent_h)

    def content_rect(self, parent_w: float, parent_h: float) -> QRectF:
        """Union of the children's bounds inside the group frame."""
        bounds = QRectF()
        for child in self.layers:
            if isinstance(child, TransformLayer):
                child_rect = child.parent_rect(parent_w, parent_h)
                if child_rect.width() > 0 and child_rect.height() > 0:
                    bounds = bounds.united(child_rect)
        return bounds

    @classmethod
    def create_layer(cls, parent_widget=None):
        return cls(name="Group")

    def add_layer(self, layer: BaseLayer, index: int = -1):
        """Add child layer to the group."""
        if index < 0 or index > len(self.layers):
            self.layers.insert(0, layer)
        else:
            self.layers.insert(index, layer)
        self.changed.emit()

    def remove_layer(self, layer: BaseLayer):
        """Remove child layer from the group."""
        if layer in self.layers:
            self.layers.remove(layer)
            self.changed.emit()

    def create_inspector_widget(self, parent=None) -> QWidget:
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(inspector_header("Group Info"))

        count_lbl = QLabel(f"{len(self.layers)} child layer(s)")
        count_lbl.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 11px;")
        layout.addWidget(inspector_row("Contents", count_lbl))

        # Include standard Transform controls (Position, Rotation, Scale)
        transform_widget = super().create_inspector_widget(parent=widget)
        if transform_widget:
            layout.addWidget(transform_widget)

        return widget

    def render(self, target: QImage, render_child_fn=None):
        """Recursively render child layers into target, applying group transform hierarchy."""
        if not self.layers or render_child_fn is None:
            return

        group_comp = QImage(target.width(), target.height(), QImage.Format_ARGB32_Premultiplied)
        group_comp.fill(Qt.transparent)

        for child in reversed(self.layers):
            render_child_fn(child, group_comp)

        self.draw_in_frame(target, group_comp)

    def clone(self) -> "GroupLayer":
        new_l = super().clone()
        new_l.is_expanded = self.is_expanded
        new_l.layers = [child.clone() for child in self.layers]
        return new_l

    def to_dict(self) -> dict:
        d = super().to_dict()
        d["type"] = "group"
        if not self.is_expanded:
            d["expanded"] = False
        if self.layers:
            d["layers"] = [layer_dict(child) for child in self.layers]
        return d

    def update_from_dict(self, d: dict) -> bool:
        changed = super().update_from_dict(d)
        new_exp = bool(d.get("expanded", d.get("is_expanded", True)))
        if new_exp != self.is_expanded:
            self.is_expanded = new_exp
            changed = True
        return changed


    def __repr__(self) -> str:
        return f"<GroupLayer '{self.name}' count={len(self.layers)}>"

