"""Outline and Dither filter layers (CPU paths; GPU parity lives in test_gpu_parity.py)."""

import numpy as np
import pytest

from helpers import image_array, make_gradient_image, make_solid_image
from slip.core.render_spec import RenderSpec
from slip.core.renderer import SlipRenderer
from slip.layers import create_layer_from_dict
from slip.layers.dither_layer import bayer_matrix
from slip.layers.import_layer import ImportLayer
from slip.layers.outline_layer import dilate, footprint_half_width

WHITE = (255, 255, 255, 255)


def render(layers, size=(16, 16)):
    return image_array(SlipRenderer.render(RenderSpec.from_layers(layers, *size)))


def square(size=4):
    return ImportLayer(image=make_solid_image(size, size, WHITE))  # centered on the canvas


@pytest.mark.parametrize("shape, expected", [
    ("Square", [2, 2, 2, 2, 2]), ("Diamond", [0, 1, 2, 1, 0]), ("Circle", [0, 1, 2, 1, 0]),
])
def test_footprint_rows(shape, expected):
    assert [footprint_half_width(2, row, shape) for row in range(-2, 3)] == expected
    assert [footprint_half_width(3, row, "Circle") for row in range(-3, 4)] == [0, 2, 2, 3, 2, 2, 0]


def test_dilate_matches_a_brute_force_footprint():
    rng = np.random.default_rng(3)
    values = (rng.random((9, 11)) > 0.85).astype(np.uint8) * 255
    for shape in ("Circle", "Square", "Diamond"):
        expected = np.zeros_like(values)
        padded = np.pad(values, 3)
        for row in range(-3, 4):
            half = footprint_half_width(3, row, shape)
            for column in range(-half, half + 1):
                expected = np.maximum(expected, padded[3 + row:3 + row + 9, 3 + column:3 + column + 11])
        np.testing.assert_array_equal(dilate(values, 3, shape, 0), expected, err_msg=shape)


def test_outside_outline_rings_the_shape_behind_it():
    outline = create_layer_from_dict({"name": "Outline", "type": "outline", "color": "#FF0000", "width": 1,
                                      "shape": "Square"})
    pixels = render([outline, square()])
    # The 4x4 square spans 6..9; the ring is one pixel around it, red; the square stays white.
    assert tuple(pixels[5, 5]) == (0, 0, 255, 255) and tuple(pixels[5, 10]) == (0, 0, 255, 255)
    assert tuple(pixels[7, 7]) == WHITE
    assert pixels[4, 4, 3] == 0


def test_inside_outline_covers_the_edge_and_center_straddles_it():
    inside = create_layer_from_dict({"name": "Outline", "type": "outline", "position": "Inside", "width": 1})
    pixels = render([inside, square()])
    assert tuple(pixels[6, 6]) == (0, 0, 0, 255) and tuple(pixels[7, 7]) == WHITE and pixels[5, 5, 3] == 0
    center = create_layer_from_dict({"name": "Outline", "type": "outline", "position": "Center", "width": 1,
                                     "shape": "Diamond"})
    pixels = render([center, square()])
    assert tuple(pixels[6, 5]) == (0, 0, 0, 255) and tuple(pixels[6, 6]) == (0, 0, 0, 255)
    assert pixels[5, 5, 3] == 0  # the diamond misses the corner


def test_bayer_matrix_is_the_standard_one():
    y, x = np.mgrid[0:4, 0:4]
    assert bayer_matrix(x, y, 1)[:2, :2].tolist() == [[0, 2], [3, 1]]
    assert bayer_matrix(x, y, 2).tolist() == [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]


def test_dither_quantizes_to_levels_with_the_tone_preserved():
    dither = create_layer_from_dict({"name": "Dither", "type": "dither", "levels": 2, "matrix": "8x8"})
    gray = ImportLayer(image=make_solid_image(16, 16, (128, 128, 128, 255)))
    pixels = render([dither, gray])
    assert set(np.unique(pixels[..., :3])) == {0, 255}
    assert abs(pixels[..., 0].mean() - 128) < 8  # about half the pixels on
    levels = create_layer_from_dict({"name": "Dither", "type": "dither", "levels": 4})
    pixels = render([levels, ImportLayer(image=make_gradient_image(16, 16))])
    assert set(np.unique(pixels[..., :3])) <= {0, 85, 170, 255}


def test_float_paths_match_the_8_bit_paths():
    for layer in (create_layer_from_dict({"name": "Dither", "type": "dither", "levels": 3}),
                  create_layer_from_dict({"name": "Outline", "type": "outline", "width": 2, "color": "#3080FF"})):
        source = render([square(6)])
        stage = source[..., [2, 1, 0, 3]].astype(np.float32) / 255.0  # opaque or empty: straight == premultiplied
        layer.apply_float(stage)
        expected = render([layer, square(6)])[..., [2, 1, 0, 3]].astype(np.float32) / 255.0
        visible = expected[..., 3] > 0
        np.testing.assert_allclose(stage[visible], expected[visible], atol=1.5 / 255, err_msg=layer.LAYER_TYPE)
