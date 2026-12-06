"""Shape layer: ellipse, regular polygon and star coverage, from rendered pixels (goldens in test_gpu_render.py)."""

import pytest

from helpers import rendered
from slip.layers import create_layer_from_dict
from slip.layers.shape_layer import ShapeLayer


def shape(**settings) -> ShapeLayer:
    return create_layer_from_dict({"name": "S", "type": "shape", "size": [40, 40], **settings})


def alpha(layer, width=40, height=40):
    return rendered(layer, width, height)[..., 3]


def test_circle_fills_its_frame_and_leaves_the_corners():
    coverage = alpha(shape())
    assert coverage[20, 20] == 1.0 and coverage[20, 1] == 1.0 and coverage[1, 20] == 1.0
    assert coverage[0, 0] == 0.0 and coverage[39, 39] == 0.0
    assert coverage[4, 4] == 0.0 and coverage[7, 7] == 1.0  # the circle passes (5.9, 5.9)


def test_ellipse_fills_a_non_square_frame():
    coverage = alpha(shape(size=[40, 20]), 40, 20)
    assert coverage[10, 1] == pytest.approx(1.0, abs=0.3) and coverage[10, 20] == 1.0  # spans the full width
    assert coverage[0, 0] == 0.0 and coverage[19, 39] == 0.0  # corners are outside


def test_polygon_points_up_and_its_edges_are_flat():
    diamond = alpha(shape(shape="Polygon", sides=4))  # the first corner points up
    assert diamond[2, 20] > 0.5 and diamond[20, 2] > 0.5 and diamond[20, 20] == 1.0
    assert diamond[5, 5] == 0.0 and diamond[34, 34] == 0.0
    assert diamond[9, 29] == pytest.approx(0.5, abs=0.1)  # pixel center (29.5, 9.5) is on the top right edge


def test_star_points_out_and_its_inner_corners_cut_in():
    star = alpha(shape(shape="Star", sides=5, inner_radius=0.4))
    assert star[20, 20] == 1.0 and star[3, 20] == 1.0  # center and the top point
    assert star[9, 26] == 0.0  # between the top and the next point
