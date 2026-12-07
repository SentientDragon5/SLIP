"""
SLIP Inspector Widgets: Standardized UI components for layer inspectors.
"""

from PySide6.QtCore import Qt, QPoint, QSize, Signal, QEvent
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QBoxLayout, QLabel, QFrame,
    QPushButton, QCheckBox, QMenu, QApplication, QAbstractSpinBox, QToolTip
)
from slip.ui.icons import get_icon
from slip.ui.theme import (
    COLOR_BORDER, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY,
    COLOR_WARNING, COLOR_WARNING_BG, BUTTON_STYLE,
    INSPECTOR_HEADER_STYLE, ICON_BUTTON_STYLE
)

from slip.ui.field_editors import (
    ChoiceBox, FontBox, ReferenceField, set_editor_value, Slider, DraggableDoubleSpinBox,
    Vector2Edit, LinkedValuesEdit, ColorPickerBox, Color
)


class ResetButton(QPushButton):
    """Reset arrow, shown only while its value differs from the default.

    Inspectors decide its visibility before the row that holds it exists. A
    parentless widget that is shown opens as its own top-level window (a box that
    flashes on screen), so while it has no parent the button only remembers the
    request and applies it once it is placed in a row.
    """

    def __init__(self, slot, tooltip: str):
        super().__init__()
        self._wants_visible = False
        self.setFixedSize(16, 16)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(tooltip)
        self.setIcon(get_icon("reset", COLOR_TEXT_SECONDARY, 12))
        self.setStyleSheet(ICON_BUTTON_STYLE)
        self.clicked.connect(slot)
        self.hide()

    def setVisible(self, visible: bool):
        self._wants_visible = bool(visible)
        if self.parentWidget() is not None:
            super().setVisible(self._wants_visible)

    def event(self, event):
        result = super().event(event)
        if event.type() == QEvent.ParentChange and self.parentWidget() is not None:
            super().setVisible(self._wants_visible)
        return result


def make_reset_btn(slot, tooltip="Reset to default") -> ResetButton:
    """Create a reset button hidden by default (see ResetButton)."""
    return ResetButton(slot, tooltip)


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


class FieldBinding(ReferenceField):
    """A field editor for one layer field (a path, see BaseLayer.field_target) that can hold a
    `$variable`: typing `$name` binds the field, clearing the reference unbinds it, and while
    bound the editor shows `$name` and the variable's value."""

    def __init__(self, editor: QWidget, layer, path: str, to_editor=None):
        super().__init__(editor)
        self.layer, self.path = None, path
        self.to_editor = to_editor or (lambda value: value)  # e.g. opacity 0..1 shown as 0..100 %
        self.referenceEntered.connect(self._bind)
        self.referenceCleared.connect(self._unbind)
        self.set_layer(layer)

    def set_layer(self, layer):
        """Point a reused editor (the inspector's opacity, visibility, blend) at another layer."""
        if self.layer is not None:
            self.layer.changed.disconnect(self.sync)
        if layer is not None and type(layer).field_target(self.path) is None:
            raise ValueError(f"{type(layer).__name__} has no bindable field {self.path!r}")
        self.layer = layer
        if layer is not None:
            layer.changed.connect(self.sync)
        self.sync()

    def suggestions(self) -> list[str]:
        tree = getattr(self.editor.window(), "layer_tree", None)
        return [variable.name for variable in tree.variables] if tree else []

    def sync(self):
        name = self.layer.bindings.get(self.path) if self.layer is not None else None
        if name is not None:
            attribute, index, _spec = type(self.layer).field_target(self.path)
            value = getattr(self.layer, attribute)
            set_editor_value(self.editor, self.to_editor(value[index] if index is not None else value))
        self.set_reference(name)

    def _bind(self, name: str):
        """Bind to $name; a name with no variable yet creates it from the field's current value."""
        window = self.editor.window()
        creating = window.layer_tree.variable(name) is None
        try:
            if creating:
                window.layer_tree.bind_new_variable(self.layer, self.path, name)
            else:
                window.layer_tree.bind_field(self.layer, self.path, name)
        except ValueError as error:
            QToolTip.showText(self.editor.mapToGlobal(QPoint(0, self.editor.height())), str(error), self.editor)
            return
        window.commit_undo(f"Create ${name} from {self.layer.name} {self.path}" if creating
                           else f"Bind {self.layer.name} {self.path} to ${name}")

    def _unbind(self):
        window = self.editor.window()
        window.layer_tree.unbind_field(self.layer, self.path)
        window.commit_undo(f"Unbind {self.layer.name} {self.path}")


def make_bindable(editor: QWidget, binding):
    """Let a field editor hold a `$variable` for `binding` = (layer, field path); None: plain field."""
    if binding is not None:
        FieldBinding(editor, *binding)


def make_vector_bindable(edit, layer, key: str):
    """Each number of a Vector2Edit binds on its own, as '<key>.0' and '<key>.1'."""
    make_bindable(edit.spin_x, (layer, f"{key}.0"))
    make_bindable(edit.spin_y, (layer, f"{key}.1"))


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
    lbl.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 11px; padding-top: 3px;")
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


class FieldOverride:
    """One field's override state, kept by its owner (a layer, preferences, a text style), which
    provides is_overridden(key), mark_override(key) and clear_override(key). Any user edit marks
    the field, even one that leaves it at its default value; its reset arrow clears it."""

    def __init__(self, owner, key: str):
        self.owner, self.key = owner, key

    def is_overridden(self) -> bool:
        return self.owner.is_overridden(self.key)

    def mark(self):
        self.owner.mark_override(self.key)

    def clear(self):
        self.owner.clear_override(self.key)


def track_override(reset: ResetButton, user_edited, override: FieldOverride | None, differs_from_default):
    """Show `reset` while the field is overridden and return the function that re-checks it.
    With `override`, a user edit (the editor's `user_edited` signal) marks the field; a row that
    is no stored field (override None) shows the arrow while `differs_from_default()`."""
    def show(*_args):
        reset.setVisible(override.is_overridden() if override is not None else differs_from_default())

    if override is not None:
        def on_user_edit(*_args):
            override.mark()
            show()
        user_edited.connect(on_user_edit)
    show()
    return show


def reset_field(apply_default, override: FieldOverride | None, show):
    """Reset arrow click: restore the default value, then the field is no longer an override."""
    apply_default()
    if override is not None:
        override.clear()
    show()


def inspector_slider_spin_row(label: str, min_val: float, max_val: float, step: float, default_val: float,
                              suffix: str, get_val: callable, set_val: callable, decimals: int = 2,
                              tooltip: str = "", binding=None, override: FieldOverride | None = None) -> QWidget:
    """Create a synchronized slider + draggable spinbox inspector row with reset button."""
    widget = Slider(min_val=min_val, max_val=max_val, default_val=default_val, step=step,
                    decimals=decimals, suffix=suffix, corner_mode="all", height=24)
    widget._property_default = default_val
    widget.setValue(get_val())

    reset = make_reset_btn(lambda: reset_field(
        lambda: (widget.setValue(default_val), set_val(default_val)), override, show), f"Reset {label}")
    show = track_override(reset, widget.userEdited, override, lambda: abs(get_val() - default_val) > 1e-3)

    def on_change(v):
        set_val(v)
        show()

    widget.valueChanged.connect(on_change)
    make_bindable(widget, binding)
    return inspector_row(label, widget, reset, tooltip)


def inspector_spin_row(label: str, min_val: float, max_val: float, step: float, default_val: float,
                       suffix: str, get_val: callable, set_val: callable, decimals: int = 2,
                       with_slider: bool = False, tooltip: str = "", binding=None,
                       override: FieldOverride | None = None) -> QWidget:
    """Create a numeric spin row (optionally with synchronized slider), reset button, and automatic sync."""
    if with_slider:
        return inspector_slider_spin_row(
            label, min_val, max_val, step, default_val, suffix, get_val, set_val, decimals, tooltip, binding, override
        )

    spin = DraggableDoubleSpinBox()
    spin._property_default = default_val
    spin.setRange(min_val, max_val)
    spin.setSingleStep(step)
    spin.setDecimals(decimals)
    spin.setValue(get_val())
    spin.setFixedHeight(24)
    if suffix:
        spin.setSuffix(suffix)

    reset = make_reset_btn(lambda: reset_field(
        lambda: (spin.setValue(default_val), set_val(default_val)), override, show), f"Reset {label}")
    show = track_override(reset, spin.userEdited, override, lambda: abs(get_val() - default_val) > 1e-3)

    def on_change(v):
        set_val(v)
        show()

    spin.valueChanged.connect(on_change)
    make_bindable(spin, binding)
    return inspector_row(label, spin, reset, tooltip)


def inspector_color_row(label: str, get_color: callable, set_color: callable,
                        default_color: QColor, parent_dialog: QWidget = None, tooltip: str = "",
                        binding=None, override: FieldOverride | None = None) -> QWidget:
    """Create a color picker row with colored button, hex display, and reset button."""
    picker_box = ColorPickerBox(get_color(), default_color=default_color)

    reset = make_reset_btn(lambda: reset_field(
        lambda: (picker_box.reset_to_default(), set_color(default_color)), override, show), f"Reset {label}")
    show = track_override(reset, picker_box.userEdited, override, lambda: not picker_box.is_default())

    def on_color_changed(new_c):
        set_color(new_c.to_qcolor() if isinstance(default_color, QColor) else new_c)
        show()

    picker_box.colorChanged.connect(on_color_changed)
    make_bindable(picker_box, binding)
    return inspector_row(label, picker_box, reset, tooltip)


def inspector_checkbox_row(label: str, text: str, get_val: callable, set_val: callable, default_val: bool = False,
                           tooltip: str = "", binding=None, override: FieldOverride | None = None) -> QWidget:
    """Create a checkbox inspector row (the text wraps in narrow panels)."""
    cb, cb_box = wrapping_checkbox(text)
    cb.setChecked(bool(get_val()))

    reset = make_reset_btn(lambda: reset_field(
        lambda: (cb.setChecked(default_val), set_val(default_val)), override, show), f"Reset {label}")
    show = track_override(reset, cb.clicked, override, lambda: get_val() != default_val)

    def on_toggle(checked):
        set_val(checked)
        show()

    cb.toggled.connect(on_toggle)
    make_bindable(cb, binding)
    return inspector_row(label, cb_box, reset, tooltip)


def inspector_choice_row(label: str, choices, get_val: callable, set_val: callable, default_val: str,
                         tooltip: str = "", binding=None, override: FieldOverride | None = None) -> QWidget:
    """Create a dropdown row (each choice listed with its index) with a reset button shown while overridden."""
    combo = ChoiceBox(choices)
    combo.setFixedHeight(24)
    combo.setCurrentText(str(get_val()))
    choice_by_text = {str(choice): choice for choice in choices}  # e.g. "16" -> 16

    reset = make_reset_btn(lambda: reset_field(
        lambda: (combo.setCurrentText(str(default_val)), set_val(choice_by_text[str(default_val)])), override, show),
        f"Reset {label}")
    show = track_override(reset, combo.userEdited, override, lambda: combo.currentText() != str(default_val))

    def on_change(text):
        set_val(choice_by_text[text])
        show()

    combo.currentTextChanged.connect(on_change)
    make_bindable(combo, binding)
    return inspector_row(label, combo, reset, tooltip)


def inspector_font_row(label: str, get_val: callable, set_val: callable, default_val: str,
                       tooltip: str = "", override: FieldOverride | None = None) -> QWidget:
    """A font family dropdown filtered by typing (FontBox) with a reset button shown while overridden.
    It shows the family text is actually drawn with: a family the system lacks (Helvetica on
    Windows) shows the one Qt substitutes."""
    from PySide6.QtGui import QFont, QFontInfo

    def drawn_font(family: str) -> QFont:
        return QFont(QFontInfo(QFont(family)).family())

    combo = FontBox()
    combo.setFixedHeight(24)
    combo.setCurrentFont(drawn_font(get_val()))
    reset = make_reset_btn(lambda: reset_field(
        lambda: (combo.setCurrentFont(drawn_font(default_val)), set_val(default_val)), override, show),
        f"Reset {label}")
    show = track_override(reset, combo.userEdited, override, lambda: get_val() != default_val)

    def on_change(family: str):
        set_val(family)
        show()

    combo.familyChosen.connect(on_change)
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
    `layer` is a layer, or any owner with the same override methods (preferences, a
    text style): every row's reset arrow shows while its field is overridden.
    """
    from slip.layers.base_layer import BaseLayer  # local: slip.layers imports this module

    is_layer = isinstance(layer, BaseLayer)  # preferences reuse these rows; only layers bind to variables

    widget = QWidget(parent)
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(4)

    for spec in specs:
        if spec.section:
            layout.addWidget(inspector_header(spec.section))
        if spec.group:
            if spec is next(s for s in specs if s.group == spec.group):
                layout.addWidget(linked_values_row(layer, tuple(s for s in specs if s.group == spec.group)))
            continue

        def getter(name=spec.name):
            return getattr(layer, name)

        def setter(value, name=spec.name, convert=None):
            setattr(layer, name, convert(value) if convert else value)
            layer.changed.emit()

        binding = (layer, spec.name) if is_layer and type(layer).field_target(spec.name) else None
        default = layer.field_default(spec.name) if is_layer else spec.default
        override = FieldOverride(layer, spec.name)
        layout.addWidget(_property_row(layer, spec, getter, setter, widget, binding, default, override))
    return widget


def _property_row(layer, spec, getter, setter, parent: QWidget, binding, default, override) -> QWidget:
    """The editor row for one Prop; `binding` (layer, field path) lets it hold a `$variable`;
    `default` (YAML form) is what its reset arrow returns to."""
    label, tip = spec.display_label, spec.description
    if spec.kind in ("float", "int"):
        convert = int if spec.kind == "int" else float
        return inspector_spin_row(
            label,
            spec.min if spec.min is not None else -1e9,
            spec.max if spec.max is not None else 1e9,
            spec.step, default, spec.suffix, getter,
            lambda v, s=setter, c=convert: s(v, convert=c),
            0 if spec.kind == "int" else spec.decimals,
            with_slider=spec.slider, tooltip=tip, binding=binding, override=override,
        )
    if spec.kind == "bool":
        return inspector_checkbox_row(
            label, spec.check_text, getter, lambda v, s=setter: s(bool(v)), bool(default), tip, binding, override
        )
    if spec.kind == "color":
        return inspector_color_row(label, getter, setter, Color.from_any(default).to_qcolor(), parent, tip, binding,
                                   override)
    if spec.kind == "choice":
        return inspector_choice_row(label, spec.choices, getter, setter, default, tip, binding, override)
    if spec.kind == "font":
        return inspector_font_row(label, getter, setter, default, tip, override)
    if spec.kind == "vector2":
        return vector2_row(
            layer, spec.name, label, spec.step,
            spec.min if spec.min is not None else -1e6, spec.max if spec.max is not None else 1e6,
            spec=spec, default=default,
        )
    raise ValueError(f"No inspector editor for {spec.kind!r} property {spec.name!r}")


def linked_values_row(layer, specs) -> QWidget:
    """One row for a group of number Props (e.g. the four corner bevels) in a two-column
    grid, labeled by their initials, with a link button that keeps them equal.
    Starts linked when the values are equal. The row has sync() to re-read the layer.
    Its reset arrow shows while any of them is overridden and resets them all."""
    first = specs[0]
    edit = LinkedValuesEdit(
        ["".join(word[0] for word in spec.display_label.split()) for spec in specs],
        suffix=first.suffix, single_step=first.step,
        min_val=first.min if first.min is not None else -1e9, max_val=first.max if first.max is not None else 1e9,
    )
    for spin, spec in zip(edit.spins, specs):
        spin.setToolTip(f"{spec.display_label}: {spec.description}")
        make_bindable(spin, (layer, spec.name))
    defaults = [spec.default for spec in specs]

    def current():
        return [getattr(layer, spec.name) for spec in specs]

    def show_reset():
        reset.setVisible(any(layer.is_overridden(spec.name) for spec in specs))

    def reset_all():
        apply(defaults, sync_fields=True)
        for spec in specs:
            layer.clear_override(spec.name)
        show_reset()

    def on_user_edit(index: int):
        # Linked, an edit sets every value, so every one is the user's.
        for spec in (specs if edit.is_locked else (specs[index],)):
            layer.mark_override(spec.name)
        show_reset()

    reset = make_reset_btn(reset_all, f"Reset {first.group}")

    def apply(values, sync_fields=False):
        for spec, value in zip(specs, values):
            setattr(layer, spec.name, int(value) if spec.kind == "int" else float(value))
        if sync_fields:
            sync()
        show_reset()
        layer.changed.emit()

    def sync():
        edit.set_values(current())
        show_reset()

    edit.valueChanged.connect(apply)
    edit.userEdited.connect(on_user_edit)
    row = inspector_row(first.group, edit, reset, f"{first.group}: link to keep every value equal.")
    row.sync = sync
    sync()
    edit.set_locked(len(set(current())) == 1)
    return row


def fraction_pair_row(layer, attribute: str, label: str) -> QWidget:
    """Vector2 row for a [x, y] fraction attribute (pivot, anchors) declared as a Prop."""
    return vector2_row(layer, attribute, label, 0.05, -10.0, 10.0)


def vector2_row(layer, attribute: str, label: str, step: float, minimum: float, maximum: float,
                spec=None, default=None) -> QWidget:
    """Vector2 row for a [x, y] attribute declared as a Prop (`spec`, else the layer's own).
    The returned row has sync() to re-read the layer after gizmo or undo edits."""
    from slip.layers.base_layer import BaseLayer  # local: slip.layers imports this module

    spec = spec or layer.field_spec(attribute)
    default = [float(value) for value in (default if default is not None else spec.default)]
    edit = Vector2Edit(single_step=step, min_val=minimum, max_val=maximum)
    override = FieldOverride(layer, attribute)
    reset = make_reset_btn(lambda: reset_field(lambda: apply(*default), override, show), f"Reset {label}")
    show = track_override(reset, edit.userEdited, override, None)

    def apply(x, y):
        setattr(layer, attribute, [float(x), float(y)])
        show()
        layer.changed.emit()

    def sync():
        edit.blockSignals(True)
        edit.set_values(*getattr(layer, attribute))
        edit.blockSignals(False)
        show()

    edit.valueChanged.connect(apply)
    if isinstance(layer, BaseLayer):  # a text style's fields are edited outside any layer
        make_vector_bindable(edit, layer, attribute)
    row = inspector_row(label, edit, reset, spec.description)
    row.sync = sync
    sync()
    return row


# Anchor presets laid out like Godot's anchor preset picker: (tooltip, anchor_min,
# anchor_max) per cell, None for an empty cell. Columns 0-2 are the point anchors
# (plus the tall presets on the last row); column 3, after a separator, holds the
# wide presets and Full Rect. The pivot follows the anchor so the layer sits inside
# that corner/edge with position [0, 0].
ANCHOR_PRESET_ROWS = (
    (("Top Left", [0.0, 0.0], [0.0, 0.0]), ("Center Top", [0.5, 0.0], [0.5, 0.0]),
     ("Top Right", [1.0, 0.0], [1.0, 0.0]), ("Top Wide", [0.0, 0.0], [1.0, 0.0])),
    (("Center Left", [0.0, 0.5], [0.0, 0.5]), ("Center", [0.5, 0.5], [0.5, 0.5]),
     ("Center Right", [1.0, 0.5], [1.0, 0.5]), ("HCenter Wide", [0.0, 0.5], [1.0, 0.5])),
    (("Bottom Left", [0.0, 1.0], [0.0, 1.0]), ("Center Bottom", [0.5, 1.0], [0.5, 1.0]),
     ("Bottom Right", [1.0, 1.0], [1.0, 1.0]), ("Bottom Wide", [0.0, 1.0], [1.0, 1.0])),
    (("Left Wide", [0.0, 0.0], [0.0, 1.0]), ("VCenter Wide", [0.5, 0.0], [0.5, 1.0]),
     ("Right Wide", [1.0, 0.0], [1.0, 1.0]), ("Full Rect", [0.0, 0.0], [1.0, 1.0])),
)


def apply_anchor_preset(layer, anchor_min: list[float], anchor_max: list[float]):
    """Anchor the layer and move it there: the pivot follows the anchors and
    position returns to [0, 0] (Godot's "anchors and offsets" preset)."""
    layer.anchor_min = list(anchor_min)
    layer.anchor_max = list(anchor_max)
    layer.pivot = [
        anchor_min[0] if anchor_min[0] == anchor_max[0] else 0.5,
        anchor_min[1] if anchor_min[1] == anchor_max[1] else 0.5,
    ]
    layer.x = layer.y = 0.0
    layer.changed.emit()


def _anchor_preset_svg(anchor_min, anchor_max) -> str:
    """Box outline with the anchored point, edge or area filled."""
    left, top = 4 + anchor_min[0] * 12, 4 + anchor_min[1] * 12
    right, bottom = 4 + anchor_max[0] * 12, 4 + anchor_max[1] * 12
    return (
        '<svg viewBox="0 0 20 20" fill="none" stroke="{color}" stroke-width="1">'
        '<rect x="3.5" y="3.5" width="13" height="13" rx="1" stroke-opacity="0.5"/>'
        f'<rect x="{left - 2}" y="{top - 2}" width="{right - left + 4}" height="{bottom - top + 4}" '
        'rx="1" fill="{color}" stroke="none"/></svg>'
    )


def anchor_preset_row(layer) -> QWidget:
    """Godot's anchor preset picker: point anchors and tall presets, then wide presets and Full Rect."""
    from PySide6.QtWidgets import QGridLayout
    from slip.ui.icons import render_svg_pixmap
    from PySide6.QtGui import QIcon

    def preset_button(tooltip, anchor_min, anchor_max):
        button = QPushButton()
        button.setFixedSize(22, 22)
        button.setCursor(Qt.PointingHandCursor)
        button.setToolTip(tooltip)
        button.setIcon(QIcon(render_svg_pixmap(_anchor_preset_svg(anchor_min, anchor_max), COLOR_TEXT_PRIMARY, 18)))
        button.setIconSize(QSize(18, 18))
        button.setStyleSheet(ICON_BUTTON_STYLE)
        button.clicked.connect(lambda: apply_anchor_preset(layer, anchor_min, anchor_max))
        return button

    from PySide6.QtWidgets import QFrame

    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setSpacing(2)
    def separator(shape):
        line = QFrame()
        line.setFrameShape(shape)
        line.setStyleSheet(f"color: {COLOR_BORDER};")
        return line

    # Godot: each row ends with a separator before its wide preset, and a
    # horizontal separator sits above the last (tall presets + Full Rect) row.
    last_row = len(ANCHOR_PRESET_ROWS) - 1
    for row, presets in enumerate(ANCHOR_PRESET_ROWS):
        grid_row = row + 1 if row == last_row else row
        for column, preset in enumerate(presets):
            grid.addWidget(preset_button(*preset), grid_row, column if column < 3 else 4)
        grid.addWidget(separator(QFrame.VLine), grid_row, 3)
    grid.addWidget(separator(QFrame.HLine), last_row, 0, 1, 5)
    grid.setColumnStretch(5, 1)
    return inspector_row("Anchors", box, tooltip="Anchor the layer to a point, edge or the whole parent (canvas or group).")
