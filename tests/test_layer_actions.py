"""Layer Actions: declared once, run on the image composited below the layer."""

import pytest

from helpers import BLUE, RED, image_array, make_solid_image
from slip.core.layer_actions import image_below, run_layer_action
from slip.core.layer_tree import LayerTree
from slip.layers.crop_layer import CropLayer
from slip.layers.horizon_layer import HorizonLayer
from slip.layers.import_layer import ImportLayer


def test_subclass_actions_replace_the_parents():
    assert [action.name for action in CropLayer.ACTIONS] == ["recommend"]
    assert [action.name for action in HorizonLayer.ACTIONS] == ["detect"]


def test_image_below_renders_only_the_layers_under_the_layer(qapp):
    tree = LayerTree(16, 16)
    tree.add_layer(ImportLayer(image=make_solid_image(16, 16, BLUE)))
    horizon = tree.add_layer(HorizonLayer())
    tree.add_layer(ImportLayer(image=make_solid_image(16, 16, RED)))  # above: excluded
    pixel = image_array(image_below(tree, horizon))[8, 8]
    assert tuple(pixel) == BLUE


def test_unknown_action_fails_fast(qapp):
    tree = LayerTree(16, 16)
    horizon = tree.add_layer(HorizonLayer())
    with pytest.raises(ValueError, match="has no action 'recommend'"):
        run_layer_action(tree, horizon, "recommend")


def test_inspector_shows_one_button_per_action(qapp):
    from PySide6.QtWidgets import QPushButton

    widget = HorizonLayer().create_inspector_widget()
    labels = [button.text() for button in widget.findChildren(QPushButton) if button.toolTip()]
    assert "Detect from Preview" in labels
