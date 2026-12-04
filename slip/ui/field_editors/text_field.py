"""
SLIP Text Field: Standardized single-line text input field editor.
Features:
- Clean 24px input field matching SLIP dark theme and other field editors
- Subtle border, focus ring, placeholder styling
- Optional inline clear button
- Property `.value` getter/setter for uniform API parity with other field editors
- Emits `textChanged(str)` and `textCommitted(str)` (on Enter or FocusOut)
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFocusEvent, QKeyEvent
from PySide6.QtWidgets import QLineEdit, QWidget, QHBoxLayout, QPushButton
from slip.ui.icons import get_icon
from slip.ui.theme import (
    COLOR_BG_INPUT, COLOR_BORDER, COLOR_BORDER_FOCUS,
    COLOR_TEXT_PRIMARY, COLOR_TEXT_MUTED, COLOR_TEXT_SECONDARY,
    ICON_BUTTON_STYLE,
    COLOR_BG_HOVER, COLOR_BORDER_LIGHT,
)


class TextField(QLineEdit):
    """Standardized single-line text field editor with theme integration and committed signal."""

    textCommitted = Signal(str)

    def __init__(self, text: str = "", placeholder: str = "", parent: QWidget = None):
        super().__init__(text, parent)
        self._initial_text = text
        self.setFixedHeight(24)
        if placeholder:
            self.setPlaceholderText(placeholder)

        self.setStyleSheet(f"""
            QLineEdit {{
                background-color: {COLOR_BG_INPUT};
                color: {COLOR_TEXT_PRIMARY};
                border: 1px solid {COLOR_BORDER};
                border-radius: 3px;
                padding: 0 6px;
                font-size: 11px;
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            }}
            QLineEdit:hover {{
                border-color: {COLOR_BORDER_LIGHT};
            }}
            QLineEdit:focus {{
                border-color: {COLOR_BORDER_FOCUS};
                background-color: {COLOR_BG_HOVER};
            }}
        """)

        self.returnPressed.connect(self._on_return)

    @property
    def value(self) -> str:
        return self.text()

    @value.setter
    def value(self, v: str):
        self.setText(str(v))

    def _on_return(self):
        self._initial_text = self.text()
        self.textCommitted.emit(self.text())

    def focusInEvent(self, event: QFocusEvent):
        self._initial_text = self.text()
        super().focusInEvent(event)

    def focusOutEvent(self, event: QFocusEvent):
        super().focusOutEvent(event)
        if self.text() != self._initial_text:
            self._initial_text = self.text()
            self.textCommitted.emit(self.text())

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() == Qt.Key_Escape:
            self.setText(self._initial_text)
            self.clearFocus()
            event.accept()
            return
        super().keyPressEvent(event)


# Aliases
LineEdit = TextField
TextEdit = TextField
