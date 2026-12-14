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


def test_hypocycloid_cusps_point_up_and_its_sides_curve_in():
    astroid = alpha(shape(shape="Hypocycloid", sides=4))
    assert astroid[20, 20] == 1.0 and astroid[8, 20] == 1.0 and astroid[1, 20] > 0.0  # center and the top cusp
    assert astroid[8, 8] == 0.0  # the sides bow in toward the center
    assert alpha(shape(shape="Hypocycloid", sides=3))[34, 20] == 0.0  # three cusps: none points down


def test_ring_has_a_hole_and_an_arc_cuts_it():
    ring = alpha(shape(shape="Ring", inner_radius=0.5))
    assert ring[20, 20] == 0.0 and ring[20, 2] == 1.0 and ring[2, 20] == 1.0
    arc = alpha(shape(shape="Ring", inner_radius=0.5, arc=90))  # swept 45 degrees each side of the top
    assert arc[2, 20] == 1.0 and arc[20, 2] == 0.0 and arc[37, 20] == 0.0


def test_squircle_is_boxier_than_an_ellipse():
    squircle = alpha(shape(shape="Squircle", corner_exponent=4))
    assert squircle[5, 5] == 1.0 and alpha(shape())[5, 5] == 0.0  # the corner region is covered
    assert squircle[0, 0] == 0.0 and squircle[20, 20] == 1.0


def test_cross_has_arms_and_empty_corners():
    cross = alpha(shape(shape="Cross", arm_width=0.2))
    assert cross[20, 20] == 1.0 and cross[2, 20] == 1.0 and cross[20, 37] == 1.0
    assert cross[8, 8] == 0.0 and cross[31, 31] == 0.0
