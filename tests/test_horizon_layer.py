"""Auto Horizon guide layer: detection, output rotation override, and overlay."""

import math

import numpy as np
import pytest
from PySide6.QtGui import QImage, QPainter, QPen, QColor

from helpers import RED, image_array, make_solid_image
from slip.core.layer_tree import LayerTree, OutputTexture
from slip.core.render_spec import RenderSpec
from slip.core.renderer import SlipRenderer
from slip.layers import discover_layer_types
from slip.layers.horizon_layer import HorizonLayer, detect_horizon_angle
from slip.layers.import_layer import ImportLayer


def make_line_image(angle_deg: float, size: int = 128) -> QImage:
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(QColor("#000000"))
    painter = QPainter(img)
    pen = QPen(QColor("#FFFFFF"), 3.0)
    painter.setPen(pen)
    half = size / 2.0
    span = size * 0.42
    rad = math.radians(angle_deg)
    dx, dy = math.cos(rad) * span, math.sin(rad) * span
    painter.drawLine(int(half - dx), int(half - dy), int(half + dx), int(half + dy))
    painter.end()
    return img


@pytest.mark.parametrize("angle", [0.0, 8.0, -12.0])
def test_detect_horizon_angle(angle):
    detected, confidence = detect_horizon_angle(make_line_image(angle))
    assert confidence > 0.05
    assert abs(detected - angle) <= 4.0, f"expected {angle}, got {detected}"


def test_detect_on_blank_image_is_zero():
    img = QImage(64, 64, QImage.Format_ARGB32_Premultiplied)
    img.fill(QColor("#000000"))
    angle, confidence = detect_horizon_angle(img)
    assert angle == 0.0 and confidence == 0.0


def test_horizon_layer_is_registered():
    assert HorizonLayer in discover_layer_types()
    assert HorizonLayer.MENU_LABEL == "&Auto Horizon Guide"


def test_horizon_is_noop_during_in_frame_render():
    photo = ImportLayer(image=make_solid_image(32, 32, RED))
    horizon = HorizonLayer(angle=15.0)
    base = RenderSpec.from_layers([photo], 32, 32)
    with_h = RenderSpec.from_layers([photo, horizon], 32, 32)
    a = image_array(SlipRenderer.render(base, include_background=False))
    b = image_array(SlipRenderer.render(with_h, include_background=False))
    assert np.array_equal(a, b)


def test_horizon_levels_final_output_like_crop():
    tree = LayerTree()
    photo = ImportLayer(image=make_solid_image(32, 32, RED))
    horizon = HorizonLayer(angle=20.0)
    out = OutputTexture(name="Leveled", width=32, height=32, layers=[photo, horizon])
    tree.output_textures.append(out)

    assert out.get_visible_horizon() is horizon
    ow, oh = out.get_effective_dimensions()
    assert ow > 32 and oh > 32

    spec = RenderSpec.from_layers([photo, horizon], 32, 32)
    rendered = SlipRenderer.render_final(spec, include_background=False, apply_output_crop=True)
    assert rendered.width() == ow and rendered.height() == oh
    assert image_array(rendered).max() > 0  # content survived the rotation


def test_disabled_output_override_keeps_dimensions():
    photo = ImportLayer(image=make_solid_image(32, 32, RED))
    horizon = HorizonLayer(angle=20.0, apply_to_output=False)
    out = OutputTexture(name="Plain", width=32, height=32, layers=[photo, horizon])
    assert out.get_visible_horizon() is None
    assert out.get_effective_dimensions() == (32, 32)


def test_detect_stores_angle_unless_manual():
    layer = HorizonLayer()
    img = make_line_image(10.0)
    assert abs(layer.detect(img) - 10.0) <= 4.0
    assert abs(layer.angle - 10.0) <= 4.0

    locked = HorizonLayer(manual=True, angle=5.0)
    locked.detect(img)
    assert locked.angle == 5.0


def test_horizon_overlay_visible_when_guide_enabled(qapp):
    from PySide6.QtWidgets import QGraphicsScene

    from slip.ui.horizon_overlay import HorizonOverlayItem

    class FakeCanvas:
        _doc_rect = None
        canvas_width = 64
        canvas_height = 64
        layer_tree = None

    tree = LayerTree()
    horizon = HorizonLayer(angle=10.0)
    tree.add_layer(horizon)
    canvas = FakeCanvas()
    canvas._doc_rect = __import__("PySide6").QtCore.QRectF(-32, -32, 64, 64)
    canvas.layer_tree = tree
    QGraphicsScene()  # keeps Qt initialized for graphics items
    overlay = HorizonOverlayItem(canvas)
    overlay.update_overlay()
    assert overlay.isVisible()
    horizon.guide_visible = False
    overlay.update_overlay()
    assert not overlay.isVisible()
