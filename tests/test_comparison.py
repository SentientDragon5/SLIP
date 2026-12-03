"""Before/After comparison: bypass layer filtering and split/onion rendering."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QColor, QPainter
from PySide6.QtWidgets import QStyleOptionGraphicsItem

from slip.layers.base_layer import BaseLayer
from slip.layers.import_layer import ImportLayer
from slip.ui.comparison import ComparisonItem, ComparisonState, comparison_layers


def make_solid(w, h, rgba):
    img = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
    img.fill(QColor(*rgba))
    return img


def test_bypass_all_keeps_bottom_raster_only():
    base = ImportLayer(image=make_solid(8, 8, (200, 100, 50, 255)))
    top = ImportLayer(image=make_solid(8, 8, (50, 100, 200, 255)))
    adjust = BaseLayer(name="adjust")
    layers = [adjust, top, base]
    result = comparison_layers(layers, ComparisonState(bypass_all=True))
    assert result == [base]


def test_bypass_active_removes_primary():
    a = BaseLayer(name="a")
    b = BaseLayer(name="b")
    result = comparison_layers([a, b], ComparisonState(bypass_active=True), b)
    assert result == [a]


def test_split_shows_compare_on_left_full_on_right(qapp):
    full = make_solid(40, 20, (220, 20, 20, 255))   # red
    compare = make_solid(40, 20, (20, 20, 220, 255))  # blue
    item = ComparisonItem()
    item.set_images(full, compare)
    item.set_state(ComparisonState(mode="split", split_position=0.5))

    target = QImage(40, 20, QImage.Format_ARGB32_Premultiplied)
    target.fill(Qt.transparent)
    painter = QPainter(target)
    painter.translate(20, 10)
    option = QStyleOptionGraphicsItem()
    option.exposedRect = item.boundingRect()
    item.paint(painter, option, None)
    painter.end()

    left = target.pixelColor(8, 10)
    right = target.pixelColor(32, 10)
    assert left.blue() > left.red()  # comparison side
    assert right.red() > right.blue()  # full side


def test_onion_blends_compare_over_full(qapp):
    full = make_solid(20, 20, (255, 0, 0, 255))
    compare = make_solid(20, 20, (0, 0, 255, 255))
    item = ComparisonItem()
    item.set_images(full, compare)
    item.set_state(ComparisonState(mode="onion"))

    target = QImage(20, 20, QImage.Format_ARGB32_Premultiplied)
    target.fill(Qt.transparent)
    painter = QPainter(target)
    painter.translate(10, 10)
    option = QStyleOptionGraphicsItem()
    option.exposedRect = item.boundingRect()
    item.paint(painter, option, None)
    painter.end()

    px = target.pixelColor(10, 10)
    assert px.red() > 0 and px.blue() > 0  # both contribute
