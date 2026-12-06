"""SDF group: its shape children merge into one smoothly blended shape, filled with the group's own style."""

import numpy as np
import pytest

from helpers import assert_matches_golden, make_solid_image, render, rendered
from slip.core.render_spec import RenderSpec
from slip.layers import create_layer_from_dict
from slip.layers.import_layer import ImportLayer
from slip.layers.sdf_group_layer import SdfGroupLayer

# Two circles of radius 15 centered at (20, 20) and (60, 20): a 10 px gap, its middle at (40, 20).
CIRCLES = [
    {"name": "Left", "type": "shape", "size": [30, 30], "position": [-20, 0], "color": "#FF0000"},
    {"name": "Right", "type": "shape", "size": [30, 30], "position": [20, 0], "color": "#FF0000"},
]


def sdf_group(smoothness: float, **settings) -> SdfGroupLayer:
    return create_layer_from_dict({"name": "Blob", "type": "sdf_group", "smoothness": smoothness,
                                   "layers": CIRCLES, **settings})


def test_sharp_union_matches_the_shapes_drawn_alone():
    merged = rendered(sdf_group(0.0, color="#FF0000"), 80, 40)
    plain = rendered(create_layer_from_dict({"name": "G", "type": "group", "layers": CIRCLES}), 80, 40)
    assert np.abs(merged - plain).max() <= 1 / 255


def test_smoothness_bridges_the_gap_between_shapes():
    assert rendered(sdf_group(0.0), 80, 40)[20, 40, 3] == 0.0
    # Both distances are 5 at the middle; a 30 px smooth union pulls it to -2.5: inside.
    assert rendered(sdf_group(30.0), 80, 40)[20, 40, 3] == 1.0
    assert rendered(sdf_group(30.0), 80, 40)[2, 40, 3] == 0.0  # far above the neck stays empty


def test_group_style_replaces_the_children_colors():
    pixels = rendered(sdf_group(0.0, color="#00FF00", border_width=3, border_color="#0000FF"), 80, 40)
    assert tuple(pixels[20, 20]) == (0.0, 1.0, 0.0, 1.0)  # center: the group's fill, not the children's red
    assert tuple(pixels[20, 7]) == (0.0, 0.0, 1.0, 1.0)  # 2 px inside the left edge: the border


def test_layers_that_are_not_shapes_are_not_drawn():
    group = sdf_group(0.0)
    image = ImportLayer(image=make_solid_image(80, 40, (255, 255, 255, 255)))
    group.layers = [image, *group.layers]
    assert rendered(group, 80, 40)[2, 2, 3] == 0.0  # the image would cover this corner

    group.layers = [image]
    assert rendered(group, 80, 40).max() == 0.0


def test_hidden_shapes_are_left_out():
    group = sdf_group(30.0)
    group.layers[1].visible = False
    pixels = rendered(group, 80, 40)
    assert pixels[20, 60, 3] == 0.0 and pixels[20, 20, 3] == 1.0


def test_yaml_round_trip():
    group = sdf_group(12.0, color="#336699", feather=2)
    data = group.to_dict()
    assert data["type"] == "sdf_group" and data["smoothness"] == 12.0 and len(data["layers"]) == 2
    copy = create_layer_from_dict(data)
    assert isinstance(copy, SdfGroupLayer) and copy.to_dict() == data


def test_default_smoothness_is_not_written():
    assert "smoothness" not in SdfGroupLayer().to_dict()


@pytest.mark.parametrize("settings", [
    dict(smoothness=40.0, color="#4C8BF5", border_width=2, border_color="#102040"),
    dict(smoothness=24.0, feather=4, rotation=30.0, scale=[1.2, 1.2]),
])
def test_sdf_group_renders(settings):
    assert_matches_golden(render(RenderSpec.from_layers([sdf_group(**settings)], 80, 40)))
