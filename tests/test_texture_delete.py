"""Delete Texture: the texture, the layers drawing it in every output, after a confirmation."""

import os

from PySide6.QtWidgets import QMessageBox

from helpers import RED, make_solid_image
from slip.core.layer_tree import LayerTree
from slip.layers.group_layer import GroupLayer
from slip.layers.import_layer import ImportLayer
from slip.layers.rect_layer import RectLayer
from slip.ui.variables_panel import VariablesPanel


def _tree_using_texture(tmp_path) -> tuple[LayerTree, str]:
    """Two outputs drawing one texture file (one inside a group), plus a rect that stays."""
    path = str(tmp_path / "brick.png")
    make_solid_image(8, 8, RED).save(path)
    tree = LayerTree()
    first = tree.add_output_texture(name="A", width=8, height=8)
    group = GroupLayer(name="Group")
    group.layers = [ImportLayer.from_file(path)]
    first.layers = [RectLayer(name="Keep"), group]
    second = tree.add_output_texture(name="B", width=8, height=8)
    second.layers = [ImportLayer.from_file(path)]
    tree.set_fake_user(path, True)
    return tree, path


def test_remove_texture_takes_its_layers_out_of_every_output(qapp, tmp_path):
    tree, path = _tree_using_texture(tmp_path)
    assert len(tree.texture_users(path)) == 2
    assert tree.remove_texture(path) == 2
    assert tree.texture_users(path) == []
    assert not tree.has_fake_user(path)
    first, second = tree.output_textures
    assert [layer.name for layer in first.layers] == ["Keep", "Group"] and first.layers[1].layers == []
    assert second.layers == []
    assert os.path.isfile(path)  # the file on disk stays
    assert "brick.png" not in tree.to_yaml()


def test_delete_asks_first_and_cancel_keeps_the_texture(qapp, tmp_path, monkeypatch):
    tree, path = _tree_using_texture(tmp_path)
    panel = VariablesPanel(tree)
    committed = []
    monkeypatch.setattr(panel, "_commit_undo", committed.append)
    questions = []

    def answer(choice):
        def ask(_parent, _title, text, *_args):
            questions.append(text)
            return choice
        return ask

    monkeypatch.setattr(QMessageBox, "question", answer(QMessageBox.Cancel))
    panel._on_texture_delete_requested(path)
    assert len(tree.texture_users(path)) == 2 and committed == []
    assert "2 layers use it" in questions[0]

    monkeypatch.setattr(QMessageBox, "question", answer(QMessageBox.Yes))
    panel._on_texture_delete_requested(path)
    assert tree.texture_users(path) == [] and committed == ["Delete Texture (brick.png)"]
