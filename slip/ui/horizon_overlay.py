"""SLIP Horizon Overlay: the level guide of the visible Horizon layer, dragged vertically."""

import math

from PySide6.QtCore import Qt, QRectF, QLineF
from PySide6.QtGui import QColor, QPen, QPainter, QPainterPath
from PySide6.QtWidgets import QGraphicsItem

GRAB_HALF_HEIGHT_PX = 6.0  # screen pixels above/below the line that start a drag


class HorizonOverlayItem(QGraphicsItem):
    """Level guide line across the Horizon crop window. Only the thin strip around
    the line takes mouse input, so clicks elsewhere reach the canvas as before."""

    def __init__(self, canvas_view, parent=None):
        super().__init__(parent)
        self.canvas_view = canvas_view
        self.setZValue(11)  # above the crop overlay (10), below the gizmo (1000)
        self.setVisible(False)
        self.setFlag(QGraphicsItem.ItemUsesExtendedStyleOption, True)
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.SizeVerCursor)
        self._drag_offset: float | None = None  # guide y minus pointer y at press

    def boundingRect(self) -> QRectF:
        return self.canvas_view._doc_rect or QRectF()

    def get_active_horizon(self):
        tree = getattr(self.canvas_view, "layer_tree", None)
        if tree is None:
            return None
        for layer in tree.all_layers():
            if getattr(layer, "LAYER_TYPE", None) == "Horizon" and layer.visible and layer.guide_visible:
                return layer
        return None

    def update_overlay(self):
        should_show = (
            self.get_active_horizon() is not None
            and self.canvas_view.canvas_width > 0
            and self.canvas_view.canvas_height > 0
        )
        if self.isVisible() != should_show:
            self.setVisible(should_show)
        if should_show:
            self.prepareGeometryChange()  # the grab strip follows the guide
            self.update()

    # ------------------------------------------------------------------
    # Geometry (scene space: the document is centered on the origin)
    # ------------------------------------------------------------------

    def guide_line(self, horizon) -> QLineF:
        doc_w, doc_h = self.canvas_view.canvas_width, self.canvas_view.canvas_height
        window_w, _window_h = horizon.get_window_size(doc_w, doc_h)
        y = horizon.get_guide_y(doc_w, doc_h) - doc_h / 2.0
        return QLineF(-window_w / 2.0, y, window_w / 2.0, y)

    def _view_scale(self) -> float:
        transform = self.canvas_view.transform()
        return math.hypot(transform.m11(), transform.m12()) or 1.0

    def shape(self) -> QPainterPath:
        path = QPainterPath()
        horizon = self.get_active_horizon()
        if horizon is not None:
            line = self.guide_line(horizon)
            half = GRAB_HALF_HEIGHT_PX / self._view_scale()
            path.addRect(QRectF(line.x1(), line.y1() - half, line.length(), 2.0 * half))
        return path

    def paint(self, painter: QPainter, option, widget=None):
        horizon = self.get_active_horizon()
        if horizon is None:
            return
        line = self.guide_line(horizon)
        pen = QPen(QColor(horizon.guide_color), 1.5, Qt.DashLine)
        pen.setCosmetic(True)
        painter.setPen(pen)
        painter.drawLine(line)

    # ------------------------------------------------------------------
    # Dragging
    # ------------------------------------------------------------------

    def mousePressEvent(self, event):
        horizon = self.get_active_horizon()
        if event.button() != Qt.LeftButton or horizon is None:
            event.ignore()
            return
        self._drag_offset = self.guide_line(horizon).y1() - event.pos().y()
        event.accept()

    def mouseMoveEvent(self, event):
        horizon = self.get_active_horizon()
        if self._drag_offset is None or horizon is None:
            return
        doc_h = self.canvas_view.canvas_height
        _window_w, window_h = horizon.get_window_size(self.canvas_view.canvas_width, doc_h)
        offset = event.pos().y() + self._drag_offset  # scene y == offset from center
        horizon.guide_y = max(-window_h / 2.0, min(window_h / 2.0, offset))
        horizon.changed.emit()

    def mouseReleaseEvent(self, event):
        if self._drag_offset is None:
            return
        self._drag_offset = None
        horizon = self.get_active_horizon()
        main_window = self.canvas_view.window()
        if horizon is not None and hasattr(main_window, "commit_undo"):
            main_window.commit_undo(f"Move {horizon.name} guide")
        if hasattr(main_window, "inspector"):
            main_window.inspector.refresh()
