"""Preferences: declared once, saved only when overridden (edited, or away from the default),
in editor and project scopes."""

import pytest
import yaml
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QComboBox

from slip.chat.worker import DEFAULT_MODEL  # registers the chat preferences
from slip.core import preferences
from slip.core.layer_tree import LayerTree
from slip.core.preferences import EDITOR, PREFERENCES, PROJECT, EditorPreferences
from slip.core.texture_format import TextureFormat
from slip.ui.preferences_window import PreferencesWindow
from slip.ui.stray_window_guard import show_standalone


def test_every_preference_declares_a_valid_default_and_description():
    for pref in PREFERENCES:
        assert pref.scope in (EDITOR, PROJECT)
        assert pref.description, pref.key
        assert pref.validate(pref.default) is None, pref.key


def test_editor_file_holds_only_overridden_values(tmp_path):
    path = tmp_path / "preferences.yaml"
    prefs = EditorPreferences(path)
    prefs.set("chat.max_changes", 8)
    prefs.set("renderer.use_gpu", True)  # the default: not written
    assert yaml.safe_load(path.read_text()) == {"chat": {"max_changes": 8}}
    assert EditorPreferences(path).get("chat.max_changes") == 8
    prefs.reset("chat.max_changes")
    assert path.read_text() == ""


def test_invalid_values_fail_fast_and_bad_file_values_fall_back(tmp_path):
    path = tmp_path / "preferences.yaml"
    prefs = EditorPreferences(path)
    with pytest.raises(ValueError):
        prefs.set("chat.max_image_size", 99999)
    with pytest.raises(ValueError):
        prefs.set("chat.model", "retired-model")
    path.write_text("chat:\n  model: retired-model\n")
    assert EditorPreferences(path).get("chat.model") == DEFAULT_MODEL


def test_keys_of_unloaded_modules_survive_a_save(tmp_path):
    path = tmp_path / "preferences.yaml"
    path.write_text("plugin:\n  speed: 3\n")
    prefs = EditorPreferences(path)
    prefs.set("chat.max_changes", 4)
    assert yaml.safe_load(path.read_text()) == {"chat": {"max_changes": 4}, "plugin": {"speed": 3}}


def test_values_move_once_from_qsettings(tmp_path):
    stored = QSettings()
    stored.setValue("chat/max_changes", 32)
    stored.setValue("renderer/use_gpu", "false")
    stored.setValue("recent_files", ["a.slip"])
    prefs = EditorPreferences(tmp_path / "preferences.yaml")
    assert prefs.get("chat.max_changes") == 32
    assert prefs.get("renderer.use_gpu") is False
    assert prefs.get("files.recent") == ["a.slip"]
    assert not stored.contains("chat/max_changes")


def test_project_preferences_save_in_the_project_and_drive_the_default_format():
    tree = LayerTree(8, 8)
    tree.set_project_preference("textures.bit_depth", 16)
    assert tree.default_texture_format == TextureFormat(bit_depth=16)
    assert tree.active_output.texture_format.bit_depth == 16
    data = tree.to_dict()
    assert data["preferences"] == {"textures": {"bit_depth": 16}}

    restored = LayerTree(8, 8)
    restored.from_dict(data)
    assert restored.project_preference("textures.bit_depth") == 16
    tree.set_project_preference("textures.bit_depth", 8)  # set back to the default: still an override
    assert tree.to_dict()["preferences"] == {"textures": {"bit_depth": 8}}
    tree.clear_project_preference("textures.bit_depth")
    assert "preferences" not in tree.to_dict()


def test_an_edited_editor_preference_stays_saved_at_its_default(tmp_path):
    path = tmp_path / "preferences.yaml"
    prefs = EditorPreferences(path)
    prefs.mark_override("renderer.use_gpu")  # the user edits it without changing the value
    assert prefs.is_overridden("renderer.use_gpu")
    assert yaml.safe_load(path.read_text()) == {"renderer": {"use_gpu": True}}
    prefs.set("chat.max_changes", 8)
    prefs.set("chat.max_changes", 16)  # back to the default: still overridden
    assert EditorPreferences(path).is_overridden("chat.max_changes")
    prefs.reset("chat.max_changes")
    assert not prefs.is_overridden("chat.max_changes")


def test_invalid_project_preferences_are_reported_by_validation():
    tree = LayerTree(8, 8)
    text = tree.to_yaml() + "preferences:\n  textures:\n    bit_depth: 12\n  chat:\n    model: x\n"
    problems = [e["problem"] for e in tree.validate_yaml(text)]
    assert any("bit_depth" in p for p in problems)
    assert any("unknown project preference 'chat.model'" in p for p in problems)


def test_window_edits_editor_and_project_preferences(qapp):
    tree = LayerTree(8, 8)
    committed = []
    window = PreferencesWindow(tree, committed.append)
    show_standalone(window)
    combo_texts = {combo.currentText() for combo in window.findChildren(QComboBox)}
    assert {DEFAULT_MODEL, "RGBA", "8", "sRGB"} <= combo_texts  # editor and project rows, current values
    window._set_project("textures.color_space", "Linear")
    assert tree.default_texture_format.color_space == "Linear"
    assert committed == ["Set textures.color_space"]
    window._set_project("textures.color_space", "Linear")  # unchanged: no extra undo step
    assert committed == ["Set textures.color_space"]
    preferences.editor().set("chat.max_changes", 2)
    window.close()
