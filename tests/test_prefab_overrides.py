"""Output textures as Godot-style prefabs: live instances with parameter overrides."""

import numpy as np
import pytest

from helpers import RED, image_array, make_solid_image
from slip.core.layer_tree import LayerTree, OutputTexture
from slip.core.render_spec import RenderSpec
from slip.core.renderer import SlipRenderer
from slip.layers.import_layer import ImportLayer
from slip.layers.output_texture_layer import OutputTextureLayer


def make_document():
    tree = LayerTree()
    photo = ImportLayer(image=make_solid_image(16, 16, RED), name="photo")
    target = OutputTexture(name="Target", width=16, height=16, layers=[photo])
    tree.output_textures.append(target)
    return tree, target


def render_instance(tree, rt):
    spec = RenderSpec.from_layers(
        [rt], 16, 16, outputs=tree.output_textures, owner_output=None
    )
    return image_array(SlipRenderer.render(spec, include_background=False))


def test_override_serialization_roundtrip():
    rt = OutputTextureLayer(output_name="Target")
    rt.overrides = {"photo": {"opacity": 0.5, "visible": False}}
    data = rt.to_dict()
    assert data["overrides"] == {"photo": {"opacity": 0.5, "visible": False}}

    restored = OutputTextureLayer.from_dict(data)
    assert restored.output_name == "Target"
    assert restored.overrides == rt.overrides


def test_malformed_overrides_fail_fast():
    with pytest.raises(ValueError):
        OutputTextureLayer(output_name="Target").update_from_dict({"overrides": ["bad"]})
    with pytest.raises(ValueError):
        OutputTextureLayer(output_name="Target").update_from_dict(
            {"overrides": {"photo": 5}}
        )


def test_override_changes_instance_render_without_mutating_source():
    tree, target = make_document()
    rt = OutputTextureLayer(output_name="Target")
    before = render_instance(tree, rt)

    rt.overrides = {"photo": {"opacity": 0.5}}
    after = render_instance(tree, rt)

    assert not np.array_equal(before, after)
    # The referenced output itself is never changed by an instance override.
    assert target.layers[0].opacity == 1.0
    assert target.layers[0].visible is True


def test_override_on_missing_property_is_ignored():
    tree, _ = make_document()
    rt = OutputTextureLayer(output_name="Target")
    rt.overrides = {"photo": {"not_a_property": 9}}
    baseline = render_instance(tree, rt)
    assert np.array_equal(baseline, render_instance(tree, rt))


def test_output_card_emits_add_as_layer(qapp):
    from slip.ui.variables_panel import OutputTextureCardWidget

    tree = LayerTree()
    out = tree.add_output_texture(name="Prefab", width=32, height=32)
    card = OutputTextureCardWidget(out, True, tree)
    received = []
    card.addAsLayerRequested.connect(received.append)
    card.add_layer_btn.click()
    assert received == [out]


def test_add_as_layer_creates_valid_instance():
    tree, _ = make_document()
    rt = OutputTextureLayer(output_name="Target")
    assert rt.is_valid  # accepted by the main window's add_layer gate
    tree.add_layer(rt)
    assert rt in tree.all_layers()
