"""Noise layer from rendered pixels: range, seeds, tiling, gradients, colors (goldens in test_gpu_render.py)."""

import numpy as np
import pytest

from helpers import render, rendered
from slip.layers import create_layer_from_dict
from slip.layers.noise_layer import NOISE_TYPES


def noise(**settings):
    return create_layer_from_dict({"name": "N", "type": "noise", **settings})


def field(layer, width=64, height=48):
    """The noise value (0..1) at every pixel: black low, white high."""
    return rendered(layer, width, height)[..., 0]


@pytest.mark.parametrize("noise_type", NOISE_TYPES)
def test_every_type_stays_in_range_and_varies(noise_type):
    values = field(noise(noise_type=noise_type))
    assert values.min() >= 0.0 and values.max() <= 1.0
    assert values.std() > 0.05


def test_same_seed_repeats_and_another_seed_differs():
    assert np.array_equal(field(noise(seed=3)), field(noise(seed=3)))
    assert np.abs(field(noise(seed=3)) - field(noise(seed=4))).mean() > 0.05


def seam_jump(layer):
    """How much the value jumps where a 32 px wide frame repeats, against the largest step inside it."""
    values = field(layer, 96, 48)  # frame columns 32..63, repeated left and right
    steps = np.abs(np.diff(values, axis=1)).max(axis=0)
    inside = np.delete(steps, [31, 63]).max()
    return max(steps[31], steps[63]) / inside


@pytest.mark.parametrize("noise_type", ["Value", "Perlin", "Voronoi", "Voronoi Edges"])
def test_seamless_tiles_across_the_frame(noise_type):
    layer = noise(noise_type=noise_type, seamless=True, frequency=3.3, distortion=0.8, size=[32, 48], wrap="Repeat")
    assert seam_jump(layer) <= 1.5


def test_without_seamless_it_does_not_tile():
    assert seam_jump(noise(noise_type="Value", fractal="None", size=[32, 48], wrap="Repeat")) > 1.5


def test_invert_flips_the_value():
    for noise_type in ("Perlin", "Radial Gradient"):
        flipped = field(noise(noise_type=noise_type, invert=True)) + field(noise(noise_type=noise_type))
        assert np.allclose(flipped, 1.0, atol=1.5 / 255)


def test_gradients_run_from_low_to_high():
    linear = field(noise(noise_type="Linear Gradient"))[24]
    assert linear[0] < 0.02 and linear[-1] > 0.98 and (np.diff(linear) >= 0).all()
    radial = field(noise(noise_type="Radial Gradient"))
    assert radial[24, 32] < 0.05 and radial[24, 0] == 1.0
    assert field(noise(noise_type="Diamond Gradient"))[24, 32] < 0.05
    angular = field(noise(noise_type="Angular Gradient"))
    assert angular[4, 33] < 0.05 and angular[24, 60] == pytest.approx(0.25, abs=0.02)  # clockwise from up


def test_colors_map_low_and_high():
    rgba = rendered(noise(noise_type="Linear Gradient", color_low="#FF0000", color_high="#0000FF"), 64, 48)
    assert rgba[24, 0].tolist() == pytest.approx([1.0, 0.0, 0.0, 1.0], abs=0.02)
    assert rgba[24, -1].tolist() == pytest.approx([0.0, 0.0, 1.0, 1.0], abs=0.02)


def test_fractal_none_uses_one_octave():
    assert np.array_equal(field(noise(fractal="None", octaves=8)), field(noise(fractal="fBM", octaves=1)))


def render_layer(layer, size=(40, 30)):
    from helpers import image_array
    from slip.core.render_spec import RenderSpec

    return image_array(render(RenderSpec.from_layers([layer], *size)))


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


def test_normalize_stretches_perlin_and_simplex_to_the_full_range():
    for noise_type in ("Perlin", "Simplex"):
        plain = field(noise(noise_type=noise_type, fractal="None", frequency=20), 256, 256)
        stretched = field(noise(noise_type=noise_type, fractal="None", frequency=20, normalize=True), 256, 256)
        assert stretched.std() > plain.std() * 1.2
        assert stretched.max() > 0.97 and stretched.min() < 0.03


def test_minkowski_exponent_changes_voronoi_cells():
    euclid = field(noise(noise_type="Voronoi"))
    manhattan = field(noise(noise_type="Voronoi", distance_metric="Minkowski", minkowski_exponent=1.0))
    star = field(noise(noise_type="Voronoi", distance_metric="Minkowski", minkowski_exponent=0.5))
    assert np.abs(manhattan - field(noise(noise_type="Voronoi", distance_metric="Manhattan"))).max() < 2 / 255
    assert np.abs(star - euclid).mean() > 0.02
    assert np.abs(star - manhattan).mean() > 0.02


def test_simplex_tiles_when_seamless():
    layer = noise(noise_type="Simplex", seamless=True, frequency=3.3, size=[32, 48], wrap="Repeat")
    assert seam_jump(layer) <= 1.5


def test_wrap_row_hides_for_infinite_noise(qapp):
    from PySide6.QtWidgets import QLabel

    layer = noise()
    widget = layer.create_inspector_widget()
    wrap_label = next(label for label in widget.findChildren(QLabel) if label.text() == "Wrap")

    def wrap_hidden():  # no show(): ask whether the label or one of its parents was hidden explicitly
        ancestor = wrap_label
        while ancestor is not widget:
            if ancestor.isHidden():
                return True
            ancestor = ancestor.parentWidget()
        return False

    assert not wrap_hidden()
    layer.infinite = True
    layer.changed.emit()
    assert wrap_hidden()
