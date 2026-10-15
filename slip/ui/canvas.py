"""
SLIP Canvas: Multi-Layer Viewport with Decoupled Renderer and Interactive Pan/Zoom.
"""

from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QPainter, QColor, QPixmap, QImage, QBrush, QPen
from PySide6.QtWidgets import QGraphicsView, QGraphicsScene, QGraphicsPixmapItem, QGraphicsRectItem
from slip.layers.base_layer import BaseLayer
from slip.core.renderer import SlipRenderer
from slip.core.layer_tree import LayerTree


class CanvasView(QGraphicsView):
    """Central multi-layer canvas viewport for image processing."""

    def __init__(self, parent=None, layer_tree: LayerTree | None = None):
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.scene().setSceneRect(-50000, -50000, 100000, 100000)
        self.setTransformationAnchor(QGraphicsView.AnchorViewCenter)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self.setObjectName("CentralWorkspace")
        self.setBackgroundBrush(QBrush(QColor("#141519")))
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        self.layer_tree = layer_tree
        self._composite_item = None
        self._bg_rect_item = None
        self._doc_rect = None
        self.canvas_width = 0
        self.canvas_height = 0
        self.bg_color = None  # None = transparent

        self._is_panning = False
        self._pan_start = QPointF()

        if layer_tree:
            self.bind_layer_tree(layer_tree)

    def bind_layer_tree(self, layer_tree: LayerTree):
        """Bind canvas viewport directly to backend LayerTree model."""
        self.layer_tree = layer_tree
        self.canvas_width = layer_tree.width
        self.canvas_height = layer_tree.height
        self.bg_color = layer_tree.bg_color

        layer_tree.topology_changed.connect(self._on_tree_changed)
        layer_tree.node_modified.connect(self._on_node_changed)
        layer_tree.document_resized.connect(self._on_doc_resized)
        layer_tree.document_bg_changed.connect(self._on_doc_bg_changed)

        if layer_tree.width > 0 and layer_tree.height > 0:
            self.set_canvas_size(layer_tree.width, layer_tree.height, recenter=True)
        self.render_composite()

    def _on_tree_changed(self):
        self.render_composite()

    def _on_node_changed(self, node=None):
        self.render_composite()

    def _on_doc_resized(self, w: int, h: int):
        self.set_canvas_size(w, h, recenter=False)

    def _on_doc_bg_changed(self, color: QColor | None):
        self.set_canvas_bg(color)

    def set_canvas_size(self, width: int, height: int, recenter: bool = False):
        """Set the canvas document dimensions."""
        if width <= 0 or height <= 0:
            return
        self.canvas_width = width
        self.canvas_height = height
        self._doc_rect = QRectF(-width / 2.0, -height / 2.0, width, height)

        bg_brush = SlipRenderer.get_bg_brush(width, height, self.bg_color)
        if self._bg_rect_item is None:
            self._bg_rect_item = self.scene().addRect(
                self._doc_rect,
                QPen(QColor("#363A48"), 1),
                bg_brush
            )
            self._bg_rect_item.setZValue(-1000)
        else:
            self._bg_rect_item.setRect(self._doc_rect)
            self._bg_rect_item.setBrush(bg_brush)

        self.render_composite()
        if recenter:
            self.recenter()

    def set_canvas_bg(self, color: QColor | None):
        """Set the canvas background color (None for transparent checkerboard)."""
        self.bg_color = color
        if self._bg_rect_item is not None:
            self._bg_rect_item.setBrush(SlipRenderer.get_bg_brush(self.canvas_width, self.canvas_height, color))

    def render_composite(self):
        """Re-composite all visible layers using the decoupled headless SlipRenderer."""
        if self.canvas_width <= 0 or self.canvas_height <= 0:
            return

        source_layers = self.layer_tree.root_layers if self.layer_tree else []
        comp = SlipRenderer.render(source_layers, self.canvas_width, self.canvas_height)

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
