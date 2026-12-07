"""Typing a new `$name` into a field: the variable is created from the field's value and type."""

import pytest

from slip.core.layer_tree import LayerTree
from slip.layers.rect_layer import RectLayer
from slip.layers.shape_layer import ShapeLayer


def _tree_with(layer) -> LayerTree:
    tree = LayerTree()
    tree.add_output_texture(name="Out", width=32, height=32)
    tree.add_layer(layer)
    return tree


@pytest.mark.parametrize("path, set_up, kind, value", [
    ("bevel_top_left", lambda layer: setattr(layer, "bevel_top_left", 12.0), "float", 12.0),
    ("position.0", lambda layer: setattr(layer, "x", 7.5), "float", 7.5),
])
def test_new_number_variable_takes_the_field_value(qapp, path, set_up, kind, value):
    rect = RectLayer(name="Body")
    set_up(rect)
    tree = _tree_with(rect)
    variable = tree.bind_new_variable(rect, path, "bevel_size")
    assert (variable.kind, variable.value) == (kind, value)
    assert rect.bindings[path] == "bevel_size"
    assert "$bevel_size" in tree.to_yaml()


def test_new_variable_from_a_dropdown_is_its_choice_index(qapp):
    shape = ShapeLayer(name="Star")
    shape.shape = "Star"
    tree = _tree_with(shape)
    variable = tree.bind_new_variable(shape, "shape", "which")
    assert (variable.kind, variable.value) == ("int", 2)
    assert shape.shape == "Star"


def test_new_variable_from_a_color_field(qapp):
    rect = RectLayer(name="Body")
    tree = _tree_with(rect)
    assert tree.bind_new_variable(rect, "color", "tint").value == "#FFFFFF"


def test_existing_or_invalid_names_are_refused(qapp):
    rect = RectLayer(name="Body")
    tree = _tree_with(rect)
    tree.bind_new_variable(rect, "bevel_top_left", "bevel")
    with pytest.raises(ValueError, match="already exists"):
        tree.bind_new_variable(rect, "feather", "bevel")
    with pytest.raises(ValueError):
        tree.bind_new_variable(rect, "feather", "2bad")
