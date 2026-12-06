"""Skin Tone layer: warm hue-band targeting, serialization, goldens."""

import numpy as np
import pytest
from PySide6.QtGui import QImage

from helpers import adjusted, assert_matches_golden, image_array, make_gradient_image, render
from slip.core.render_spec import RenderSpec
from slip.layers.import_layer import ImportLayer
from slip.layers.skin_tone_layer import SkinToneLayer

def make_warm_cool_image(size=32):
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    arr = np.frombuffer(img.bits(), dtype=np.uint8).reshape(size, size, 4)
    arr[:, :, :] = (120, 180, 230, 255)  # cool blue (BGRA)
    arr[:, size // 2:, :] = (90, 140, 235, 255)  # warm orange (BGRA)
    return img


def test_default_layer_is_noop():
    img = make_warm_cool_image()
    before = image_array(img)
    after = adjusted(SkinToneLayer(saturation=0.0, warmth=0.0), img)
    assert np.array_equal(before, after)


def test_warm_pixels_are_adjusted_more_than_cool():
    img = make_warm_cool_image()
    before = image_array(img)
    after = adjusted(
        SkinToneLayer(hue_center=25, hue_range=40, saturation=0.8, warmth=0.9), img
    )
    warm_delta = np.abs(after[:, 24, :3].astype(int) - before[:, 24, :3].astype(int)).max()
    cool_delta = np.abs(after[:, 8, :3].astype(int) - before[:, 8, :3].astype(int)).max()
    assert warm_delta > 0
    assert warm_delta > cool_delta


def test_serialization_roundtrip():
    layer = SkinToneLayer(hue_center=18, warmth=0.6, strength=0.7)
    data = layer.to_dict()
    assert data["hue_center"] == 18.0 and data["warmth"] == 0.6
    restored = SkinToneLayer.from_dict(data)
    assert restored.hue_center == 18.0
    assert restored.warmth == 0.6
    assert restored.strength == 0.7


@pytest.mark.parametrize("props", [
    dict(hue_center=25, hue_range=40, saturation=0.6, warmth=0.4, opacity=1.0),
    dict(hue_center=45, hue_range=30, saturation=0.9, warmth=0.7, opacity=0.6),
])
def test_skin_tone_renders(props):
    layer = SkinToneLayer(hue_center=props["hue_center"], hue_range=props["hue_range"],
                          saturation=props["saturation"], warmth=props["warmth"])
    layer.opacity = props["opacity"]
    spec = RenderSpec.from_layers([layer, ImportLayer(image=make_gradient_image(48, 40))], 48, 40)
    assert_matches_golden(render(spec))
