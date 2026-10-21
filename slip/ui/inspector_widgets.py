"""
SLIP Inspector Widgets: Standardized UI components for layer inspectors.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QColorDialog, QSlider
)
from slip.ui.draggable_spinbox import DraggableDoubleSpinBox
from slip.ui.icons import get_icon
from slip.ui.theme import (
    COLOR_BG_INPUT, COLOR_BG_HOVER, COLOR_BORDER, COLOR_BORDER_LIGHT,
    COLOR_HIGHLIGHT, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY,
    INSPECTOR_HEADER_STYLE, ICON_BUTTON_STYLE
)


class FloatSliderSpinBox(QWidget):
    """Generic synchronized horizontal slider and draggable spin box for float values."""

    valueChanged = Signal(float)

    def __init__(self, min_val: float = 0.0, max_val: float = 100.0, step: float = 1.0,
                 default_val: float = 0.0, decimals: int = 2, suffix: str = "", parent=None):
        super().__init__(parent)
        self._min = float(min_val)
        self._max = float(max_val)
        self._step = float(step)
        self._default = float(default_val)
        self._decimals = decimals
        self._steps_n = 1000
        self._updating = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.slider = QSlider(Qt.Horizontal, self)
        self.slider.setRange(0, self._steps_n)
        self.slider.setFixedHeight(20)

        self.spin = DraggableDoubleSpinBox(self)
        self.spin.setRange(self._min, self._max)
        self.spin.setSingleStep(self._step)
        self.spin.setDecimals(self._decimals)
        self.spin.setFixedHeight(24)
        self.spin.setFixedWidth(74)
        if suffix:
            self.spin.setSuffix(suffix)

        layout.addWidget(self.slider, 1)
        layout.addWidget(self.spin, 0)

        self.slider.valueChanged.connect(self._on_slider_changed)
        self.spin.valueChanged.connect(self._on_spin_changed)

        self.setValue(self._default)

    def _val_to_slider(self, val: float) -> int:
        if self._max <= self._min:
            return 0
        ratio = (val - self._min) / (self._max - self._min)
        ratio = max(0.0, min(1.0, ratio))
        return int(round(ratio * self._steps_n))

    def _slider_to_val(self, s: int) -> float:
        ratio = s / float(self._steps_n)
        val = self._min + ratio * (self._max - self._min)
        return round(val, self._decimals)

    def _on_slider_changed(self, s_val: int):
        if self._updating:
            return
        self._updating = True
        try:
            val = self._slider_to_val(s_val)
            self.spin.setValue(val)
            self.valueChanged.emit(val)
        finally:
            self._updating = False

    def _on_spin_changed(self, val: float):
        if self._updating:
            return
        self._updating = True
        try:
            s_val = self._val_to_slider(val)
            self.slider.setValue(s_val)
            self.valueChanged.emit(val)
        finally:
            self._updating = False

    def value(self) -> float:
        return self.spin.value()

    def setValue(self, val: float):
        clamped = max(self._min, min(self._max, float(val)))
        old_val = self.spin.value()
        self._updating = True
        try:
            self.spin.setValue(clamped)
            self.slider.setValue(self._val_to_slider(clamped))
        finally:
            self._updating = False
        if abs(clamped - old_val) > 1e-6:
            self.valueChanged.emit(clamped)

    def setRange(self, min_val: float, max_val: float):
        self._min = float(min_val)
        self._max = float(max_val)
        self.spin.setRange(self._min, self._max)
        self.slider.setValue(self._val_to_slider(self.spin.value()))


def make_reset_btn(slot, tooltip="Reset to default") -> QPushButton:
    """Create a reset button hidden by default."""
    btn = QPushButton()
    btn.setFixedSize(16, 16)
    btn.setCursor(Qt.PointingHandCursor)
    btn.setToolTip(tooltip)
    btn.setIcon(get_icon("reset", COLOR_TEXT_SECONDARY, 12))
    btn.setStyleSheet(ICON_BUTTON_STYLE)
    btn.clicked.connect(slot)
    btn.hide()
    return btn


def inspector_header(text: str) -> QLabel:
    """Section header label with centralized theme style."""
    lbl = QLabel(text)
    lbl.setStyleSheet(INSPECTOR_HEADER_STYLE)
    return lbl


def inspector_row(label: str, field: QWidget, reset_btn: QPushButton = None) -> QWidget:
    """Standard inspector row with fixed label, field widget, and optional reset button."""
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


def inspector_slider_spin_row(label: str, min_val: float, max_val: float, step: float, default_val: float,
                              suffix: str, get_val: callable, set_val: callable, decimals: int = 2) -> QWidget:
    """Create a synchronized slider + draggable spinbox inspector row with reset button."""
    widget = FloatSliderSpinBox(min_val, max_val, step, default_val, decimals, suffix)
    current = get_val()
    widget.setValue(current)

    reset = make_reset_btn(lambda: (widget.setValue(default_val), set_val(default_val)), f"Reset {label}")
    reset.setVisible(abs(current - default_val) > 1e-3)

    def on_change(v):
        reset.setVisible(abs(v - default_val) > 1e-3)
        set_val(v)

    widget.valueChanged.connect(on_change)
    return inspector_row(label, widget, reset)


def inspector_spin_row(label: str, min_val: float, max_val: float, step: float, default_val: float,
                       suffix: str, get_val: callable, set_val: callable, decimals: int = 2,
                       with_slider: bool = False) -> QWidget:
    """Create a numeric spin row (optionally with synchronized slider), reset button, and automatic sync."""
    if with_slider:
        return inspector_slider_spin_row(label, min_val, max_val, step, default_val, suffix, get_val, set_val, decimals)

    spin = DraggableDoubleSpinBox()
    spin.setRange(min_val, max_val)
    spin.setSingleStep(step)
    spin.setDecimals(decimals)
    current = get_val()
    spin.setValue(current)
    spin.setFixedHeight(24)
    if suffix:
        spin.setSuffix(suffix)

    reset = make_reset_btn(lambda: (spin.setValue(default_val), set_val(default_val)), f"Reset {label}")
    reset.setVisible(abs(current - default_val) > 1e-3)

    def on_change(v):
        reset.setVisible(abs(v - default_val) > 1e-3)
        set_val(v)

    spin.valueChanged.connect(on_change)
    return inspector_row(label, spin, reset)


def inspector_color_row(label: str, get_color: callable, set_color: callable,
                        default_color: QColor, parent_dialog: QWidget = None) -> QWidget:
    """Create a color picker row with colored button, hex display, and reset button."""
    btn = QPushButton()
    btn.setFixedHeight(24)

    def update_btn(c: QColor):
        h = c.name().upper()
        lum = (c.red() * 299 + c.green() * 587 + c.blue() * 114) / 1000
        fg = "#000000" if lum > 128 else "#FFFFFF"
        btn.setText(f" {h} ")
        btn.setStyleSheet(f"QPushButton {{ background-color: {h}; color: {fg}; font-weight: 600; border: 1px solid #363A48; border-radius: 3px; padding: 2px; }}")

    cur_col = get_color()
    update_btn(cur_col)

    reset = make_reset_btn(lambda: on_reset(), f"Reset {label}")
    reset.setVisible(cur_col != default_color)

    def on_reset():
        update_btn(default_color)
        reset.setVisible(False)
        set_color(default_color)

    def on_click():
        dlg = QColorDialog(get_color(), parent_dialog)
        if dlg.exec():
            selected = dlg.selectedColor()
            update_btn(selected)
            reset.setVisible(selected != default_color)
            set_color(selected)

    btn.clicked.connect(on_click)
    return inspector_row(label, btn, reset)


def inspector_checkbox_row(label: str, text: str, get_val: callable, set_val: callable, default_val: bool = False) -> QWidget:
    """Create a checkbox inspector row."""
    from PySide6.QtWidgets import QCheckBox
    cb = QCheckBox(text)
    cb.setChecked(bool(get_val()))
    cb.setStyleSheet("color: #EDEFF4; font-size: 11px;")

    reset = make_reset_btn(lambda: (cb.setChecked(default_val), set_val(default_val)), f"Reset {label}")
    reset.setVisible(get_val() != default_val)

    def on_toggle(checked):
        reset.setVisible(checked != default_val)
        set_val(checked)

    cb.toggled.connect(on_toggle)
    return inspector_row(label, cb, reset)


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
        w.setStyleSheet(f"QWidget {{ background-color: {COLOR_BG_INPUT}; border: 1px solid {COLOR_BORDER}; border-radius: 3px; }} QWidget:hover {{ border-color: {COLOR_BORDER_LIGHT}; }}")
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
        spin.setStyleSheet(f"background: transparent; border: none; padding: 0px; color: {COLOR_TEXT_PRIMARY};")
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
        color = COLOR_HIGHLIGHT if self.is_locked else COLOR_TEXT_SECONDARY
        bg = "#232938" if self.is_locked else "transparent"
        border = COLOR_HIGHLIGHT if self.is_locked else COLOR_BORDER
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
