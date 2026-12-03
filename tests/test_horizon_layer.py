"""Horizon layer: detection, live leveling of the layers below, auto crop, and the guide."""

import math

import numpy as np
import pytest
from PySide6.QtGui import QImage, QPainter, QPen, QColor

from helpers import RED, image_array, make_solid_image
from slip.core.layer_tree import LayerTree, OutputTexture
from slip.core.render_spec import RenderSpec
from slip.core.renderer import SlipRenderer
from slip.layers import discover_layer_types
from slip.layers.horizon_layer import HorizonLayer, detect_horizon_angle, inscribed_size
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


def make_seascape(tilt_deg: float, width: int = 400, height: int = 300) -> QImage:
    """Bright sky over darker sea split by a straight horizon descending to the right by
    `tilt_deg`, with a cluttered foreground: dark rocks and bright surf whose strong,
    jagged edges outweigh the horizon in total edge energy."""
    rows, columns = np.mgrid[0:height, 0:width]
    horizon_row = height * 0.45 + (columns - width / 2.0) * math.tan(math.radians(tilt_deg))
    luminance = np.where(rows < horizon_row, 200.0, 120.0)
    rng = np.random.default_rng(7)
    for _ in range(40):
        center_x, center_y = rng.uniform(0, width), rng.uniform(height * 0.65, height)
        radius_x, radius_y = rng.uniform(8, 40), rng.uniform(5, 25)
        blob = ((columns - center_x) / radius_x) ** 2 + ((rows - center_y) / radius_y) ** 2 < 1.0
        luminance[blob] = rng.choice([20.0, 250.0])
    gray = np.clip(luminance, 0, 255).astype(np.uint8)
    pixels = np.dstack([gray, gray, gray, np.full_like(gray, 255)]).copy()
    return QImage(pixels.data, width, height, width * 4, QImage.Format_ARGB32).copy()


@pytest.mark.parametrize("angle", [0.0, 8.0, -12.0])
def test_detect_horizon_angle(angle):
    detected, confidence = detect_horizon_angle(make_line_image(angle))
    assert confidence > 0.05
    assert abs(detected - angle) <= 1.0, f"expected {angle}, got {detected}"  # 128px, whole-pixel endpoints


@pytest.mark.parametrize("tilt", [-3.0, -1.0, 0.0, 2.5, 6.0])
def test_detect_finds_the_horizon_not_the_foreground(tilt):
    detected, confidence = detect_horizon_angle(make_seascape(tilt))
    assert abs(detected - tilt) <= 0.3, f"expected {tilt}, got {detected}"
    assert confidence > 0.3


def test_detect_on_blank_image_is_zero():
    img = QImage(64, 64, QImage.Format_ARGB32_Premultiplied)
    img.fill(QColor("#000000"))
    angle, confidence = detect_horizon_angle(img)
    assert angle == 0.0 and confidence == 0.0


def test_horizon_layer_is_a_registered_crop():
    from slip.layers.crop_layer import CropLayer

    assert HorizonLayer in discover_layer_types()
    assert issubclass(HorizonLayer, CropLayer)
    assert HorizonLayer().to_dict()["type"] == "horizon"


def test_zero_angle_changes_nothing():
    photo = ImportLayer(image=make_solid_image(32, 32, RED))
    base = RenderSpec.from_layers([photo], 32, 32)
    with_h = RenderSpec.from_layers([HorizonLayer(), photo], 32, 32)
    a = image_array(SlipRenderer.render(base, include_background=False))
    b = image_array(SlipRenderer.render(with_h, include_background=False))
    assert np.array_equal(a, b)


def test_angle_rotates_the_layers_below_live():
    photo = ImportLayer(image=make_solid_image(64, 64, RED))
    above = ImportLayer(image=make_solid_image(64, 64, RED))
    rotated = image_array(SlipRenderer.render(
        RenderSpec.from_layers([HorizonLayer(angle=30.0), photo], 64, 64), include_background=False
    ))
    assert rotated[0, 0, 3] == 0 and rotated[32, 32, 3] == 255  # empty corner, full center

    # Layers above the horizon are not rotated.
    covered = image_array(SlipRenderer.render(
        RenderSpec.from_layers([above, HorizonLayer(angle=30.0), photo], 64, 64), include_background=False
    ))
    assert covered[0, 0, 3] == 255


@pytest.mark.parametrize("width, height, angle", [(200, 100, 0.0), (200, 100, 10.0), (100, 300, -25.0)])
def test_inscribed_size_keeps_aspect_and_fits_inside(width, height, angle):
    inner_w, inner_h = inscribed_size(width, height, angle)
    assert inner_w / inner_h == pytest.approx(width / height)
    rad = math.radians(angle)
    c, s = abs(math.cos(rad)), abs(math.sin(rad))
    # The inner rect's corners, expressed in the rotated image frame, stay inside it.
    assert inner_w * c + inner_h * s <= width + 1e-6
    assert inner_w * s + inner_h * c <= height + 1e-6
    if angle == 0.0:
        assert (inner_w, inner_h) == (width, height)


def test_export_crops_away_the_empty_corners():
    photo = ImportLayer(image=make_solid_image(64, 48, RED))
    horizon = HorizonLayer(angle=12.0)
    out = OutputTexture(name="Leveled", width=64, height=48, layers=[horizon, photo])
    assert out.get_visible_crop() is horizon
    out_w, out_h = out.get_effective_dimensions()
    assert out_w < 64 and out_h < 48

    spec = RenderSpec.from_layers([horizon, photo], 64, 48)
    rendered = SlipRenderer.render_final(spec, include_background=False, apply_output_crop=True)
    assert (rendered.width(), rendered.height()) == (out_w, out_h)
    assert image_array(rendered)[:, :, 3].min() == 255  # no transparent pixels left

    horizon.auto_crop = False
    assert out.get_effective_dimensions() == (64, 48)


def test_detect_sets_the_leveling_rotation():
    layer = HorizonLayer()
    tilted = make_line_image(10.0)
    summary = layer.detect(tilted)
    assert abs(layer.angle + 10.0) <= 1.0  # rotate back by the detected tilt
    assert f"rotation set to {layer.angle:.2f} deg" in summary

    leveled = image_array(SlipRenderer.render(
        RenderSpec.from_layers([layer, ImportLayer(image=tilted)], 128, 128), include_background=False
    ))
    rows = np.nonzero(leveled[:, 20:108, 1].max(axis=1) > 128)[0]
    assert rows.max() - rows.min() <= 8  # the line is now (nearly) level


def test_yaml_round_trip_keeps_only_horizon_keys(qapp):
    tree = LayerTree(64, 48)
    horizon = HorizonLayer(angle=-3.5)
    horizon.guide_y = 6.0
    tree.add_layer(horizon)
    yaml_text = tree.to_yaml()
    assert "width: 0" not in yaml_text and "angle: -3.5" in yaml_text
    assert tree.validate_yaml(yaml_text) == []


class _FakeCanvas:
    def __init__(self, tree, width=64, height=48):
        from PySide6.QtCore import QRectF

        self.layer_tree = tree
        self.canvas_width, self.canvas_height = width, height
        self._doc_rect = QRectF(-width / 2, -height / 2, width, height)

    def transform(self):
        from PySide6.QtGui import QTransform

        return QTransform()

    def window(self):
        return None


def _mouse(event_type, y):
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtWidgets import QGraphicsSceneMouseEvent

    event = QGraphicsSceneMouseEvent(event_type)
    event.setPos(QPointF(0.0, y))
    event.setButton(Qt.LeftButton)
    return event


def test_guide_drags_vertically_within_the_crop_window(qapp):
    from PySide6.QtCore import QEvent, QPointF

    from slip.ui.horizon_overlay import HorizonOverlayItem

    tree = LayerTree(64, 48)
    horizon = HorizonLayer()
    tree.add_layer(horizon)
    overlay = HorizonOverlayItem(_FakeCanvas(tree))
    overlay.update_overlay()
    assert overlay.isVisible()
    assert overlay.shape().contains(QPointF(0, 3)) and not overlay.shape().contains(QPointF(0, 10))

    overlay.mousePressEvent(_mouse(QEvent.GraphicsSceneMousePress, 2.0))
    overlay.mouseMoveEvent(_mouse(QEvent.GraphicsSceneMouseMove, 12.0))
    assert horizon.guide_y == pytest.approx(10.0)
    overlay.mouseMoveEvent(_mouse(QEvent.GraphicsSceneMouseMove, 500.0))
    assert horizon.guide_y == pytest.approx(24.0)  # clamped to the window's bottom edge
    overlay.mouseReleaseEvent(_mouse(QEvent.GraphicsSceneMouseRelease, 500.0))

    horizon.guide_visible = False
    overlay.update_overlay()
    assert not overlay.isVisible()


def test_transform_gizmo_skips_horizon(qapp):
    from slip.ui.main_window import SlipMainWindow

    window = SlipMainWindow()
    try:
        window.layer_tree.add_output_texture("Out", width=32, height=32)
        horizon = HorizonLayer()
        window.canvas.gizmo.set_target_layer(horizon)
        assert window.canvas.gizmo.layer is None
    finally:
        window.undo_stack.clear()
        window.close()
        window.deleteLater()


def test_detect_button_levels_and_updates_the_inspector(qapp, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QPushButton

    from slip.ui.field_editors import DraggableDoubleSpinBox, Slider
    import slip.ui.main_window as main_window_module

    monkeypatch.setattr(main_window_module, "LAYOUT_STATE_VERSION", -1)  # ignore saved layouts
    photo_path = tmp_path / "sea.png"
    make_seascape(-2.0).save(str(photo_path))
    window = main_window_module.SlipMainWindow()
    try:
        window.layer_tree.add_layer(ImportLayer.from_file(str(photo_path)))
        horizon = window.layer_tree.add_layer(HorizonLayer())
        window.inspector.set_layer(horizon)
        detect_button = next(b for b in window.inspector.findChildren(QPushButton)
                             if b.text() == "Detect from Preview")
        detect_button.click()
        qapp.processEvents()

        assert abs(horizon.angle - 2.0) <= 0.3  # horizon rose to the right: rotate clockwise
        editors = window.inspector.findChildren(Slider) + window.inspector.findChildren(DraggableDoubleSpinBox)
        shown = [editor.value() for editor in editors]
        assert any(abs(value - horizon.angle) < 1e-6 for value in shown), shown
    finally:
        window.undo_stack.clear()
        window.close()
        window.deleteLater()
