"""
SLIP Crop Overlay: shows the active crop the way the layer stack applies it.

A crop is a step in the stack. Layers below it are edited in the uncropped
image, so while one of them is selected the area outside the crop frame is
dimmed for context. At the crop and above (or with nothing selected) the image
is already cropped, so everything outside the frame is hidden behind the
canvas background.

Painting is two vector fills (no image copies), so it looks the same at every
zoom level.
"""

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF, QTransform
from PySide6.QtWidgets import QGraphicsItem

from slip.layers.crop_layer import CropLayer

BORDER_MARGIN = 8.0  # scene units around the document that the overlay may paint in
CONTEXT_DIM_COLOR = QColor(10, 11, 14)  # tint for the dimmed outside; alpha from dim_opacity


class CropOverlayItem(QGraphicsItem):
    """Dims (below the crop) or hides (at and above the crop) what lies outside the frame."""

    def __init__(self, canvas_view, parent=None):
        super().__init__(parent)
        self.canvas_view = canvas_view
        self.setZValue(10)  # above the composite (0), below the gizmo (1000)
        self.setVisible(False)

    def document_rect(self) -> QRectF:
        return self.canvas_view._doc_rect or QRectF()

    def boundingRect(self) -> QRectF:
        """The document plus room for the frame's border: a crop on the document's edge puts the
        border half outside it, and anything painted past the bounding rect is clipped away."""
        document = self.document_rect()
        return document.adjusted(-BORDER_MARGIN, -BORDER_MARGIN, BORDER_MARGIN, BORDER_MARGIN) if not document.isNull() else document

    def _focus_layer(self):
        """The layer whose place in the stack decides the display: the primary selection."""
        layer_tree = self.canvas_view.layer_tree
        primary = getattr(layer_tree, "primary_layer", None)
        if primary is not None:
            return primary
        return layer_tree.selected_layers[0] if layer_tree.selected_layers else None

    def get_active_crop(self) -> CropLayer | None:
        """The selected crop when one is selected, else the topmost visible crop."""
        layer_tree = getattr(self.canvas_view, "layer_tree", None)
        if layer_tree is None:
            return None
        focus = self._focus_layer()
        if isinstance(focus, CropLayer) and focus.visible:
            return focus
        return next((l for l in layer_tree.all_layers() if isinstance(l, CropLayer) and l.visible), None)

    def shows_context(self, crop_layer: CropLayer) -> bool:
        """True while the focused layer sits below the crop (index 0 is the top)."""
        focus = self._focus_layer()
        layers = self.canvas_view.layer_tree.all_layers()
        if focus is None or focus not in layers or crop_layer not in layers:
            return False
        return layers.index(focus) > layers.index(crop_layer)

    def update_overlay(self):
        crop_layer = self.get_active_crop()
        should_show = (
            crop_layer is not None
            and self.canvas_view.canvas_width > 0
            and self.canvas_view.canvas_height > 0
        )
        if self.isVisible() != should_show:
            self.setVisible(should_show)
        if should_show:
            self.update()

    def framed_rect(self, crop_layer: CropLayer) -> QRectF:
        """The unrotated crop window in scene coordinates (document centered at 0, 0).

        Geometry comes from CropLayer.get_crop_rect(), the same source the renderer
        and gizmo use, so the frame can never drift from the exported crop."""
        doc_w = float(self.canvas_view.canvas_width)
        doc_h = float(self.canvas_view.canvas_height)
        left, top, crop_w, crop_h = crop_layer.get_crop_rect(int(doc_w), int(doc_h))
        return QRectF(left - doc_w / 2.0, top - doc_h / 2.0, crop_w, crop_h)

    def frame_polygon(self, crop_layer: CropLayer) -> QPolygonF:
        """The crop window as drawn: the framed rect turned by the crop's rotation."""
        rect = self.framed_rect(crop_layer)
        center = rect.center()
        turn = QTransform().translate(center.x(), center.y()).rotate(crop_layer.rotation)
        local = QRectF(-rect.width() / 2.0, -rect.height() / 2.0, rect.width(), rect.height())
        return turn.map(QPolygonF(local))

    def paint(self, painter: QPainter, option, widget=None):
        crop_layer = self.get_active_crop()
        if crop_layer is None or self.canvas_view.canvas_width <= 0 or self.canvas_view.canvas_height <= 0:
            return
        frame = QPainterPath()
        frame.addPolygon(self.frame_polygon(crop_layer))
        frame.closeSubpath()
        outside = QPainterPath()
        outside.addRect(self.document_rect())
        outside = outside.subtracted(frame)

        painter.save()
        if self.shows_context(crop_layer):
            dim = QColor(CONTEXT_DIM_COLOR)
            dim.setAlphaF(max(0.0, min(1.0, crop_layer.dim_opacity)))
            painter.fillPath(outside, dim)
            border = QPen(QColor(255, 255, 255, 220), 1.0)
            border.setCosmetic(True)
            painter.setPen(border)
            painter.drawPath(frame)
        else:
            painter.fillPath(outside, self.canvas_view.backgroundBrush())
        painter.restore()
