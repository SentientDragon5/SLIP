"""Outline and Dither filter layers."""

import numpy as np

from helpers import image_array, make_gradient_image, make_solid_image, render
from slip.core.render_spec import RenderSpec
from slip.layers import create_layer_from_dict
from slip.layers.import_layer import ImportLayer

WHITE = (255, 255, 255, 255)


def composite(layers, size=(16, 16)):
    return image_array(render(RenderSpec.from_layers(layers, *size)))


def square(size=4):
    return ImportLayer(image=make_solid_image(size, size, WHITE))  # centered on the canvas


def test_outside_outline_rings_the_shape_behind_it():
    outline = create_layer_from_dict({"name": "Outline", "type": "outline", "color": "#FF0000", "width": 1,
                                      "shape": "Square"})
    pixels = composite([outline, square()])
    # The 4x4 square spans 6..9; the ring is one pixel around it, red; the square stays white.
    assert tuple(pixels[5, 5]) == (0, 0, 255, 255) and tuple(pixels[5, 10]) == (0, 0, 255, 255)
    assert tuple(pixels[7, 7]) == WHITE
    assert pixels[4, 4, 3] == 0


def test_inside_outline_covers_the_edge_and_center_straddles_it():
    inside = create_layer_from_dict({"name": "Outline", "type": "outline", "position": "Inside", "width": 1})
    pixels = composite([inside, square()])
    assert tuple(pixels[6, 6]) == (0, 0, 0, 255) and tuple(pixels[7, 7]) == WHITE and pixels[5, 5, 3] == 0
    center = create_layer_from_dict({"name": "Outline", "type": "outline", "position": "Center", "width": 1,
                                     "shape": "Diamond"})
    pixels = composite([center, square()])
    assert tuple(pixels[6, 5]) == (0, 0, 0, 255) and tuple(pixels[6, 6]) == (0, 0, 0, 255)
    assert pixels[5, 5, 3] == 0  # the diamond misses the corner


def test_dither_quantizes_to_levels_with_the_tone_preserved():
    dither = create_layer_from_dict({"name": "Dither", "type": "dither", "levels": 2, "matrix": "8x8"})
    gray = ImportLayer(image=make_solid_image(16, 16, (128, 128, 128, 255)))
    pixels = composite([dither, gray])
    assert set(np.unique(pixels[..., :3])) == {0, 255}
    assert abs(pixels[..., 0].mean() - 128) < 8  # about half the pixels on
    levels = create_layer_from_dict({"name": "Dither", "type": "dither", "levels": 4})
    pixels = composite([levels, ImportLayer(image=make_gradient_image(16, 16))])
    assert set(np.unique(pixels[..., :3])) <= {0, 85, 170, 255}
