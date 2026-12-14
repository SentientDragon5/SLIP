"""
SLIP Draw tools: the canvas tools a draw layer offers (DrawLayer.CANVAS_TOOLS).

After Aseprite: B brush, E eraser (E again returns to the previous tool), L line,
F fill; Shift+click draws a line from the last point, Alt+click picks a color,
X swaps the colors, [ and ] change the size. The tools share `PaintSettings`
(brush size, foreground / background colors), whose widgets the tool options
bar shows. Each finished stroke is one `StrokeCommand` on the document undo
stack holding the changed tiles before and after.
"""

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPen, QTransform, QUndoCommand
from PySide6.QtWidgets import QGraphicsItem, QHBoxLayout, QLabel, QPushButton, QWidget

from slip.layers.draw.pixels import Stroke, flood_mask, line_points, stamp_mask
from slip.ui.canvas_tools import CanvasTool, ToolSettings
from slip.ui.field_editors import ColorPickerBox, DraggableSpinBox
from slip.ui.icons import get_icon
from slip.ui.theme import COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY, ICON_BUTTON_STYLE

MAX_BRUSH_SIZE = 512
_PICK = ("Alt+LMB", "Pick color")
_SIZE = ("[ ]", "Size")
_SWAP = ("X", "Swap colors")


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


class PaintSettings(ToolSettings):
    """Brush size and colors shared by the draw tools, and the brush cursor."""

    def __init__(self, controller):
        super().__init__(controller)
        self.size = 1
        self.foreground = QColor(255, 255, 255, 255)  # a new draw layer is transparent; paint opaque white
        self.background = QColor(0, 0, 0, 255)
        self.last_point = None  # (layer, pixel) where the last stroke ended, for Shift+click lines
        self.cursor = BrushCursorItem()
        controller.canvas.scene().addItem(self.cursor)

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

    def key(self, key: int) -> bool:
        if key == Qt.Key_X:
            self.swap_colors()
        elif key == Qt.Key_BracketLeft:
            self.set_size(self.size - max(1, self.size // 10))
        elif key == Qt.Key_BracketRight:
            self.set_size(self.size + max(1, self.size // 10))
        else:
            return False
        return True

    def options_widget(self, parent: QWidget) -> QWidget:
        return PaintOptions(self, parent)


class PaintOptions(QWidget):
    """Tool options bar widgets for PaintSettings: size, foreground, swap, background."""

    def __init__(self, settings: PaintSettings, parent=None):
        super().__init__(parent)
        self.settings = settings
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        size_label = QLabel("Size")
        size_label.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 11px;")
        layout.addWidget(size_label)
        self.size_field = DraggableSpinBox()
        self.size_field.setRange(1, MAX_BRUSH_SIZE)
        self.size_field.setSuffix(" px")
        self.size_field.setFixedWidth(64)
        self.size_field.setToolTip("Brush size in layer pixels ([ and ] on the canvas)")
        self.size_field.valueChanged.connect(settings.set_size)
        layout.addWidget(self.size_field)
        layout.addSpacing(12)
        self.foreground_box = ColorPickerBox(settings.foreground)
        self.foreground_box.setToolTip("Foreground color: brush, line and fill (Alt+click on the canvas picks it)")
        self.foreground_box.setFixedWidth(84)
        self.foreground_box.colorChanged.connect(lambda color: settings.set_foreground(color.to_qcolor()))
        swap = QPushButton()
        swap.setFixedSize(24, 24)
        swap.setIcon(get_icon("swap", COLOR_TEXT_PRIMARY, 14))
        swap.setToolTip("Swap colors (X)")
        swap.setStyleSheet(ICON_BUTTON_STYLE)
        swap.clicked.connect(settings.swap_colors)
        self.background_box = ColorPickerBox(settings.background)
        self.background_box.setToolTip("Background color")
        self.background_box.setFixedWidth(84)
        self.background_box.colorChanged.connect(lambda color: settings.set_background(color.to_qcolor()))
        for widget in (self.foreground_box, swap, self.background_box):
            layout.addWidget(widget)
        settings.changed.connect(self.sync)
        self.sync()

    def sync(self):
        """Show the settings (they change from canvas shortcuts too)."""
        self.size_field.blockSignals(True)
        self.size_field.setValue(self.settings.size)
        self.size_field.blockSignals(False)
        self.foreground_box.set_color(self.settings.foreground, emit_signal=False)
        self.background_box.set_color(self.settings.background, emit_signal=False)


class PaintTool(CanvasTool):
    """Base of the draw tools: turns canvas input into Strokes on the draw layer."""

    SETTINGS = PaintSettings
    UNDO_LABEL = "Paint"

    def __init__(self, controller):
        super().__init__(controller)
        self.stroke: Stroke | None = None
        self.stroke_start = self.previous_pixel = None

    # Geometry

    def layer_to_scene(self, layer) -> QTransform:
        tree = self.controller.canvas.layer_tree
        return (layer.local_to_parent(tree.width, tree.height) * tree.parent_to_document(layer)
                * QTransform.fromTranslate(-tree.width / 2.0, -tree.height / 2.0))

    def pixel_at(self, layer, scene_pos: QPointF) -> tuple[int, int]:
        local = self.layer_to_scene(layer).inverted()[0].map(scene_pos)
        return math.floor(local.x()), math.floor(local.y())

    def footprint_size(self) -> int:
        return self.settings.size

    def paint_color(self) -> QColor | None:
        return self.settings.foreground

    def paint_line(self, start: tuple[int, int], end: tuple[int, int]):
        x0, y0, mask = stamp_mask(line_points(*start, *end), self.settings.size)
        self.stroke.paint(x0, y0, mask, self.paint_color())

    # Input

    def press(self, layer, scene_pos: QPointF, modifiers):
        if modifiers & Qt.AltModifier:
            self.pick_color(scene_pos)
            return
        tree = self.controller.canvas.layer_tree
        layer.pin_frame(tree.width, tree.height)
        pixel = self.pixel_at(layer, scene_pos)
        self.stroke = Stroke(layer.pixels)
        self.stroke_start = self.previous_pixel = pixel
        self.begin(layer, pixel, modifiers)

    def begin(self, layer, pixel: tuple[int, int], modifiers):
        """Brush and eraser: a dab, or with Shift a line from where the last stroke ended."""
        last = self.settings.last_point
        start = last[1] if modifiers & Qt.ShiftModifier and last and last[0] is layer else pixel
        self.paint_line(start, pixel)

    def move(self, layer, scene_pos: QPointF, buttons, dragging: bool):
        pixel = self.pixel_at(layer, scene_pos)
        self.settings.cursor.show_at(self.layer_to_scene(layer), pixel, self.footprint_size())
        if self.stroke is None:
            return
        self.drag(pixel)
        self.previous_pixel = pixel

    def drag(self, pixel: tuple[int, int]):
        if pixel != self.previous_pixel:
            self.paint_line(self.previous_pixel, pixel)

    def release(self, layer):
        """Close the stroke: one undo step with the changed tiles."""
        stroke, self.stroke = self.stroke, None
        if stroke is None:
            return  # Alt+click picked a color
        self.settings.last_point = (layer, self.previous_pixel)
        if not stroke.before:
            return
        window = self.controller.canvas.window()
        command = StrokeCommand(f"{self.UNDO_LABEL} {layer.name}", layer.pixels, stroke.before, stroke.after())
        if hasattr(window, "undo_stack"):
            window.undo_stack.push(command)

    def leave(self):
        self.settings.cursor.setVisible(False)

    def pick_color(self, scene_pos: QPointF):
        """Alt+click: the composited color under the mouse becomes the foreground."""
        canvas = self.controller.canvas
        image = getattr(canvas, "_last_composite_img", None)
        if image is None or image.isNull():
            return
        x = math.floor(scene_pos.x() + canvas.canvas_width / 2.0)
        y = math.floor(scene_pos.y() + canvas.canvas_height / 2.0)
        if 0 <= x < image.width() and 0 <= y < image.height() and image.pixelColor(x, y).alpha() > 0:
            self.settings.set_foreground(image.pixelColor(x, y))


class BrushTool(PaintTool):
    NAME, LABEL, SHORTCUT = "brush", "Brush", "B"
    STARTS_ACTIVE = True
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m9.06 11.9 8.07-8.06a2.85 2.85 0 1 1 4.03 4.03l-8.06 8.08"/><path d="M7.07 14.94c-1.66 0-3 1.35-3 3.02 0 1.33-2.5 1.52-2 2.02 1.08 1.1 2.49 2.02 4 2.02 2.2 0 4-1.8 4-4.04a3.01 3.01 0 0 0-3-3.02z"/></svg>'
    HINTS = (("LMB", "Paint"), ("Shift+LMB", "Line from last point"), _PICK, _SIZE, _SWAP)


class EraserTool(PaintTool):
    NAME, LABEL, SHORTCUT = "eraser", "Eraser", "E"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m7 21-4.3-4.3c-1-1-1-2.5 0-3.4l9.6-9.6c1-1 2.5-1 3.4 0l5.6 5.6c1 1 1 2.5 0 3.4L13 21"/><path d="M22 21H7"/><path d="m5 11 9 9"/></svg>'
    HINTS = (("LMB", "Erase"), ("Shift+LMB", "Line from last point"), _PICK, _SIZE, ("E", "Back to previous tool"))
    TOGGLES_BACK = True
    UNDO_LABEL = "Erase"

    def paint_color(self) -> QColor | None:
        return None


class LineTool(PaintTool):
    NAME, LABEL, SHORTCUT = "line", "Line", "L"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"><line x1="6" y1="18" x2="18" y2="6"/><circle cx="5" cy="19" r="2"/><circle cx="19" cy="5" r="2"/></svg>'
    HINTS = (("LMB", "Drag a line"), _PICK, _SIZE, _SWAP)
    UNDO_LABEL = "Line"

    def begin(self, layer, pixel, modifiers):
        self.paint_line(pixel, pixel)

    def drag(self, pixel):
        self.stroke.reset()  # preview: only the final line stays
        self.paint_line(self.stroke_start, pixel)


class FillTool(PaintTool):
    NAME, LABEL, SHORTCUT = "fill", "Fill", "F"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m19 11-8-8-8.6 8.6a2 2 0 0 0 0 2.8l5.2 5.2c.8.8 2 .8 2.8 0L19 11Z"/><path d="m5 2 5 5"/><path d="M2 13h15"/><path d="M22 20a2 2 0 1 1-4 0c0-1.6 1.7-2.4 2-4 .3 1.6 2 2.4 2 4Z"/></svg>'
    HINTS = (("LMB", "Fill the area of one color"), _PICK, _SWAP)
    UNDO_LABEL = "Fill"

    def footprint_size(self) -> int:
        return 1

    def begin(self, layer, pixel, modifiers):
        """Flood fill inside the layer's frame (the drawing has no edge of its own)."""
        tree = self.controller.canvas.layer_tree
        frame_w, frame_h = (int(v) for v in layer.frame_size(tree.width, tree.height))
        if 0 <= pixel[0] < frame_w and 0 <= pixel[1] < frame_h:
            mask = flood_mask(layer.pixels.read(0, 0, frame_w, frame_h), *pixel)
            self.stroke.paint(0, 0, mask, self.settings.foreground)

    def drag(self, pixel):
        pass
