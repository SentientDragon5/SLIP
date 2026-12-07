"""
SLIP Canvas Tools: the tools on the canvas toolbar.

The canvas hands the controller its own tools (Select, Move, Rotate, Scale, Move
Pivot in `transform_tools.py`), always offered, and the selected layer adds its
`CANVAS_TOOLS` after them (merged along its bases, parents first, like PROPERTIES);
each layer tool lives in its layer's module, e.g. the draw module's Brush, Eraser,
Line and Fill. The tool options bar and the canvas only talk to
`CanvasToolController`; nothing here names a concrete tool.

Tools that share settings (the draw tools' brush size and colors) name the same
`ToolSettings` class in `SETTINGS`; the controller keeps one instance of it,
whose `options_widget` the tool options bar shows beside the tool buttons.

A tool with MODAL set starts a transform that follows the mouse when its shortcut
is pressed with something selected: click or Enter confirms, Esc or right-click
cancels (Blender's G / R / S).
"""

from PySide6.QtCore import QObject, QPointF, Qt, Signal
from PySide6.QtGui import QGuiApplication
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
    """One canvas tool; the canvas sends it the left mouse button."""

    NAME = ""
    LABEL = ""
    SHORTCUT = ""        # a single key, active while the canvas has focus
    ICON_SVG = ""        # Lucide-style template with {color}
    HINTS: tuple = ()    # (keys, action) pairs shown while hovering the canvas
    NEEDS_LAYER = True   # works on the selected layer, which must be visible (paint tools)
    SHOWS_GIZMO = False  # the transform gizmo stays up (and takes the presses on its handles)
    CURSOR = Qt.CrossCursor
    MODAL = False        # its shortcut also starts follow_mouse() (G / R / S)
    TOGGLES_BACK = False  # its shortcut pressed again returns to the previous tool (the eraser)
    SETTINGS: type[ToolSettings] | None = None

    def __init__(self, controller: "CanvasToolController"):
        self.controller = controller
        self.settings = controller.settings_for(self.SETTINGS) if self.SETTINGS else None

    def wants_press(self, scene_pos: QPointF, modifiers) -> bool:
        """False leaves the press to the canvas items (the gizmo's handles)."""
        return True

    def press(self, layer, scene_pos: QPointF, modifiers):
        pass

    def follow_mouse(self, doc_point: QPointF):
        """For MODAL tools: a change that follows the mouse from doc_point (with follow(doc_point,
        modifiers), cancel() and label()), or None when there is nothing to change."""
        return None

    def move(self, layer, scene_pos: QPointF, buttons, dragging: bool):
        pass

    def release(self, layer):
        pass

    def leave(self):
        pass


class CanvasToolController(QObject):
    """The canvas's tools and the selected layer's, the active one, and the canvas input routed to it."""

    changed = Signal()  # the offered tools or the active tool changed

    def __init__(self, canvas, canvas_tools: tuple = ()):
        super().__init__(canvas)
        self.canvas = canvas
        self.canvas_tool_classes = tuple(canvas_tools)
        self.tool: CanvasTool | None = None
        self.previous_tool_name = ""
        self.selecting_on_canvas = False  # a canvas click picks a layer: keep the tool
        self.modal = None  # the transform following the mouse after G / R / S
        self._tools_by_class: dict[type, CanvasTool] = {}
        self._settings_by_class: dict[type, ToolSettings] = {}
        self._dragging = False
        self._layer_class = None

    def settings_for(self, settings_class: type[ToolSettings]) -> ToolSettings:
        if settings_class not in self._settings_by_class:
            self._settings_by_class[settings_class] = settings_class(self)
        return self._settings_by_class[settings_class]

    def layer(self):
        tree = self.canvas.layer_tree
        return tree.primary_layer if tree is not None and tree.active_output is not None else None

    def tools(self) -> list[CanvasTool]:
        """The canvas's tools, then the selected layer's, in its classes' order."""
        tree = self.canvas.layer_tree
        if tree is None or tree.active_output is None:
            return []
        layer = self.layer()
        layer_tools = [tool for tool in type(layer).canvas_tools() if tool not in self.canvas_tool_classes] if layer else []
        return [self._tool(tool_class) for tool_class in (*self.canvas_tool_classes, *layer_tools)]

    def _tool(self, tool_class: type[CanvasTool]) -> CanvasTool:
        if tool_class not in self._tools_by_class:
            self._tools_by_class[tool_class] = tool_class(self)
        return self._tools_by_class[tool_class]

    def set_tool(self, name: str):
        """Activate one of the offered tools by NAME."""
        tool = next((tool for tool in self.tools() if tool.NAME == name), None)
        if tool is None:
            raise ValueError(f"No canvas tool {name!r} is offered")
        if tool is self.tool and tool.TOGGLES_BACK and self.previous_tool_name:
            return self.set_tool(self.previous_tool_name)
        if tool is not self.tool:
            self.previous_tool_name = self.tool.NAME if self.tool else ""
            self.tool = tool
            self.refresh()

    def refresh(self):
        """Selection or tool changed. A newly selected layer with tools of its own starts on its first
        (a draw layer on the brush) unless a canvas click picked it; a tool no longer offered falls
        back to the first canvas tool. Shows the gizmo only for tools that keep it, and the hints."""
        self.cancel_modal()
        tools = self.tools()
        layer = self.layer()
        layer_class = type(layer) if layer is not None else None
        if layer_class is not self._layer_class:
            self._layer_class = layer_class
            own_first = _own_first_tool(layer_class) if layer_class else None
            if own_first and not self.selecting_on_canvas and own_first not in self.canvas_tool_classes:
                self.previous_tool_name, self.tool = "", self._tool(own_first)
        if self.tool not in tools:
            self.previous_tool_name = ""
            self.tool = tools[0] if tools else None
        self.canvas.gizmo.set_suspended(not (self.tool and self.tool.SHOWS_GIZMO))
        self.canvas.viewport().setCursor(self.tool.CURSOR if self.taking_input() else Qt.ArrowCursor)
        self.canvas.update_selection_overlays()
        if self.canvas.underMouse():
            self.show_hints()
        self.changed.emit()

    def taking_input(self) -> bool:
        """True while the active tool can take the mouse (a layer tool needs its layer visible)."""
        if self.tool is None:
            return False
        if not self.tool.NEEDS_LAYER:
            return True
        layer = self.layer()
        return layer is not None and layer.visible

    def show_hints(self):
        if self.modal is not None:
            show_hints(_MODAL_HINTS)
        else:
            show_hints(self.tool.HINTS if self.taking_input() else CANVAS_HINTS)

    # Canvas input; each returns True when the tool used the event.

    def press(self, scene_pos: QPointF, modifiers) -> bool:
        if not self.taking_input() or not self.tool.wants_press(scene_pos, modifiers):
            return False
        self._dragging = True
        self.tool.press(self.layer(), scene_pos, modifiers)
        return True

    def move(self, scene_pos: QPointF, buttons) -> bool:
        if self.modal is not None:
            self.modal.follow(self.canvas.scene_to_document(scene_pos), QGuiApplication.keyboardModifiers())
            self.canvas.update_selection_overlays()
            return True
        if not self._dragging and not (self.taking_input() and self.tool.NEEDS_LAYER):
            return False
        self.tool.move(self.layer(), scene_pos, buttons, self._dragging)
        return True

    def release(self) -> bool:
        if not self._dragging:
            return False
        self._dragging = False
        self.tool.release(self.layer())
        return True

    def leave(self):
        if self.tool is not None:
            self.tool.leave()

    def key(self, key: int) -> bool:
        """Tool shortcuts, the transform following the mouse, and the active tool's settings keys
        (only while the canvas has focus)."""
        if self.modal is not None and key in (Qt.Key_Return, Qt.Key_Enter):
            self.confirm_modal()
            return True
        if self.modal is not None and key == Qt.Key_Escape:
            self.cancel_modal()
            return True
        for tool in self.tools():
            if tool.SHORTCUT and key == getattr(Qt, f"Key_{tool.SHORTCUT}"):
                self.set_tool(tool.NAME)
                if tool.MODAL:
                    self.start_modal(self.canvas.cursor_scene_pos())
                return True
        return bool(self.tool and self.tool.settings and self.tool.settings.key(key))

    def button(self, button) -> bool:
        """While a transform follows the mouse, a left click confirms it and a right click cancels it."""
        if self.modal is None:
            return False
        if button == Qt.LeftButton:
            self.confirm_modal()
        else:
            self.cancel_modal()
        return True

    # The transform following the mouse (G / R / S).

    def start_modal(self, scene_pos: QPointF) -> bool:
        """The active tool's change follows the mouse from scene_pos; False with nothing to change."""
        self.cancel_modal()
        self.modal = self.tool.follow_mouse(self.canvas.scene_to_document(scene_pos)) if self.tool else None
        if self.modal is None:
            return False
        self.show_hints()
        return True

    def confirm_modal(self):
        modal, self.modal = self.modal, None
        if modal is not None:
            self.finish_transform(modal.label())
            self.show_hints()

    def cancel_modal(self):
        modal, self.modal = self.modal, None
        if modal is not None:
            modal.cancel()
            self.canvas.update_selection_overlays()
            self.show_hints()

    def finish_transform(self, label: str):
        """A transform of the selection is done: one undo step, the final render, the inspector."""
        self.canvas.update_selection_overlays()
        self.canvas.render_composite(immediate=True)
        window = self.canvas.window()
        if hasattr(window, "commit_undo"):
            window.commit_undo(label)
        if hasattr(window, "inspector"):
            window.inspector.refresh()


_MODAL_HINTS = (("LMB", "Confirm"), ("Enter", "Confirm"), ("Esc", "Cancel"), ("RMB", "Cancel"))


def _own_first_tool(layer_class) -> type[CanvasTool] | None:
    """The first tool the most specific class declares itself (a draw layer starts on the brush)."""
    for base in layer_class.__mro__:
        own = base.__dict__.get("CANVAS_TOOLS", ())
        if own:
            return own[0]
    return None
