"""
SLIP Layer Inspector: Godot-style Inspector with Vector2 Aspect-Lock, Revert/Reset buttons, and Dynamic Layer Property Panels.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QSlider, QComboBox, QCheckBox, QPushButton
)
from slip.layers.base_layer import BaseLayer
from slip.layers.transform_layer import TransformLayer
from slip.layers.exposure_layer import ExposureLayer
from slip.ui.draggable_spinbox import DraggableDoubleSpinBox


class ResetBtn(QPushButton):
    """Revert/reset button (↺) visible only when value differs from default."""

    def __init__(self, tooltip: str = "Reset to default", parent=None):
        super().__init__("↺", parent)
        self.setFixedSize(16, 16)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(tooltip)
        self.setStyleSheet("""
            QPushButton { background: transparent; border: none; color: #8E95A5; font-size: 13px; font-weight: bold; }
            QPushButton:hover { color: #00E599; }
        """)
        self.hide()


class Vector2Edit(QWidget):
    """Godot-style Vector2 container with X (red), Y (green), and optional aspect lock."""
    valueChanged = Signal(float, float)

    def __init__(self, suffix="", single_step=1.0, has_link=False, min_val=-10000.0, max_val=10000.0, parent=None):
        super().__init__(parent)
        self.has_link = has_link
        self.is_locked = bool(has_link)
        self._ratio = 1.0
        self._updating = False

        self.setStyleSheet("""
            Vector2Edit { background-color: #16171B; border: 1px solid #2B2E37; border-radius: 4px; }
            Vector2Edit:hover { border-color: #363A48; }
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 3, 6, 3)
        layout.setSpacing(6)

        fields = QVBoxLayout()
        fields.setContentsMargins(0, 0, 0, 0)
        fields.setSpacing(2)

        self.spin_x = self._make_spin(fields, "x", "#E06C75", suffix, single_step, min_val, max_val, self._on_x_changed)
        self.spin_y = self._make_spin(fields, "y", "#98C379", suffix, single_step, min_val, max_val, self._on_y_changed)
        layout.addLayout(fields, 1)

        if has_link:
            self.link_btn = QPushButton("🔗")
            self.link_btn.setFixedSize(24, 24)
            self.link_btn.setCursor(Qt.PointingHandCursor)
            self.link_btn.clicked.connect(self._toggle_lock)
            self._update_link_style()
            layout.addWidget(self.link_btn, 0, Qt.AlignVCenter)

    def _make_spin(self, parent_layout, label, color, suffix, step, min_val, max_val, slot):
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        lbl = QLabel(label)
        lbl.setStyleSheet(f"color: {color}; font-weight: 700; font-size: 11px; min-width: 10px;")
        spin = DraggableDoubleSpinBox()
        spin.setRange(min_val, max_val)
        spin.setSingleStep(step)
        spin.setDecimals(2)
        if suffix:
            spin.setSuffix(suffix)
        spin.setStyleSheet("background: transparent; border: none; padding: 1px 2px; color: #EDEFF4;")
        spin.valueChanged.connect(slot)
        row.addWidget(lbl)
        row.addWidget(spin)
        parent_layout.addLayout(row)
        return spin

    def _toggle_lock(self):
        self.is_locked = not self.is_locked
        if self.is_locked:
            vx, vy = self.spin_x.value(), self.spin_y.value()
            self._ratio = (vy / vx) if abs(vx) > 1e-6 else 1.0
        self._update_link_style()

    def _update_link_style(self):
        color = "#00E599" if self.is_locked else "#555968"
        bg = "#262933" if self.is_locked else "transparent"
        border = "#00E599" if self.is_locked else "#2B2E37"
        self.link_btn.setToolTip(f"Lock Aspect Ratio ({'Locked' if self.is_locked else 'Unlocked'})")
        self.link_btn.setStyleSheet(f"QPushButton {{ background-color: {bg}; color: {color}; border: 1px solid {border}; border-radius: 4px; font-size: 12px; }}")

    def _on_x_changed(self, val: float):
        if not self._updating:
            if self.has_link and self.is_locked:
                self._updating = True
                self.spin_y.setValue(val * self._ratio)
                self._updating = False
            self.valueChanged.emit(self.spin_x.value(), self.spin_y.value())

    def _on_y_changed(self, val: float):
        if not self._updating:
            if self.has_link and self.is_locked:
                self._updating = True
                self.spin_x.setValue((val / self._ratio) if abs(self._ratio) > 1e-6 else val)
                self._updating = False
            self.valueChanged.emit(self.spin_x.value(), self.spin_y.value())

    def set_values(self, x: float, y: float):
        self._updating = True
        self.spin_x.setValue(x)
        self.spin_y.setValue(y)
        self._ratio = (y / x) if abs(x) > 1e-6 else 1.0
        self._updating = False

    def values(self) -> tuple[float, float]:
        return self.spin_x.value(), self.spin_y.value()


class LayerInspector(QWidget):
    """Godot-style Inspector panel displaying and editing properties of the active layer."""
    layerModified = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._current_layer = None
        self._updating = False

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(8, 8, 8, 8)
        main_layout.setSpacing(0)

        self.content_widget = QWidget()
        layout = QVBoxLayout(self.content_widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        # 1. Header Pill
        header = QWidget()
        header.setStyleSheet("background-color: #22242B; border: 1px solid #2B2E37; border-radius: 4px;")
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(8, 4, 8, 4)
        h_layout.setSpacing(6)
        h_layout.addWidget(QLabel("🔵"))
        self.name_edit = QLineEdit()
        self.name_edit.setStyleSheet("background: transparent; border: none; font-weight: 600; color: #EDEFF4;")
        self.name_edit.textChanged.connect(self._on_name_changed)
        h_layout.addWidget(self.name_edit, 1)
        layout.addWidget(header)

        # 2. Transform Section (for TransformLayer)
        self.trans_group = QWidget()
        t_layout = QVBoxLayout(self.trans_group)
        t_layout.setContentsMargins(0, 0, 0, 0)
        t_layout.setSpacing(8)
        t_layout.addWidget(self._section_header("Transform"))

        self.pos_reset = ResetBtn("Reset Position")
        self.pos_edit = Vector2Edit(suffix=" px", single_step=1.0)
        self.pos_edit.valueChanged.connect(self._on_pos_changed)
        self.pos_reset.clicked.connect(lambda: (self.pos_edit.set_values(0, 0), self._on_pos_changed(0, 0)))
        t_layout.addWidget(self._property_row("Position", self.pos_reset, self.pos_edit))

        self.rot_reset = ResetBtn("Reset Rotation")
        self.rot_spin = DraggableDoubleSpinBox()
        self.rot_spin.setRange(-360.0, 360.0)
        self.rot_spin.setSuffix("°")
        self.rot_spin.valueChanged.connect(self._on_rot_changed)
        self.rot_reset.clicked.connect(lambda: (self.rot_spin.setValue(0), self._on_rot_changed(0)))
        t_layout.addWidget(self._property_row("Rotation", self.rot_reset, self.rot_spin))

        self.scale_reset = ResetBtn("Reset Scale")
        self.scale_edit = Vector2Edit(single_step=0.1, has_link=True, min_val=0.01, max_val=1000.0)
        self.scale_edit.valueChanged.connect(self._on_scale_changed)
        self.scale_reset.clicked.connect(lambda: (self.scale_edit.set_values(1, 1), self._on_scale_changed(1, 1)))
        t_layout.addWidget(self._property_row("Scale", self.scale_reset, self.scale_edit))

        self.size_lbl = QLabel("-")
        self.size_lbl.setStyleSheet("color: #8E95A5; font-size: 11px;")
        t_layout.addWidget(self._property_row("Size", None, self.size_lbl))
        layout.addWidget(self.trans_group)

        # 3. Exposure Section (for ExposureLayer)
        self.exp_group = QWidget()
        e_layout = QVBoxLayout(self.exp_group)
        e_layout.setContentsMargins(0, 0, 0, 0)
        e_layout.setSpacing(8)
        e_layout.addWidget(self._section_header("Exposure Adjustment"))

        self.exp_reset = ResetBtn("Reset Exposure (0.0 EV)")
        self.exp_spin = DraggableDoubleSpinBox()
        self.exp_spin.setRange(-10.0, 10.0)
        self.exp_spin.setSingleStep(0.1)
        self.exp_spin.setSuffix(" EV")
        self.exp_spin.valueChanged.connect(self._on_exposure_changed)
        self.exp_reset.clicked.connect(lambda: (self.exp_spin.setValue(0.0), self._on_exposure_changed(0.0)))
        e_layout.addWidget(self._property_row("Exposure", self.exp_reset, self.exp_spin))

        self.off_reset = ResetBtn("Reset Offset (0.0)")
        self.off_spin = DraggableDoubleSpinBox()
        self.off_spin.setRange(-1.0, 1.0)
        self.off_spin.setSingleStep(0.01)
        self.off_spin.setDecimals(3)
        self.off_spin.valueChanged.connect(self._on_offset_changed)
        self.off_reset.clicked.connect(lambda: (self.off_spin.setValue(0.0), self._on_offset_changed(0.0)))
        e_layout.addWidget(self._property_row("Offset", self.off_reset, self.off_spin))

        self.gam_reset = ResetBtn("Reset Gamma (1.0)")
        self.gam_spin = DraggableDoubleSpinBox()
        self.gam_spin.setRange(0.01, 10.0)
        self.gam_spin.setSingleStep(0.05)
        self.gam_spin.setValue(1.0)
        self.gam_spin.valueChanged.connect(self._on_gamma_changed)
        self.gam_reset.clicked.connect(lambda: (self.gam_spin.setValue(1.0), self._on_gamma_changed(1.0)))
        e_layout.addWidget(self._property_row("Gamma", self.gam_reset, self.gam_spin))
        layout.addWidget(self.exp_group)

        # 4. Appearance Section (Common to all layers)
        layout.addWidget(self._section_header("Appearance"))

        self.op_reset = ResetBtn("Reset Opacity")
        op_w = QWidget()
        op_l = QHBoxLayout(op_w)
        op_l.setContentsMargins(0, 0, 0, 0)
        op_l.setSpacing(6)
        self.op_slider = QSlider(Qt.Horizontal)
        self.op_slider.setRange(0, 100)
        self.op_lbl = QLabel("100%")
        self.op_lbl.setStyleSheet("color: #00E599; font-weight: 600; min-width: 35px;")
        self.op_slider.valueChanged.connect(self._on_op_changed)
        self.op_reset.clicked.connect(lambda: (self.op_slider.setValue(100), self._on_op_changed(100)))
        op_l.addWidget(self.op_slider)
        op_l.addWidget(self.op_lbl)
        layout.addWidget(self._property_row("Opacity", self.op_reset, op_w))

        self.vis_reset = ResetBtn("Reset Visibility")
        self.vis_check = QCheckBox("Visible")
        self.vis_check.toggled.connect(self._on_vis_changed)
        self.vis_reset.clicked.connect(lambda: (self.vis_check.setChecked(True), self._on_vis_changed(True)))
        layout.addWidget(self._property_row("Visibility", self.vis_reset, self.vis_check))

        self.blend_reset = ResetBtn("Reset Blend Mode")
        self.blend_combo = QComboBox()
        self.blend_combo.addItems(["Normal", "Multiply", "Screen", "Overlay", "Darken", "Lighten"])
        self.blend_combo.currentTextChanged.connect(self._on_blend_changed)
        self.blend_reset.clicked.connect(lambda: (self.blend_combo.setCurrentText("Normal"), self._on_blend_changed("Normal")))
        layout.addWidget(self._property_row("Blend Mode", self.blend_reset, self.blend_combo))

        layout.addStretch()
        main_layout.addWidget(self.content_widget)
        main_layout.addStretch()
        self.content_widget.hide()

    def _section_header(self, text: str) -> QLabel:
        lbl = QLabel(f"▾  {text}")
        lbl.setStyleSheet("color: #00E599; font-weight: 700; font-size: 11px; padding: 4px 0 2px 0;")
        return lbl

    def _property_row(self, label: str, reset_btn, field) -> QWidget:
        row = QWidget()
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 1, 0, 1)
        rl.setSpacing(6)
        left = QWidget()
        ll = QHBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(4)
        lbl = QLabel(label)
        lbl.setStyleSheet("color: #EDEFF4; font-size: 11px;")
        ll.addWidget(lbl)
        if reset_btn:
            ll.addWidget(reset_btn)
        ll.addStretch()
        left.setFixedWidth(80)
        rl.addWidget(left)
        rl.addWidget(field, 1)
        return row

    def set_layer(self, layer: BaseLayer):
        self._current_layer = layer
        if not layer:
            self.content_widget.hide()
            return

        self._updating = True
        self.name_edit.setText(layer.name)

        # 1. Transform Section (only for TransformLayer)
        if isinstance(layer, TransformLayer):
            self.trans_group.show()
            self.pos_edit.set_values(layer.x, layer.y)
            self.pos_reset.setVisible(abs(layer.x) > 1e-3 or abs(layer.y) > 1e-3)

            self.rot_spin.setValue(layer.rotation)
            self.rot_reset.setVisible(abs(layer.rotation) > 1e-3)

            self.scale_edit.set_values(layer.scale_x, layer.scale_y)
            self.scale_reset.setVisible(abs(layer.scale_x - 1) > 1e-3 or abs(layer.scale_y - 1) > 1e-3)
            self.size_lbl.setText(f"{layer.width} × {layer.height} px")
        else:
            self.trans_group.hide()

        # 2. Exposure Section (only for ExposureLayer)
        if isinstance(layer, ExposureLayer):
            self.exp_group.show()
            self.exp_spin.setValue(layer.exposure)
            self.exp_reset.setVisible(abs(layer.exposure) > 1e-3)

            self.off_spin.setValue(layer.offset)
            self.off_reset.setVisible(abs(layer.offset) > 1e-3)

            self.gam_spin.setValue(layer.gamma)
            self.gam_reset.setVisible(abs(layer.gamma - 1.0) > 1e-3)
        else:
            self.exp_group.hide()

        # 3. Appearance Section
        op_pct = int(layer.opacity * 100)
        self.op_slider.setValue(op_pct)
        self.op_lbl.setText(f"{op_pct}%")
        self.op_reset.setVisible(op_pct != 100)

        self.vis_check.setChecked(layer.visible)
        self.vis_reset.setVisible(not layer.visible)

        self.blend_combo.setCurrentText(layer.blend_mode)
        self.blend_reset.setVisible(layer.blend_mode != "Normal")

        self._updating = False
        self.content_widget.show()

    def _sync(self, attr: str, val):
        if not self._updating and self._current_layer:
            setattr(self._current_layer, attr, val)
            self.layerModified.emit(self._current_layer)

    def _on_name_changed(self, text: str):
        self._sync("name", text)

    def _on_pos_changed(self, x: float, y: float):
        self.pos_reset.setVisible(abs(x) > 1e-3 or abs(y) > 1e-3)
        if not self._updating and self._current_layer:
            self._current_layer.x, self._current_layer.y = x, y
            self.layerModified.emit(self._current_layer)

    def _on_rot_changed(self, val: float):
        self.rot_reset.setVisible(abs(val) > 1e-3)
        self._sync("rotation", val)

    def _on_scale_changed(self, sx: float, sy: float):
        self.scale_reset.setVisible(abs(sx - 1) > 1e-3 or abs(sy - 1) > 1e-3)
        if not self._updating and self._current_layer:
            self._current_layer.scale_x, self._current_layer.scale_y = sx, sy
            self.layerModified.emit(self._current_layer)

    def _on_exposure_changed(self, val: float):
        self.exp_reset.setVisible(abs(val) > 1e-3)
        self._sync("exposure", val)

    def _on_offset_changed(self, val: float):
        self.off_reset.setVisible(abs(val) > 1e-3)
        self._sync("offset", val)

    def _on_gamma_changed(self, val: float):
        self.gam_reset.setVisible(abs(val - 1.0) > 1e-3)
        self._sync("gamma", val)

    def _on_op_changed(self, val: int):
        self.op_lbl.setText(f"{val}%")
        self.op_reset.setVisible(val != 100)
        self._sync("opacity", val / 100.0)

    def _on_vis_changed(self, checked: bool):
        self.vis_reset.setVisible(not checked)
        self._sync("visible", checked)

    def _on_blend_changed(self, mode: str):
        self.blend_reset.setVisible(mode != "Normal")
        self._sync("blend_mode", mode)
