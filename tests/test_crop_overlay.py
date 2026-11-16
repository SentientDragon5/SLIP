"""
SLIP Crop Overlay Tests: exposed-rect clipping and grayscale cache behavior.

The overlay used to re-rasterize the full-resolution document on every repaint
(pan lag on large documents) and rebuilt its grayscale copy per frame.
"""

import numpy as np
import pytest
from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QStyleOptionGraphicsItem

from slip.ui.crop_overlay import CropOverlayItem

DOC = 64
CROP_W = CROP_H = 32  # crop covers the left half of the document


class FakeLayerTree:
    def __init__(self, layers, selected):
        self._layers = layers
        self.selected_layers = selected

    def all_layers(self):
        return self._layers


class FakeCropLayer:
    LAYER_TYPE = "Crop"
    visible = True
    x = -DOC / 4.0  # left half
    y = 0.0
    width = CROP_W
    height = CROP_H
    scale_x = 1.0
    scale_y = 1.0
    rotation = 0.0
    dim_opacity = 0.4

    def get_crop_rect(self, source_w: int, source_h: int) -> tuple[float, float, float, float]:
        # Mirror of CropLayer.get_crop_rect(): centered doc-space framing.
        cw = max(1.0, self.width * self.scale_x)
        ch = max(1.0, self.height * self.scale_y)
        cx = source_w / 2.0 + self.x
        cy = source_h / 2.0 + self.y
        return (cx - cw / 2.0, cy - ch / 2.0, cw, ch)


class FakeCanvasView:
    def __init__(self, composite):
        # Item coordinates are scene coordinates: the document is centered at origin.
        self._doc_rect = QRectF(-DOC / 2.0, -DOC / 2.0, DOC, DOC)
        self.layer_tree = FakeLayerTree([FakeCropLayer()], [FakeCropLayer()])
        self.canvas_width = DOC
        self.canvas_height = DOC
        self._last_composite_img = composite


def make_gradient_composite() -> QImage:
    """Opaque doc-sized composite: every pixel unique red/blue gradient."""
    img = QImage(DOC, DOC, QImage.Format_ARGB32_Premultiplied)
    arr = np.frombuffer(img.bits(), dtype=np.uint8).reshape(DOC, DOC, 4)
    arr[:, :, 0] = np.arange(DOC, dtype=np.uint8)[None, :]  # B = x
    arr[:, :, 1] = 0                                        # G = 0
    arr[:, :, 2] = np.arange(DOC, dtype=np.uint8)[:, None]  # R = y
    arr[:, :, 3] = 255
    return img


def render_paint(item: CropOverlayItem, exposed: QRectF) -> QImage:
    """Run item.paint() clipped to `exposed` into a fresh image.

    `exposed` is in item coordinates; the painter is offset so item coords map
    onto image pixels (item (0,0) -> pixel center offset by DOC/2).
    """
    target = QImage(DOC, DOC, QImage.Format_ARGB32_Premultiplied)
    target.fill(QColor(1, 2, 3))  # sentinel: anything unpainted keeps this
    painter = QPainter(target)
    painter.translate(DOC / 2.0, DOC / 2.0)
    option = QStyleOptionGraphicsItem()
    option.exposedRect = exposed
    item.paint(painter, option, None)
    painter.end()
    arr = np.frombuffer(target.constBits(), dtype=np.uint8).reshape(DOC, DOC, 4)
    return target, arr


@pytest.fixture
def overlay(qapp):
    view = FakeCanvasView(make_gradient_composite())
    return CropOverlayItem(view)


def test_gray_cache_reuses_same_composite_object(overlay):
    source = overlay.canvas_view._last_composite_img
    first = overlay._get_grayscale_bleed_image(source, darken_factor=0.6)
    second = overlay._get_grayscale_bleed_image(source, darken_factor=0.6)
    assert first is second  # no 98 MB rebuild between repaints of the same frame


def test_gray_cache_invalidates_on_new_composite(overlay):
    first = overlay._get_grayscale_bleed_image(overlay.canvas_view._last_composite_img)
    overlay.canvas_view._last_composite_img = make_gradient_composite()  # next frame
    second = overlay._get_grayscale_bleed_image(overlay.canvas_view._last_composite_img)
    assert first is not second


def test_gray_pixels_are_darkened_luminance(overlay):
    gray = overlay._get_grayscale_bleed_image(overlay.canvas_view._last_composite_img)
    arr = np.frombuffer(gray.constBits(), dtype=np.uint8).reshape(DOC, DOC, 4)
    src = np.frombuffer(overlay.canvas_view._last_composite_img.constBits(), dtype=np.uint8).reshape(DOC, DOC, 4)
    expected = (0.299 * src[5, 10, 2].astype(np.float32) * 0.6).round()  # darken_factor 0.6
    assert arr[5, 10, 0] == expected
    assert arr[5, 10, 3] == 255  # alpha preserved


def test_paint_clips_to_exposed_rect(overlay):
    """Only the exposed region is rasterized; the rest keeps its sentinel pixels."""
    exposed = QRectF(16, -DOC / 2.0, 16, DOC)  # right strip in item coords, outside the portal
    _, arr = render_paint(overlay, exposed)

    # Inside the exposed strip: gray bleed (darkened luminance of the composite).
    sample = arr[8, 56]  # pixel (56,8) -> item (24,-24), inside the strip
    assert sample[3] == 255 and not np.array_equal(sample[:3], [3, 2, 1])
    # Outside the exposed rect: sentinel untouched -> clipping worked.
    assert np.array_equal(arr[8, 8][:3], [3, 2, 1])


def test_paint_renders_color_portal_inside_crop(overlay):
    """Within the exposed rect, the crop window shows the full-color composite."""
    exposed = QRectF(-DOC / 2.0, -16.0, 16, 16)  # inside the crop window
    _, arr = render_paint(overlay, exposed)

    src = np.frombuffer(overlay.canvas_view._last_composite_img.constBits(), dtype=np.uint8).reshape(DOC, DOC, 4)
    np.testing.assert_array_equal(arr[24, 8], src[24, 8])  # portal: exact composite color


# --- Active crop selection ------------------------------------------------

class FakeGizmo:
    """Gizmo stub whose bound layer drives overlay framing (as in CanvasView)."""

    def __init__(self, layer=None):
        self.layer = layer


class FakeSelectedTree:
    """Layer tree stand-in with explicit selection for multi-crop tests."""

    def __init__(self, layers, selected):
        self._layers = layers
        self.selected_layers = selected

    def all_layers(self):
        return self._layers


def make_crop(name, size):
    layer = FakeCropLayer()
    layer.name = name
    layer.width = size
    return layer


def overlay_over(view, layers, gizmo_layer):
    view.layer_tree = FakeSelectedTree(layers, [gizmo_layer])
    view.gizmo = FakeGizmo(gizmo_layer)
    return CropOverlayItem(view)


def test_active_crop_follows_gizmo_target():
    """With several crops, the overlay frames the gizmo's bound layer, not the topmost."""
    big = make_crop("big", 516)
    small = make_crop("small", 441)
    view = FakeCanvasView(make_gradient_composite())
    overlay = overlay_over(view, [big, small], small)
    assert overlay.get_active_crop() is small


def test_active_crop_falls_back_to_topmost_visible():
    """No gizmo target (e.g. a raster selected): frame the topmost visible crop."""
    big = make_crop("big", 516)
    small = make_crop("small", 441)
    raster = make_crop("raster-not-a-crop", 0)
    raster.LAYER_TYPE = "Import Layer"
    view = FakeCanvasView(make_gradient_composite())
    overlay = overlay_over(view, [big, small, raster], raster)
    assert overlay.get_active_crop() is big


def test_active_crop_skips_hidden_gizmo_target():
    """An invisible gizmo target must not hijack the overlay; fall back to topmost."""
    big = make_crop("big", 516)
    hidden = make_crop("hidden", 100)
    hidden.visible = False
    view = FakeCanvasView(make_gradient_composite())
    overlay = overlay_over(view, [big, hidden], hidden)
    assert overlay.get_active_crop() is big


# --- Overlay/gizmo geometry invariant (real CanvasView) --------------------

def test_framed_rect_matches_gizmo_rect_across_scale_changes(qapp):
    """Invariant: the portal rect the overlay frames equals the gizmo rect.

    Uses a real CanvasView and mutates scale/size through the same setters the
    gizmo and inspector use, then compares CropOverlayItem.framed_rect() against
    the gizmo's scene rect (mapFromItem on the local bounds). If these ever
    disagree, the crop border and the dashed gizmo rect visibly diverge.
    """
    from slip.core.layer_tree import LayerTree
    from slip.layers.crop_layer import CropLayer
    from slip.layers.import_layer import ImportLayer
    from slip.ui.canvas import CanvasView
    from helpers import make_solid_image

    doc_w, doc_h = 512, 384
    lt = LayerTree(doc_w, doc_h)
    raster = ImportLayer(image=make_solid_image(doc_w, doc_h, (20, 20, 20, 255)), name="photo")
    crop = CropLayer(name="Crop", width=300, height=240)
    lt.add_layer(raster)
    lt.add_layer(crop)

    view = CanvasView(layer_tree=lt)
    view.resize(640, 480)
    view.bind_layer_tree(lt)
    lt.set_selection([crop])
    view.show()
    try:
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        for scale, size in [(0.9, (300, 240)), (0.77, (300, 240)), (0.77, (1080, 1080)), (1.35, (500, 260))]:
            crop.set_scale(scale, scale)
            crop.set_size(size[0], size[1])
            crop.set_position(15.0, -7.5)
            app.processEvents()

            overlay = view.crop_overlay
            crop_layer = overlay.get_active_crop()
            assert crop_layer is crop, "gizmo-bound crop must be the overlay's framed crop"

            framed = overlay.framed_rect(crop_layer)
            gizmo_local = view.gizmo._get_local_bounds()
            gizmo_scene = view.gizmo.mapRectToScene(gizmo_local)
            assert framed.topLeft() == gizmo_scene.topLeft(), f"top-left drift at scale={scale}, size={size}"
            assert framed.size() == gizmo_scene.size(), f"size drift at scale={scale}, size={size}"
    finally:
        view._shutdown_render_thread()
        view.close()
