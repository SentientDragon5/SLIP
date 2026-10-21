"""
SLIP Inspector Widgets: Standardized UI components for layer inspectors.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QCheckBox
)
from slip.ui.icons import get_icon
from slip.ui.theme import (
    COLOR_BG_INPUT, COLOR_BG_HOVER, COLOR_BORDER, COLOR_BORDER_LIGHT,
    COLOR_HIGHLIGHT, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY,
    INSPECTOR_HEADER_STYLE, ICON_BUTTON_STYLE
)

from slip.ui.field_editors import (
    Slider, FloatSliderSpinBox,
    DraggableDoubleSpinBox, DraggableSpinBox,
    Vector2Edit, ColorPickerBox, ColorBox, Color, ColorPickerDialog,
    TextField, LineEdit
)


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
    cur_col = get_color()
    picker_box = ColorPickerBox(cur_col, default_color=default_color)

    reset = make_reset_btn(lambda: on_reset(), f"Reset {label}")
    reset.setVisible(not picker_box.is_default())

    def on_reset():
        picker_box.reset_to_default()
        reset.setVisible(False)
        set_color(default_color)

    def on_color_changed(new_c):
        reset.setVisible(not picker_box.is_default())
        set_color(new_c.to_qcolor() if isinstance(default_color, QColor) else new_c)

    picker_box.colorChanged.connect(on_color_changed)
    return inspector_row(label, picker_box, reset)


def inspector_text_row(label: str, get_val: callable, set_val: callable,
                       default_val: str = "", placeholder: str = "") -> QWidget:
    """Create a standardized text line edit inspector row with reset button."""
    cur_val = str(get_val() or "")
    field = TextField(cur_val, placeholder=placeholder)

    reset = make_reset_btn(lambda: on_reset(), f"Reset {label}")
    reset.setVisible(cur_val != default_val)

    def on_reset():
        field.value = default_val
        reset.setVisible(False)
        set_val(default_val)

    def on_committed(new_text):
        reset.setVisible(new_text != default_val)
        set_val(new_text)

    field.textCommitted.connect(on_committed)
    return inspector_row(label, field, reset)


def inspector_checkbox_row(label: str, text: str, get_val: callable, set_val: callable, default_val: bool = False) -> QWidget:
    """Create a checkbox inspector row."""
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
