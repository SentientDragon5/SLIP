"""
SLIP Layer Inspector: Godot-style Inspector with ScrollArea, Vector2 Aspect-Lock, and Stable Layout.
"""

from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QSlider, QComboBox, QCheckBox, QPushButton,
    QScrollArea, QFrame, QColorDialog
)
from slip.layers.base_layer import BaseLayer
from slip.layers.transform_layer import TransformLayer
from slip.layers.exposure_layer import ExposureLayer
from slip.layers.saturation_layer import SaturationLayer
from slip.layers.colorize_layer import ColorizeLayer
from slip.layers.remove_background_layer import RemoveBackgroundLayer
from slip.ui.draggable_spinbox import DraggableDoubleSpinBox
from slip.ui.icons import get_icon, get_pixmap


def make_reset_btn(slot, tooltip="Reset to default") -> QPushButton:
    """Create a reset button hidden by default."""
    btn = QPushButton()
    btn.setFixedSize(16, 16)
    btn.setCursor(Qt.PointingHandCursor)
    btn.setToolTip(tooltip)
    btn.setIcon(get_icon("reset", "#8E95A5", 12))
    btn.setStyleSheet("QPushButton { background: transparent; border: none; border-radius: 2px; } QPushButton:hover { background-color: #2D303B; }")
    btn.clicked.connect(slot)
    btn.hide()
    return btn


class Vector2Edit(QWidget):
    """Godot-style Vector2 editor with X (red) stacked over Y (green), plus aspect lock."""
    valueChanged = Signal(float, float)

    def __init__(self, suffix="", single_step=1.0, has_link=False, min_val=-10000.0, max_val=10000.0, parent=None):
        super().__init__(parent)
        self.has_link = has_link
        self.is_locked = bool(has_link)
        self._ratio = 1.0
        self._updating = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        boxes = QVBoxLayout()
        boxes.setContentsMargins(0, 0, 0, 0)
        boxes.setSpacing(3)

        self._wrap_x, self.spin_x = self._sub_box("X", "#E06C75", suffix, single_step, min_val, max_val, self._on_x)
        self._wrap_y, self.spin_y = self._sub_box("Y", "#98C379", suffix, single_step, min_val, max_val, self._on_y)
        boxes.addWidget(self._wrap_x)
        boxes.addWidget(self._wrap_y)
        layout.addLayout(boxes, 1)

        if has_link:
            self.link_btn = QPushButton(self)
            self.link_btn.setFixedSize(22, 51)
            self.link_btn.setCursor(Qt.PointingHandCursor)
            self.link_btn.clicked.connect(self._toggle_lock)
            self._update_link()
            layout.addWidget(self.link_btn)

    def _sub_box(self, label, color, suffix, step, min_val, max_val, slot):
        w = QWidget()
        w.setFixedHeight(24)
        w.setStyleSheet("QWidget { background-color: #16171B; border: 1px solid #2B2E37; border-radius: 3px; } QWidget:hover { border-color: #363A48; }")
        wl = QHBoxLayout(w)
        wl.setContentsMargins(6, 0, 4, 0)
        wl.setSpacing(4)

        lbl = QLabel(label)
        lbl.setStyleSheet(f"color: {color}; font-weight: 700; font-size: 10px; border: none; background: transparent;")
        spin = DraggableDoubleSpinBox()
        spin.setRange(min_val, max_val)
        spin.setSingleStep(step)
        spin.setDecimals(2)
        if suffix:
            spin.setSuffix(suffix)
        spin.setStyleSheet("background: transparent; border: none; padding: 0px; color: #EDEFF4;")
        spin.valueChanged.connect(slot)

        wl.addWidget(lbl)
        wl.addWidget(spin, 1)
        return w, spin

    def _toggle_lock(self):
        self.is_locked = not self.is_locked
        if self.is_locked:
            vx, vy = self.spin_x.value(), self.spin_y.value()
            self._ratio = (vy / vx) if abs(vx) > 1e-6 else 1.0
        self._update_link()

    def _update_link(self):
        icon = "chain_linked" if self.is_locked else "chain_unlinked"
        color = "#00E599" if self.is_locked else "#555968"
        bg = "#262933" if self.is_locked else "transparent"
        border = "#00E599" if self.is_locked else "#2B2E37"
        self.link_btn.setIcon(get_icon(icon, color, 14))
        self.link_btn.setToolTip(f"Lock Aspect Ratio ({'Locked' if self.is_locked else 'Unlocked'})")
        self.link_btn.setStyleSheet(f"QPushButton {{ background-color: {bg}; border: 1px solid {border}; border-radius: 4px; padding: 2px; }}")

    def _on_x(self, val: float):
        if not self._updating:
            if self.has_link and self.is_locked:
                self._updating = True
                self.spin_y.setValue(val * self._ratio)
                self._updating = False
            self.valueChanged.emit(self.spin_x.value(), self.spin_y.value())

    def _on_y(self, val: float):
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


class LayerInspector(QWidget):
    """Inspector panel displaying and editing properties of the active layer."""
    layerModified = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self._current_layer = None
        self._updating = False

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)

        self.placeholder = QLabel("No Layer Selected", self)
        self.placeholder.setAlignment(Qt.AlignCenter)
        self.placeholder.setStyleSheet("color: #555968; font-size: 11px; padding: 24px;")
        main_layout.addWidget(self.placeholder)

        self.scroll_area = QScrollArea(self)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll_area.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.scroll_area.viewport().setStyleSheet("background: transparent; border: none;")

        self.content = QWidget()
        self.content.setStyleSheet("background: transparent;")
        c_layout = QVBoxLayout(self.content)
        c_layout.setContentsMargins(8, 8, 8, 8)
        c_layout.setSpacing(6)

        # 1. Header Pill
        header = QWidget()
        header.setFixedHeight(28)
        header.setStyleSheet("background-color: #22242B; border: 1px solid #2B2E37; border-radius: 4px;")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(8, 2, 8, 2)
        hl.setSpacing(6)

        self.type_icon = QLabel()
        self.type_icon.setFixedSize(14, 14)
        self.type_icon.setScaledContents(True)
        hl.addWidget(self.type_icon)

        self.name_edit = QLineEdit()
        self.name_edit.setStyleSheet("background: transparent; border: none; font-weight: 600; color: #EDEFF4; padding: 0px;")
        self.name_edit.textChanged.connect(lambda t: self._sync("name", t))
        hl.addWidget(self.name_edit, 1)
        c_layout.addWidget(header)

        # 2. Transform Section
        self.trans_group = QWidget()
        tl = QVBoxLayout(self.trans_group)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(4)
        tl.addWidget(self._header("Transform"))

        self.pos_reset = make_reset_btn(lambda: (self.pos_edit.set_values(0, 0), self._on_pos(0, 0)), "Reset Position")
        self.pos_edit = Vector2Edit(suffix=" px", single_step=1.0)
        self.pos_edit.valueChanged.connect(self._on_pos)
        tl.addWidget(self._row("Position", self.pos_edit, self.pos_reset))

        self.rot_spin, self.rot_reset = self._spin_row("Rotation", -360.0, 360.0, 1.0, 0.0, " deg", "rotation", tl, 2)

        self.scale_reset = make_reset_btn(lambda: (self.scale_edit.set_values(1, 1), self._on_scale(1, 1)), "Reset Scale")
        self.scale_edit = Vector2Edit(single_step=0.1, has_link=True, min_val=0.01, max_val=1000.0)
        self.scale_edit.valueChanged.connect(self._on_scale)
        tl.addWidget(self._row("Scale", self.scale_edit, self.scale_reset))

        self.size_lbl = QLabel("-")
        self.size_lbl.setStyleSheet("color: #8E95A5; font-size: 11px;")
        tl.addWidget(self._row("Size", self.size_lbl))
        c_layout.addWidget(self.trans_group)

        # 3. Exposure Section
        self.exp_group = QWidget()
        el = QVBoxLayout(self.exp_group)
        el.setContentsMargins(0, 0, 0, 0)
        el.setSpacing(4)
        el.addWidget(self._header("Exposure Adjustment"))

        self.exp_spin, self.exp_reset = self._spin_row("Exposure", -10.0, 10.0, 0.1, 0.0, " EV", "exposure", el, 2)
        self.off_spin, self.off_reset = self._spin_row("Offset", -1.0, 1.0, 0.01, 0.0, "", "offset", el, 3)
        self.gam_spin, self.gam_reset = self._spin_row("Gamma", 0.01, 10.0, 0.05, 1.0, "", "gamma", el, 2)
        c_layout.addWidget(self.exp_group)

        # 4. Saturation Section
        self.sat_group = QWidget()
        sl = QVBoxLayout(self.sat_group)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(4)
        sl.addWidget(self._header("Saturation Adjustment"))
        self.sat_spin, self.sat_reset = self._spin_row("Saturation", 0.0, 5.0, 0.05, 1.0, "x", "saturation", sl, 2)
        c_layout.addWidget(self.sat_group)

        # 5. Colorize Section
        self.col_group = QWidget()
        cl = QVBoxLayout(self.col_group)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(4)
        cl.addWidget(self._header("Colorize Adjustment"))

        self.col_btn = QPushButton(" #00E599 ")
        self.col_btn.setFixedHeight(24)
        self.col_btn.clicked.connect(self._pick_colorize_color)
        cl.addWidget(self._row("Tint Color", self.col_btn))

        self.col_strength_spin, self.col_strength_reset = self._spin_row("Strength", 0.0, 1.0, 0.05, 1.0, "", "strength", cl, 2)
        c_layout.addWidget(self.col_group)

        # 6. Remove Background Section
        self.rm_bg_group = QWidget()
        rl = QVBoxLayout(self.rm_bg_group)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(4)
        rl.addWidget(self._header("Remove Background"))

        self.rm_key_btn = QPushButton(" #FFFFFF ")
        self.rm_key_btn.setFixedHeight(24)
        self.rm_key_btn.clicked.connect(self._pick_key_color)
        rl.addWidget(self._row("Key Color", self.rm_key_btn))

        self.rm_tol_spin, self.rm_tol_reset = self._spin_row("Tolerance", 0.0, 1.0, 0.01, 0.15, "", "tolerance", rl, 3)
        self.rm_feather_spin, self.rm_feather_reset = self._spin_row("Feather", 0.0, 0.5, 0.01, 0.05, "", "feather", rl, 3)
        c_layout.addWidget(self.rm_bg_group)

        # 7. Appearance Section
        c_layout.addWidget(self._header("Appearance"))

        op_w = QWidget()
        op_w.setFixedHeight(24)
        opl = QHBoxLayout(op_w)
        opl.setContentsMargins(0, 0, 0, 0)
        opl.setSpacing(6)
        self.op_slider = QSlider(Qt.Horizontal)
        self.op_slider.setRange(0, 100)
        self.op_lbl = QLabel("100%")
        self.op_lbl.setStyleSheet("color: #00E599; font-weight: 600; min-width: 35px;")
        self.op_reset = make_reset_btn(lambda: self.op_slider.setValue(100), "Reset Opacity")
        self.op_slider.valueChanged.connect(self._on_op)
        opl.addWidget(self.op_slider)
        opl.addWidget(self.op_lbl)
        c_layout.addWidget(self._row("Opacity", op_w, self.op_reset))

        self.vis_check = QCheckBox("Visible")
        self.vis_check.setFixedHeight(24)
        self.vis_reset = make_reset_btn(lambda: self.vis_check.setChecked(True), "Reset Visibility")
        self.vis_check.toggled.connect(lambda c: (self.vis_reset.setVisible(not c), self._sync("visible", c)))
        c_layout.addWidget(self._row("Visibility", self.vis_check, self.vis_reset))

        self.blend_combo = QComboBox()
        self.blend_combo.setFixedHeight(24)
        self.blend_combo.addItems(["Normal", "Multiply", "Screen", "Overlay", "Darken", "Lighten"])
        self.blend_reset = make_reset_btn(lambda: self.blend_combo.setCurrentText("Normal"), "Reset Blend Mode")
        self.blend_combo.currentTextChanged.connect(lambda m: (self.blend_reset.setVisible(m != "Normal"), self._sync("blend_mode", m)))
        c_layout.addWidget(self._row("Blend Mode", self.blend_combo, self.blend_reset))

        c_layout.addStretch()
        self.scroll_area.setWidget(self.content)
        main_layout.addWidget(self.scroll_area)
        self.scroll_area.hide()
        self.setMinimumWidth(260)

    def sizeHint(self) -> QSize:
        return QSize(280, 440)

    def _header(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setStyleSheet("color: #00E599; font-weight: 700; font-size: 11px; padding: 6px 0 2px 0;")
        return lbl

    def _row(self, label: str, field: QWidget, reset_btn=None) -> QWidget:
        row = QWidget()
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 2, 0, 2)
        rl.setSpacing(6)

        lbl = QLabel(label)
        lbl.setFixedWidth(68)
        lbl.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        lbl.setStyleSheet("color: #8E95A5; font-size: 11px; padding-top: 3px;")
        rl.addWidget(lbl)
        rl.addWidget(field, 1)

        rc = QWidget()
        rc.setFixedWidth(18)
        rcl = QVBoxLayout(rc)
        rcl.setContentsMargins(0, 3, 0, 0)
        rcl.setSpacing(0)
        if reset_btn:
            rcl.addWidget(reset_btn, 0, Qt.AlignTop | Qt.AlignCenter)
        rl.addWidget(rc)
        return row

    def _spin_row(self, label, min_val, max_val, step, default_val, suffix, attr, parent_layout, decimals=2):
        spin = DraggableDoubleSpinBox()
        spin.setRange(min_val, max_val)
        spin.setSingleStep(step)
        spin.setDecimals(decimals)
        spin.setValue(default_val)
        spin.setFixedHeight(24)
        if suffix:
            spin.setSuffix(suffix)

        reset = make_reset_btn(lambda: spin.setValue(default_val), f"Reset {label}")
        spin.valueChanged.connect(lambda v: (reset.setVisible(abs(v - default_val) > 1e-3), self._sync(attr, v)))
        parent_layout.addWidget(self._row(label, spin, reset))
        return spin, reset

    def set_layer(self, layer: BaseLayer):
        self._current_layer = layer
        if not layer:
            self.scroll_area.hide()
            self.placeholder.show()
            return

        self._updating = True
        self.placeholder.hide()
        self.name_edit.setText(layer.name)

        icons = {
            "Exposure": "layer_exposure",
            "Saturation": "layer_saturation",
            "Colorize": "layer_colorize",
            "Remove Background": "layer_remove_bg",
            "Import Layer": "layer_image",
        }
        icon_name = icons.get(getattr(layer, "LAYER_TYPE", ""), "layer_image")
        self.type_icon.setPixmap(get_pixmap(icon_name, "#00E599", 16))

        # Transform
        is_trans = isinstance(layer, TransformLayer)
        self.trans_group.setVisible(is_trans)
        if is_trans:
            self.pos_edit.set_values(layer.x, layer.y)
            self.pos_reset.setVisible(abs(layer.x) > 1e-3 or abs(layer.y) > 1e-3)
            self.rot_spin.setValue(layer.rotation)
            self.rot_reset.setVisible(abs(layer.rotation) > 1e-3)
            self.scale_edit.set_values(layer.scale_x, layer.scale_y)
            self.scale_reset.setVisible(abs(layer.scale_x - 1) > 1e-3 or abs(layer.scale_y - 1) > 1e-3)
            self.size_lbl.setText(f"{layer.width} x {layer.height} px")

        # Exposure
        is_exp = isinstance(layer, ExposureLayer)
        self.exp_group.setVisible(is_exp)
        if is_exp:
            self.exp_spin.setValue(layer.exposure)
            self.exp_reset.setVisible(abs(layer.exposure) > 1e-3)
            self.off_spin.setValue(layer.offset)
            self.off_reset.setVisible(abs(layer.offset) > 1e-3)
            self.gam_spin.setValue(layer.gamma)
            self.gam_reset.setVisible(abs(layer.gamma - 1.0) > 1e-3)

        # Saturation
        is_sat = isinstance(layer, SaturationLayer)
        self.sat_group.setVisible(is_sat)
        if is_sat:
            self.sat_spin.setValue(layer.saturation)
            self.sat_reset.setVisible(abs(layer.saturation - 1.0) > 1e-3)

        # Colorize
        is_col = isinstance(layer, ColorizeLayer)
        self.col_group.setVisible(is_col)
        if is_col:
            self._update_color_btn(self.col_btn, layer.color)
            self.col_strength_spin.setValue(layer.strength)
            self.col_strength_reset.setVisible(abs(layer.strength - 1.0) > 1e-3)

        # Remove Background
        is_rm_bg = isinstance(layer, RemoveBackgroundLayer)
        self.rm_bg_group.setVisible(is_rm_bg)
        if is_rm_bg:
            self._update_color_btn(self.rm_key_btn, layer.key_color)
            self.rm_tol_spin.setValue(layer.tolerance)
            self.rm_tol_reset.setVisible(abs(layer.tolerance - 0.15) > 1e-3)
            self.rm_feather_spin.setValue(layer.feather)
            self.rm_feather_reset.setVisible(abs(layer.feather - 0.05) > 1e-3)

        # Appearance
        op_pct = int(layer.opacity * 100)
        self.op_slider.setValue(op_pct)
        self.op_lbl.setText(f"{op_pct}%")
        self.op_reset.setVisible(op_pct != 100)
        self.vis_check.setChecked(layer.visible)
        self.vis_reset.setVisible(not layer.visible)
        self.blend_combo.setCurrentText(layer.blend_mode)
        self.blend_reset.setVisible(layer.blend_mode != "Normal")

        self._updating = False
        self.scroll_area.show()

    def _update_color_btn(self, btn: QPushButton, color: QColor):
        h = color.name().upper()
        lum = (color.red() * 299 + color.green() * 587 + color.blue() * 114) / 1000
        fg = "#000000" if lum > 128 else "#FFFFFF"
        btn.setText(f" {h} ")
        btn.setStyleSheet(f"QPushButton {{ background-color: {h}; color: {fg}; font-weight: 600; border: 1px solid #363A48; border-radius: 3px; padding: 2px; }}")

    def _pick_colorize_color(self):
        if isinstance(self._current_layer, ColorizeLayer):
            dlg = QColorDialog(self._current_layer.color, self)
            if dlg.exec():
                self._current_layer.color = dlg.selectedColor()
                self._update_color_btn(self.col_btn, self._current_layer.color)
                self.layerModified.emit(self._current_layer)

    def _pick_key_color(self):
        if isinstance(self._current_layer, RemoveBackgroundLayer):
            dlg = QColorDialog(self._current_layer.key_color, self)
            if dlg.exec():
                self._current_layer.key_color = dlg.selectedColor()
                self._update_color_btn(self.rm_key_btn, self._current_layer.key_color)
                self.layerModified.emit(self._current_layer)

    def _sync(self, attr: str, val):
        if not self._updating and self._current_layer:
            setattr(self._current_layer, attr, val)
            self.layerModified.emit(self._current_layer)

    def _on_pos(self, x: float, y: float):
        self.pos_reset.setVisible(abs(x) > 1e-3 or abs(y) > 1e-3)
        if not self._updating and self._current_layer:
            self._current_layer.x, self._current_layer.y = x, y
            self.layerModified.emit(self._current_layer)

    def _on_scale(self, sx: float, sy: float):
        self.scale_reset.setVisible(abs(sx - 1) > 1e-3 or abs(sy - 1) > 1e-3)
        if not self._updating and self._current_layer:
            self._current_layer.scale_x, self._current_layer.scale_y = sx, sy
            self.layerModified.emit(self._current_layer)

    def _on_op(self, val: int):
        self.op_lbl.setText(f"{val}%")
        self.op_reset.setVisible(val != 100)
        self._sync("opacity", val / 100.0)
