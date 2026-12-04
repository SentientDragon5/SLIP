"""Layer property metadata drives inspectors, validation, the LLM catalog and docs."""

import pytest
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QLabel

from slip.core.layer_tree import LayerTree
from slip.layers import discover_layer_types
from slip.layers.base_layer import COMMON_PROPERTIES, BaseLayer
from slip.layers.properties import Prop
from slip.layers.reference import DOCS_DIR, layer_catalog_text, layer_markdown, reference_pages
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


def test_docs_pages_are_up_to_date(qapp):
    expected = reference_pages()
    on_disk = {path.name: path.read_text(encoding="utf-8") for path in DOCS_DIR.glob("*.md")}
    assert on_disk == expected, "Regenerate with: python -m slip.layers.reference"


def test_class_page_follows_godot_layout(qapp):
    page = layer_markdown(VignetteLayer)
    assert page.startswith("# Vignette\n")
    assert "**Inherits:** [Layer](class_layer.md)" in page
    assert "| float | [amount](#property-amount) | `0.6` |" in page
    assert '<a id="property-amount"></a>' in page and "- Range: -1 to 1" in page
    assert page.index("## Properties") < page.index("## Property Descriptions")


def test_index_links_every_page_in_an_inheritance_tree(qapp):
    pages = reference_pages()
    index = pages["README.md"]
    for name in pages:
        if name != "README.md":
            assert f"]({name})" in index
    assert "\n  - [Transform Layer](class_transform_layer.md)" in index


def test_catalog_gives_the_model_ranges_and_descriptions(qapp):
    catalog = layer_catalog_text()
    assert "contrast (float, -1 to 1, default 0.0)" in catalog
    assert "blend_mode (choice, Normal, Multiply" in catalog
    assert "- import:" in catalog and "path (text" in catalog


def test_catalog_and_docs_list_actions_so_the_model_does_not_guess(qapp):
    from slip.layers.horizon_layer import HorizonLayer

    catalog = layer_catalog_text()
    horizon_entry = catalog.split("- horizon:")[1].split("\n- ")[0]
    assert "action detect:" in horizon_entry and "action recommend" not in horizon_entry
    assert "action recommend:" in catalog.split("- crop:")[1].split("\n- ")[0]
    page = layer_markdown(HorizonLayer)
    assert "## Actions" in page and "| `detect` | Detect from Preview |" in page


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
    ("        type: exposure\n        blend_mode: Dissolve\n", "'blend_mode' must be one of"),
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
    from slip.layers.group_layer import GroupLayer

    panel = LayerReferencePanel()
    panel.show_layer_type("vignette")
    assert panel.current_class is VignetteLayer
    assert "amount" in panel.page.toPlainText()

    panel.show_layer_type("output_texture")  # no layer page: falls back to the base Layer page
    assert panel.current_class is BaseLayer

    panel.show_layer(GroupLayer)
    text = panel.page.toPlainText()
    assert "Inherits: Transform Layer < Layer" in text
    assert "expanded" in text and "rotation" not in text.split("Also accepts")[0]  # own properties only

    panel._on_link(QUrl("class:TransformLayer"))
    assert panel.current_class.__name__ == "TransformLayer"
    assert "Inherited By:" in panel.page.toPlainText()

    panel.search_edit.setText("roundness")
    visible = [cls.__name__ for cls, item in panel._items.items() if not item.isHidden()]
    assert visible == ["BaseLayer", "VignetteLayer"]  # match plus its ancestor


def test_class_tree_follows_inheritance(qapp):
    from slip.layers.group_layer import GroupLayer
    from slip.layers.transform_layer import TransformLayer

    panel = LayerReferencePanel()
    assert panel._items[GroupLayer].parent() is panel._items[TransformLayer]
    assert panel._items[VignetteLayer].parent() is panel._items[BaseLayer]


def test_view_documentation_tabs_reference_beside_closable_canvas(qapp, monkeypatch):
    from PySide6.QtWidgets import QDockWidget

    import slip.ui.main_window as main_window_module

    monkeypatch.setattr(main_window_module, "LAYOUT_STATE_VERSION", -1)  # ignore saved layouts
    window = main_window_module.SlipMainWindow()
    try:
        assert window.dock_canvas.features() & QDockWidget.DockWidgetClosable
        window.show()
        window.layer_hierarchy.documentationRequested.emit(VignetteLayer)
        qapp.processEvents()  # tab groups are reported once the dock layout has run
        assert not window.dock_layer_reference.isHidden()
        assert window.dock_layer_reference in window.tabifiedDockWidgets(window.dock_canvas)
        assert window.layer_reference.current_class is VignetteLayer
    finally:
        window.undo_stack.clear()
        window.close()
        window.deleteLater()
