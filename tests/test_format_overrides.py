"""Output format defaults come from the LayerTree; outputs store only overrides (any field the user
picks, even at the default value, until reset)."""

from slip.core.layer_tree import LayerTree
from slip.core.texture_format import TextureFormat


def test_new_output_inherits_document_default():
    tree = LayerTree(16, 16)
    tree.set_default_texture_format(TextureFormat(bit_depth=16, color_space="Linear"))
    out = tree.add_output_texture(name="Derived")
    assert out.texture_format == TextureFormat(bit_depth=16, color_space="Linear")
    assert out.format_overrides == {}


def test_changing_default_rebases_outputs_but_keeps_their_overrides():
    tree = LayerTree(16, 16)
    out = tree.active_output
    out.set_format_override("bit_depth", 32)
    out.set_format_override("color_space", "Linear")
    assert out.format_overrides == {"bit_depth": 32, "color_space": "Linear"}

    tree.set_default_texture_format(TextureFormat(bit_depth=16, color_space="Linear"))
    assert out.format_overrides == {"bit_depth": 32, "color_space": "Linear"}  # still pinned
    assert out.texture_format == TextureFormat(bit_depth=32, color_space="Linear")
    other = tree.add_output_texture(name="Other")
    assert other.texture_format == TextureFormat(bit_depth=16, color_space="Linear")


def test_picking_the_default_value_is_an_override(qapp):
    from slip.ui.inspector import Inspector

    tree = LayerTree(16, 16)
    out = tree.active_output
    inspector = Inspector()
    inspector.set_output_texture(out)
    assert inspector.out_colorspace_reset.isHidden()
    inspector.out_colorspace_combo.textActivated.emit("sRGB")  # the user picks the current value
    assert out.format_overrides == {"color_space": "sRGB"}
    assert not inspector.out_colorspace_reset.isHidden()
    assert out.to_dict()["format"] == {"color_space": "sRGB"}
    inspector.out_colorspace_reset.click()
    assert out.format_overrides == {} and inspector.out_colorspace_reset.isHidden()


def test_serialize_only_overridden_fields():
    tree = LayerTree(16, 16)
    tree.set_default_texture_format(TextureFormat(bit_depth=16))
    out = tree.active_output
    out.set_format_override("channels", "RGB")
    assert out.to_dict()["format"] == {"channels": "RGB"}


def test_reset_override_falls_back_to_default():
    tree = LayerTree(16, 16)
    out = tree.active_output
    out.set_format_override("color_space", "Linear")
    assert out.texture_format.color_space == "Linear"
    out.reset_format_override("color_space")
    assert out.texture_format.color_space == "sRGB"
    assert out.format_overrides == {}


def test_yaml_roundtrip_preserves_defaults_and_overrides():
    tree = LayerTree(16, 16)
    tree.set_default_texture_format(TextureFormat(bit_depth=16))
    tree.active_output.set_format_override("channels", "RGB")

    data = tree.to_dict()
    assert data["preferences"] == {"textures": {"bit_depth": 16}}  # only overrides are saved

    restored = LayerTree(16, 16)
    restored.from_dict(data)
    assert restored.default_texture_format == TextureFormat(bit_depth=16)
    assert restored.active_output.texture_format == TextureFormat(
        channels="RGB", bit_depth=16
    )


def test_inspector_shows_reset_only_for_overridden_fields(qapp):
    from slip.ui.inspector import Inspector

    tree = LayerTree(16, 16)
    tree.set_default_texture_format(TextureFormat(bit_depth=16))
    out = tree.active_output
    inspector = Inspector()
    inspector.set_output_texture(out)
    assert inspector.out_bitdepth_reset.isHidden()
    out.set_format_override("bit_depth", 32)
    inspector.set_output_texture(out)
    assert not inspector.out_bitdepth_reset.isHidden()
    assert inspector.out_channels_reset.isHidden()
