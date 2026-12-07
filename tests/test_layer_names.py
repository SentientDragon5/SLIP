"""Unique layer names: a trailing number counts up instead of gaining another."""

import pytest

from slip.layers.base_layer import get_unique_layer_name


@pytest.mark.parametrize("candidate, existing, expected", [
    ("Arm", [], "Arm"),
    ("Arm", ["Arm"], "Arm 1"),
    ("Arm 1", ["Arm", "Arm 1"], "Arm 2"),
    ("Arm 1", ["Arm 1", "Arm 2"], "Arm 3"),
    ("Leg 1", ["Leg 1"], "Leg 2"),
    ("photo.png", ["photo.png"], "photo 1.png"),
    ("2024", ["2024"], "2024 1"),
])
def test_unique_layer_name(candidate, existing, expected):
    assert get_unique_layer_name(candidate, existing) == expected
