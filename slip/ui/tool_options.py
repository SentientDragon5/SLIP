"""
SLIP Tool Options Bar: along the top of the canvas, the canvas tools, the selected
layer's (its CANVAS_TOOLS) and the active tool's settings. Empty when no
output is open; nothing here names a concrete tool.
"""

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QPushButton, QWidget

from slip.ui.canvas_tools import CanvasToolController
from slip.ui.global_colors import GlobalColorsBar
from slip.ui.icons import render_svg_pixmap
from slip.ui.theme import COLOR_BORDER, COLOR_HIGHLIGHT, COLOR_HIGHLIGHT_MUTED, COLOR_TEXT_PRIMARY, ICON_BUTTON_STYLE

_CHECKED_STYLE = ICON_BUTTON_STYLE + f"QPushButton:checked {{ background-color: {COLOR_HIGHLIGHT_MUTED}; border: 1px solid {COLOR_HIGHLIGHT}; }}"
BAR_HEIGHT = 34


class ToolOptionsBar(QWidget):
    """Tool buttons and the active tool's settings widgets for a CanvasToolController."""

    def __init__(self, controller: CanvasToolController, parent=None):
        super().__init__(parent)
        self.controller = controller
        self.setObjectName("ToolOptionsBar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(f"#ToolOptionsBar {{ border-bottom: 1px solid {COLOR_BORDER}; }}")
        self.setFixedHeight(BAR_HEIGHT)  # same height with or without tools: the canvas does not jump
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(6, 2, 6, 2)
        self._layout.setSpacing(4)
        self.tool_buttons = QButtonGroup(self)
        self.tool_buttons.setExclusive(True)
        self._options_by_settings = {}  # ToolSettings -> its options widget (made once)
        self._dividers: list[QFrame] = []
        self._layout.addStretch(1)
        self._layout.addWidget(GlobalColorsBar(self))  # always at the right end, after the stretch
        controller.changed.connect(self.sync)
        self.sync()

    def sync(self):
        """Rebuild the tool buttons for the offered tools and show the active tool's settings."""
        for button in self.tool_buttons.buttons():
            self.tool_buttons.removeButton(button)
            button.deleteLater()
        for widget in self._options_by_settings.values():
            widget.hide()
        for divider in self._dividers:
            self._layout.removeWidget(divider)
            divider.deleteLater()
        self._dividers.clear()
        index = 0
        for group_index, group in enumerate(self.controller.tool_groups()):
            if group_index:
                divider = QFrame()
                divider.setFrameShape(QFrame.VLine)
                divider.setStyleSheet(f"color: {COLOR_BORDER};")
                self._dividers.append(divider)
                self._layout.insertWidget(index, divider)
                index += 1
            for tool in group:
                index = self._add_tool_button(tool, index)
        settings = self.controller.tool.settings if self.controller.tool else None
        if settings is None:
            return
        if settings not in self._options_by_settings:
            widget = settings.options_widget(self)
            if widget is None:
                return
            widget.setContentsMargins(12, 0, 0, 0)  # gap after the tool buttons
            self._options_by_settings[settings] = widget
        widget = self._options_by_settings[settings]
        self._layout.removeWidget(widget)
        self._layout.insertWidget(index, widget)
        widget.show()

    def _add_tool_button(self, tool, index: int) -> int:
        """Insert the button for `tool` at `index`; the next free index."""
        button = QPushButton()
        button.setCheckable(True)
        button.setChecked(tool is self.controller.tool)
        button.setFixedSize(28, 28)
        button.setIcon(render_svg_pixmap(tool.ICON_SVG, COLOR_TEXT_PRIMARY, 18))
        button.setIconSize(QSize(18, 18))
        button.setToolTip(f"{tool.LABEL} ({tool.SHORTCUT})" if tool.SHORTCUT else tool.LABEL)
        button.setStyleSheet(_CHECKED_STYLE)
        button.setCursor(Qt.PointingHandCursor)
        button.setProperty("tool", tool.NAME)
        button.clicked.connect(lambda checked=False, name=tool.NAME: self.controller.set_tool(name))
        self.tool_buttons.addButton(button)
        self._layout.insertWidget(index, button)
        return index + 1
