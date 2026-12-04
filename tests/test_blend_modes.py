"""CPU blend modes QPainter lacks (Add, Subtract, Clip) and Difference: exact values.
GPU parity for every mode is in test_gpu_parity.py."""

import pytest
from PySide6.QtGui import QPainter

from helpers import image_array, make_solid_image
from slip.core.render_spec import RenderSpec
from slip.core.renderer import SlipRenderer
from slip.layers.blend import paint_blended
from slip.layers.import_layer import ImportLayer


def gray(level: int, size: int, alpha: int = 255, **attributes) -> ImportLayer:
    layer = ImportLayer(image=make_solid_image(size, size, (level, level, level, alpha)))
    for name, value in attributes.items():
        setattr(layer, name, value)
    return layer


def composite(layers, size=8):
    """Top-first layers -> (height, width, 4) uint8, no background."""
    return image_array(SlipRenderer.render(RenderSpec.from_layers(layers, size, size), include_background=False))


@pytest.mark.parametrize(
    "mode, top, bottom, expected",
    [
        ("Add", 100, 100, 200),
        ("Add", 200, 100, 255),
        ("Subtract", 50, 200, 150),
        ("Subtract", 200, 50, 0),
        ("Difference", 50, 200, 150),
        ("Difference", 200, 50, 150),
    ],
)
def test_separable_modes_on_opaque_pixels(qapp, mode, top, bottom, expected):
    pixels = composite([gray(top, 8, blend_mode=mode), gray(bottom, 8)])
    assert pixels[4, 4, :3].tolist() == [expected] * 3
    assert pixels[4, 4, 3] == 255


def test_add_over_transparent_shows_the_layer(qapp):
    pixels = composite([gray(100, 4, blend_mode="Add"), gray(100, 8, alpha=0)])
    assert pixels[4, 4].tolist() == [100, 100, 100, 255]


def test_clip_keeps_the_backdrop_only_inside_the_layer(qapp):
    pixels = composite([gray(0, 4, blend_mode="Clip"), gray(180, 8)])
    assert pixels[4, 4].tolist() == [180, 180, 180, 255]  # inside: the backdrop, not the layer's color
    assert pixels[0, 0].tolist() == [0, 0, 0, 0]  # outside the 4x4 layer: cut away


def test_clip_follows_the_layer_alpha_and_opacity(qapp):
    half_alpha = composite([gray(0, 8, alpha=128, blend_mode="Clip"), gray(200, 8)])
    assert half_alpha[4, 4, 3] == pytest.approx(128, abs=1)
    half_opacity = composite([gray(0, 4, blend_mode="Clip", opacity=0.5), gray(200, 8)])
    assert half_opacity[4, 4, 3] == 255  # inside the layer: kept
    assert half_opacity[0, 0, 3] == pytest.approx(128, abs=1)  # outside: half clipped


def test_unknown_blend_mode_raises(qapp):
    target = make_solid_image(2, 2, (0, 0, 0, 255))
    with pytest.raises(ValueError, match="Unknown blend mode"):
        paint_blended(target, "Dissolve", 1.0, lambda painter: None)
