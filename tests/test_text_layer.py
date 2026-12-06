"""Text layers and Text Style variables: a style's fields are the layer's defaults, layer fields override."""

import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage

from slip.core.layer_tree import LayerTree

PROJECT = """
Textures:
- name: Out
  type: output_texture
  width: 160
  height: 90
  layers:
  - name: Heading
    type: text
    text: |-
      Hello
      there
    style: $title
    size: 30
  - name: Caption
    type: text
    style: $title
Variables:
- name: title
  type: text_style
  value: {font: Arial, size: 18, color: '#FFFFFF', outline_width: 2, outline_color: '#000000',
          shadow_offset: [-2, -2], shadow_color: '#000000'}
"""


@pytest.fixture
def tree(qapp):
    tree = LayerTree(160, 90)
    assert tree.apply_yaml(PROJECT) == (True, [])
    return tree


def layers_by_name(tree):
    return {layer.name: layer for layer in tree.all_project_layers()}


def test_a_style_is_the_default_and_layer_fields_override_it(tree):
    heading, caption = layers_by_name(tree)["Heading"], layers_by_name(tree)["Caption"]
    assert heading.text == "Hello\nthere" and heading.bindings == {"style": "title"}
    assert (heading.size, heading.outline_width, heading.shadow_offset) == (30.0, 2.0, [-2.0, -2.0])
    assert caption.size == 18.0 and caption.outline_color == QColor("#000000")
    assert heading.style_overrides.keys() == {"size"}
    assert heading.field_default("size") == 18 and caption.field_default("align") == "Left"


def test_saving_writes_the_style_reference_and_only_the_overrides(tree):
    text = tree.to_yaml()
    heading_yaml = text.split("- name: Heading")[1].split("- name: Caption")[0]
    assert "style: $title" in heading_yaml and "size: 30" in heading_yaml
    assert "outline_width" not in heading_yaml and "font" not in heading_yaml
    assert "shadow_offset: [-2, -2]" in text  # in the style variable
    reloaded = LayerTree(160, 90)
    assert reloaded.apply_yaml(text) == (True, [])
    assert layers_by_name(reloaded)["Heading"].style_overrides.keys() == {"size"}


def test_changing_the_style_restyles_every_layer_but_keeps_overrides(tree):
    heading, caption = layers_by_name(tree)["Heading"], layers_by_name(tree)["Caption"]
    style = tree.variable("title").value
    tree.set_variable_value("title", {**style, "size": 40, "color": "#FFD000"})
    assert caption.size == 40.0 and caption.color == QColor("#FFD000")
    assert heading.size == 30.0 and heading.color == QColor("#FFD000")


def test_setting_a_field_back_to_the_style_value_removes_the_override(tree):
    heading = layers_by_name(tree)["Heading"]
    heading.size = 18.0
    assert "size" not in heading.style_overrides
    heading.color = QColor("#00FF00")
    assert heading.style_overrides.keys() == {"color"}
    heading.color = QColor("#FFFFFF")
    assert heading.style_overrides == {}


def test_copies_keep_style_bindings_and_overrides(tree):
    copy = layers_by_name(tree)["Heading"].clone()
    assert copy.bindings == {"style": "title"} and copy.style_overrides.keys() == {"size"}
    assert copy.size == 30.0 and copy.outline_width == 2.0


def test_a_style_written_in_place_and_no_style(qapp):
    from slip.layers import create_layer_from_dict

    layer = create_layer_from_dict({"name": "T", "type": "text", "style": {"size": 12, "bold": True}})
    assert (layer.size, layer.bold, layer.style_overrides) == (12.0, True, {})
    assert layer.to_dict()["style"] == {"size": 12, "bold": True}
    plain = create_layer_from_dict({"name": "P", "type": "text"})
    assert plain.size == 48.0 and "style" not in plain.to_dict()


@pytest.mark.parametrize("change, problem", [
    (("outline_width: 2,", "outline_width: -2,"), "outline_width must be"),
    (("outline_width: 2,", "glow: 2,"), "no text style field 'glow'"),
    (("style: $title\n    size", "style: $nope\n    size"), "unknown variable $nope"),
    (("    size: 30\n", "    size: 30\n    style_x: 1\n"), "no property 'style_x'"),
])
def test_validation_reports_bad_styles(qapp, change, problem):
    errors = LayerTree(160, 90).validate_yaml(PROJECT.replace(*change, 1))
    assert any(problem in error["problem"] for error in errors), errors


def test_a_number_variable_cannot_be_a_style(qapp):
    project = PROJECT + "- name: big\n  type: float\n  value: 3\n"
    errors = LayerTree(160, 90).validate_yaml(project.replace("style: $title\n    size", "style: $big\n    size", 1))
    assert any("$big is float" in error["problem"] for error in errors), errors


def test_outline_and_shadow_draw_past_the_text_block(tree):
    heading, caption = layers_by_name(tree)["Heading"], layers_by_name(tree)["Caption"]
    block_w, block_h = heading.frame_size(160, 90)
    image_rect = heading.image_rect(160, 90)
    assert image_rect.left() < -2 and image_rect.top() < -2  # outline 2 px and shadow up-left
    image = heading.frame_image(160, 90)
    assert (image.width(), image.height()) == (int(image_rect.width()), int(image_rect.height()))
    target = QImage(160, 90, QImage.Format_ARGB32_Premultiplied)
    target.fill(0)
    caption.render(target)
    pixels = np.frombuffer(target.constBits(), np.uint8).reshape(90, 160, 4)
    assert pixels[..., 3].max() == 255 and (pixels[..., :3].max(axis=2) == 255).any()  # white glyphs, opaque
    heading.text = "Hello\nthere, wider"
    assert heading.frame_size(160, 90)[0] > block_w and heading.frame_size(160, 90)[1] == block_h


def test_a_box_width_wraps_lines_at_spaces_and_is_the_frame(tree):
    caption = layers_by_name(tree)["Caption"]
    caption.text = "one two three four five six"
    fitted_w, line_h = caption.frame_size(160, 90)
    caption.resize_frame(int(fitted_w / 2), 0)
    wrapped_w, wrapped_h = caption.frame_size(160, 90)
    assert wrapped_w == int(fitted_w / 2) and wrapped_h > line_h  # wrapped onto more lines
    caption.resize_frame(120, 80)
    assert caption.frame_size(160, 90) == (120.0, 80.0)
    assert caption.to_dict()["box"] == [120, 80]
    reloaded = LayerTree(160, 90)
    assert reloaded.apply_yaml(tree.to_yaml()) == (True, [])
    assert layers_by_name(reloaded)["Caption"].frame_size(160, 90) == (120.0, 80.0)
    caption.resize_frame(0, 0)
    assert caption.frame_size(160, 90) == (fitted_w, line_h) and "box" not in caption.to_dict()


def test_the_font_box_filters_without_choosing_and_reports_picks(qapp):
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QDialog, QVBoxLayout
    from slip.ui.field_editors import FontBox

    dialog = QDialog()
    box = FontBox(dialog)
    QVBoxLayout(dialog).addWidget(box)
    box.model().setStringList(["Arial", "Courier New", "Verdana"])  # the offscreen platform has no fonts
    dialog.show()
    try:
        chosen = []
        box.familyChosen.connect(chosen.append)
        box.showPopup()  # the arrow
        completer = box.completer()
        assert completer.popup().isVisible() and box.lineEdit().hasSelectedText()
        assert completer.completionCount() == 3
        QTest.keyClicks(box.lineEdit(), "ER")
        assert completer.completionCount() == 2 and chosen == []  # contains, any case; typing picks nothing
        box.setCurrentIndex(2)
        assert chosen == ["Verdana"]
    finally:
        box.completer().popup().hide()
        dialog.close()


def test_text_matches_on_the_gpu(tree):
    from test_gpu_parity import GpuRenderer_render, _gpu_available
    from slip.core.render_spec import RenderSpec
    from slip.core.renderer import SlipRenderer

    if not _gpu_available():
        pytest.skip("no GPU")
    heading = layers_by_name(tree)["Heading"]
    spec = RenderSpec.from_layers([heading], 160, 90)
    cpu_image, gpu_image = SlipRenderer.render(spec), GpuRenderer_render(spec)  # kept: the arrays view them
    cpu = np.frombuffer(cpu_image.constBits(), np.uint8)
    gpu = np.frombuffer(gpu_image.constBits(), np.uint8)
    assert np.abs(cpu.astype(int) - gpu.astype(int)).max() <= 1  # placed on whole pixels: no resampling


def test_the_inspector_takes_its_defaults_from_the_style(qapp):
    from slip.ui.field_editors import DraggableDoubleSpinBox
    from slip.ui.inspector_widgets import ResetButton
    from slip.ui.main_window import SlipMainWindow
    from slip.ui.variables_panel import ValueVariableRow

    window = SlipMainWindow()
    window.show()
    try:
        tree = window.layer_tree
        assert tree.apply_yaml(PROJECT) == (True, [])
        tree.variables_changed.emit()
        heading = layers_by_name(tree)["Heading"]
        tree.set_selection([heading], primary=heading)
        window.inspector.set_layers([heading], primary=heading)

        def reset_shown(label):
            buttons = [button for button in window.inspector._custom_widget.findChildren(ResetButton)
                       if button.toolTip() == f"Reset {label}"]
            return [button._wants_visible for button in buttons]

        assert reset_shown("Size") == [True] and reset_shown("Width") == [False]  # override vs style value

        row = next(row for row in window.findChildren(ValueVariableRow) if row.variable.name == "title")
        row.value_editor.setChecked(True)
        assert not row.style_editor.isHidden()
        size_spin = row.style_editor.findChildren(DraggableDoubleSpinBox)[0]  # font, then size
        size_spin.setValue(22)
        assert tree.variable("title").value["size"] == 22 and layers_by_name(tree)["Caption"].size == 22.0
        tree.set_variable_value("title", {**tree.variable("title").value, "outline_width": 5})
        assert heading.outline_width == 5.0 and reset_shown("Width") == [False]  # rows follow the new style
    finally:
        window.undo_stack.setClean()
        window.close()
