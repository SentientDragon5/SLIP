"""A field the user edits is an override, even when the value typed is the one it already had,
until its reset arrow clears it: the arrow shows exactly then, and YAML writes exactly those fields."""

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from slip.core.layer_tree import LayerTree
from slip.layers import create_layer_from_dict
from slip.layers.base_layer import layer_dict
from slip.layers.exposure_layer import ExposureLayer
from slip.ui.field_editors import ChoiceBox, DraggableDoubleSpinBox
from slip.ui.inspector import Inspector
from slip.ui.inspector_widgets import ResetButton, inspector_property_rows


def type_into(spin, text: str):
    """Select the field's text, type `text` and press Enter, as the user does."""
    spin.selectAll()
    QTest.keyClicks(spin, text)
    QTest.keyClick(spin, Qt.Key_Return)


def test_typing_the_canvas_size_it_already_has_pins_it(qapp):
    tree = LayerTree(64, 48)
    out = tree.active_output
    inspector = Inspector()
    inspector.set_output_texture(out)
    assert not out.dims_manual and inspector.out_size_reset.isHidden()

    type_into(inspector.out_size_edit.spin_x, "64")
    assert out.dims_manual and (out.width, out.height) == (64, 48)
    assert not inspector.out_size_reset.isHidden()
    assert out.to_dict()["dims_manual"] is True

    inspector.out_size_reset.click()
    assert not out.dims_manual and inspector.out_size_reset.isHidden()


def test_focusing_a_field_without_typing_changes_nothing(qapp):
    layer = ExposureLayer()
    rows = inspector_property_rows(layer, layer.property_specs())
    spin = rows.findChildren(DraggableDoubleSpinBox)[0]
    spin.editingFinished.emit()  # focus left the field, nothing typed
    assert layer.overridden_fields == frozenset()


def test_typing_a_layer_field_its_default_value_is_an_override(qapp):
    layer = ExposureLayer()
    rows = inspector_property_rows(layer, layer.property_specs())
    spin = rows.findChildren(DraggableDoubleSpinBox)[0]  # exposure, default 0
    reset = rows.findChildren(ResetButton)[0]
    assert not layer.is_overridden("exposure") and not reset._wants_visible

    type_into(spin, "0")
    assert layer.exposure == 0.0 and layer.is_overridden("exposure") and reset._wants_visible
    data = layer_dict(layer)
    assert data["exposure"] == 0.0

    reloaded = create_layer_from_dict(data)
    assert reloaded.overridden_fields == {"exposure"} and layer_dict(reloaded)["exposure"] == 0.0

    reset.click()
    assert not layer.is_overridden("exposure") and not reset._wants_visible
    assert "exposure" not in layer_dict(layer)


def test_picking_the_current_choice_is_an_override(qapp):
    from slip.layers.upscale_layer import UpscaleLayer

    layer = UpscaleLayer()
    widget = layer.create_inspector_widget()
    combo = widget.findChildren(ChoiceBox)[0]
    combo.activated.emit(combo.currentIndex())  # the user picks the choice already shown
    assert layer.is_overridden("filter") and layer_dict(layer)["filter"] == "Smooth"


def test_typing_a_transform_value_overrides_the_pair(qapp):
    from slip.layers.transform_layer import TransformLayer

    layer = TransformLayer()
    widget = layer.create_inspector_widget(show_size=False, show_layout=False)
    position_x = widget.findChildren(DraggableDoubleSpinBox)[0]
    type_into(position_x, "0")
    assert layer.overridden_fields == {"position"}
    assert layer_dict(layer)["position"] == [0.0, 0.0]


def test_appearance_edits_are_overrides_on_every_selected_layer(qapp):
    first, second = ExposureLayer(name="A"), ExposureLayer(name="B")
    inspector = Inspector()
    inspector.set_layers([first, second], primary=first)
    assert inspector.op_reset.isHidden()

    inspector.op_control.userEdited.emit()  # dragged back to where it was
    assert first.is_overridden("opacity") and second.is_overridden("opacity")
    assert layer_dict(first)["opacity"] == 1.0
    assert not inspector.op_reset.isHidden()

    inspector.op_reset.click()
    assert not first.is_overridden("opacity") and not second.is_overridden("opacity")
    assert inspector.op_reset.isHidden()


def test_typing_the_canvas_width_into_a_shape_pins_it(qapp):
    from slip.layers.rect_layer import RectLayer

    layer = RectLayer()
    widget = layer.create_inspector_widget()
    widget.layer_tree = LayerTree(512, 512)  # the size row reads the canvas size from its window
    size_edit = next(edit for edit in widget.findChildren(type(Inspector().out_size_edit))
                     if edit.spin_x.suffix() == " px" and edit.spin_x.minimum() == 0.0)
    size_edit.set_values(512, 512)  # the canvas size the row shows while following it
    type_into(size_edit.spin_x, "512")
    assert (layer.width, layer.height) == (512, 0)  # typed axis pinned, the other still follows
    assert layer_dict(layer)["size"] == [512, 0]


def test_text_style_field_typed_at_the_style_value_survives_a_style_change(qapp):
    layer = create_layer_from_dict({"name": "T", "type": "text", "style": {"size": 12}})
    layer.mark_override("size")  # the user typed 12, the style's value
    assert layer_dict(layer)["size"] == 12.0
    layer.style = {"size": 30}
    assert layer.size == 12.0  # still pinned
    layer.clear_override("size")
    layer.size = 30.0
    assert "size" not in layer_dict(layer)
