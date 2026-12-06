"""Vibrance layer: muted colors change most, vivid colors and skin are spared (golden: test_gpu_render)."""

import numpy as np
from PySide6.QtGui import QImage

from helpers import adjusted
from slip.layers import create_layer_from_dict
from slip.layers.vibrance_layer import VibranceLayer

MUTED_BLUE, VIVID_BLUE, SKIN = (110, 130, 170), (20, 60, 230), (200, 150, 120)


def hsv_saturation(bgra: np.ndarray) -> np.ndarray:
    rgb = bgra[..., :3].astype(np.float32)
    high, low = rgb.max(axis=-1), rgb.min(axis=-1)
    return (high - low) / np.maximum(high, 1e-6)


def saturations_after(layer, colors=(MUTED_BLUE, VIVID_BLUE, SKIN)):
    """HSV saturation of each color before and after the layer."""
    image = QImage(len(colors), 1, QImage.Format_ARGB32_Premultiplied)
    pixels = np.frombuffer(image.bits(), np.uint8).reshape(1, len(colors), 4)
    pixels[0, :, 2::-1] = colors
    pixels[0, :, 3] = 255
    before = hsv_saturation(pixels[0])
    return before, hsv_saturation(adjusted(layer, image)[0])


def test_a_boost_raises_muted_colors_most_and_spares_skin():
    before, after = saturations_after(VibranceLayer(vibrance=80))
    muted_gain, vivid_gain, skin_gain = after - before
    assert muted_gain > vivid_gain >= 0 and muted_gain > skin_gain > 0


def test_a_cut_mutes_dull_colors_first():
    before, after = saturations_after(VibranceLayer(vibrance=-100))
    muted_loss, vivid_loss, _ = before - after
    assert muted_loss > vivid_loss >= 0 and after[0] < before[0] / 2


def test_zero_changes_nothing_and_opacity_scales_the_change():
    before, after = saturations_after(VibranceLayer(vibrance=0))
    assert np.array_equal(before, after)
    half = VibranceLayer(vibrance=80)
    half.opacity = 0.5
    full_gain = np.subtract(*saturations_after(VibranceLayer(vibrance=80))[::-1])[0]
    half_gain = np.subtract(*saturations_after(half)[::-1])[0]
    assert 0 < half_gain < full_gain


def test_saves_and_loads():
    layer = create_layer_from_dict({"name": "V", "type": "Vibrance", "vibrance": 35})
    assert layer.vibrance == 35.0 and create_layer_from_dict(layer.to_dict()).vibrance == 35.0
