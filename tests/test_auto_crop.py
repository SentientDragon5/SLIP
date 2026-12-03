"""Content-aware crop recommendation engine."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QColor, QPainter

from slip.core.auto_crop import recommend_crop
from slip.layers.crop_layer import CropLayer


def make_image_with_content(size=100, rect=(10, 10, 30, 30)):
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    painter = QPainter(img)
    painter.fillRect(*rect, QColor("#FF0000"))
    painter.end()
    return img


def test_blank_image_recommends_full_frame():
    img = QImage(64, 48, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    rec = recommend_crop(img)
    assert (rec.left, rec.top, rec.width, rec.height) == (0, 0, 64, 48)


def test_recommendation_frames_transparent_border_content():
    img = make_image_with_content()
    rec = recommend_crop(img, coverage=0.95)
    assert rec.left <= 12 and rec.top <= 12
    assert rec.left + rec.width >= 28 and rec.top + rec.height >= 28
    assert rec.width < 100 and rec.height < 100


def test_aspect_ratio_expands_window():
    img = make_image_with_content(rect=(10, 20, 30, 60))
    free = recommend_crop(img)
    square = recommend_crop(img, aspect=1.0)
    assert abs(square.width - square.height) <= 2
    assert square.width >= free.width


def test_recommendation_stays_inside_source():
    img = make_image_with_content(size=40, rect=(2, 2, 8, 8))
    rec = recommend_crop(img, aspect=16 / 9)
    assert rec.left >= 0 and rec.top >= 0
    assert rec.left + rec.width <= img.width()
    assert rec.top + rec.height <= img.height()


def test_crop_layer_applies_recommendation():
    from types import SimpleNamespace

    img = make_image_with_content()
    layer = CropLayer(width=100, height=100)

    class FakeWidget:
        def window(self):
            return SimpleNamespace(
                canvas=SimpleNamespace(_last_composite_img=img),
                layer_tree=SimpleNamespace(width=100, height=100),
            )

    layer._apply_recommended_crop(FakeWidget())
    assert layer.width < 100 and layer.height < 100
    assert (layer.scale_x, layer.scale_y) == (1.0, 1.0)
    window = layer.get_crop_rect(100, 100)
    assert window[0] < 30 and window[1] < 30
