"""
SLIP Transform Layer: Abstract Base Class for Layers with Dimensions and Transform.
"""

from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel
from slip.layers.base_layer import BaseLayer, get_composition_mode
from slip.ui.field_editors import DraggableDoubleSpinBox, Vector2Edit
from slip.ui.inspector_widgets import (
    inspector_header, inspector_row,
    make_reset_btn
)


class TransformLayer(BaseLayer):
    """Abstract base layer with inherent dimensions, position, scale, and rotation."""
    LAYER_PROPERTIES = ("x", "y", "scale_x", "scale_y", "rotation")

    def __init__(self, name: str = "Transform Layer"):
        super().__init__(name=name)
        self.width = 0
        self.height = 0
        self.x = 0.0
        self.y = 0.0
        self.scale_x = 1.0
        self.scale_y = 1.0
        self.rotation = 0.0  # Degrees

    def set_position(self, x: float, y: float):
        self.x = float(x)
        self.y = float(y)
        self.changed.emit()

    def set_scale(self, sx: float, sy: float):
        self.scale_x = float(sx)
        self.scale_y = float(sy)
        self.changed.emit()

    def set_rotation(self, deg: float):
        self.rotation = float(deg)
        self.changed.emit()

    def create_inspector_widget(self, parent=None, show_size: bool = True) -> QWidget:
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(inspector_header("Transform"))

        # Position
        pos_edit = Vector2Edit(suffix=" px", single_step=1.0)
        pos_edit.set_values(self.x, self.y)
        pos_reset = make_reset_btn(lambda: (pos_edit.set_values(0, 0), on_pos(0, 0)), "Reset Position")
        pos_reset.setVisible(abs(self.x) > 1e-3 or abs(self.y) > 1e-3)

        def on_pos(x, y):
            if getattr(widget, "_internal_updating", False):
                return
            pos_reset.setVisible(abs(x) > 1e-3 or abs(y) > 1e-3)
            self.set_position(x, y)

        pos_edit.valueChanged.connect(on_pos)
        layout.addWidget(inspector_row("Position", pos_edit, pos_reset))

        # Rotation
        rot_spin = DraggableDoubleSpinBox()
        rot_spin.setRange(-360.0, 360.0)
        rot_spin.setSingleStep(1.0)
        rot_spin.setDecimals(1)
        rot_spin.setValue(self.rotation)
        rot_spin.setSuffix(" deg")
        rot_reset = make_reset_btn(lambda: (rot_spin.setValue(0.0), on_rot(0.0)), "Reset Rotation")
        rot_reset.setVisible(abs(self.rotation) > 1e-3)

        def on_rot(deg):
            if getattr(widget, "_internal_updating", False):
                return
            rot_reset.setVisible(abs(deg) > 1e-3)
            self.set_rotation(deg)

        rot_spin.valueChanged.connect(on_rot)
        layout.addWidget(inspector_row("Rotation", rot_spin, rot_reset))

        # Scale
        scale_edit = Vector2Edit(single_step=0.1, has_link=True, min_val=0.01, max_val=1000.0)
        scale_edit.set_values(self.scale_x, self.scale_y)
        scale_reset = make_reset_btn(lambda: (scale_edit.set_values(1, 1), on_scale(1, 1)), "Reset Scale")
        scale_reset.setVisible(abs(self.scale_x - 1) > 1e-3 or abs(self.scale_y - 1) > 1e-3)

        def on_scale(sx, sy):
            if getattr(widget, "_internal_updating", False):
                return
            scale_reset.setVisible(abs(sx - 1) > 1e-3 or abs(sy - 1) > 1e-3)
            self.set_scale(sx, sy)

        scale_edit.valueChanged.connect(on_scale)
        layout.addWidget(inspector_row("Scale", scale_edit, scale_reset))

        # Size
        if show_size:
            size_lbl = QLabel(f"{self.width} x {self.height} px")
            size_lbl.setStyleSheet("color: #8E95A5; font-size: 11px;")
            layout.addWidget(inspector_row("Size", size_lbl))

        # Real-time synchronization when gizmo or undo changes the layer properties
        def sync_ui():
            if getattr(widget, "_internal_updating", False):
                return
            widget._internal_updating = True
            try:
                pos_edit.set_values(self.x, self.y)
                pos_reset.setVisible(abs(self.x) > 1e-3 or abs(self.y) > 1e-3)
                rot_spin.setValue(self.rotation)
                rot_reset.setVisible(abs(self.rotation) > 1e-3)
                scale_edit.set_values(self.scale_x, self.scale_y)
                scale_reset.setVisible(abs(self.scale_x - 1) > 1e-3 or abs(self.scale_y - 1) > 1e-3)
            finally:
                widget._internal_updating = False

        def _safe_disconnect():
            try:
                self.changed.disconnect(sync_ui)
            except (RuntimeError, TypeError):
                pass

        self.changed.connect(sync_ui)
        widget.destroyed.connect(_safe_disconnect)

        return widget

    def render(self, target: QImage, render_child_fn=None):
        """Render transformed image into target buffer."""
        if not hasattr(self, "image") or self.image.isNull():
            return

        w, h = target.width(), target.height()
        painter = QPainter(target)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.setOpacity(self.opacity)
        painter.setCompositionMode(get_composition_mode(self.blend_mode))

        painter.translate(w / 2.0 + self.x, h / 2.0 + self.y)
        painter.rotate(self.rotation)
        painter.scale(self.scale_x, self.scale_y)
        painter.drawImage(-self.width / 2.0, -self.height / 2.0, self.image)
        painter.end()

    def clone(self) -> "TransformLayer":
        new_l = super().clone()
        new_l.width = self.width
        new_l.height = self.height
        new_l.x = self.x
        new_l.y = self.y
        new_l.scale_x = self.scale_x
        new_l.scale_y = self.scale_y
        new_l.rotation = self.rotation
        if hasattr(self, "image") and not self.image.isNull():
            new_l.image = self.image.copy()
        return new_l

    def to_dict(self) -> dict:
        d = super().to_dict()
        for k in ("x", "y", "scale_x", "scale_y"):
            d.pop(k, None)
        if abs(self.x) > 1e-4 or abs(self.y) > 1e-4:
            d["position"] = [round(self.x, 2), round(self.y, 2)]
        if abs(self.rotation) > 1e-4:
            d["rotation"] = round(self.rotation, 2)
        if abs(self.scale_x - 1.0) > 1e-4 or abs(self.scale_y - 1.0) > 1e-4:
            d["scale"] = [round(self.scale_x, 3), round(self.scale_y, 3)]
        return d

    def update_from_dict(self, d: dict) -> bool:
        changed = super().update_from_dict(d)
        if "position" in d:
            pos = d["position"]
            if isinstance(pos, (list, tuple)) and len(pos) >= 2:
                nx, ny = float(pos[0]), float(pos[1])
            else:
                nx, ny = 0.0, 0.0
        elif "x" in d or "y" in d:
            nx = float(d.get("x", 0.0))
            ny = float(d.get("y", 0.0))
        else:
            nx, ny = 0.0, 0.0
        if abs(nx - self.x) > 1e-4 or abs(ny - self.y) > 1e-4:
            self.x, self.y = nx, ny
            changed = True

        new_rot = float(d.get("rotation", 0.0))
        if abs(new_rot - self.rotation) > 1e-4:
            self.rotation = new_rot
            changed = True

        if "scale" in d:
            sc = d["scale"]
            if isinstance(sc, (int, float)):
                nsx, nsy = float(sc), float(sc)
            elif isinstance(sc, (list, tuple)) and len(sc) >= 2:
                nsx, nsy = float(sc[0]), float(sc[1])
            else:
                nsx, nsy = 1.0, 1.0
        elif "scale_x" in d or "scale_y" in d:
            nsx = float(d.get("scale_x", 1.0))
            nsy = float(d.get("scale_y", 1.0))
        else:
            nsx, nsy = 1.0, 1.0
        if abs(nsx - self.scale_x) > 1e-4 or abs(nsy - self.scale_y) > 1e-4:
            self.scale_x, self.scale_y = nsx, nsy
            changed = True

        if changed:
            self.changed.emit()
        return changed


