"""
SLIP field references: any field editor can hold a `$variable` reference.

`ReferenceField` attaches to an editor (spin box, slider, dropdown, checkbox,
color box) without the editor knowing:
- typing `$` in the field opens an inline entry; Enter on `$name` emits
  `referenceEntered(name)`, Enter on an empty entry emits `referenceCleared()`,
  Enter on a plain value clears the reference and types the value in;
- `set_reference(name)` shows the field as bound: `$name` at its left, the
  value greyed after it (read-only, no caret), and the editor's own input
  blocked (clicking it opens the entry with the reference, to change or
  remove it).
The per-editor differences (where the value text starts, how to show a value)
are the small adapters below, the only place that knows editor types.
"""

from PySide6.QtCore import QEvent, QObject, Qt, Signal
from PySide6.QtWidgets import QAbstractSpinBox, QCheckBox, QComboBox, QCompleter, QLabel, QLineEdit, QWidget

from slip.ui.theme import COLOR_BG_INPUT, COLOR_HIGHLIGHT, COLOR_TEXT_MUTED, COLOR_TEXT_PRIMARY

REFERENCE_PREFIX = "$"
_BADGE_LEFT = 4


def set_editor_value(editor: QWidget, value):
    """Show `value` in an editor without emitting its change signals."""
    from slip.ui.field_editors.color_box import ColorPickerBox

    editor.blockSignals(True)
    try:
        if isinstance(editor, ColorPickerBox):
            editor.set_color(value, emit_signal=False)
        elif isinstance(editor, QComboBox):
            editor.setCurrentText(str(value))
        elif isinstance(editor, QCheckBox):
            editor.setChecked(bool(value))
        else:
            editor.setValue(value)  # spin boxes and the Slider fill bar
    finally:
        editor.blockSignals(False)


def _apply_text(editor: QWidget, text: str):
    """Type a plain value into an editor (number fields), as if the user had."""
    if isinstance(editor, QAbstractSpinBox):
        editor.lineEdit().setText(text)
        editor.interpretText()
    elif hasattr(editor, "setValue") and not isinstance(editor, (QComboBox, QCheckBox)):
        try:
            editor.setValue(float(text))
        except ValueError:
            pass


def _add_style(editor: QWidget, extra: str):
    """The editor's own style sheet plus `extra` ('' restores it)."""
    base = editor.property("reference_base_style")
    if base is None:
        base = editor.styleSheet()
        editor.setProperty("reference_base_style", base)
    editor.setStyleSheet(base + extra)


def _show_value_as_bound(editor: QWidget, badge_width: int):
    """Show the editor's own value greyed, right of a badge `badge_width` wide, and not
    editable; 0 restores the plain field."""
    bound = badge_width > 0
    if isinstance(editor, QAbstractSpinBox):
        editor.setReadOnly(bound)  # no caret in a value that comes from a variable
        editor.lineEdit().setTextMargins(badge_width, 0, 0, 0)
        editor.lineEdit().deselect()
        _add_style(editor, f"QAbstractSpinBox {{ color: {COLOR_TEXT_MUTED}; }}" if bound else "")
    elif isinstance(editor, QComboBox):
        _add_style(editor, f"QComboBox {{ padding-left: {badge_width + _BADGE_LEFT}px; "
                           f"color: {COLOR_TEXT_MUTED}; }}" if bound else "")


def _badge_x(editor: QWidget) -> int:
    return 22 if isinstance(editor, QCheckBox) else _BADGE_LEFT  # after the check box's indicator


class ReferenceField(QObject):
    """Typed `$name` references and the bound display for one field editor."""

    referenceEntered = Signal(str)
    referenceCleared = Signal()

    def __init__(self, editor: QWidget):
        super().__init__(editor)
        self.editor = editor
        self.reference: str | None = None
        self.badge = QLabel(editor)
        self.badge.setAttribute(Qt.WA_TransparentForMouseEvents)  # clicks reach the editor
        self.badge.setStyleSheet(f"color: {COLOR_TEXT_PRIMARY}; background: transparent;")
        self.badge.hide()
        self.entry: QLineEdit | None = None
        for widget in (editor, *editor.findChildren(QWidget)):
            if widget is not self.badge:
                widget.installEventFilter(self)

    def set_reference(self, name: str | None):
        """Show the field as bound to `$name`, or unbound with None."""
        self.reference = name
        if name is None:
            self.badge.hide()
            _show_value_as_bound(self.editor, 0)
            self.editor.setToolTip(self.editor.property("reference_base_tooltip") or self.editor.toolTip())
            return
        if self.editor.property("reference_base_tooltip") is None:
            self.editor.setProperty("reference_base_tooltip", self.editor.toolTip())
        self.badge.setText(f"{REFERENCE_PREFIX}{name}")
        self.badge.adjustSize()
        self.badge.move(_badge_x(self.editor), (self.editor.height() - self.badge.height()) // 2)
        self.badge.show()
        self.badge.raise_()
        _show_value_as_bound(self.editor, self.badge.width() + _BADGE_LEFT)
        self.editor.setToolTip(f"Bound to {REFERENCE_PREFIX}{name}: click to change the reference, "
                               "clear it to unbind")

    def eventFilter(self, obj, event):
        kind = event.type()
        if obj is self.entry:
            if kind == QEvent.KeyPress and event.key() == Qt.Key_Escape:
                self._close()
                return True
            return False
        if kind == QEvent.Resize and obj is self.editor and self.reference:
            self.badge.move(_badge_x(self.editor), (self.editor.height() - self.badge.height()) // 2)
        elif kind == QEvent.KeyPress:
            if event.text() == REFERENCE_PREFIX:
                self.open_entry(REFERENCE_PREFIX)
                return True
            if self.reference and event.key() not in (Qt.Key_Tab, Qt.Key_Backtab):
                return True  # a bound field's value comes from its variable
        elif self.reference and kind in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick):
            if event.button() == Qt.LeftButton:
                self.open_entry(f"{REFERENCE_PREFIX}{self.reference}")
            return True
        elif self.reference and kind in (QEvent.MouseMove, QEvent.MouseButtonRelease):
            return True  # no scrubbing a bound value
        return False

    def suggestions(self) -> list[str]:
        """Names offered while typing a reference (subclasses know the project's variables)."""
        return []

    def open_entry(self, text: str):
        """An inline line edit over the editor for typing a reference. It is the editor's sibling:
        style sheets treat a line edit inside a spin box or combo box as part of it and paint no
        background, which would show the editor's value through the typed reference."""
        if self.entry is None:
            self.entry = QLineEdit(self.editor.parentWidget())
            self.entry.setStyleSheet(f"QLineEdit {{ background: {COLOR_BG_INPUT}; color: {COLOR_TEXT_PRIMARY}; "
                                     f"border: 1px solid {COLOR_HIGHLIGHT}; border-radius: 3px; padding: 0 3px; }}")
            self.entry.returnPressed.connect(self._commit)
            self.entry.editingFinished.connect(self._close)
            self.entry.installEventFilter(self)
        names = [f"{REFERENCE_PREFIX}{name}" for name in self.suggestions()]
        self.entry.setCompleter(QCompleter(names, self.entry) if names else None)
        self.entry.setGeometry(self.editor.geometry())
        self.entry.setText(text)
        self.entry.show()
        self.entry.raise_()
        self.entry.setFocus()
        self.entry.deselect()
        self.entry.end(False)

    def _commit(self):
        text = self.entry.text().strip()
        self._close()
        if text.startswith(REFERENCE_PREFIX) and text[1:].strip():
            self.referenceEntered.emit(text[1:].strip())
        elif text in ("", REFERENCE_PREFIX):
            if self.reference:
                self.referenceCleared.emit()
        else:
            if self.reference:
                self.referenceCleared.emit()
            _apply_text(self.editor, text)

    def _close(self):
        if self.entry is not None and self.entry.isVisible():
            self.entry.hide()
            self.editor.setFocus()
