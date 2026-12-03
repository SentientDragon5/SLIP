"""Strict YAML validation: only known layer types and their declared keys pass."""

from PySide6.QtGui import QColor

from slip.core.layer_tree import LayerTree
from slip.layers import GroupLayer, discover_layer_types, layer_class_for_type
from slip.layers.vignette_layer import VignetteLayer


def _output_yaml(layers_block: str) -> str:
    return (
        "Outputs:\n"
        "  - name: Main\n"
        "    type: output_texture\n"
        "    width: 16\n"
        "    height: 16\n"
        "    layers:\n" + layers_block
    )


def _problems(yaml_text: str) -> list[str]:
    return [error["problem"] for error in LayerTree(16, 16).validate_yaml(yaml_text)]


def test_unknown_layer_property_is_rejected_with_its_line(qapp):
    yaml_text = _output_yaml(
        "      - name: Vignette\n"
        "        type: vignette\n"
        "        strength: 0.5\n"
    )
    errors = LayerTree(16, 16).validate_yaml(yaml_text)
    assert [e["problem"] for e in errors] == ["Layer 'Vignette' (vignette) has no property 'strength'."]
    assert errors[0]["line"] == 9


def test_unknown_property_in_group_child_is_rejected(qapp):
    yaml_text = _output_yaml(
        "      - name: Folder\n"
        "        type: group\n"
        "        layers:\n"
        "          - name: Exposure\n"
        "            type: exposure\n"
        "            brightness: 1.0\n"
    )
    assert _problems(yaml_text) == ["Layer 'Exposure' (exposure) has no property 'brightness'."]


def test_mapping_form_layers_are_validated(qapp):
    yaml_text = _output_yaml(
        "      Vignette:\n"
        "        type: vignette\n"
        "        bogus: 1\n"
    )
    assert _problems(yaml_text) == ["Layer 'Vignette' (vignette) has no property 'bogus'."]


def test_unknown_layer_type_matches_what_the_loader_accepts(qapp):
    assert layer_class_for_type("hsl") is None
    assert "Unknown layer type 'hsl'." in _problems(
        _output_yaml("      - name: X\n        type: hsl\n")
    )


def test_yaml_keys_include_transform_and_class_specific_keys():
    assert {"position", "scale", "layers", "expanded"} <= GroupLayer.yaml_keys()
    assert "position" not in VignetteLayer.yaml_keys()
    assert {"amount", "opacity", "blend_mode"} <= VignetteLayer.yaml_keys()


def _non_default_value(spec):
    """An in-range value different from the default, for each editable kind."""
    if spec.kind == "bool":
        return not spec.default
    if spec.kind in ("float", "int"):
        low = spec.min if spec.min is not None else spec.default - 10
        high = spec.max if spec.max is not None else spec.default + 10
        candidate = (low + high) / 2 if abs((low + high) / 2 - spec.default) > 1e-3 else low
        return int(candidate) if spec.kind == "int" else float(candidate)
    if spec.kind == "color":
        return QColor("#123456") if isinstance(spec.default, str) else None
    if spec.kind == "choice":
        return next(choice for choice in spec.choices if choice != spec.default)
    return None


def test_every_layer_type_round_trips_with_non_default_values(qapp):
    tree = LayerTree(64, 64)
    group = None
    for layer_class in discover_layer_types():
        if layer_class.__name__ == "OutputTextureLayer":
            layer = layer_class(output_name="Output Texture")
        else:
            layer = layer_class()
        for spec in layer_class.property_specs():
            changed_value = _non_default_value(spec)
            if changed_value is not None:
                setattr(layer, spec.name, changed_value)
        layer.visible, layer.opacity, layer.blend_mode = False, 0.5, "Multiply"
        if isinstance(layer, GroupLayer):
            layer.is_expanded = False
            group = layer
        tree.add_layer(layer)
    tree.add_layer(VignetteLayer(), parent=group)

    assert tree.validate_yaml(tree.to_yaml()) == []
