"""Custom layers: Python scripts referenced from YAML, run only once trusted."""

import numpy as np
import pytest
import yaml
from PySide6.QtCore import QSettings

from helpers import adjusted, image_array, make_solid_image, RED, render
from slip.core.layer_tree import LayerTree
from slip.core.output_texture import OutputTexture
from slip.core.project_io import ProjectIO
from slip.core.render_spec import RenderSpec
from slip.core.texture_format import TextureFormat
from slip.layers import create_layer_from_dict, custom_layer
from slip.layers.custom_layer import (
    CustomLayer, ScriptPlaceholderLayer, NOT_TRUSTED, available_scripts_text, copy_to_library,
    inspect_script, layer_class_for_script, trust_script, write_project_script,
)
from slip.layers.import_layer import ImportLayer
from slip.ui.stray_window_guard import show_standalone

DARKEN_SCRIPT = '''
from slip.layers.custom_layer import CustomLayer
from slip.layers.properties import Prop


class DarkenLayer(CustomLayer):
    """Scales the color channels down."""

    LAYER_TYPE = "Darken Test"
    PROPERTIES = (Prop("amount", "float", 0.5, "Fraction of brightness removed.", min=0.0, max=1.0),)

    def process(self, rgba):
        rgba[..., :3] *= 1.0 - self.amount
        return rgba
'''

LAYER_ENTRY = {"name": "Dim", "type": "darken_test", "script": "layers/darken.py", "amount": 0.25}


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A saved project folder with one script, an isolated library and trust store."""
    folder = tmp_path / "project"
    (folder / "layers").mkdir(parents=True)
    (folder / "layers" / "darken.py").write_text(DARKEN_SCRIPT, encoding="utf-8")
    trust_file = str(tmp_path / "trust.ini")
    monkeypatch.setattr(custom_layer, "_trust_settings", lambda: QSettings(trust_file, QSettings.Format.IniFormat))
    monkeypatch.setattr(custom_layer, "library_dir", lambda: tmp_path / "library")
    custom_layer.set_project_dir(folder)
    yield folder
    custom_layer.set_project_dir(None)


def _trust(project_folder):
    trust_script(project_folder / "layers" / "darken.py")


def _project_yaml(layer_entry: dict) -> str:
    return yaml.safe_dump({"Outputs": [{
        "name": "Main", "type": "output_texture", "width": 8, "height": 8, "layers": [layer_entry],
    }]}, sort_keys=False)


@pytest.mark.parametrize("code, problem", [
    ("def broken(:", "syntax error on line 1"),
    ("x = 1", "exactly one CustomLayer subclass, found 0"),
    ("class A(CustomLayer):\n    def process(self, rgba): return rgba", "needs a LAYER_TYPE"),
    ("class A(CustomLayer):\n    LAYER_TYPE = 'A'", "needs a process(self, rgba) method"),
])
def test_inspect_script_names_the_problem_without_running_it(code, problem):
    with pytest.raises(ValueError, match=problem.replace("(", r"\(").replace(")", r"\)")):
        inspect_script(code)


def test_inspect_script_reads_type_summary_and_properties():
    info = inspect_script(DARKEN_SCRIPT)
    assert (info.class_name, info.layer_type, info.summary) == ("DarkenLayer", "Darken Test", "Scales the color channels down.")
    assert info.properties_source.startswith("PROPERTIES = (Prop(\"amount\"")


def test_untrusted_script_is_a_placeholder_that_keeps_its_settings(qapp, project):
    layer = create_layer_from_dict(dict(LAYER_ENTRY))
    assert isinstance(layer, ScriptPlaceholderLayer) and layer.PROBLEM == NOT_TRUSTED
    assert layer.to_dict() == LAYER_ENTRY
    image = make_solid_image(4, 4, RED)
    assert np.array_equal(adjusted(layer, image), image_array(image))  # renders as a pass-through


def test_trusted_script_runs_with_its_declared_properties(qapp, project):
    _trust(project)
    layer = create_layer_from_dict(dict(LAYER_ENTRY))
    assert isinstance(layer, CustomLayer) and layer.amount == 0.25
    assert layer.to_dict() == LAYER_ENTRY
    darker = adjusted(layer, make_solid_image(4, 4, RED))
    assert abs(int(darker[0, 0, 2]) - 232 * 0.75) <= 1


def test_editing_a_trusted_script_needs_trust_again(qapp, project):
    _trust(project)
    script = project / "layers" / "darken.py"
    script.write_text(DARKEN_SCRIPT.replace("0.5,", "0.6,"), encoding="utf-8")
    assert layer_class_for_script("layers/darken.py").PROBLEM == NOT_TRUSTED


def test_missing_script_loads_as_placeholder_but_fails_validation(qapp, project):
    entry = dict(LAYER_ENTRY, script="layers/missing.py")
    layer = create_layer_from_dict(entry)
    assert "Script not found" in layer.PROBLEM
    problems = [e["problem"] for e in LayerTree(8, 8).validate_yaml(_project_yaml(entry))]
    assert any("Script not found" in problem for problem in problems), problems


def test_validation_of_script_layers(qapp, project):
    tree = LayerTree(8, 8)
    unknown_setting = dict(LAYER_ENTRY, glow=3)
    assert tree.validate_yaml(_project_yaml(unknown_setting)) == []  # untrusted: settings unknown yet
    _trust(project)
    problems = [e["problem"] for e in tree.validate_yaml(_project_yaml(unknown_setting))]
    assert any("has no property 'glow'" in problem for problem in problems), problems
    problems = [e["problem"] for e in tree.validate_yaml(_project_yaml(dict(LAYER_ENTRY, type="other")))]
    assert any("does not match its script" in problem for problem in problems), problems


def test_trusting_then_reapplying_rebuilds_the_layer(qapp, project):
    tree = LayerTree(8, 8)
    ok, errors = tree.apply_yaml(_project_yaml(dict(LAYER_ENTRY)))
    assert ok, errors
    (placeholder,) = tree.all_layers()
    assert isinstance(placeholder, ScriptPlaceholderLayer)
    _trust(project)
    ok, errors = tree.apply_yaml(tree.to_yaml())
    assert ok, errors
    (layer,) = tree.all_layers()
    assert isinstance(layer, CustomLayer) and layer.amount == 0.25


def test_custom_layer_renders_in_a_16_bit_output(qapp, project):
    _trust(project)
    layer = create_layer_from_dict(dict(LAYER_ENTRY))
    photo = ImportLayer(image=make_solid_image(4, 4, RED))
    spec = RenderSpec.from_layers([layer, photo], 4, 4, format=TextureFormat(bit_depth=16))
    rendered = image_array(render(spec, include_background=False))
    assert rendered[0, 0, 2] == int(232 * 0.75)


def test_saving_elsewhere_copies_the_scripts_and_loading_resolves_them(qapp, project, tmp_path):
    _trust(project)
    tree = LayerTree(8, 8)
    out = OutputTexture(name="Main", width=8, height=8, layers=[create_layer_from_dict(dict(LAYER_ENTRY))])
    tree.output_textures = [out]
    tree.set_active_output(out)
    moved = tmp_path / "moved" / "copy.slip"
    assert ProjectIO.save_project(tree, str(moved))
    assert (moved.parent / "layers" / "darken.py").read_text(encoding="utf-8") == DARKEN_SCRIPT

    loaded = LayerTree(8, 8)
    assert ProjectIO.load_project(loaded, str(moved))
    assert custom_layer.project_dir() == moved.parent.resolve()
    (layer,) = loaded.all_project_layers()
    assert isinstance(layer, CustomLayer) and layer.script == "layers/darken.py"


def test_library_copy_keeps_trust_and_is_listed_for_the_chat(qapp, project):
    _trust(project)
    ref = copy_to_library("layers/darken.py")
    assert ref == "library:darken.py"
    assert issubclass(layer_class_for_script(ref), CustomLayer)  # same content, still trusted
    listing = available_scripts_text()
    assert "type: darken_test, script: layers/darken.py: Scales the color channels down." in listing
    assert "script: library:darken.py" in listing


def test_write_project_script_checks_name_code_and_project(qapp, project):
    assert write_project_script("glow.py", DARKEN_SCRIPT) == "layers/glow.py"
    assert (project / "layers" / "glow.py").is_file()
    with pytest.raises(ValueError, match="snake_case"):
        write_project_script("../evil.py", DARKEN_SCRIPT)
    with pytest.raises(ValueError, match="CustomLayer subclass"):
        write_project_script("empty.py", "x = 1")
    custom_layer.set_project_dir(None)
    with pytest.raises(ValueError, match="save the project first"):
        write_project_script("glow.py", DARKEN_SCRIPT)


def test_trust_button_in_the_main_window_runs_the_script(qapp, project, monkeypatch):
    import slip.ui.main_window as main_window_module

    monkeypatch.setattr(main_window_module, "LAYOUT_STATE_VERSION", -1)  # ignore saved layouts
    window = main_window_module.SlipMainWindow()
    try:
        window.layer_tree.add_output_texture("Main", width=8, height=8)
        custom_layer.set_project_dir(project)  # as if the project had been saved there
        assert window.text_editor.set_yaml_text(_project_yaml(dict(LAYER_ENTRY)))
        (placeholder,) = window.layer_tree.all_layers()
        window.trust_custom_layer(placeholder)
        (layer,) = window.layer_tree.all_layers()
        assert isinstance(layer, CustomLayer) and layer.amount == 0.25
    finally:
        window.undo_stack.clear()
        window.close()
        window.deleteLater()


@pytest.fixture
def window(qapp, project, monkeypatch):
    import slip.ui.main_window as main_window_module

    monkeypatch.setattr(main_window_module, "LAYOUT_STATE_VERSION", -1)  # ignore saved layouts
    main = main_window_module.SlipMainWindow()
    main.layer_tree.add_output_texture("Main", width=8, height=8)
    custom_layer.set_project_dir(project)  # as if the project had been saved there
    yield main
    main.undo_stack.clear()
    main.close()
    main.deleteLater()


@pytest.mark.parametrize("trusted", [False, True])
def test_script_inspectors_fit_a_narrow_dock(qapp, project, trusted):
    from slip.core.layer_tree import LayerTree
    from slip.ui.inspector import Inspector

    if trusted:
        _trust(project)
    inspector = Inspector()
    inspector.layer_tree = LayerTree(8, 8)
    inspector.resize(200, 900)
    show_standalone(inspector)
    inspector.set_layer(create_layer_from_dict(dict(LAYER_ENTRY)))
    qapp.processEvents()
    assert inspector.content.width() <= inspector.scroll_area.viewport().width()
    inspector.close()


def test_library_setting_switches_copies_both_ways(window, project, tmp_path):
    _trust(project)
    assert window.text_editor.set_yaml_text(_project_yaml(dict(LAYER_ENTRY)))
    (layer,) = window.layer_tree.all_layers()
    window.set_custom_layer_in_library(layer, True)
    (layer,) = window.layer_tree.all_layers()
    assert layer.script == "library:darken.py" and (tmp_path / "library" / "darken.py").is_file()

    (project / "layers" / "darken.py").unlink()  # off copies the library script back into the project
    window.set_custom_layer_in_library(layer, False)
    (layer,) = window.layer_tree.all_layers()
    assert layer.script == "layers/darken.py" and (project / "layers" / "darken.py").is_file()


def test_open_in_vscode_launches_code_cmd_on_windows(window, project, monkeypatch):
    import slip.ui.main_window as main_window_module

    launched = []
    monkeypatch.setattr(main_window_module.sys, "platform", "win32")
    monkeypatch.setattr(main_window_module.shutil, "which", lambda name: f"C:/VS Code/bin/{name}")
    monkeypatch.setattr(main_window_module.subprocess, "Popen", lambda args: launched.append(args))
    window.open_in_vscode(str(project / "layers" / "darken.py"))
    assert launched == [["C:/VS Code/bin/code.cmd", str(project.resolve()), str(project / "layers" / "darken.py")]]


# --- GLSL custom layers -------------------------------------------------------------

HALVE_SHADER = """// Halves the color.
// @layer Halve Test
// @prop amount float 0.5 min=0 max=1 "Fraction of brightness removed."
uniform float u_amount;
uniform float u_opacity;

vec4 process(vec4 color, vec2 uv) {
    return vec4(mix(color.rgb, color.rgb * (1.0 - u_amount), u_opacity), color.a);
}
"""


def write_shader(project, code, name="halve.frag"):
    (project / "layers" / name).write_text(code, encoding="utf-8")
    return {"name": "Half", "type": "halve_test", "script": f"layers/{name}"}


def test_a_shader_layer_needs_no_trust_and_renders_on_the_gpu(qapp, project):
    entry = {**write_shader(project, HALVE_SHADER), "amount": 0.25}
    layer = create_layer_from_dict(entry)
    assert isinstance(layer, custom_layer.ShaderLayer) and layer.amount == 0.25
    assert layer.to_dict() == entry and type(layer).__doc__ == "Halves the color."
    darker = adjusted(layer, make_solid_image(4, 4, RED))
    assert abs(int(darker[0, 0, 2]) - 232 * 0.75) <= 1


def test_editing_a_shader_renders_the_new_code(qapp, project):
    entry = write_shader(project, HALVE_SHADER)
    before = adjusted(create_layer_from_dict(entry), make_solid_image(4, 4, RED))
    write_shader(project, HALVE_SHADER.replace("(1.0 - u_amount)", "0.0"))
    after = adjusted(create_layer_from_dict(entry), make_solid_image(4, 4, RED))
    assert before[0, 0, 2] > 100 and after[0, 0, 2] == 0


@pytest.mark.parametrize("changes, problem", [
    ([("color.a);\n}", "color.a)\n}")], "does not compile: line 9"),  # the '}' after the missing ';'
    ([("uniform float u_amount;", "uniform float u_amount;\nuniform float u_glow;"),
      ("(1.0 - u_amount)", "(1.0 - u_amount - u_glow)")], "no @prop for u_glow"),
    ([("min=0 max=1", "low=0")], "line 3: unknown @prop option 'low'"),
    ([("// @layer Halve Test\n", "")], "needs a '// @layer <Layer Type>' line"),
])
def test_a_broken_shader_is_a_placeholder_naming_the_problem(qapp, project, changes, problem):
    code = HALVE_SHADER
    for change in changes:
        code = code.replace(*change)
    layer = create_layer_from_dict(write_shader(project, code))
    assert isinstance(layer, ScriptPlaceholderLayer) and problem in layer.PROBLEM, layer.PROBLEM
    image = make_solid_image(4, 4, RED)
    assert np.array_equal(adjusted(layer, image), image_array(image))  # passes the image through


# --- Templates and the quick-add palette ----------------------------------------------

def test_templates_make_numbered_layers_that_run(qapp, project):
    python_ref = custom_layer.new_script_from_template(".py")
    shader_ref = custom_layer.new_script_from_template(".frag")
    assert (python_ref, shader_ref) == ("layers/custom_1.py", "layers/custom_2.frag")
    python_layer = custom_layer.layer_class_for_script(python_ref)(script=python_ref)
    shader_layer = custom_layer.layer_class_for_script(shader_ref)(script=shader_ref)
    assert isinstance(python_layer, CustomLayer) and python_layer.LAYER_TYPE == "Custom 1"  # trusted: SLIP wrote it
    assert isinstance(shader_layer, custom_layer.ShaderLayer) and shader_layer.LAYER_TYPE == "Custom 2"
    gray = make_solid_image(4, 4, (128, 128, 128, 255))
    for layer in (python_layer, shader_layer):
        warmed = adjusted(layer, gray)[0, 0]
        assert warmed[2] > 128 > warmed[0], layer.LAYER_TYPE  # red up, blue down (BGRA)


def test_templates_need_a_saved_project(qapp, project):
    custom_layer.set_project_dir(None)
    with pytest.raises(ValueError, match="Save the project first"):
        custom_layer.new_script_from_template(".py")


def test_typing_custom_and_enter_starts_a_python_layer_in_vscode(window, project, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    opened = []
    monkeypatch.setattr(window, "open_in_vscode", opened.append)
    palette = window.quick_add_palette
    palette.show_palette()
    QTest.keyClicks(palette.search_edit, "custom")
    labels = [palette.list_widget.item(row).data(Qt.UserRole).label for row in range(palette.list_widget.count())]
    assert labels[:2] == ["Custom (Python)", "Custom (GLSL)"]
    QTest.keyClick(palette, Qt.Key_Return)
    (layer,) = window.layer_tree.all_layers()
    assert isinstance(layer, CustomLayer) and layer.script == "layers/custom_1.py"
    assert opened == [str(project / "layers" / "custom_1.py")]
