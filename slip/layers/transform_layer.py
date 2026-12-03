"""
SLIP Transform Layer: Abstract Base Class for Layers with Dimensions and Transform.
"""

from PySide6.QtCore import QRectF
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QMessageBox
from slip.layers.base_layer import BaseLayer, get_composition_mode
from slip.ui.field_editors import DraggableDoubleSpinBox, Vector2Edit
from slip.ui.inspector_widgets import (
    inspector_header, inspector_row,
    make_reset_btn
)
from slip.layers.properties import Prop


class TransformLayer(BaseLayer):
    """Abstract base layer with inherent dimensions, position, scale, and rotation."""
    PROPERTIES = (
        Prop("x", "float", 0.0, "Horizontal offset in pixels. Usually written as position: [x, y].", suffix=" px"),
        Prop("y", "float", 0.0, "Vertical offset in pixels. Usually written as position: [x, y].", suffix=" px"),
        Prop("scale_x", "float", 1.0, "Horizontal scale. Usually written as scale: [x, y].", min=0.01, max=1000.0),
        Prop("scale_y", "float", 1.0, "Vertical scale. Usually written as scale: [x, y].", min=0.01, max=1000.0),
        Prop("rotation", "float", 0.0, "Rotation in degrees.", min=-360.0, max=360.0, suffix=" deg"),
    )
    YAML_FIELDS = (
        Prop("position", "vector2", [0.0, 0.0], "Offset in pixels as [x, y]."),
        Prop("scale", "vector2", [1.0, 1.0], "Scale as [x, y], or one number for both."),
    )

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

        # Size (editable for raster layers: width/height resample the source)
        if show_size:
            native_w, native_h = self._native_dimensions()
            if native_w > 0 and native_h > 0:
                size_edit = Vector2Edit(suffix=" px", single_step=1.0, has_link=True, min_val=1.0, max_val=16384.0)
                size_edit.set_values(self.width, self.height)
                size_reset = make_reset_btn(
                    lambda: (size_edit.set_values(native_w, native_h), on_size(native_w, native_h)),
                    "Reset Size",
                )
                size_reset.setVisible(self.width != native_w or self.height != native_h)

                def on_size(w_val, h_val):
                    if getattr(widget, "_internal_updating", False):
                        return
                    new_w, new_h = max(1, int(round(w_val))), max(1, int(round(h_val)))
                    size_reset.setVisible(new_w != native_w or new_h != native_h)
                    self.width, self.height = new_w, new_h
                    self.changed.emit()
                    if new_w > native_w or new_h > native_h:
                        self._offer_upscale_layer(widget, native_w, native_h, new_w, new_h, size_edit)

                size_edit.valueChanged.connect(on_size)
                layout.addWidget(inspector_row("Size", size_edit, size_reset))
            else:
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
        # Rect-based draw: width/height declare the drawn size and resample the
        # source when they differ from the native image dimensions.
        painter.drawImage(QRectF(-self.width / 2.0, -self.height / 2.0, self.width, self.height), self.image)
        painter.end()

    def _native_dimensions(self) -> tuple[int, int]:
        """Natural source dimensions (raster image), or (0, 0) when non-raster."""
        image = getattr(self, "image", None)
        if image is not None and not image.isNull():
            return image.width(), image.height()
        return 0, 0

    def _offer_upscale_layer(self, widget, native_w: int, native_h: int, new_w: int, new_h: int, size_edit):
        """Y/N offer when declared dimensions exceed the source resolution.

        Yes: adds a real Upscale layer (factor = requested/native) at the top of
        the stack and reverts this layer's dimensions to native. No: keeps the
        manual dimensions (render resamples the source via the rect draw).
        """
        answer = QMessageBox.question(
            widget,
            "Add Upscale Layer?",
            "Image dimensions are greater than source. Add an upscale layer?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        from slip.layers.upscale_layer import UpscaleLayer

        upscale = UpscaleLayer(scale_x=new_w / native_w, scale_y=new_h / native_h)
        main_window = widget.window()
        if hasattr(main_window, "add_layer"):
            widget._internal_updating = True
            try:
                self.width, self.height = native_w, native_h
                size_edit.set_values(native_w, native_h)
            finally:
                widget._internal_updating = False
            main_window.add_layer(upscale)
        self.changed.emit()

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


