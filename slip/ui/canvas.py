"""
SLIP Canvas: Multi-Layer Viewport with Transform Support and Document Checkerboard.
"""

from PySide6.QtCore import Qt, QRectF, QPointF, Signal
from PySide6.QtGui import QPainter, QColor, QPixmap, QBrush, QPen, QTransform
from PySide6.QtWidgets import QGraphicsView, QGraphicsScene, QGraphicsPixmapItem, QGraphicsRectItem
from slip.layers.base_layer import BaseLayer


class CanvasView(QGraphicsView):
    """Central multi-layer canvas viewport for image processing."""
    canvasSizeChanged = Signal(int, int)
    canvasBgChanged = Signal(object)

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

        self.layers = []
        self._layer_items = {}
        self._bg_rect_item = None
        self._doc_rect = None
        self.canvas_width = 0
        self.canvas_height = 0
        self.bg_color = None  # None = transparent

        self._is_panning = False
        self._pan_start = QPointF()

    def _create_checker_brush(self, tile_size: int = 8) -> QBrush:
        """Create Aseprite-style checkerboard sized proportionally."""
        tile = QPixmap(tile_size * 2, tile_size * 2)
        p = QPainter(tile)
        c1, c2 = QColor("#2A2D36"), QColor("#1E2028")
        p.fillRect(0, 0, tile_size, tile_size, c1)
        p.fillRect(tile_size, tile_size, tile_size, tile_size, c1)
        p.fillRect(tile_size, 0, tile_size, tile_size, c2)
        p.fillRect(0, tile_size, tile_size, tile_size, c2)
        p.end()
        return QBrush(tile)

    def _get_bg_brush(self) -> QBrush:
        """Get the current background brush (checkerboard or solid color)."""
        if self.bg_color is not None:
            return QBrush(self.bg_color)
        min_dim = min(self.canvas_width, self.canvas_height) if (self.canvas_width and self.canvas_height) else 32
        tile_size = 4 if min_dim <= 32 else (8 if min_dim <= 256 else 16)
        return self._create_checker_brush(tile_size)

    def set_canvas_size(self, width: int, height: int, recenter: bool = False):
        """Set the canvas document dimensions."""
        if width <= 0 or height <= 0:
            return
        self.canvas_width = width
        self.canvas_height = height
        self._doc_rect = QRectF(-width / 2.0, -height / 2.0, width, height)

        if self._bg_rect_item is None:
            self._bg_rect_item = self.scene().addRect(
                self._doc_rect,
                QPen(QColor("#363A48"), 1),
                self._get_bg_brush()
            )
            self._bg_rect_item.setZValue(-1000)
        else:
            self._bg_rect_item.setRect(self._doc_rect)
            self._bg_rect_item.setBrush(self._get_bg_brush())

        self.canvasSizeChanged.emit(width, height)
        if recenter:
            self.recenter()

    def set_canvas_bg(self, color: QColor | None):
        """Set the canvas background color (None for transparent checkerboard)."""
        self.bg_color = color
        if self._bg_rect_item is not None:
            self._bg_rect_item.setBrush(self._get_bg_brush())
        self.canvasBgChanged.emit(color)

    def add_layer(self, layer: BaseLayer):
        """Add a layer to the canvas stack and render it."""
        if not getattr(layer, "is_valid", True):
            return

        is_first_layer = len(self.layers) == 0
        self.layers.append(layer)

        # The first layer that is added determines the canvas size
        if is_first_layer:
            self.set_canvas_size(layer.width, layer.height, recenter=True)

        # Create graphics item for raster layers
        if hasattr(layer, "pixmap") and not layer.pixmap.isNull():
            item = self.scene().addPixmap(layer.pixmap)
            item.setTransformationMode(Qt.FastTransformation)
            item.setTransformOriginPoint(layer.width / 2.0, layer.height / 2.0)
            item.setZValue(len(self.layers))
            self._layer_items[layer] = item
            self.update_layer(layer)

        if is_first_layer:
            self.recenter()

    def update_layer(self, layer: BaseLayer):
        """Update graphics item transform, opacity, and visibility from layer model."""
        item = self._layer_items.get(layer)
        if not item:
            return

        w, h = layer.width, layer.height
        item.setPos(layer.x - w / 2.0, layer.y - h / 2.0)
        item.setRotation(layer.rotation)
        item.setTransform(QTransform().scale(layer.scale_x, layer.scale_y))
        item.setOpacity(layer.opacity)
        item.setVisible(layer.visible)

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
