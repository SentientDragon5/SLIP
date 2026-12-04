"""
SLIP Paint Tools: the canvas tool system for draw layers.

`ToolState` holds the active tool, brush size and the foreground / background
colors (shown by the tool options bar). `PaintController` turns canvas mouse
input into `Stroke`s on the selected draw layer; each finished stroke is one
`StrokeCommand` on the document undo stack holding the changed tiles before and
after. Tools follow Aseprite: V move, B brush, E eraser (E again returns to the
previous tool), L line, F fill; Shift+click draws a line from the last point,
Alt+click picks a color, X swaps the colors, [ and ] change the size.
"""

import math

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainterPath, QPen, QTransform, QUndoCommand
from PySide6.QtWidgets import QGraphicsItem

from slip.layers.draw_layer import DrawLayer, Stroke, flood_mask, line_points, stamp_mask
from slip.ui.context_hints import show_hints

# (name, shortcut, label)
TOOLS = (
    ("move", "V", "Move"),
    ("brush", "B", "Brush"),
    ("eraser", "E", "Eraser"),
    ("line", "L", "Line"),
    ("fill", "F", "Fill"),
)
PAINT_TOOLS = ("brush", "eraser", "line", "fill")
MAX_BRUSH_SIZE = 512

_PICK = ("Alt+LMB", "Pick color")
_SIZE = ("[ ]", "Size")
_SWAP = ("X", "Swap colors")
TOOL_HINTS = {
    "brush": (("LMB", "Paint"), ("Shift+LMB", "Line from last point"), _PICK, _SIZE, _SWAP),
    "eraser": (("LMB", "Erase"), ("Shift+LMB", "Line from last point"), _PICK, _SIZE, ("E", "Back to previous tool")),
    "line": (("LMB", "Drag a line"), _PICK, _SIZE, _SWAP),
    "fill": (("LMB", "Fill the area of one color"), _PICK, _SWAP),
}


class ToolState(QObject):
    """Active tool, brush size and colors, shared by the canvas and the tool options bar."""

    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.tool = "move"
        self.previous_tool = "move"
        self.size = 1
        self.foreground = QColor(255, 255, 255, 255)  # a new draw layer is transparent; the brush paints opaque white
        self.background = QColor(0, 0, 0, 255)

    def set_tool(self, name: str):
        if name not in {tool[0] for tool in TOOLS}:
            raise ValueError(f"Unknown tool {name!r}")
        if name == "eraser" and self.tool == "eraser":
            name = self.previous_tool  # E toggles the eraser
        if name != self.tool:
            self.previous_tool, self.tool = self.tool, name
            self.changed.emit()

    def set_size(self, size: int):
        size = max(1, min(MAX_BRUSH_SIZE, int(size)))
        if size != self.size:
            self.size = size
            self.changed.emit()

    def set_foreground(self, color: QColor):
        self.foreground = QColor(color)
        self.changed.emit()

    def set_background(self, color: QColor):
        self.background = QColor(color)
        self.changed.emit()

    def swap_colors(self):
        self.foreground, self.background = self.background, self.foreground
        self.changed.emit()


class StrokeCommand(QUndoCommand):
    """One stroke on the undo stack: the tiles it changed, before and after."""

    def __init__(self, description: str, pixels, before: dict, after: dict):
        super().__init__(description)
        self.pixels, self.before, self.after = pixels, before, after
        self._initial = True

    def undo(self):
        self.pixels.put_tiles(self.before)

    def redo(self):
        if self._initial:  # already painted
            self._initial = False
            return
        self.pixels.put_tiles(self.after)


class BrushCursorItem(QGraphicsItem):
    """Outline of the brush footprint under the mouse, drawn in the layer's pixel grid."""

    def __init__(self):
        super().__init__()
        self.setZValue(10000)
        self.setVisible(False)
        self._rect = QRectF()

    def show_at(self, layer_to_scene: QTransform, pixel: tuple[int, int], size: int):
        self.prepareGeometryChange()
        self.setTransform(layer_to_scene)
        offset = (size - 1) // 2
        self._rect = QRectF(pixel[0] - offset, pixel[1] - offset, size, size)
        self.setVisible(True)
        self.update()

    def boundingRect(self) -> QRectF:
        return self._rect.adjusted(-2, -2, 2, 2)

    def paint(self, painter, option, widget=None):
        path = QPainterPath()
        if self._rect.width() <= 2:
            path.addRect(self._rect)  # one or two pixels: the pixel square
        else:
            path.addEllipse(self._rect)
        for color, width in ((QColor(0, 0, 0, 160), 3.0), (QColor(255, 255, 255), 1.0)):
            pen = QPen(color, width)
            pen.setCosmetic(True)
            painter.setPen(pen)
            painter.drawPath(path)


class PaintController:
    """Mouse input on the canvas -> strokes on the selected draw layer."""

    def __init__(self, canvas):
        self.canvas = canvas
        self.tool_state = ToolState(canvas)
        self.cursor = BrushCursorItem()
        canvas.scene().addItem(self.cursor)
        self.stroke: Stroke | None = None
        self.stroke_layer: DrawLayer | None = None
        self.stroke_start: tuple[int, int] | None = None
        self.previous_pixel: tuple[int, int] | None = None
        self.last_point: tuple[DrawLayer, tuple[int, int]] | None = None  # for Shift+click lines
        self.tool_state.changed.connect(self.refresh)

    # ------------------------------------------------------------------
    # State
    # ------------------------------------------------------------------

    def target(self) -> DrawLayer | None:
        layer = self.canvas.gizmo.layer
        return layer if isinstance(layer, DrawLayer) and layer.visible else None

    def active(self) -> bool:
        """True while a paint tool is chosen and a visible draw layer is selected."""
        return self.tool_state.tool in PAINT_TOOLS and self.target() is not None

    def refresh(self):
        """Hide the transform gizmo while painting; show the tool's hints."""
        painting = self.active()
        self.canvas.gizmo.set_suspended(painting)
        self.canvas.viewport().setCursor(Qt.CrossCursor if painting else Qt.ArrowCursor)
        if not painting:
            self.cursor.setVisible(False)
        elif self.canvas.underMouse():
            show_hints(TOOL_HINTS[self.tool_state.tool])

    def _layer_to_scene(self, layer: DrawLayer) -> QTransform:
        tree = self.canvas.layer_tree
        return (layer.local_to_parent(tree.width, tree.height) * tree.parent_to_document(layer)
                * QTransform.fromTranslate(-tree.width / 2.0, -tree.height / 2.0))

    def _pixel_at(self, layer: DrawLayer, scene_pos: QPointF) -> tuple[int, int]:
        local = self._layer_to_scene(layer).inverted()[0].map(scene_pos)
        return math.floor(local.x()), math.floor(local.y())

    # ------------------------------------------------------------------
    # Mouse
    # ------------------------------------------------------------------

    def press(self, scene_pos: QPointF, modifiers) -> bool:
        """Start a stroke; False when painting does not apply (the canvas handles the event)."""
        layer = self.target()
        if not self.active():
            return False
        if modifiers & Qt.AltModifier:
            self._pick_color(scene_pos)
            return True
        tree = self.canvas.layer_tree
        layer.pin_frame(tree.width, tree.height)
        pixel = self._pixel_at(layer, scene_pos)
        tool = self.tool_state.tool
        self.stroke, self.stroke_layer = Stroke(layer.pixels), layer
        self.stroke_start = self.previous_pixel = pixel
        if tool == "fill":
            self._fill(layer, pixel)
            self.finish()
        elif tool == "line":
            self._paint_line(pixel, pixel)
        else:
            last = self.last_point[1] if self.last_point and self.last_point[0] is layer else None
            self._paint_line(last if (modifiers & Qt.ShiftModifier and last) else pixel, pixel)
        return True

    def move(self, scene_pos: QPointF, buttons) -> bool:
        """Continue the stroke, or update the brush cursor while hovering."""
        layer = self.stroke_layer or self.target()
        if layer is None or not (self.stroke or self.active()):
            return False
        pixel = self._pixel_at(layer, scene_pos)
        self.cursor.show_at(self._layer_to_scene(layer), pixel, self._footprint_size())
        if self.stroke is None:
            return True
        if self.tool_state.tool == "line":
            self.stroke.reset()
            self._paint_line(self.stroke_start, pixel)
        elif pixel != self.previous_pixel:
            self._paint_line(self.previous_pixel, pixel)
        self.previous_pixel = pixel
        return True

    def release(self) -> bool:
        if self.stroke is None:
            return False
        self.finish()
        return True

    def finish(self):
        """Close the stroke: one undo step with the changed tiles."""
        stroke, layer = self.stroke, self.stroke_layer
        self.stroke = self.stroke_layer = None
        self.last_point = (layer, self.previous_pixel)
        if not stroke.before:
            return
        window = self.canvas.window()
        label = {"eraser": "Erase", "line": "Line", "fill": "Fill"}.get(self.tool_state.tool, "Paint")
        command = StrokeCommand(f"{label} {layer.name}", layer.pixels, stroke.before, stroke.after())
        if hasattr(window, "undo_stack"):
            window.undo_stack.push(command)

    # ------------------------------------------------------------------
    # Tools
    # ------------------------------------------------------------------

    def _footprint_size(self) -> int:
        return 1 if self.tool_state.tool == "fill" else self.tool_state.size

    def _paint_color(self) -> QColor | None:
        return None if self.tool_state.tool == "eraser" else self.tool_state.foreground

    def _paint_line(self, start: tuple[int, int], end: tuple[int, int]):
        x0, y0, mask = stamp_mask(line_points(*start, *end), self.tool_state.size)
        self.stroke.paint(x0, y0, mask, self._paint_color())

    def _fill(self, layer: DrawLayer, pixel: tuple[int, int]):
        """Flood fill inside the layer's frame (the drawing has no edge of its own)."""
        tree = self.canvas.layer_tree
        frame_w, frame_h = (int(v) for v in layer.frame_size(tree.width, tree.height))
        if not (0 <= pixel[0] < frame_w and 0 <= pixel[1] < frame_h):
            return
        mask = flood_mask(layer.pixels.read(0, 0, frame_w, frame_h), *pixel)
        self.stroke.paint(0, 0, mask, self.tool_state.foreground)

    def _pick_color(self, scene_pos: QPointF):
        """Alt+click: the composited color under the mouse becomes the foreground."""
        image = getattr(self.canvas, "_last_composite_img", None)
        if image is None or image.isNull():
            return
        x = math.floor(scene_pos.x() + self.canvas.canvas_width / 2.0)
        y = math.floor(scene_pos.y() + self.canvas.canvas_height / 2.0)
        if 0 <= x < image.width() and 0 <= y < image.height() and image.pixelColor(x, y).alpha() > 0:
            self.tool_state.set_foreground(image.pixelColor(x, y))

    # ------------------------------------------------------------------
    # Keys (only while the canvas has focus)
    # ------------------------------------------------------------------

    def key(self, key: int) -> bool:
        shortcuts = {getattr(Qt, f"Key_{shortcut}"): name for name, shortcut, _ in TOOLS}
        if key in shortcuts:
            self.tool_state.set_tool(shortcuts[key])
        elif key == Qt.Key_X:
            self.tool_state.swap_colors()
        elif key == Qt.Key_BracketLeft:
            self.tool_state.set_size(self.tool_state.size - max(1, self.tool_state.size // 10))
        elif key == Qt.Key_BracketRight:
            self.tool_state.set_size(self.tool_state.size + max(1, self.tool_state.size // 10))
        else:
            return False
        return True
