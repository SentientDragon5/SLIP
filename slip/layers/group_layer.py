"""
SLIP Group Layer: Container layer acting as a folder for organizing and compositing child layers.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel
from slip.layers.base_layer import BaseLayer, get_composition_mode
from slip.layers.transform_layer import TransformLayer
from slip.ui.inspector_widgets import inspector_header, inspector_row
from slip.layers.properties import Prop


class GroupLayer(TransformLayer):
    """Container layer acting as a folder for child layers, inheriting spatial transforms."""

    LAYER_TYPE = "Group"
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
        self._explicit_width: int = 0
        self._explicit_height: int = 0
        self.layers: list[BaseLayer] = []
        self.is_expanded: bool = True

    @property
    def width(self) -> int:
        """Dynamic width encompassing child layers if not explicitly set."""
        if self._explicit_width > 0:
            return self._explicit_width
        bounds = self.compute_children_bounds()
        return int(bounds[2]) if bounds else 0

    @width.setter
    def width(self, val: int):
        self._explicit_width = max(0, int(val))

    @property
    def height(self) -> int:
        """Dynamic height encompassing child layers if not explicitly set."""
        if self._explicit_height > 0:
            return self._explicit_height
        bounds = self.compute_children_bounds()
        return int(bounds[3]) if bounds else 0

    @height.setter
    def height(self, val: int):
        self._explicit_height = max(0, int(val))

    def compute_children_bounds(self) -> tuple[float, float, float, float] | None:
        """Compute union bounding box (min_x, min_y, width, height) of child transform layers."""
        tf_children = [c for c in self.layers if isinstance(c, TransformLayer) and c.width > 0 and c.height > 0]
        if not tf_children:
            return None
        min_x = float("inf")
        min_y = float("inf")
        max_x = float("-inf")
        max_y = float("-inf")
        for c in tf_children:
            half_w = (c.width * c.scale_x) / 2.0
            half_h = (c.height * c.scale_y) / 2.0
            left = c.x - half_w
            right = c.x + half_w
            top = c.y - half_h
            bottom = c.y + half_h
            min_x = min(min_x, left)
            min_y = min(min_y, top)
            max_x = max(max_x, right)
            max_y = max(max_y, bottom)
        w = max(0.0, max_x - min_x)
        h = max(0.0, max_y - min_y)
        return (min_x, min_y, w, h)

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

        # Include standard Transform controls (Position, Rotation, Scale)
        transform_widget = super().create_inspector_widget(parent=widget)
        if transform_widget:
            layout.addWidget(transform_widget)

        return widget

    def render(self, target: QImage, render_child_fn=None):
        """Recursively render child layers into target, applying group transform hierarchy."""
        if not self.layers or render_child_fn is None:
            return

        w, h = target.width(), target.height()
        group_comp = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
        group_comp.fill(Qt.transparent)

        for child in reversed(self.layers):
            render_child_fn(child, group_comp)

        painter = QPainter(target)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.setOpacity(self.opacity)
        painter.setCompositionMode(get_composition_mode(self.blend_mode))

        # Apply Group transform around canvas center
        has_transform = (
            abs(self.x) > 1e-4 or abs(self.y) > 1e-4 or
            abs(self.rotation) > 1e-4 or
            abs(self.scale_x - 1.0) > 1e-4 or abs(self.scale_y - 1.0) > 1e-4
        )
        if has_transform:
            painter.translate(w / 2.0 + self.x, h / 2.0 + self.y)
            painter.rotate(self.rotation)
            painter.scale(self.scale_x, self.scale_y)
            painter.drawImage(-w / 2.0, -h / 2.0, group_comp)
        else:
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
        if not self.is_expanded:
            d["expanded"] = False
        if self.layers:
            d["layers"] = [child.to_dict() for child in self.layers]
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

