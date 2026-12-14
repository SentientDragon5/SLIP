"""
SLIP Polygon Tool: Edit Points, the canvas tool of a polygon layer (PolygonLayer.CANVAS_TOOLS).

Drag a vertex to move it (it snaps like a moved layer: canvas edges and center, other layers,
guides; Alt turns that off), click an edge to add a vertex there and drag it, Ctrl+click a
vertex to remove it (three stay). Each press-to-release edit is one undo step.
"""

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QGuiApplication, QPen, QPolygonF, QTransform
from PySide6.QtWidgets import QGraphicsItem

from slip.ui.canvas_tools import CanvasTool
from slip.ui.theme import COLOR_HIGHLIGHT

GRAB_RADIUS_PIXELS = 8.0  # screen pixels around a vertex or edge that a press grabs
MIN_POINTS = 3


def _distance_to_segment(point: QPointF, start: QPointF, end: QPointF) -> tuple[float, float]:
    """(distance, position along the segment from 0 to 1) of the nearest point of start-end."""
    edge = end - start
    length_squared = QPointF.dotProduct(edge, edge)
    along = 0.0 if length_squared <= 0.0 else max(0.0, min(1.0, QPointF.dotProduct(point - start, edge) / length_squared))
    return QLineF(point, start + edge * along).length(), along


class PointsOverlay(QGraphicsItem):
    """The polygon's outline and vertex handles while its tool is active."""

    def __init__(self, tool: "PolygonTool"):
        super().__init__()
        self.tool = tool
        self.setZValue(1000)
        self._vertices: list[QPointF] = []

    def sync(self):
        self.prepareGeometryChange()
        layer = self.tool.controller.layer()
        self._vertices = self.tool.vertices_in_scene(layer) if self.tool.offered(layer) else []
        self.update()

    def boundingRect(self) -> QRectF:
        return QPolygonF(self._vertices).boundingRect().adjusted(-12, -12, 12, 12) if self._vertices else QRectF()

    def paint(self, painter, option, widget=None):
        if not self._vertices:
            return
        painter.setRenderHint(painter.RenderHint.Antialiasing)
        outline = QPen(QColor(COLOR_HIGHLIGHT), 1.5)
        outline.setCosmetic(True)
        painter.setPen(outline)
        painter.setBrush(Qt.NoBrush)
        painter.drawPolygon(QPolygonF(self._vertices))
        radius = 4.0 / self.tool.controller.canvas.get_zoom_factor()
        painter.setPen(QPen(QColor(COLOR_HIGHLIGHT), 0))
        painter.setBrush(QBrush(QColor("#FFFFFF")))
        for vertex in self._vertices:
            painter.drawEllipse(vertex, radius, radius)


class PolygonTool(CanvasTool):
    NAME, LABEL, SHORTCUT = "polygon_points", "Edit Points", "P"
    HINTS = (("LMB drag", "Move vertex"), ("LMB on edge", "Add vertex"), ("Ctrl+LMB", "Remove vertex"),
             ("Alt", "No snapping"))
    CURSOR = Qt.PointingHandCursor
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round"><path d="M4 18L7 5l8 3 5-2-2 13z"/><circle cx="4" cy="18" r="1.5" fill="{color}"/><circle cx="7" cy="5" r="1.5" fill="{color}"/><circle cx="20" cy="6" r="1.5" fill="{color}"/></svg>'

    def __init__(self, controller):
        super().__init__(controller)
        self.overlay: PointsOverlay | None = None
        self._vertex_index: int | None = None  # the vertex a drag moves
        self._edited = False

    # Geometry

    def offered(self, layer) -> bool:
        return layer is not None and hasattr(layer, "points")

    def frame_to_scene(self, layer) -> QTransform:
        tree = self.controller.canvas.layer_tree
        return (layer.local_to_parent(tree.width, tree.height) * tree.parent_to_document(layer)
                * QTransform.fromTranslate(-tree.width / 2.0, -tree.height / 2.0))

    def vertices_in_scene(self, layer) -> list[QPointF]:
        tree = self.controller.canvas.layer_tree
        frame_w, frame_h = layer.frame_size(tree.width, tree.height)
        to_scene = self.frame_to_scene(layer)
        return [to_scene.map(QPointF(x * frame_w, y * frame_h)) for x, y in layer.points]

    def fraction_at(self, layer, scene_pos: QPointF) -> list[float]:
        """A scene point as a fraction of the layer frame (what vertices store)."""
        tree = self.controller.canvas.layer_tree
        frame_w, frame_h = layer.frame_size(tree.width, tree.height)
        local = self.frame_to_scene(layer).inverted()[0].map(scene_pos)
        return [round(local.x() / frame_w, 4), round(local.y() / frame_h, 4)]

    # Overlay

    def activate(self):
        canvas = self.controller.canvas
        if self.overlay is None:
            self.overlay = PointsOverlay(self)
            canvas.scene().addItem(self.overlay)
        self.overlay.setVisible(True)
        canvas.layer_tree.node_modified.connect(self.overlay.sync)
        self.controller.changed.connect(self.overlay.sync)
        self.overlay.sync()

    def deactivate(self):
        if self.overlay is None:
            return
        self.controller.canvas.layer_tree.node_modified.disconnect(self.overlay.sync)
        self.controller.changed.disconnect(self.overlay.sync)
        self.overlay.setVisible(False)

    # Input

    def press(self, layer, scene_pos: QPointF, modifiers):
        self._vertex_index, self._edited = None, False
        radius = GRAB_RADIUS_PIXELS / self.controller.canvas.get_zoom_factor()
        vertices = self.vertices_in_scene(layer)
        for index, vertex in enumerate(vertices):
            if QLineF(vertex, scene_pos).length() <= radius:
                if modifiers & Qt.ControlModifier:
                    if len(layer.points) > MIN_POINTS:
                        self._set_points(layer, [point for i, point in enumerate(layer.points) if i != index])
                else:
                    self._vertex_index = index
                return
        if modifiers & Qt.ControlModifier:
            return
        for index, vertex in enumerate(vertices):
            distance, _along = _distance_to_segment(scene_pos, vertex, vertices[(index + 1) % len(vertices)])
            if distance <= radius:
                points = [list(point) for point in layer.points]
                points.insert(index + 1, self.fraction_at(layer, scene_pos))
                self._set_points(layer, points)
                self._vertex_index = index + 1
                return

    def move(self, layer, scene_pos: QPointF, buttons, dragging: bool):
        if self._vertex_index is None or not dragging:
            return
        canvas = self.controller.canvas
        guides = []
        if not QGuiApplication.keyboardModifiers() & Qt.AltModifier:
            engine, tree, zoom = canvas.snapping_engine, canvas.layer_tree, canvas.get_zoom_factor()
            snapped_x, guide_x = engine.snap_scale_edge(scene_pos.x(), True, tree, [layer], view_scale=zoom)
            snapped_y, guide_y = engine.snap_scale_edge(scene_pos.y(), False, tree, [layer], view_scale=zoom)
            scene_pos = QPointF(snapped_x, snapped_y)
            guides = [guide for guide in (guide_x, guide_y) if guide is not None]
        canvas.snap_indicator.set_guides(guides)
        points = [list(point) for point in layer.points]
        points[self._vertex_index] = self.fraction_at(layer, scene_pos)
        self._set_points(layer, points)

    def release(self, layer):
        canvas = self.controller.canvas
        canvas.snap_indicator.clear()
        self._vertex_index = None
        if self._edited:
            self.controller.finish_transform(f"Edit Points {layer.name}")
        self._edited = False

    def _set_points(self, layer, points: list[list[float]]):
        layer.points = points
        layer.mark_override("points")
        layer.changed.emit()
        self._edited = True
