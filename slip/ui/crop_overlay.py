"""
SLIP Crop Overlay: Interactive Framing Window Overlay.
Renders out-of-window bleed in desaturated grayscale and slightly darkened,
with a full-color portal inside the crop window, plus framing boundary and thirds guidelines.
"""

import numpy as np
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QPainter, QColor, QPen, QBrush, QPainterPath, QImage
from PySide6.QtWidgets import QGraphicsItem


class CropOverlayItem(QGraphicsItem):
    """Framing window overlay showing grayscale/darkened bleed outside the active CropLayer."""

    def __init__(self, canvas_view, parent=None):
        super().__init__(parent)
        self.canvas_view = canvas_view
        self.setZValue(10)  # Render above composite item (0) but below Gizmo (1000)
        self.setVisible(False)
        self._cached_gray_img = None
        self._cached_gray_arr = None  # the QImage wraps this buffer; keep it alive
        self._cached_gray_key = None
        self._cached_gray_src = None  # holds the cached source alive so id() stays valid
        # Ask the view for the real exposed region in option.exposedRect so paint()
        # can limit its work to the visible viewport instead of the whole document.
        self.setFlags(self.flags() | QGraphicsItem.ItemUsesExtendedStyleOption)

    def boundingRect(self) -> QRectF:
        if not self.canvas_view._doc_rect:
            return QRectF()
        # Enclose the document rectangle exactly
        return self.canvas_view._doc_rect

    def get_active_crop(self):
        """The crop layer this overlay frames.

        Prefers the gizmo's bound layer when it is a visible crop: the gizmo is
        the single source of truth for which layer is being edited, so the
        framed window can never disagree with the gizmo rect. Falls back to the
        topmost visible crop for the out-of-bounds indicator mode.
        """
        lt = getattr(self.canvas_view, "layer_tree", None)
        if not lt:
            return None

        gizmo = getattr(self.canvas_view, "gizmo", None)
        gizmo_layer = getattr(gizmo, "layer", None)
        if gizmo_layer is not None and getattr(gizmo_layer, "LAYER_TYPE", None) == "Crop" and getattr(gizmo_layer, "visible", True):
            return gizmo_layer

        for l in lt.all_layers():
            if getattr(l, "LAYER_TYPE", None) == "Crop" and getattr(l, "visible", True):
                return l
        return None

    def is_crop_or_lower_selected(self, crop_layer) -> bool:
        """Return True if CropLayer itself or any layer below it in the stack is currently selected."""
        lt = getattr(self.canvas_view, "layer_tree", None)
        if not lt or not crop_layer:
            return False
        selected = lt.selected_layers
        if not selected:
            return False
        all_l = lt.all_layers()
        if crop_layer not in all_l:
            return False
        crop_idx = all_l.index(crop_layer)
        for sel in selected:
            if sel in all_l:
                sel_idx = all_l.index(sel)
                # In LayerTree.all_layers(), index 0 is topmost. Layers at or below crop have sel_idx >= crop_idx.
                if sel_idx >= crop_idx:
                    return True
        return False

    def update_overlay(self):
        """Update visibility and repaint overlay based on CropLayer presence and selection."""
        crop_layer = self.get_active_crop()
        has_crop = (crop_layer is not None and self.canvas_view.canvas_width > 0 and self.canvas_view.canvas_height > 0)
        should_show = has_crop and self.is_crop_or_lower_selected(crop_layer)
        if self.isVisible() != should_show:
            self.setVisible(should_show)
        if should_show:
            self.update()

    def _get_grayscale_bleed_image(self, source_img: QImage, darken_factor: float = 0.65) -> QImage:
        """Create and cache a desaturated (grayscale) and darkened version of the source composite."""
        # Key on object identity: the canvas keeps `_last_composite_img` alive and
        # unchanged between repaints, so panning must not rebuild a ~98 MB gray
        # copy. cacheKey() is unusable here — accessing bits() bumps it every time.
        # Holding `_cached_gray_src` keeps the id() valid (no address reuse).
        cache_key = (id(source_img), round(darken_factor, 2))
        if self._cached_gray_key == cache_key and self._cached_gray_img is not None:
            return self._cached_gray_img

        w, h = source_img.width(), source_img.height()
        if w <= 0 or h <= 0:
            return source_img

        ptr = source_img.bits()
        arr = np.frombuffer(ptr, np.uint8).reshape((h, w, 4))
        b = arr[:, :, 0].astype(np.float32)
        g = arr[:, :, 1].astype(np.float32)
        r = arr[:, :, 2].astype(np.float32)
        a = arr[:, :, 3]

        gray = (0.299 * r + 0.587 * g + 0.114 * b) * darken_factor
        gray_u8 = np.clip(gray, 0, 255).astype(np.uint8)
        gray_arr = np.dstack((gray_u8, gray_u8, gray_u8, a)).copy()

        # QImage does not own the numpy buffer it wraps; retain the array or the
        # image reads freed memory after the local goes out of scope.
        self._cached_gray_arr = gray_arr
        self._cached_gray_src = source_img
        self._cached_gray_img = QImage(gray_arr.data, w, h, w * 4, QImage.Format_ARGB32_Premultiplied)
        self._cached_gray_key = cache_key
        return self._cached_gray_img

    def framed_rect(self, crop_layer) -> QRectF:
        """The framed crop window in item (scene) coordinates.

        Delegates the geometry to CropLayer.get_crop_rect() — the canonical
        source of truth shared with the renderer — mapped from top-left document
        space into the scene's centered document frame. Do not duplicate this
        math elsewhere; extend get_crop_rect() if the geometry changes.
        """
        doc_w = float(self.canvas_view.canvas_width)
        doc_h = float(self.canvas_view.canvas_height)
        left, top, cw, ch = crop_layer.get_crop_rect(int(doc_w), int(doc_h))
        return QRectF(left - doc_w / 2.0, top - doc_h / 2.0, cw, ch)

    def paint(self, painter: QPainter, option, widget=None):
        crop_layer = self.get_active_crop()
        if not crop_layer or self.canvas_view.canvas_width <= 0 or self.canvas_view.canvas_height <= 0:
            return

        source_img = getattr(self.canvas_view, "_last_composite_img", None)
        if not source_img or source_img.isNull():
            return

        # Repaint only what the view actually exposed. Without this, every scroll
        # step re-rasterizes the full-resolution document (multiple 98 MB blits on
        # large images), which is the dominant pan-lag cost at fit-zoom.
        exposed = option.exposedRect & self.boundingRect() if option is not None else self.boundingRect()
        if exposed.isEmpty():
            return
        painter.setClipRect(exposed)

        crop_rect = self.framed_rect(crop_layer)
        cw, ch = crop_rect.width(), crop_rect.height()
        cx, cy = crop_rect.center().x(), crop_rect.center().y()
        doc_rect = QRectF(-self.canvas_view.canvas_width / 2.0, -self.canvas_view.canvas_height / 2.0,
                          float(self.canvas_view.canvas_width), float(self.canvas_view.canvas_height))

        darken_factor = max(0.0, min(1.0, 1.0 - getattr(crop_layer, "dim_opacity", 0.4)))
        gray_img = self._get_grayscale_bleed_image(source_img, darken_factor=darken_factor)

        # 1. Paint grayscale bleed over the entire document
        painter.save()
        painter.drawImage(doc_rect.topLeft(), gray_img)

        # 2. Paint color portal inside the crop window
        color_clip_path = QPainterPath()
        if abs(crop_layer.rotation) > 1e-4:
            painter.save()
            painter.translate(cx, cy)
            painter.rotate(crop_layer.rotation)
            local_crop = QRectF(-cw / 2.0, -ch / 2.0, cw, ch)
            color_clip_path.addRect(local_crop)
            painter.setClipPath(color_clip_path, Qt.IntersectClip)
            painter.rotate(-crop_layer.rotation)
            painter.translate(-cx, -cy)
            painter.drawImage(doc_rect.topLeft(), source_img)
            painter.restore()
        else:
            color_clip_path.addRect(crop_rect)
            painter.save()
            painter.setClipPath(color_clip_path, Qt.IntersectClip)
            painter.drawImage(doc_rect.topLeft(), source_img)
            painter.restore()

        # 3. Draw framing lines and rule-of-thirds grid around/inside the crop window
        painter.save()
        if abs(crop_layer.rotation) > 1e-4:
            painter.translate(cx, cy)
            painter.rotate(crop_layer.rotation)
            draw_rect = QRectF(-cw / 2.0, -ch / 2.0, cw, ch)
        else:
            draw_rect = crop_rect

        # 1px crisp border framing the active crop window
        border_pen = QPen(QColor(255, 255, 255, 220), 1.0)
        border_pen.setCosmetic(True)
        painter.setPen(border_pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(draw_rect)

        # Clean crop window frame

        painter.restore()
        painter.restore()
