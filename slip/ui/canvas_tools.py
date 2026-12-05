"""
SLIP Canvas Tools: the tools a selected layer offers on the canvas.

A layer class lists its tools in `CANVAS_TOOLS` (merged along its bases, parents
first, like PROPERTIES), and each tool lives in the module of the layer that
offers it: TransformLayer offers Move, the draw module adds Brush, Eraser, Line
and Fill. With no layer selected there are no tools. The tool options bar and
the canvas only talk to `CanvasToolController`; nothing names a concrete tool.

Tools that share settings (the draw tools' brush size and colors) name the same
`ToolSettings` class in `SETTINGS`; the controller keeps one instance of it,
whose `options_widget` the tool options bar shows beside the tool buttons.
"""

from PySide6.QtCore import QObject, QPointF, Qt, Signal
from PySide6.QtWidgets import QWidget

from slip.ui.context_hints import CANVAS_HINTS, show_hints


class ToolSettings(QObject):
    """Settings shared by the tools that name this class in SETTINGS."""

    changed = Signal()

    def __init__(self, controller: "CanvasToolController"):
        super().__init__(controller)
        self.controller = controller

    def options_widget(self, parent: QWidget) -> QWidget | None:
        """Widgets for the tool options bar (made once, kept by the bar)."""
        return None

    def key(self, key: int) -> bool:
        """A canvas key for these settings (e.g. X swaps colors); True when used."""
        return False


class CanvasTool:
    """One canvas tool. Mouse methods run only for tools with TAKES_INPUT."""

    NAME = ""
    LABEL = ""
    SHORTCUT = ""        # a single key, active while the canvas has focus
    ICON_SVG = ""        # Lucide-style template with {color}
    HINTS: tuple = ()    # (keys, action) pairs shown while hovering the canvas
    TAKES_INPUT = True   # False: the canvas handles the mouse (gizmo, selection), e.g. Move
    TOGGLES_BACK = False  # its shortcut pressed again returns to the previous tool (the eraser)
    SETTINGS: type[ToolSettings] | None = None

    def __init__(self, controller: "CanvasToolController"):
        self.controller = controller
        self.settings = controller.settings_for(self.SETTINGS) if self.SETTINGS else None

    def press(self, layer, scene_pos: QPointF, modifiers):
        pass

    def move(self, layer, scene_pos: QPointF, buttons, dragging: bool):
        pass

    def release(self, layer):
        pass

    def leave(self):
        pass


class CanvasToolController(QObject):
    """The selected layer's tools, the active one, and the canvas input routed to it."""

    changed = Signal()  # the offered tools or the active tool changed

    def __init__(self, canvas):
        super().__init__(canvas)
        self.canvas = canvas
        self.tool: CanvasTool | None = None
        self.previous_tool_name = ""
        self._tools_by_class: dict[type, CanvasTool] = {}
        self._settings_by_class: dict[type, ToolSettings] = {}
        self._dragging_layer = None

    def settings_for(self, settings_class: type[ToolSettings]) -> ToolSettings:
        if settings_class not in self._settings_by_class:
            self._settings_by_class[settings_class] = settings_class(self)
        return self._settings_by_class[settings_class]

    def layer(self):
        return self.canvas.gizmo.layer

    def tools(self) -> list[CanvasTool]:
        """The selected layer's tools, in its classes' order."""
        layer = self.layer()
        if layer is None:
            return []
        return [self._tool(tool_class) for tool_class in type(layer).canvas_tools()]

    def _tool(self, tool_class: type[CanvasTool]) -> CanvasTool:
        if tool_class not in self._tools_by_class:
            self._tools_by_class[tool_class] = tool_class(self)
        return self._tools_by_class[tool_class]

    def set_tool(self, name: str):
        """Activate one of the selected layer's tools by NAME."""
        tool = next((tool for tool in self.tools() if tool.NAME == name), None)
        if tool is None:
            raise ValueError(f"The selected layer offers no tool {name!r}")
        if tool is self.tool and tool.TOGGLES_BACK and self.previous_tool_name:
            return self.set_tool(self.previous_tool_name)
        if tool is not self.tool:
            self.previous_tool_name = self.tool.NAME if self.tool else ""
            self.tool = tool
            self.refresh()

    def refresh(self):
        """Selection or tool changed: keep the tool if the layer still offers it, else the layer's
        own first tool; suspend the gizmo while a tool takes the mouse; show its hints."""
        tools = self.tools()
        if self.tool not in tools:
            self.previous_tool_name = ""
            first = _own_first_tool(type(self.layer())) if self.layer() is not None else None
            self.tool = self._tool(first) if first else None
        taking_input = self.taking_input()
        self.canvas.gizmo.set_suspended(taking_input)
        self.canvas.viewport().setCursor(Qt.CrossCursor if taking_input else Qt.ArrowCursor)
        if not taking_input and self.tool is not None:
            self.tool.leave()
        if self.canvas.underMouse():
            self.show_hints()
        self.changed.emit()

    def taking_input(self) -> bool:
        """True while the active tool handles the mouse on a visible layer."""
        layer = self.layer()
        return self.tool is not None and self.tool.TAKES_INPUT and layer is not None and layer.visible

    def show_hints(self):
        show_hints(self.tool.HINTS if self.taking_input() else CANVAS_HINTS)

    # Canvas input; each returns True when the tool used the event.

    def press(self, scene_pos: QPointF, modifiers) -> bool:
        if not self.taking_input():
            return False
        self._dragging_layer = self.layer()
        self.tool.press(self._dragging_layer, scene_pos, modifiers)
        return True

    def move(self, scene_pos: QPointF, buttons) -> bool:
        layer = self._dragging_layer or (self.layer() if self.taking_input() else None)
        if layer is None:
            return False
        self.tool.move(layer, scene_pos, buttons, self._dragging_layer is not None)
        return True

    def release(self) -> bool:
        if self._dragging_layer is None:
            return False
        layer, self._dragging_layer = self._dragging_layer, None
        self.tool.release(layer)
        return True

    def leave(self):
        if self.tool is not None:
            self.tool.leave()

    def key(self, key: int) -> bool:
        """Tool shortcuts and the active tool's settings keys (only while the canvas has focus)."""
        for tool in self.tools():
            if tool.SHORTCUT and key == getattr(Qt, f"Key_{tool.SHORTCUT}"):
                self.set_tool(tool.NAME)
                return True
        return bool(self.tool and self.tool.settings and self.tool.settings.key(key))


def _own_first_tool(layer_class) -> type[CanvasTool] | None:
    """The first tool the most specific class declares itself (a draw layer starts on the brush)."""
    for base in layer_class.__mro__:
        own = base.__dict__.get("CANVAS_TOOLS", ())
        if own:
            return own[0]
    return None
