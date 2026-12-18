"""
SLIP global colors: Color 1 and Color 2, shared by every tool and new layer.

Color 1 paints: the draw tools' brush, line and fill, and the fill of a new text, shape, rect or
polygon layer. Color 2 outlines: the outline of new text and the border of new shapes. The tool
options bar shows both at its right end (`GlobalColorsBar`).
"""

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget

from slip.ui.field_editors import ColorPickerBox
from slip.ui.icons import get_icon
from slip.ui.theme import COLOR_TEXT_PRIMARY, ICON_BUTTON_STYLE


class GlobalColors(QObject):
    """The two app-wide colors; `changed` fires when either changes."""

    changed = Signal()

    def __init__(self):
        super().__init__()
        self.color_1 = QColor(255, 255, 255, 255)
        self.color_2 = QColor(0, 0, 0, 255)

    def set_color_1(self, color: QColor):
        self.color_1 = QColor(color)
        self.changed.emit()

    def set_color_2(self, color: QColor):
        self.color_2 = QColor(color)
        self.changed.emit()

    def swap(self):
        self.color_1, self.color_2 = self.color_2, self.color_1
        self.changed.emit()


_global_colors: GlobalColors | None = None


def global_colors() -> GlobalColors:
    """The app-wide colors (created on first use)."""
    global _global_colors
    if _global_colors is None:
        _global_colors = GlobalColors()
    return _global_colors


class GlobalColorsBar(QWidget):
    """Color 1, swap and Color 2 for the tool options bar."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.colors = global_colors()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.color_1_box = ColorPickerBox(self.colors.color_1)
        self.color_1_box.setToolTip("Color 1: brush, line, fill, and the fill of new text and shapes (Alt+click on the canvas picks it)")
        self.color_1_box.setFixedWidth(84)
        self.color_1_box.colorChanged.connect(lambda color: self.colors.set_color_1(color.to_qcolor()))
        swap = QPushButton()
        swap.setFixedSize(24, 24)
        swap.setIcon(get_icon("swap", COLOR_TEXT_PRIMARY, 14))
        swap.setToolTip("Swap Color 1 and Color 2 (X)")
        swap.setStyleSheet(ICON_BUTTON_STYLE)
        swap.clicked.connect(self.colors.swap)
        self.color_2_box = ColorPickerBox(self.colors.color_2)
        self.color_2_box.setToolTip("Color 2: outlines and borders of new text and shapes")
        self.color_2_box.setFixedWidth(84)
        self.color_2_box.colorChanged.connect(lambda color: self.colors.set_color_2(color.to_qcolor()))
        for widget in (self.color_1_box, swap, self.color_2_box):
            layout.addWidget(widget)
        self.colors.changed.connect(self.sync)

    def sync(self):
        """Show the colors (they change from canvas shortcuts too)."""
        self.color_1_box.set_color(self.colors.color_1, emit_signal=False)
        self.color_2_box.set_color(self.colors.color_2, emit_signal=False)
