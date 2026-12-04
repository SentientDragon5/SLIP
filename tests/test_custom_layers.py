"""Custom layers: Python scripts referenced from YAML, run only once trusted."""

import numpy as np
import pytest
import yaml
from PySide6.QtCore import QSettings

from helpers import RED, image_array, make_solid_image
from slip.core.layer_tree import LayerTree, OutputTexture
from slip.core.project_io import ProjectIO
from slip.core.render_spec import RenderSpec
from slip.core.renderer import SlipRenderer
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
from slip.layers.image_math import bgra_view
from slip.layers.properties import Prop


class DarkenLayer(CustomLayer):
    """Scales the color channels down."""

    LAYER_TYPE = "Darken Test"
    PROPERTIES = (Prop("amount", "float", 0.5, "Fraction of brightness removed.", min=0.0, max=1.0),)

    def apply(self, img):
        pixels = bgra_view(img)
        pixels[:, :, :3] = (pixels[:, :, :3] * (1.0 - self.amount)).astype("uint8")
        return img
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
    ("class A(CustomLayer):\n    def apply(self, img): return img", "needs a LAYER_TYPE"),
    ("class A(CustomLayer):\n    LAYER_TYPE = 'A'", "needs an apply(self, img) method"),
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
    assert np.array_equal(image_array(layer.apply(image)), image_array(make_solid_image(4, 4, RED)))


def test_trusted_script_runs_with_its_declared_properties(qapp, project):
    _trust(project)
    layer = create_layer_from_dict(dict(LAYER_ENTRY))
    assert isinstance(layer, CustomLayer) and layer.amount == 0.25
    assert layer.to_dict() == LAYER_ENTRY
    darker = image_array(layer.apply(make_solid_image(4, 4, RED)))
    assert darker[0, 0, 2] == int(232 * 0.75)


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
    rendered = image_array(SlipRenderer.render(spec, include_background=False))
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
