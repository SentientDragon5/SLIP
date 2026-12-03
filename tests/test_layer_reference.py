"""Layer property metadata drives inspectors, validation, the LLM catalog and docs."""

import pytest
from PySide6.QtWidgets import QLabel

from slip.core.layer_tree import LayerTree
from slip.layers import discover_layer_types
from slip.layers.base_layer import COMMON_PROPERTIES, BaseLayer
from slip.layers.properties import Prop
from slip.layers.reference import DOCS_PATH, layer_catalog_text, reference_markdown
from slip.layers.vignette_layer import VignetteLayer
from slip.ui.layer_reference_panel import LayerReferencePanel, layer_type_at_line


def _matches(declared, actual) -> bool:
    if isinstance(declared, str) and isinstance(actual, str):
        return declared.upper() == actual.upper()
    return declared == actual


@pytest.mark.parametrize("layer_class", discover_layer_types(), ids=lambda cls: cls.__name__)
def test_declared_defaults_match_constructor_and_validate(qapp, layer_class):
    default_layer = layer_class._get_default_instance()
    for spec in layer_class.property_specs():
        actual = BaseLayer._serialize_prop_value(getattr(default_layer, spec.name))
        assert _matches(spec.default, actual), f"{spec.name}: declared {spec.default!r}, constructor {actual!r}"
        assert spec.validate(actual) is None
        assert spec.description, f"{layer_class.__name__}.{spec.name} needs a description"


def test_docs_file_is_up_to_date(qapp):
    assert DOCS_PATH.read_text(encoding="utf-8") == reference_markdown(), (
        "Regenerate with: python -m slip.layers.reference"
    )


def test_catalog_gives_the_model_ranges_and_descriptions(qapp):
    catalog = layer_catalog_text()
    assert "contrast (float, -1 to 1, default 0.0)" in catalog
    assert "blend_mode (choice, Normal, Multiply" in catalog
    assert "- import:" in catalog and "path (text" in catalog


@pytest.mark.parametrize("spec, value, ok", [
    (Prop("f", "float", 0.0, min=-1.0, max=1.0), 0.5, True),
    (Prop("f", "float", 0.0, min=-1.0, max=1.0), 1.5, False),
    (Prop("f", "float", 0.0), True, False),
    (Prop("i", "int", 1, min=1, max=10), 2.0, True),
    (Prop("i", "int", 1, min=1, max=10), 2.5, False),
    (Prop("b", "bool", False), "yes", False),
    (Prop("c", "color", "#000000"), "#12ab34", True),
    (Prop("c", "color", "#000000"), [0.1, 0.2, 0.3], True),
    (Prop("c", "color", "#000000"), "blue", False),
    (Prop("s", "choice", "A", choices=("A", "B")), "C", False),
    (Prop("v", "vector2", [0, 0]), [1, 2], True),
    (Prop("v", "vector2", [0, 0]), [1], False),
])
def test_prop_validate(spec, value, ok):
    assert (spec.validate(value) is None) is ok


def _output_yaml(layer_lines: str) -> str:
    return (
        "Outputs:\n  - name: Main\n    type: output_texture\n    width: 16\n    height: 16\n"
        "    layers:\n      - name: L\n" + layer_lines
    )


@pytest.mark.parametrize("layer_lines, fragment", [
    ("        type: vignette\n        amount: 4\n", "'amount' must be -1 to 1, got 4"),
    ("        type: vignette\n        color: navy\n", "'color' must be a color"),
    ("        type: guides\n        line_style: Wavy\n", "'line_style' must be one of Solid, Dashed, Dotted"),
    ("        type: invert\n        invert_r: 1\n", "'invert_r' must be true or false"),
    ("        type: exposure\n        opacity: 2\n", "'opacity' must be 0 to 1"),
    ("        type: exposure\n        blend_mode: Add\n", "'blend_mode' must be one of"),
])
def test_validator_rejects_bad_values(qapp, layer_lines, fragment):
    problems = [e["problem"] for e in LayerTree(16, 16).validate_yaml(_output_yaml(layer_lines))]
    assert any(fragment in problem for problem in problems), problems


def test_generated_inspector_has_described_rows_that_edit_the_layer(qapp):
    layer = VignetteLayer()
    widget = layer.create_inspector_widget()
    labels = {label.text(): label for label in widget.findChildren(QLabel) if label.toolTip()}
    assert set(labels) == {spec.display_label for spec in VignetteLayer.property_specs()}
    assert labels["Amount"].toolTip() == VignetteLayer.field_spec("amount").description

    from slip.ui.field_editors import DraggableDoubleSpinBox

    fired = []
    layer.changed.connect(lambda: fired.append(True))
    widget.findChildren(DraggableDoubleSpinBox)[0].setValue(-0.25)
    assert layer.amount == -0.25 and fired


def test_common_properties_cover_base_layer_fields():
    assert [spec.name for spec in COMMON_PROPERTIES] == ["name", "type", "visible", "opacity", "blend_mode"]


YAML_LINES = """Outputs:
  - name: Main
    type: output_texture
    layers:
      - name: Vignette
        type: vignette
        amount: 0.3
      - name: Folder
        type: group
        layers:
          - name: E
            type: exposure
            gamma: 2
        expanded: false
""".splitlines()


@pytest.mark.parametrize("line_index, expected", [
    (0, None), (1, "output_texture"), (4, "vignette"), (6, "vignette"),
    (7, "group"), (12, "exposure"), (13, "group"),
])
def test_layer_type_at_line(line_index, expected):
    assert layer_type_at_line(YAML_LINES, line_index) == expected


def test_reference_panel_navigation_and_search(qapp):
    panel = LayerReferencePanel()
    panel.show_layer_type("vignette")
    assert panel.layer_list.currentItem().text() == "Vignette"
    assert "amount" in panel.page.toMarkdown()

    panel.show_layer_type("output_texture")  # no layer page: falls back to the overview
    assert panel.layer_list.currentItem().text() == "Common Properties"

    panel.search_edit.setText("roundness")
    visible = [panel.layer_list.item(i).text() for i in range(panel.layer_list.count())
               if not panel.layer_list.item(i).isHidden()]
    assert visible == ["Vignette"]
