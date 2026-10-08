"""
SLIP Canvas: Interactive Viewport with Pan, Center-Zoom, Rotation, and Scaled Checkerboard.
"""

from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QPainter, QColor, QPixmap, QImage, QBrush, QPen
from PySide6.QtWidgets import QGraphicsView, QGraphicsScene


class CanvasView(QGraphicsView):
    """Central canvas viewport for image processing."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.scene().setSceneRect(-50000, -50000, 100000, 100000)
        self.setTransformationAnchor(QGraphicsView.AnchorViewCenter)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self.setObjectName("CentralWorkspace")
        self.setBackgroundBrush(QBrush(QColor("#141519")))
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        self._is_panning = False
        self._pan_start = QPointF()
        self._doc_rect = None

    def _create_checker_brush(self, tile_size: int = 8) -> QBrush:
        """Create Aseprite-style checkerboard sized proportionally to image scale."""
        tile = QPixmap(tile_size * 2, tile_size * 2)
        p = QPainter(tile)
        c1, c2 = QColor("#2A2D36"), QColor("#1E2028")
        p.fillRect(0, 0, tile_size, tile_size, c1)
        p.fillRect(tile_size, tile_size, tile_size, tile_size, c1)
        p.fillRect(tile_size, 0, tile_size, tile_size, c2)
        p.fillRect(0, tile_size, tile_size, tile_size, c2)
        p.end()
        return QBrush(tile)

    def load_image(self, file_path: str):
        """Load image centered at (0, 0) with crisp pixel scaling and proportional checkerboard."""
        img = QImage(file_path)
        if img.isNull():
            return

        self.scene().clear()
        w, h = img.width(), img.height()
        self._doc_rect = QRectF(-w / 2.0, -h / 2.0, w, h)

        # Proportional checkerboard
        min_dim = min(w, h)
        tile_size = 4 if min_dim <= 32 else (8 if min_dim <= 256 else 16)
        checker_brush = self._create_checker_brush(tile_size)

        # Document background checkerboard with frame border
        self.scene().addRect(self._doc_rect, QPen(QColor("#363A48"), 1), checker_brush)

        # Image layer centered at (0, 0)
        pixmap_item = self.scene().addPixmap(QPixmap.fromImage(img))
        pixmap_item.setPos(-w / 2.0, -h / 2.0)
        pixmap_item.setTransformationMode(Qt.FastTransformation)

        self.recenter()

    def recenter(self):
        """Reset rotation, zoom, and frame document in the viewport center."""
        self.resetTransform()
        self.centerOn(0, 0)
        if self._doc_rect:
            self.fitInView(self._doc_rect.adjusted(-40, -40, 40, 40), Qt.KeepAspectRatio)

    def mousePressEvent(self, event):
        if event.button() == Qt.MiddleButton:
            self._is_panning = True
            self._pan_start = event.pos()
            self.setCursor(Qt.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._is_panning:
            delta = event.pos() - self._pan_start
            self._pan_start = event.pos()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - delta.y())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MiddleButton:
            self._is_panning = False
            self.setCursor(Qt.ArrowCursor)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if delta == 0:
            return

        if event.modifiers() & Qt.AltModifier:
            self.rotate(5.0 if delta > 0 else -5.0)
        else:
            factor = 1.2 if delta > 0 else 1.0 / 1.2
            self.scale(factor, factor)
