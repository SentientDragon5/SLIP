"""SLIP Horizon Overlay: draws the guide owned by a visible HorizonLayer."""

from PySide6.QtCore import Qt, QRectF, QLineF
from PySide6.QtGui import QColor, QPen, QPainter
from PySide6.QtWidgets import QGraphicsItem


class HorizonOverlayItem(QGraphicsItem):
    """Non-interactive canvas guide for the active Horizon layer."""

    def __init__(self, canvas_view, parent=None):
        super().__init__(parent)
        self.canvas_view = canvas_view
        self.setZValue(9)  # above composite (0), below crop overlay (10)
        self.setVisible(False)
        self.setFlag(QGraphicsItem.ItemUsesExtendedStyleOption, True)

    def boundingRect(self) -> QRectF:
        return self.canvas_view._doc_rect or QRectF()

    def get_active_horizon(self):
        tree = getattr(self.canvas_view, "layer_tree", None)
        if tree is None:
            return None
        for layer in tree.all_layers():
            if (
                getattr(layer, "LAYER_TYPE", None) == "Horizon"
                and getattr(layer, "visible", True)
                and getattr(layer, "guide_visible", True)
            ):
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
            self.update()

    def paint(self, painter: QPainter, option, widget=None):
        horizon = self.get_active_horizon()
        if horizon is None:
            return
        w, h = self.canvas_view.canvas_width, self.canvas_view.canvas_height
        p1, p2 = horizon.get_guide_line(w, h)
        ox, oy = -w / 2.0, -h / 2.0
        line = QLineF(p1.x() + ox, p1.y() + oy, p2.x() + ox, p2.y() + oy)

        exposed = option.exposedRect if option is not None else self.boundingRect()
        if not exposed.isEmpty():
            painter.setClipRect(exposed)

        pen = QPen(QColor(horizon.guide_color), 1.5, Qt.DashLine)
        pen.setCosmetic(True)
        painter.setPen(pen)
        painter.drawLine(line)

        pen.setStyle(Qt.SolidLine)
        painter.setPen(pen)
        mid = line.center()
        marker = 5.0
        painter.drawLine(QLineF(mid.x() - marker, mid.y(), mid.x() + marker, mid.y()))
        painter.drawLine(QLineF(mid.x(), mid.y() - marker, mid.x(), mid.y() + marker))
