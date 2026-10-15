"""
SLIP Canvas: Multi-Layer Viewport with Transform Support and Document Checkerboard.
"""

from PySide6.QtCore import Qt, QRectF, QPointF, Signal
from PySide6.QtGui import QPainter, QColor, QPixmap, QImage, QBrush, QPen, QTransform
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
        self._composite_item = None
        self._bg_rect_item = None
        self._doc_rect = None
        self.canvas_width = 0
        self.canvas_height = 0
        self.bg_color = None  # None = transparent

        self._is_panning = False
        self._pan_start = QPointF()

    _CHECKER_CACHE: dict[int, QBrush] = {}

    @classmethod
    def _create_checker_brush(cls, tile_size: int = 8) -> QBrush:
        """Create and cache Aseprite-style checkerboard sized proportionally."""
        if tile_size in cls._CHECKER_CACHE:
            return cls._CHECKER_CACHE[tile_size]
        tile = QPixmap(tile_size * 2, tile_size * 2)
        p = QPainter(tile)
        c1, c2 = QColor("#2A2D36"), QColor("#1E2028")
        p.fillRect(0, 0, tile_size, tile_size, c1)
        p.fillRect(tile_size, tile_size, tile_size, tile_size, c1)
        p.fillRect(tile_size, 0, tile_size, tile_size, c2)
        p.fillRect(0, tile_size, tile_size, tile_size, c2)
        p.end()
        brush = QBrush(tile)
        cls._CHECKER_CACHE[tile_size] = brush
        return brush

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

        self.render_composite()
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
        """Add a layer to the top of canvas stack and render it."""
        if not getattr(layer, "is_valid", True):
            return

        is_first_layer = len(self.layers) == 0
        self.layers.insert(0, layer)

        # The first layer with dimensions determines the canvas size
        if hasattr(layer, "width") and hasattr(layer, "height") and layer.width > 0 and layer.height > 0:
            if self.canvas_width == 0 or self.canvas_height == 0:
                self.set_canvas_size(layer.width, layer.height, recenter=True)
            else:
                self.render_composite()
        elif self.canvas_width == 0 or self.canvas_height == 0:
            self.set_canvas_size(512, 512, recenter=True)
        else:
            self.render_composite()

        if is_first_layer and self._doc_rect is not None:
            self.recenter()

    def set_layers(self, layers: list[BaseLayer]):
        """Update layer stack ordering from external reordering (e.g. drag & drop)."""
        self.layers = list(layers)
        self.render_composite()

    def update_layer(self, layer: BaseLayer = None):
        """Re-composite the document whenever any layer properties change."""
        self.render_composite()

    def render_composite(self):
        """Re-composite all visible layers (bottom-to-top) into the central document buffer."""
        if self.canvas_width <= 0 or self.canvas_height <= 0:
            return

        comp = QImage(self.canvas_width, self.canvas_height, QImage.Format_ARGB32_Premultiplied)
        comp.fill(Qt.transparent)

        blend_modes = {
            "Normal": QPainter.CompositionMode_SourceOver,
            "Multiply": QPainter.CompositionMode_Multiply,
            "Screen": QPainter.CompositionMode_Screen,
            "Overlay": QPainter.CompositionMode_Overlay,
            "Darken": QPainter.CompositionMode_Darken,
            "Lighten": QPainter.CompositionMode_Lighten,
        }

        # Render from bottom to top (index 0 in self.layers is visually on top)
        for layer in reversed(self.layers):
            if not layer.visible:
                continue

            # Raster / Transform Layers (e.g., ImportLayer)
            if hasattr(layer, "image") and not layer.image.isNull():
                painter = QPainter(comp)
                painter.setRenderHint(QPainter.SmoothPixmapTransform)
                painter.setOpacity(layer.opacity)
                painter.setCompositionMode(blend_modes.get(layer.blend_mode, QPainter.CompositionMode_SourceOver))

                # Center in canvas + translate position
                painter.translate(
                    self.canvas_width / 2.0 + getattr(layer, "x", 0.0),
                    self.canvas_height / 2.0 + getattr(layer, "y", 0.0)
                )
                painter.rotate(getattr(layer, "rotation", 0.0))
                painter.scale(getattr(layer, "scale_x", 1.0), getattr(layer, "scale_y", 1.0))
                painter.drawImage(-layer.width / 2.0, -layer.height / 2.0, layer.image)
                painter.end()

            # Adjustment Layers (e.g., ExposureLayer)
            if hasattr(layer, "apply"):
                layer.apply(comp)

        pixmap = QPixmap.fromImage(comp)
        if self._composite_item is None:
            self._composite_item = self.scene().addPixmap(pixmap)
            self._composite_item.setTransformationMode(Qt.FastTransformation)
            self._composite_item.setZValue(0)
        else:
            self._composite_item.setPixmap(pixmap)

        self._composite_item.setPos(-self.canvas_width / 2.0, -self.canvas_height / 2.0)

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
