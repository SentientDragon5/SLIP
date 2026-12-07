"""Project variables (Float / Int / Bool / Color) and the layer fields bound to them."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor

from slip.core.layer_tree import LayerTree
from slip.ui.inspector_widgets import FieldBinding

PROJECT = """
Textures:
- name: Out
  type: output_texture
  width: 32
  height: 32
  layers:
  - name: Vig
    type: vignette
    amount: $glow
    color: $tint
  - name: Group
    type: group
    layers:
    - name: Inner
      type: vignette
      amount: $glow
Variables:
- name: glow
  type: float
  value: 0.5
- name: tint
  type: color
  value: '#FF0000'
"""


@pytest.fixture
def tree(qapp):
    tree = LayerTree(32, 32)
    assert tree.apply_yaml(PROJECT) == (True, [])
    return tree


def layers_by_name(tree):
    return {layer.name: layer for layer in tree.all_project_layers()}


def test_references_resolve_to_values_and_save_back(tree):
    layers = layers_by_name(tree)
    assert layers["Vig"].amount == 0.5 and layers["Vig"].color == QColor("#FF0000")
    assert layers["Inner"].amount == 0.5 and layers["Inner"].bindings == {"amount": "glow"}
    text = tree.to_yaml()
    assert "amount: $glow" in text and "color: $tint" in text
    assert [(v.name, v.kind, v.value, v.group) for v in tree.variables] == [
        ("glow", "float", 0.5, "Variables"), ("tint", "color", "#FF0000", "Variables")]


def test_changing_a_variable_updates_every_bound_field_within_its_range(tree):
    changed = []
    layers = layers_by_name(tree)
    layers["Inner"].changed.connect(lambda: changed.append("Inner"))
    tree.set_variable_value("glow", 0.25)
    assert layers["Vig"].amount == 0.25 and layers["Inner"].amount == 0.25 and changed == ["Inner"]
    tree.set_variable_value("glow", 5.0)  # vignette amount is -1..1
    assert layers["Vig"].amount == 1.0 and tree.variable("glow").value == 5.0
    with pytest.raises(ValueError):
        tree.set_variable_value("tint", 3)


def test_rename_and_remove_keep_the_fields_consistent(tree):
    assert tree.rename_variable("glow", "shine") == "shine"
    assert "amount: $shine" in tree.to_yaml()
    assert tree.rename_variable("shine", "tint") == "tint_2"  # names stay unique
    assert tree.rename_variable("tint_2", "2bad") == "tint_2"  # not a valid reference
    tree.remove_variable("tint_2")
    layers = layers_by_name(tree)
    assert layers["Vig"].amount == 0.5 and "amount" not in layers["Vig"].bindings
    assert "$tint_2" not in tree.to_yaml()


def test_bind_and_unbind_a_field(tree):
    added = tree.add_variable("float")
    assert (added.name, added.value) == ("float", 0.0)
    layer = layers_by_name(tree)["Vig"]
    tree.bind_field(layer, "radius", "float")
    assert layer.radius == 0.05 and layer.bindings["radius"] == "float"  # clamped to the field's minimum
    tree.unbind_field(layer, "radius")
    assert "radius" not in layer.bindings and layer.radius == 0.05
    with pytest.raises(ValueError):
        tree.bind_field(layer, "radius", "tint")  # a color cannot drive a number


def test_undo_snapshots_restore_variables_and_bindings(tree):
    snapshot = tree.to_dict()
    tree.set_variable_value("glow", 0.1)
    tree.remove_variable("tint")
    tree.from_dict(snapshot)
    layer = layers_by_name(tree)["Vig"]
    assert layer.amount == 0.5 and layer.bindings == {"amount": "glow", "color": "tint"}


@pytest.mark.parametrize("change, problem", [
    (("amount: $glow", "amount: $nope"), "unknown variable $nope"),
    (("color: $tint", "color: $glow"), "is color; $glow is float"),
    (("name: glow", "name: 9glow"), "ariable names are letters"),
    (("value: 0.5", "value: high"), "must be a number"),
    (("name: tint", "name: glow"), "declared twice"),
])
def test_validation_reports_bad_variables_and_references(tree, change, problem):
    errors = tree.validate_yaml(PROJECT.replace(*change, 1))
    assert any(problem in error["problem"] for error in errors), errors


RECT_PROJECT = """
Textures:
- name: Out
  type: output_texture
  width: 32
  height: 32
  layers:
  - name: Box
    type: rect
    position: [$glow, 3]
    rotation: $glow
    opacity: $glow
    visible: $flag
    blend_mode: $index
Variables:
- name: glow
  type: float
  value: 0.5
- name: flag
  type: bool
  value: false
- name: index
  type: int
  value: 2
"""


def test_every_kind_of_field_binds_pairs_and_enums_included(qapp):
    from slip.layers.blend import BLEND_MODES

    tree = LayerTree(32, 32)
    assert tree.apply_yaml(RECT_PROJECT) == (True, [])
    box = layers_by_name(tree)["Box"]
    assert (box.x, box.y, box.rotation, box.opacity, box.visible) == (0.5, 3.0, 0.5, 0.5, False)
    assert box.blend_mode == tuple(BLEND_MODES)[2]  # an Int picks the enum's choice by index
    tree.set_variable_value("glow", 7.0)
    assert (box.x, box.rotation, box.opacity) == (7.0, 7.0, 1.0)  # opacity clamps to 0..1
    tree.set_variable_value("index", 999)
    assert box.blend_mode == tuple(BLEND_MODES)[-1]
    text = tree.to_yaml()
    assert "position: [$glow, 3" in text and "blend_mode: $index" in text and "visible: $flag" in text


@pytest.mark.parametrize("change, problem", [
    (("position: [$glow, 3]", "x: $glow"), "'x' cannot reference a variable"),  # x is written in position
    (("blend_mode: $index", "blend_mode: $glow"), "is an enum (set it with an Int)"),
    (("position: [$glow, 3]", "position: [$glow, high]"), "must be [x, y] numbers"),
])
def test_validation_of_pair_and_enum_references(qapp, change, problem):
    errors = LayerTree(32, 32).validate_yaml(RECT_PROJECT.replace(*change, 1))
    assert any(problem in error["problem"] for error in errors), errors


def type_reference(binding, text):
    """Type `$` into a field (opens the reference entry), then `text` and Enter."""
    from PySide6.QtTest import QTest

    editor = binding.editor
    QTest.keyClicks(editor.lineEdit() if hasattr(editor, "lineEdit") else editor, "$")
    assert not binding.entry.isHidden() and binding.entry.text() == "$"
    binding.entry.setText(text)
    QTest.keyClick(binding.entry, Qt.Key_Return)


def test_fields_take_typed_references_and_show_them(qapp):
    from PySide6.QtTest import QTest
    from slip.ui.field_editors import ChoiceBox
    from slip.ui.main_window import SlipMainWindow
    from slip.ui.variables_panel import ValueVariableRow

    window = SlipMainWindow()
    window.show()
    try:
        tree = window.layer_tree
        assert tree.apply_yaml(PROJECT) == (True, [])
        tree.variables_changed.emit()
        rows = {row.variable.name: row for row in window.findChildren(ValueVariableRow)}
        rows["glow"].value_editor.setValue(0.75)
        layer = layers_by_name(tree)["Vig"]
        assert layer.amount == 0.75
        rows["glow"]._undo_timer.timeout.emit()
        assert window.undo_stack.undoText() == "Set $glow"

        tree.set_selection([layer], primary=layer)
        window.inspector.set_layers([layer], primary=layer)
        bindings = {binding.path: binding for binding in window.inspector.findChildren(FieldBinding)
                    if binding.layer is layer}
        amount = bindings["amount"]
        assert not amount.badge.isHidden() and amount.badge.text() == "$glow"  # bound: $glow greyed, then the value

        radius = bindings["radius"]
        type_reference(radius, "$glow")
        assert layer.bindings["radius"] == "glow" and radius.badge.text() == "$glow"
        assert radius.editor.isReadOnly()  # the value is shown greyed, with no caret in it
        assert radius.entry.parentWidget() is radius.editor.parentWidget()  # opaque, over the value
        QTest.mouseClick(radius.editor.lineEdit(), Qt.LeftButton)  # clicking edits the reference
        assert not radius.entry.isHidden() and radius.entry.text() == "$glow"
        assert radius.entry.cursorPosition() == len("$glow")
        QTest.keyClick(radius.entry, Qt.Key_Escape)
        assert window.undo_stack.undoText() == "Bind Vig radius to $glow"
        tree.set_variable_value("glow", 0.5)
        assert abs(radius.editor.value() - 0.5) < 1e-6  # the field shows the variable's value

        type_reference(radius, "")  # clearing the reference unbinds
        assert "radius" not in layer.bindings and radius.badge.isHidden() and not radius.editor.isReadOnly()

        blend = window.inspector.blend_binding
        assert isinstance(blend.editor, ChoiceBox) and blend.layer is layer
        window.undo_stack.undo()
        assert layers_by_name(tree)["Vig"].bindings.get("radius") == "glow"
    finally:
        window.undo_stack.setClean()
        window.close()
