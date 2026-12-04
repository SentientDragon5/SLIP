"""Wrap modes: what a layer shows outside its frame (Clip, Repeat, Mirror) on the CPU.
GPU parity in test_gpu_parity.py."""

import numpy as np
import pytest

from helpers import image_array
from slip.core.render_spec import RenderSpec
from slip.core.renderer import SlipRenderer
from slip.layers import create_layer_from_dict
from slip.layers.import_layer import ImportLayer
from slip.layers.procedural_layer import wrap_coordinates
from PySide6.QtGui import QColor, QImage

DOC_W, DOC_H = 24, 12


def two_tone_layer(wrap) -> ImportLayer:
    """A 4x4 image, left half red and right half blue, centered on the canvas."""
    image = QImage(4, 4, QImage.Format_ARGB32_Premultiplied)
    image.fill(QColor("#FF0000"))
    for y in range(4):
        for x in (2, 3):
            image.setPixelColor(x, y, QColor("#0000FF"))
    layer = ImportLayer("Tile")
    layer.image, layer.width, layer.height = image, 4, 4
    layer.wrap = wrap
    return layer


def render(layer):
    return image_array(SlipRenderer.render(RenderSpec.from_layers([layer], DOC_W, DOC_H), include_background=False))


def red_row(pixels):
    """Which columns of the middle row are red (BGRA storage)."""
    return "".join("R" if pixel[2] > 128 else "B" if pixel[0] > 128 else "." for pixel in pixels[6])


def test_clip_shows_nothing_outside_the_frame():
    assert red_row(render(two_tone_layer("Clip"))) == "." * 10 + "RRBB" + "." * 10


# The frame spans canvas columns 10-13, so tiles start 2 columns into the image.
def test_repeat_tiles_the_frame():
    assert red_row(render(two_tone_layer("Repeat"))) == "BBRR" * 6


def test_mirror_flips_every_other_tile():
    assert red_row(render(two_tone_layer("Mirror"))) == "RRRRBBBB" * 3


def test_crop_has_no_wrap():
    from slip.layers.crop_layer import CropLayer

    assert "wrap" not in {spec.name for spec in CropLayer.property_specs()}


@pytest.mark.parametrize("mode, expected", [
    ("Repeat", [9.0, 1.0, 0.0, 5.0]),
    ("Mirror", [1.0, 9.0, 0.0, 5.0]),
    ("Clip", [-1.0, 11.0, 20.0, 5.0]),
])
def test_wrap_coordinates(mode, expected):
    x, _ = wrap_coordinates(np.array([-1.0, 11.0, 20.0, 5.0]), np.zeros(4), 10.0, 10.0, mode)
    assert x.tolist() == pytest.approx(expected)


def test_a_procedural_layer_repeats_its_frame():
    stripe = create_layer_from_dict({"name": "R", "type": "rect", "size": [4, 4], "wrap": "Repeat"})
    alpha = render(stripe)[..., 3]
    assert (alpha == 255).all()  # 4x4 rect filling its frame tiles the whole canvas
