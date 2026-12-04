"""Shape layer: ellipse, regular polygon and star distances on the CPU (GPU parity in test_gpu_parity.py)."""

import math

import numpy as np
import pytest

from slip.layers import create_layer_from_dict
from slip.layers.shape_layer import ShapeLayer


def shape(**settings) -> ShapeLayer:
    return create_layer_from_dict({"name": "S", "type": "shape", "size": [40, 40], **settings})


def distance_at(layer, x, y, frame=40.0):
    return float(layer.shape_distance(np.array([x]), np.array([y]), frame, frame)[0])


def test_circle_distance_is_exact():
    circle = shape()
    assert distance_at(circle, 20, 20) == pytest.approx(-20.0)
    assert distance_at(circle, 20 + 25, 20) == pytest.approx(5.0)
    assert distance_at(circle, 20 + 6, 20 + 8) == pytest.approx(-10.0)


def test_ellipse_fills_a_non_square_frame():
    ellipse = shape(size=[40, 20])
    alpha = ellipse.coverage(40, 20)
    assert alpha[10, 1] == pytest.approx(1.0, abs=0.3) and alpha[10, 20] == 1.0  # spans the full width
    assert alpha[0, 0] == 0.0 and alpha[19, 39] == 0.0  # corners are outside


def test_polygon_points_up_and_its_edges_are_flat():
    square = shape(shape="Polygon", sides=4)
    # The first corner points up: (20, 0) is a corner, on the edge.
    assert distance_at(square, 20, 0) == pytest.approx(0.0, abs=1e-9)
    # A diamond: the edge midpoint between the top and right corners.
    assert distance_at(square, 30, 10) == pytest.approx(0.0, abs=1e-9)
    assert distance_at(square, 20, 20) == pytest.approx(-20 * math.cos(math.pi / 4))  # apothem


def test_polygon_distance_outside_a_corner_is_to_the_corner():
    triangle = shape(shape="Polygon", sides=3)
    assert distance_at(triangle, 20, -5) == pytest.approx(5.0)


def test_star_inner_corners_follow_inner_radius():
    star = shape(shape="Star", sides=5, inner_radius=0.4)
    inner_angle = math.pi / 5  # first inner corner, clockwise from up
    corner_x, corner_y = 20 + 8 * math.sin(inner_angle), 20 - 8 * math.cos(inner_angle)
    assert distance_at(star, corner_x, corner_y) == pytest.approx(0.0, abs=1e-9)
    outward_x, outward_y = 20 + 14 * math.sin(inner_angle), 20 - 14 * math.cos(inner_angle)
    assert distance_at(star, outward_x, outward_y) > 0.0  # between two points: outside
    assert distance_at(star, 20, 2) < 0.0  # just inside the top point


def test_unknown_shape_raises():
    layer = shape()
    layer.shape = "Blob"
    with pytest.raises(ValueError, match="shape must be one of"):
        distance_at(layer, 20, 20)
