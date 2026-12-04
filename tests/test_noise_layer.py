"""Noise layer on the CPU: determinism, seeds, tiling, gradients, colors (GPU parity in test_gpu_parity.py)."""

import numpy as np
import pytest

from slip.layers import create_layer_from_dict
from slip.layers.noise_layer import NOISE_TYPES


def noise(**settings):
    return create_layer_from_dict({"name": "N", "type": "noise", **settings})


GRID_X, GRID_Y = np.meshgrid(np.linspace(0.5, 63.5, 64), np.linspace(0.5, 47.5, 48))


def field(layer, x=GRID_X, y=GRID_Y, frame=(64.0, 48.0)):
    return layer.field(x, y, *frame)


@pytest.mark.parametrize("noise_type", NOISE_TYPES)
def test_every_type_stays_in_range_and_varies(noise_type):
    values = field(noise(noise_type=noise_type))
    assert values.min() >= 0.0 and values.max() <= 1.0
    assert values.std() > 0.05


def test_same_seed_repeats_and_another_seed_differs():
    assert np.array_equal(field(noise(seed=3)), field(noise(seed=3)))
    assert np.abs(field(noise(seed=3)) - field(noise(seed=4))).mean() > 0.05


@pytest.mark.parametrize("noise_type", ["Value", "Perlin", "Voronoi", "Voronoi Edges"])
def test_seamless_tiles_across_the_frame(noise_type):
    layer = noise(noise_type=noise_type, seamless=True, frequency=3.3, distortion=0.8)
    base = field(layer)
    assert np.allclose(base, field(layer, GRID_X + 64.0, GRID_Y))
    assert np.allclose(base, field(layer, GRID_X, GRID_Y - 48.0))


def test_without_seamless_it_does_not_tile():
    layer = noise(noise_type="Perlin")
    assert not np.allclose(field(layer), field(layer, GRID_X + 64.0, GRID_Y))


def test_invert_flips_the_value():
    assert np.allclose(field(noise(invert=True)), 1.0 - field(noise()))
    assert np.allclose(field(noise(noise_type="Radial Gradient", invert=True)), 1.0 - field(noise(noise_type="Radial Gradient")))


def test_gradients_run_from_low_to_high():
    center = (np.array([32.0]), np.array([24.0]))
    assert field(noise(noise_type="Radial Gradient"), *center)[0] == 0.0
    assert field(noise(noise_type="Diamond Gradient"), *center)[0] == 0.0
    linear = field(noise(noise_type="Linear Gradient"), np.array([0.0, 32.0, 64.0]), np.array([1.0, 1.0, 1.0]))
    assert linear.tolist() == [0.0, 0.5, 1.0]
    up, right = (np.array([32.0, 40.0]), np.array([10.0, 24.0]))
    angular = field(noise(noise_type="Angular Gradient"), up, right)
    assert angular[0] == pytest.approx(0.0, abs=1e-9) and angular[1] == pytest.approx(0.25)  # clockwise from up


def test_colors_map_low_and_high():
    layer = noise(noise_type="Linear Gradient", color_low="#FF0000", color_high="#0000FF")
    rgba = layer.generate(np.array([0.0, 64.0]), np.array([1.0, 1.0]), 64.0, 48.0, 1.0)
    assert rgba.tolist() == [[1.0, 0.0, 0.0, 1.0], [0.0, 0.0, 1.0, 1.0]]


def test_fractal_none_uses_one_octave():
    assert np.array_equal(field(noise(fractal="None", octaves=8)), field(noise(fractal="fBM", octaves=1)))


def test_unknown_type_raises():
    layer = noise()
    layer.noise_type = "Plasma"
    with pytest.raises(ValueError, match="noise_type must be one of"):
        field(layer)


def render_layer(layer, size=(40, 30)):
    from helpers import image_array
    from slip.core.render_spec import RenderSpec
    from slip.core.renderer import SlipRenderer

    return image_array(SlipRenderer.render(RenderSpec.from_layers([layer], *size), include_background=False))


def test_noise_is_clipped_to_its_frame_by_default():
    alpha = render_layer(noise(size=[10, 10]))[..., 3]
    assert (alpha[10:20, 15:25] == 255).all()
    assert alpha.sum() == 255 * 100  # nothing outside the 10x10 frame


def test_moving_the_layer_moves_the_noise():
    still = render_layer(noise(infinite=True))
    moved = render_layer(noise(infinite=True, position=[5, 3]))
    assert np.array_equal(moved[3:, 5:], still[:-3, :-5])


def test_infinite_noise_ignores_size_and_wrap():
    layer = noise(infinite=True, size=[10, 10], wrap="Repeat")
    assert layer.frame_size(40, 30) == (40.0, 30.0)
    assert (render_layer(layer)[..., 3] == 255).all()
    assert np.array_equal(render_layer(layer), render_layer(noise(infinite=True)))
