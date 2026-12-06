"""
SLIP Color Picker Box: Standard inline color swatch & hex button field editor.
Features:
- Solid or alpha-aware color swatch button displaying the current Hex code
- Dynamic high-contrast text foreground (white on dark, black on light)
- Click to open anchored ColorPickerDialog
- Real-time updates via colorChanged(Color) signal
- Reset support with default color tracking
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPainter, QBrush, QPixmap
from PySide6.QtWidgets import QPushButton, QWidget
from slip.ui.theme import COLOR_BORDER, COLOR_BORDER_LIGHT


class ColorPickerBox(QPushButton):
    """Inline color picker swatch box that opens ColorPickerDialog on click."""

    colorChanged = Signal(object)  # Emits Color object
    userEdited = Signal()  # the user changed the color in the picker

    def __init__(self, initial_color=None, default_color=None, parent: QWidget = None):
        super().__init__(parent)
        from slip.ui.field_editors.color_picker import Color

        self._color = Color.from_any(initial_color if initial_color is not None else "#FFFFFF")
        self._default_color = Color.from_any(default_color) if default_color is not None else None

        self.setFixedHeight(24)
        self.setCursor(Qt.PointingHandCursor)
        self._update_appearance()

        self.clicked.connect(self._open_picker)

    @property
    def color(self):
        return self._color

    @color.setter
    def color(self, val):
        self.set_color(val)

    def get_color(self):
        return self._color

    def set_color(self, val, emit_signal: bool = True):
        from slip.ui.field_editors.color_picker import Color
        new_color = Color.from_any(val)
        if new_color.to_hex(with_alpha=True) != self._color.to_hex(with_alpha=True):
            self._color = new_color
            self._update_appearance()
            if emit_signal:
                self.colorChanged.emit(self._color)

    def reset_to_default(self):
        if self._default_color is not None:
            self.set_color(self._default_color)

    def is_default(self) -> bool:
        if self._default_color is None:
            return True
        return self._color.to_hex(with_alpha=True) == self._default_color.to_hex(with_alpha=True)

    def _update_appearance(self):
        hex_code = self._color.to_hex(with_alpha=True)
        qcol = self._color.to_qcolor()
        lum = (qcol.red() * 299 + qcol.green() * 587 + qcol.blue() * 114) / 1000
        fg = "#000000" if lum > 128 else "#FFFFFF"

        self.setText(f" {hex_code} ")
        self.setStyleSheet(f"""
            QPushButton {{
                background-color: {qcol.name()};
                color: {fg};
                font-weight: 600;
                font-size: 11px;
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, monospace;
                border: 1px solid {COLOR_BORDER};
                border-radius: 3px;
                padding: 2px 6px;
            }}
            QPushButton:hover {{
                border-color: {COLOR_BORDER_LIGHT};
            }}
        """)

    def _open_picker(self):
        from slip.ui.field_editors.color_picker import ColorPickerDialog
        dlg = ColorPickerDialog(self._color, self.window())

        pos = self.mapToGlobal(self.rect().bottomLeft())
        screen = self.screen().geometry() if hasattr(self, "screen") and self.screen() else None
        if screen and pos.y() + 290 > screen.bottom():
            pos = self.mapToGlobal(self.rect().topLeft())
            pos.setY(pos.y() - 290)
        dlg.move(pos)

        def on_dialog_color_changed(new_c):
            self._color = new_c
            self._update_appearance()
            self.colorChanged.emit(self._color)
            self.userEdited.emit()

        dlg.colorChanged.connect(on_dialog_color_changed)
        dlg.exec()


# Aliases
ColorBox = ColorPickerBox
ColorButton = ColorPickerBox
