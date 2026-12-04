"""
SLIP Tool Options Bar: the canvas tools and their settings (Substance Painter style
context bar): tool buttons, brush size, and the foreground / background colors.
"""

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QLabel, QPushButton, QWidget

from slip.ui.field_editors import ColorPickerBox, DraggableSpinBox
from slip.ui.icons import get_icon
from slip.ui.paint_tools import MAX_BRUSH_SIZE, TOOLS, ToolState
from slip.ui.theme import (
    COLOR_BORDER, COLOR_HIGHLIGHT, COLOR_HIGHLIGHT_MUTED, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY, ICON_BUTTON_STYLE,
)

_CHECKED_STYLE = ICON_BUTTON_STYLE + f"QPushButton:checked {{ background-color: {COLOR_HIGHLIGHT_MUTED}; border: 1px solid {COLOR_HIGHLIGHT}; }}"


class ToolOptionsBar(QWidget):
    """Shows and edits a ToolState; sits along the top of the canvas."""

    def __init__(self, tool_state: ToolState, parent=None):
        super().__init__(parent)
        self.tool_state = tool_state
        self.setObjectName("ToolOptionsBar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(f"#ToolOptionsBar {{ border-bottom: 1px solid {COLOR_BORDER}; }}")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 2, 6, 2)
        layout.setSpacing(4)

        self.tool_buttons = QButtonGroup(self)
        self.tool_buttons.setExclusive(True)
        for name, shortcut, label in TOOLS:
            button = QPushButton()
            button.setCheckable(True)
            button.setFixedSize(28, 28)
            button.setIcon(get_icon(f"tool_{name}", COLOR_TEXT_PRIMARY, 18))
            button.setIconSize(QSize(18, 18))
            button.setToolTip(f"{label} ({shortcut})")
            button.setStyleSheet(_CHECKED_STYLE)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda checked=False, tool=name: tool_state.set_tool(tool))
            self.tool_buttons.addButton(button)
            button.setProperty("tool", name)
            layout.addWidget(button)

        layout.addSpacing(12)
        size_label = QLabel("Size")
        size_label.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 11px;")
        layout.addWidget(size_label)
        self.size_field = DraggableSpinBox()
        self.size_field.setRange(1, MAX_BRUSH_SIZE)
        self.size_field.setSuffix(" px")
        self.size_field.setFixedWidth(64)
        self.size_field.setToolTip("Brush size in layer pixels ([ and ] on the canvas)")
        self.size_field.valueChanged.connect(tool_state.set_size)
        layout.addWidget(self.size_field)

        layout.addSpacing(12)
        self.foreground_box = ColorPickerBox(tool_state.foreground)
        self.foreground_box.setToolTip("Foreground color: brush, line and fill (Alt+click on the canvas picks it)")
        self.foreground_box.setFixedWidth(84)
        self.foreground_box.colorChanged.connect(lambda color: tool_state.set_foreground(color.to_qcolor()))
        swap = QPushButton()
        swap.setFixedSize(24, 24)
        swap.setIcon(get_icon("swap", COLOR_TEXT_PRIMARY, 14))
        swap.setToolTip("Swap colors (X)")
        swap.setStyleSheet(ICON_BUTTON_STYLE)
        swap.clicked.connect(tool_state.swap_colors)
        self.background_box = ColorPickerBox(tool_state.background)
        self.background_box.setToolTip("Background color")
        self.background_box.setFixedWidth(84)
        self.background_box.colorChanged.connect(lambda color: tool_state.set_background(color.to_qcolor()))
        for widget in (self.foreground_box, swap, self.background_box):
            layout.addWidget(widget)
        layout.addStretch(1)

        tool_state.changed.connect(self.sync)
        self.sync()

    def sync(self):
        """Show the ToolState (it changes from canvas shortcuts too)."""
        state = self.tool_state
        for button in self.tool_buttons.buttons():
            button.setChecked(button.property("tool") == state.tool)
        self.size_field.blockSignals(True)
        self.size_field.setValue(state.size)
        self.size_field.blockSignals(False)
        self.foreground_box.set_color(state.foreground, emit_signal=False)
        self.background_box.set_color(state.background, emit_signal=False)
