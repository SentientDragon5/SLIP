"""Projects as folders: layout, texture gathering, optional extras, old ZIP conversion."""

import zipfile
from pathlib import Path

import pytest
import yaml

from helpers import RED, make_solid_image
from slip.core import preferences, project_folder
from slip.core.layer_tree import LayerTree, OutputTexture
from slip.core.project_io import ProjectIO
from slip.layers.import_layer import ImportLayer


def _tree_with_image(image_path: Path) -> LayerTree:
    make_solid_image(4, 4, RED).save(str(image_path))
    tree = LayerTree(4, 4)
    out = OutputTexture(name="Main", width=4, height=4, layers=[ImportLayer.from_file(str(image_path))])
    tree.output_textures = [out]
    tree.set_active_output(out)
    return tree


def _rewrite_paths(node, rewrite):
    """Apply `rewrite` to every `path` value in a document dict, in place; returns the paths seen."""
    seen = []
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "path" and isinstance(value, str):
                seen.append(value)
                node[key] = rewrite(value)
            else:
                seen += _rewrite_paths(value, rewrite)
    elif isinstance(node, list):
        for item in node:
            seen += _rewrite_paths(item, rewrite)
    return seen


def _saved_paths(project_file: Path) -> set[str]:
    return set(_rewrite_paths(yaml.safe_load(project_file.read_text(encoding="utf-8")), lambda p: p))


@pytest.mark.parametrize(
    "chosen, expected",
    [("X/project.slip", "X/project.slip"), ("X/Name.slip", "X/Name/project.slip"), ("X/Name", "X/Name/project.slip")],
)
def test_project_file_for_a_chosen_path(chosen, expected):
    assert project_folder.project_file_for(chosen) == Path(expected)


def test_project_name_is_the_folder_for_a_project_file():
    assert project_folder.project_name("a/Cliff/project.slip") == "Cliff"
    assert project_folder.project_name("a/scene.yaml") == "scene"


def test_saving_creates_the_layout_and_gathers_textures(qapp, tmp_path):
    outside = tmp_path / "photos" / "red.png"
    outside.parent.mkdir()
    tree = _tree_with_image(outside)
    project_file = tmp_path / "Cliff" / project_folder.PROJECT_FILE

    assert ProjectIO.save_project(tree, str(project_file))

    project_dir = project_file.parent
    assert (project_dir / project_folder.CACHE_DIR).is_dir()
    assert (project_dir / ".gitignore").read_text(encoding="utf-8") == project_folder.GITIGNORE_TEXT
    assert (project_dir / "textures" / "red.png").is_file()
    assert _saved_paths(project_file) == {"textures/red.png"}
    assert not (project_dir / "agents.md").exists() and not (project_dir / ".git").exists()
    # The open document still points at the original image.
    (layer,) = tree.all_project_layers()
    assert Path(layer.file_path) == outside

    loaded = LayerTree(4, 4)
    assert ProjectIO.load_project(loaded, str(project_file))
    (loaded_layer,) = loaded.all_project_layers()
    assert Path(loaded_layer.file_path) == project_dir / "textures" / "red.png"


def test_same_named_different_textures_do_not_overwrite(qapp, tmp_path):
    first, second = tmp_path / "a" / "img.png", tmp_path / "b" / "img.png"
    first.parent.mkdir()
    second.parent.mkdir()
    tree = _tree_with_image(first)
    make_solid_image(4, 4, (0, 255, 0, 255)).save(str(second))
    tree.active_output.layers.append(ImportLayer.from_file(str(second)))
    project_file = tmp_path / "P" / project_folder.PROJECT_FILE

    assert ProjectIO.save_project(tree, str(project_file))
    assert _saved_paths(project_file) == {"textures/img.png", "textures/img_1.png"}


def test_new_project_extras_follow_the_preferences(qapp, tmp_path):
    preferences.editor().set("files.new_project_agents_md", True)
    tree = _tree_with_image(tmp_path / "red.png")
    project_file = tmp_path / "P" / project_folder.PROJECT_FILE

    assert ProjectIO.save_project(tree, str(project_file))
    assert (project_file.parent / "agents.md").is_file()
    assert any((project_file.parent / "docs" / "layers").glob("*.md"))


def _write_bundle(bundle: Path, manifest: dict, textures: dict[str, bytes]):
    with zipfile.ZipFile(bundle, "w") as archive:
        archive.writestr("project.yaml", yaml.safe_dump(manifest))
        for name, data in textures.items():
            archive.writestr(f"textures/{name}", data)


def test_convert_bundle_makes_a_folder_and_keeps_the_zip(qapp, tmp_path):
    image = tmp_path / "red.png"
    tree = _tree_with_image(image)
    manifest = yaml.safe_load(tree.to_yaml())
    _rewrite_paths(manifest, lambda p: "textures/red.png")
    bundle = tmp_path / "Old.slip"
    _write_bundle(bundle, manifest, {"red.png": image.read_bytes()})
    zip_bytes = bundle.read_bytes()

    assert project_folder.is_bundle(bundle)
    project_file = project_folder.convert_bundle(bundle)

    assert project_file == tmp_path / "Old" / project_folder.PROJECT_FILE
    assert bundle.read_bytes() == zip_bytes
    assert (project_file.parent / "textures" / "red.png").is_file()
    assert (project_file.parent / ".gitignore").is_file()
    assert project_folder.convert_bundle(bundle) == project_file  # converting again reopens it

    loaded = LayerTree(4, 4)
    assert ProjectIO.load_project(loaded, str(project_file))
    (layer,) = loaded.all_project_layers()
    assert Path(layer.file_path) == project_file.parent / "textures" / "red.png"


def test_convert_bundle_refuses_a_folder_that_is_not_a_project(tmp_path):
    bundle = tmp_path / "Old.slip"
    _write_bundle(bundle, {"outputs": []}, {})
    (tmp_path / "Old").mkdir()
    (tmp_path / "Old" / "notes.txt").write_text("mine", encoding="utf-8")
    with pytest.raises(ValueError, match="not a project"):
        project_folder.convert_bundle(bundle)


def test_load_project_rejects_an_unconverted_bundle(tmp_path):
    bundle = tmp_path / "Old.slip"
    _write_bundle(bundle, {"outputs": []}, {})
    with pytest.raises(ValueError, match="convert"):
        ProjectIO.load_project(LayerTree(4, 4), str(bundle))
