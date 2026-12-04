"""
SLIP Inspector Widgets: Standardized UI components for layer inspectors.
"""

from PySide6.QtCore import Qt, QSize, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QBoxLayout, QLabel, QFrame,
    QPushButton, QCheckBox, QMenu, QApplication, QAbstractSpinBox
)
from slip.ui.icons import get_icon
from slip.ui.theme import (
    COLOR_BG_INPUT, COLOR_BG_HOVER, COLOR_BORDER, COLOR_BORDER_LIGHT,
    COLOR_HIGHLIGHT, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY,
    COLOR_WARNING, COLOR_WARNING_BG, BUTTON_STYLE,
    INSPECTOR_HEADER_STYLE, ICON_BUTTON_STYLE
)

from slip.ui.field_editors import (
    Slider, FloatSliderSpinBox,
    DraggableDoubleSpinBox, DraggableSpinBox,
    Vector2Edit, ColorPickerBox, ColorBox, Color, ColorPickerDialog,
    LineEdit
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


def _property_current_text(field: QWidget) -> str | None:
    """Serialize a field editor's current value to clipboard text ("x, y" for vector fields)."""
    if hasattr(field, "spin_x") and hasattr(field, "spin_y"):
        return f"{field.spin_x.value():g}, {field.spin_y.value():g}"
    if hasattr(field, "value") and callable(field.value):
        try:
            return f"{field.value():g}"
        except (TypeError, ValueError):
            return None
    return None


def _property_apply_text(field: QWidget, text: str):
    """Apply pasted numeric text to a field editor (single value or "x, y" vector)."""
    import re

    numbers = [float(m) for m in re.findall(r"-?\d+(?:\.\d+)?(?:e-?\d+)?", text.replace(",", " "))[:2]]
    if not numbers:
        return
    if hasattr(field, "spin_x") and hasattr(field, "spin_y"):
        if len(numbers) >= 2:
            field.set_values(numbers[0], numbers[1])
        else:
            field.set_values(numbers[0], numbers[0])
        # set_values suppresses valueChanged by design; emit manually so the
        # layer property actually updates on paste.
        field.valueChanged.emit(field.spin_x.value(), field.spin_y.value())
    elif hasattr(field, "setValue"):
        field.setValue(numbers[0])


def _property_reset(field: QWidget, reset_btn: QPushButton | None):
    """Revert a field editor to its default (reset button click, or attached default)."""
    if reset_btn is not None:
        reset_btn.click()
        return
    if hasattr(field, "spin_x") and hasattr(field, "spin_y"):
        defaults = getattr(field, "_property_defaults", None)
        if defaults:
            field.set_values(defaults[0], defaults[1])
    elif hasattr(field, "setValue"):
        default = getattr(field, "_property_default", None)
        if default is not None:
            field.setValue(default)


def _show_property_menu(label: QLabel, field: QWidget, reset_btn: QPushButton | None):
    """Godot-style property context menu: Copy / Cut / Paste / Reset."""
    current = _property_current_text(field)
    has_default = (
        reset_btn is not None
        or getattr(field, "_property_default", None) is not None
        or getattr(field, "_property_defaults", None) is not None
    )

    menu = QMenu(label)
    act_copy = menu.addAction("Copy")
    act_cut = menu.addAction("Cut")
    act_paste = menu.addAction("Paste")
    menu.addSeparator()
    act_reset = menu.addAction("Reset")
    act_copy.setEnabled(current is not None)
    act_cut.setEnabled(current is not None and has_default)
    act_reset.setEnabled(has_default)

    chosen = menu.exec(label.mapToGlobal(label.rect().bottomLeft()))
    if chosen is None:
        return
    if chosen is act_copy and current is not None:
        QApplication.clipboard().setText(current)
    elif chosen is act_cut and current is not None and has_default:
        QApplication.clipboard().setText(current)
        _property_reset(field, reset_btn)
    elif chosen is act_paste:
        _property_apply_text(field, QApplication.clipboard().text())
    elif chosen is act_reset:
        _property_reset(field, reset_btn)


ROW_LABEL_WIDTH = 68
ROW_SPACING = 6
SPIN_MIN_WIDTH = 48


class _InspectorRow(QWidget):
    """Label beside its field; when the panel is too narrow for both, the label
    moves above the field so the inspector never needs a horizontal scrollbar."""

    def __init__(self, label: QLabel, value_box: QWidget):
        super().__init__()
        self._label, self._value_box = label, value_box
        self._layout = QBoxLayout(QBoxLayout.LeftToRight, self)
        self._layout.setContentsMargins(0, 2, 0, 2)
        self._layout.setSpacing(ROW_SPACING)
        self._layout.addWidget(label)
        self._layout.addWidget(value_box, 1)

    def _side_by_side_width(self) -> int:
        return ROW_LABEL_WIDTH + ROW_SPACING + self._value_box.minimumSizeHint().width()

    def minimumSizeHint(self) -> QSize:
        hint = super().minimumSizeHint()
        return QSize(max(ROW_LABEL_WIDTH, self._value_box.minimumSizeHint().width()), hint.height())

    def resizeEvent(self, event):
        direction = (QBoxLayout.LeftToRight if event.size().width() >= self._side_by_side_width()
                     else QBoxLayout.TopToBottom)
        if self._layout.direction() != direction:
            self._layout.setDirection(direction)
        super().resizeEvent(event)


def inspector_row(label: str, field: QWidget, reset_btn: QPushButton = None, tooltip: str = "") -> QWidget:
    """Standard inspector row with fixed label, field widget, and optional reset button.

    The label hosts a Godot-style property context menu (Copy/Cut/Paste/Reset) and
    shows `tooltip` (the property's description) on hover. Narrow panels stack the
    label above the field.
    """
    lbl = QLabel(label)
    lbl.setFixedWidth(ROW_LABEL_WIDTH)
    lbl.setAlignment(Qt.AlignTop | Qt.AlignLeft)
    lbl.setStyleSheet("color: #8E95A5; font-size: 11px; padding-top: 3px;")
    lbl.setContextMenuPolicy(Qt.CustomContextMenu)
    lbl.customContextMenuRequested.connect(lambda pos, l=lbl, f=field, r=reset_btn: _show_property_menu(l, f, r))
    if tooltip:
        lbl.setToolTip(tooltip)

    if isinstance(field, QAbstractSpinBox):
        # Spin boxes size themselves for their widest possible value; let them shrink.
        field.setMinimumWidth(min(field.minimumSizeHint().width(), SPIN_MIN_WIDTH))
    value_box = QWidget()
    vl = QHBoxLayout(value_box)
    vl.setContentsMargins(0, 0, 0, 0)
    vl.setSpacing(ROW_SPACING)
    vl.addWidget(field, 1)
    rc = QWidget()
    rc.setFixedWidth(18)
    rcl = QVBoxLayout(rc)
    rcl.setContentsMargins(0, 3, 0, 0)
    rcl.setSpacing(0)
    if reset_btn:
        rcl.addWidget(reset_btn, 0, Qt.AlignTop | Qt.AlignCenter)
    vl.addWidget(rc)
    return _InspectorRow(lbl, value_box)


class _ClickableLabel(QLabel):
    clicked = Signal()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


def wrapping_checkbox(text: str) -> tuple[QCheckBox, QWidget]:
    """A checkbox whose text wraps instead of forcing the panel wider.

    Returns (checkbox, widget to place); clicking the text toggles the box."""
    checkbox = QCheckBox()
    text_label = _ClickableLabel(text)
    text_label.setWordWrap(True)
    text_label.setStyleSheet(f"color: {COLOR_TEXT_PRIMARY}; font-size: 11px;")
    text_label.clicked.connect(checkbox.toggle)
    box = QWidget()
    layout = QHBoxLayout(box)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(4)
    layout.addWidget(checkbox, 0, Qt.AlignTop)
    layout.addWidget(text_label, 1)
    return checkbox, box


def inspector_slider_spin_row(label: str, min_val: float, max_val: float, step: float, default_val: float,
                              suffix: str, get_val: callable, set_val: callable, decimals: int = 2,
                              tooltip: str = "") -> QWidget:
    """Create a synchronized slider + draggable spinbox inspector row with reset button."""
    widget = FloatSliderSpinBox(min_val, max_val, step, default_val, decimals, suffix)
    widget._property_default = default_val
    current = get_val()
    widget.setValue(current)

    reset = make_reset_btn(lambda: (widget.setValue(default_val), set_val(default_val)), f"Reset {label}")
    reset.setVisible(abs(current - default_val) > 1e-3)

    def on_change(v):
        reset.setVisible(abs(v - default_val) > 1e-3)
        set_val(v)

    widget.valueChanged.connect(on_change)
    return inspector_row(label, widget, reset, tooltip)


def inspector_spin_row(label: str, min_val: float, max_val: float, step: float, default_val: float,
                       suffix: str, get_val: callable, set_val: callable, decimals: int = 2,
                       with_slider: bool = False, tooltip: str = "") -> QWidget:
    """Create a numeric spin row (optionally with synchronized slider), reset button, and automatic sync."""
    if with_slider:
        return inspector_slider_spin_row(
            label, min_val, max_val, step, default_val, suffix, get_val, set_val, decimals, tooltip
        )

    spin = DraggableDoubleSpinBox()
    spin._property_default = default_val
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
    return inspector_row(label, spin, reset, tooltip)


def inspector_color_row(label: str, get_color: callable, set_color: callable,
                        default_color: QColor, parent_dialog: QWidget = None, tooltip: str = "") -> QWidget:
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
    return inspector_row(label, picker_box, reset, tooltip)


def inspector_checkbox_row(label: str, text: str, get_val: callable, set_val: callable, default_val: bool = False,
                           tooltip: str = "") -> QWidget:
    """Create a checkbox inspector row (the text wraps in narrow panels)."""
    cb, cb_box = wrapping_checkbox(text)
    cb.setChecked(bool(get_val()))

    reset = make_reset_btn(lambda: (cb.setChecked(default_val), set_val(default_val)), f"Reset {label}")
    reset.setVisible(get_val() != default_val)

    def on_toggle(checked):
        reset.setVisible(checked != default_val)
        set_val(checked)

    cb.toggled.connect(on_toggle)
    return inspector_row(label, cb_box, reset, tooltip)


def inspector_choice_row(label: str, choices, get_val: callable, set_val: callable, default_val: str,
                         tooltip: str = "") -> QWidget:
    """Create a dropdown row with a reset button shown only off-default."""
    from PySide6.QtWidgets import QComboBox

    combo = QComboBox()
    combo.setFixedHeight(24)
    combo.addItems([str(choice) for choice in choices])
    combo.setCurrentText(str(get_val()))
    reset = make_reset_btn(lambda: combo.setCurrentText(str(default_val)), f"Reset {label}")
    reset.setVisible(combo.currentText() != str(default_val))

    def on_change(text):
        reset.setVisible(text != str(default_val))
        set_val(text)

    combo.currentTextChanged.connect(on_change)
    return inspector_row(label, combo, reset, tooltip)


def inspector_action_buttons(layer, parent: QWidget = None) -> QWidget:
    """One button per declared layer Action. The main window runs it (on the image
    below the layer), records undo and rebuilds this inspector."""
    widget = QWidget(parent)
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(0, 2, 0, 2)
    layout.setSpacing(4)
    for action in layer.ACTIONS:
        layout.addWidget(inspector_button(
            action.label, action.description,
            lambda _checked=False, name=action.name: widget.window().run_layer_action(layer, name),
        ))
    return widget


def inspector_button(text: str, tooltip: str, on_click) -> QPushButton:
    """Full-width inspector button in the standard style."""
    button = QPushButton(text)
    button.setToolTip(tooltip)
    button.setStyleSheet(BUTTON_STYLE)
    button.setCursor(Qt.PointingHandCursor)
    button.clicked.connect(on_click)
    return button


def inspector_notice(text: str) -> QFrame:
    """Boxed warning with an icon; the text wraps to the panel width."""
    box = QFrame()
    box.setObjectName("inspector_notice")
    box.setStyleSheet(
        f"QFrame#inspector_notice {{ background: {COLOR_WARNING_BG}; border: 1px solid {COLOR_WARNING};"
        " border-radius: 4px; }"
    )
    layout = QHBoxLayout(box)
    layout.setContentsMargins(8, 6, 8, 6)
    layout.setSpacing(8)
    icon = QLabel()
    icon.setPixmap(get_icon("warning", COLOR_WARNING, 16).pixmap(16, 16))
    layout.addWidget(icon, 0, Qt.AlignTop)
    label = QLabel(text)
    label.setWordWrap(True)
    label.setStyleSheet(f"color: {COLOR_TEXT_PRIMARY}; font-size: 11px; background: transparent; border: none;")
    layout.addWidget(label, 1)
    return box


def inspector_property_rows(layer, specs, parent: QWidget = None) -> QWidget:
    """Build inspector rows for `specs` (slip.layers.properties.Prop) bound to `layer`.

    Each edit sets the attribute and emits `layer.changed`. A spec's `section`
    starts a new header. Kinds without an inspector editor raise immediately.
    """
    widget = QWidget(parent)
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(4)

    for spec in specs:
        if spec.section:
            layout.addWidget(inspector_header(spec.section))

        def getter(name=spec.name):
            return getattr(layer, name)

        def setter(value, name=spec.name, convert=None):
            setattr(layer, name, convert(value) if convert else value)
            layer.changed.emit()

        label, tip = spec.display_label, spec.description
        if spec.kind in ("float", "int"):
            convert = int if spec.kind == "int" else float
            layout.addWidget(inspector_spin_row(
                label,
                spec.min if spec.min is not None else -1e9,
                spec.max if spec.max is not None else 1e9,
                spec.step, spec.default, spec.suffix, getter,
                lambda v, s=setter, c=convert: s(v, convert=c),
                0 if spec.kind == "int" else spec.decimals,
                with_slider=spec.slider, tooltip=tip,
            ))
        elif spec.kind == "bool":
            layout.addWidget(inspector_checkbox_row(
                label, spec.check_text, getter, lambda v, s=setter: s(bool(v)), bool(spec.default), tip
            ))
        elif spec.kind == "color":
            layout.addWidget(inspector_color_row(
                label, getter, setter, QColor(spec.default), widget, tip
            ))
        elif spec.kind == "choice":
            layout.addWidget(inspector_choice_row(
                label, spec.choices, getter, setter, spec.default, tip
            ))
        else:
            raise ValueError(f"No inspector editor for {spec.kind!r} property {spec.name!r}")
    return widget
