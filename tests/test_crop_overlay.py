"""
SLIP Crop Overlay Tests: the crop acts as a step in the layer stack.

Below the crop the outside of the frame is dimmed for context; at the crop and
above (or with nothing selected) everything outside the frame is hidden.
"""

import numpy as np
import pytest
from PySide6.QtCore import QRectF
from PySide6.QtGui import QBrush, QColor, QImage, QPainter
from PySide6.QtWidgets import QStyleOptionGraphicsItem

from slip.layers.crop_layer import CropLayer
from slip.layers.import_layer import ImportLayer
from slip.ui.crop_overlay import CropOverlayItem
from slip.ui.stray_window_guard import show_standalone

DOC = 64
CROP_W = CROP_H = 32  # crop covers the left half of the document (centered vertically)
BACKGROUND = QColor(20, 21, 25)
SENTINEL = (3, 2, 1)  # BGR of the untouched target


class FakeLayerTree:
    def __init__(self, layers, selected):
        self._layers = layers
        self.selected_layers = selected

    def all_layers(self):
        return self._layers


class FakeCropLayer(CropLayer):
    """A real crop covering the left half of the document."""

    def __init__(self):
        super().__init__(width=CROP_W, height=CROP_H)
        self.x = -DOC / 4.0


class FakeCanvasView:
    def __init__(self, layers, selected):
        # Item coordinates are scene coordinates: the document is centered at origin.
        self._doc_rect = QRectF(-DOC / 2.0, -DOC / 2.0, DOC, DOC)
        self.layer_tree = FakeLayerTree(layers, selected)
        self.canvas_width = DOC
        self.canvas_height = DOC

    def backgroundBrush(self):
        return QBrush(BACKGROUND)


def render_paint(item: CropOverlayItem) -> np.ndarray:
    """Run item.paint() over a sentinel image; item (0,0) maps to the image center."""
    target = QImage(DOC, DOC, QImage.Format_ARGB32_Premultiplied)
    target.fill(QColor(*reversed(SENTINEL)))
    painter = QPainter(target)
    painter.translate(DOC / 2.0, DOC / 2.0)
    item.paint(painter, QStyleOptionGraphicsItem(), None)
    painter.end()
    return np.frombuffer(target.constBits(), dtype=np.uint8).reshape(DOC, DOC, 4).copy()


INSIDE, OUTSIDE = (32, 8), (32, 56)  # (row, column): left half is the crop, right half is outside


def overlay_with_selection(selected_position: str):
    crop = FakeCropLayer()
    raster = ImportLayer(image=QImage(8, 8, QImage.Format_ARGB32_Premultiplied))
    above = ImportLayer(image=QImage(8, 8, QImage.Format_ARGB32_Premultiplied))
    layers = [above, crop, raster]  # index 0 is the top of the stack
    selected = {"above": [above], "crop": [crop], "below": [raster], "none": []}[selected_position]
    return CropOverlayItem(FakeCanvasView(layers, selected))


def test_layer_below_the_crop_dims_the_outside_for_context(qapp):
    pixels = render_paint(overlay_with_selection("below"))
    assert tuple(pixels[INSIDE][:3]) == SENTINEL               # inside the frame untouched
    outside = pixels[OUTSIDE][:3]
    assert tuple(outside) != SENTINEL and tuple(outside) != (25, 21, 20)  # dimmed, still see-through


@pytest.mark.parametrize("selected_position", ["crop", "above", "none"])
def test_at_or_above_the_crop_only_the_frame_shows(qapp, selected_position):
    pixels = render_paint(overlay_with_selection(selected_position))
    assert tuple(pixels[INSIDE][:3]) == SENTINEL
    assert tuple(pixels[OUTSIDE][:3]) == (25, 21, 20)  # BGR of the canvas background, opaque


def test_overlay_shows_whenever_a_crop_is_visible(qapp):
    for position in ("below", "crop", "above", "none"):
        overlay = overlay_with_selection(position)
        overlay.update_overlay()
        assert overlay.isVisible(), position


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
    """With several crops, the overlay frames the selected crop, not the topmost."""
    big = make_crop("big", 516)
    small = make_crop("small", 441)
    view = FakeCanvasView([], [])
    overlay = overlay_over(view, [big, small], small)
    assert overlay.get_active_crop() is small


def test_active_crop_falls_back_to_topmost_visible():
    """A non-crop selected (e.g. a raster): frame the topmost visible crop."""
    big = make_crop("big", 516)
    small = make_crop("small", 441)
    raster = ImportLayer(image=QImage(8, 8, QImage.Format_ARGB32_Premultiplied))
    view = FakeCanvasView([], [])
    overlay = overlay_over(view, [big, small, raster], raster)
    assert overlay.get_active_crop() is big


def test_active_crop_skips_hidden_gizmo_target():
    """An invisible selected crop must not hijack the overlay; fall back to topmost."""
    big = make_crop("big", 516)
    hidden = make_crop("hidden", 100)
    hidden.visible = False
    view = FakeCanvasView([], [])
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
    show_standalone(view)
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


def test_real_canvas_keeps_the_image_inside_the_frame_while_dimming_outside(qapp):
    """Painted by the real view: the frame shows the photo, the outside is dimmed."""
    import time

    from slip.core.layer_tree import LayerTree
    from slip.ui.canvas import CanvasView
    from helpers import make_solid_image

    tree = LayerTree(200, 100)
    photo = ImportLayer(image=make_solid_image(200, 100, (200, 200, 200, 255)), name="photo")
    tree.add_layer(photo)
    tree.add_layer(CropLayer(name="Crop", width=60, height=60))
    view = CanvasView(layer_tree=tree)
    view.resize(400, 300)
    view.bind_layer_tree(tree)
    tree.set_selection([photo])
    show_standalone(view)
    try:
        deadline = time.time() + 2.0
        while getattr(view, "_last_composite_img", None) is None and time.time() < deadline:
            qapp.processEvents()
            time.sleep(0.01)
        view.recenter()
        frame = view.viewport().grab().toImage()
        inside = view.mapFromScene(-15, 15)  # off the gizmo pivot
        outside = view.mapFromScene(80, 0)
        assert frame.pixelColor(inside).lightness() > 180  # the photo, untouched
        assert frame.pixelColor(outside).lightness() < 150  # dimmed context
    finally:
        view._shutdown_render_thread()
        view.close()
