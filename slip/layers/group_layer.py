"""
SLIP Group Layer: Container layer acting as a folder for organizing and compositing child layers.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel
from slip.layers.base_layer import BaseLayer, get_composition_mode
from slip.ui.inspector_widgets import inspector_header, inspector_row


class GroupLayer(BaseLayer):
    """Container layer acting as a folder for child layers."""

    LAYER_TYPE = "Group"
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
        count_lbl.setStyleSheet("color: #8E95A5; font-size: 11px;")
        layout.addWidget(inspector_row("Contents", count_lbl))

        return widget

    def render(self, target: QImage, render_child_fn=None):
        """Recursively render child layers into target, using an isolated buffer if group opacity or blend mode is active."""
        if not self.layers or render_child_fn is None:
            return

        if self.opacity >= 0.999 and self.blend_mode == "Normal":
            for child in reversed(self.layers):
                render_child_fn(child, target)
        else:
            w, h = target.width(), target.height()
            group_comp = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
            group_comp.fill(Qt.transparent)

            for child in reversed(self.layers):
                render_child_fn(child, group_comp)

            painter = QPainter(target)
            painter.setOpacity(self.opacity)
            painter.setCompositionMode(get_composition_mode(self.blend_mode))
            painter.drawImage(0, 0, group_comp)
            painter.end()

    def clone(self) -> "GroupLayer":
        new_l = super().clone()
        new_l.is_expanded = self.is_expanded
        new_l.layers = [child.clone() for child in self.layers]
        return new_l

    def to_dict(self) -> dict:
        d = super().to_dict()
        d["type"] = "group"
        d["expanded"] = bool(self.is_expanded)
        d["layers"] = [child.to_dict() for child in self.layers]
        return d

    def update_from_dict(self, d: dict) -> bool:
        changed = super().update_from_dict(d)
        if "expanded" in d and bool(d["expanded"]) != self.is_expanded:
            self.is_expanded = bool(d["expanded"])
            changed = True
        elif "is_expanded" in d and bool(d["is_expanded"]) != self.is_expanded:
            self.is_expanded = bool(d["is_expanded"])
            changed = True
        if changed:
            self.changed.emit()
        return changed


    def __repr__(self) -> str:
        return f"<GroupLayer '{self.name}' count={len(self.layers)}>"

