"""The project's first image becomes an output texture sized to it."""

from helpers import BLUE, make_solid_image
from slip.core.layer_tree import LayerTree
from slip.layers.import_layer import ImportLayer
from slip.ui.variables_panel import VariablesPanel


def _image_file(tmp_path, name, width, height):
    path = tmp_path / name
    make_solid_image(width, height, BLUE).save(str(path))
    return str(path)


def test_first_image_creates_an_output_with_it(qapp, tmp_path):
    tree = LayerTree()
    panel = VariablesPanel(tree)
    panel.add_texture_variables([_image_file(tmp_path, "first.png", 40, 24)])

    assert len(tree.output_textures) == 1
    output = tree.active_output
    assert (output.width, output.height) == (40, 24)
    assert [type(layer) for layer in output.layers] == [ImportLayer]


def test_first_image_fills_an_empty_existing_output(qapp, tmp_path):
    tree = LayerTree(512, 512)
    panel = VariablesPanel(tree)
    panel.add_texture_variables([_image_file(tmp_path, "first.png", 40, 24)])
    assert len(tree.output_textures) == 1
    assert (tree.active_output.width, len(tree.active_output.layers)) == (40, 1)


def test_later_images_are_only_texture_variables(qapp, tmp_path):
    tree = LayerTree()
    panel = VariablesPanel(tree)
    panel.add_texture_variables([
        _image_file(tmp_path, "first.png", 40, 24), _image_file(tmp_path, "second.png", 8, 8),
    ])
    assert len(tree.output_textures) == 1 and len(tree.active_output.layers) == 1
    assert len(tree.texture_variable_groups) == 2
