"""Tests for the batch output-texture export model: export flags, target resolution, and per-output export."""

import os

from PySide6.QtGui import QImage

from helpers import BLUE, RED, image_array, make_solid_image, render, render_final
from slip.core.layer_tree import LayerTree
from slip.core.project_io import ProjectIO
from slip.core.render_spec import RenderSpec
from slip.layers.crop_layer import CropLayer
from slip.layers.import_layer import ImportLayer


def make_tree_with_outputs() -> LayerTree:
    """Two 32x32 outputs, A (red, active) and B (blue), each with one image layer."""
    tree = LayerTree()
    out_a = tree.add_output_texture(name="A", width=32, height=32, group="Outputs")
    out_a.layers = [ImportLayer(image=make_solid_image(32, 32, RED))]
    out_b = tree.add_output_texture(name="B", width=32, height=32, group="Outputs")
    out_b.layers = [ImportLayer(image=make_solid_image(32, 32, BLUE))]
    return tree


def test_output_export_flags_default_and_roundtrip():
    tree = LayerTree()
    out = tree.add_output_texture(name="A", group="Outputs")
    assert out.exports is True
    assert out.dims_manual is False

    data = out.to_dict()
    assert "exports" not in data and "dims_manual" not in data  # defaults are not serialized

    out.exports = False
    out.dims_manual = True
    restored = LayerTree()
    restored.from_dict(tree.to_dict())
    roundtripped = next(o for o in restored.output_textures if o.name == "A")
    assert roundtripped.exports is False
    assert roundtripped.dims_manual is True


def test_export_targets_single_output_is_project_sibling():
    tree = LayerTree()
    tree.add_output_texture(name="A", group="Outputs")
    project_path = os.path.abspath(os.path.join("proj", "my_project.slip"))
    targets = tree.get_export_targets(project_path)
    assert len(targets) == 1
    out, path = targets[0]
    assert out.name == "A"
    assert path == os.path.abspath(os.path.join("proj", "my_project.png"))


def test_export_targets_multiple_outputs_use_export_folder():
    tree = make_tree_with_outputs()
    project_path = os.path.abspath(os.path.join("proj", "my_project.slip"))
    targets = tree.get_export_targets(project_path)
    assert len(targets) == 2
    folder = os.path.abspath(os.path.join("proj", "my_project_export"))
    assert targets[0] == (tree.output_textures[0], os.path.join(folder, "A.png"))
    assert targets[1] == (tree.output_textures[1], os.path.join(folder, "B.png"))


def test_export_targets_explicit_path_wins_and_resolves_relative():
    tree = make_tree_with_outputs()
    explicit = os.path.abspath(os.path.join("proj", "custom.png"))
    tree.output_textures[0].export_path = explicit
    tree.output_textures[1].export_path = "rel/out.png"

    project_path = os.path.abspath(os.path.join("proj", "my_project.slip"))
    targets = dict(tree.get_export_targets(project_path))
    by_name = {out.name: path for out, path in targets.items()}
    assert by_name["A"] == explicit
    assert by_name["B"] == os.path.abspath(os.path.join("proj", "rel", "out.png"))


def test_export_targets_exclude_non_exporting_outputs():
    tree = make_tree_with_outputs()
    tree.output_textures[1].exports = False
    targets = tree.get_export_targets(None)
    assert [out.name for out, _ in targets] == ["A"]


def test_export_targets_unsaved_project_defaults():
    tree = LayerTree()
    tree.add_output_texture(name="A", group="Outputs")
    targets = tree.get_export_targets(None)
    out, path = targets[0]
    assert out.name == "A"
    assert os.path.basename(path) == "output.png"


def test_export_image_specific_output(tmp_path):
    tree = make_tree_with_outputs()
    out_a = tree.output_textures[0]

    path = str(tmp_path / "a.png")
    assert ProjectIO.export_image(tree, path, output_tex=out_a)

    img = QImage(path)
    assert not img.isNull()
    assert (img.width(), img.height()) == (32, 32)
    # Center pixel is red (stored BGRA), proving the non-active output was rendered.
    assert tuple(image_array(img)[16, 16]) == RED


def test_dims_manual_blocks_live_canvas_update():
    tree = LayerTree()
    out = tree.add_output_texture(name="A", width=32, height=32, group="Outputs")
    layer = ImportLayer(image=make_solid_image(64, 48, RED))
    tree.add_layer(layer)
    assert (tree.width, tree.height) == (64, 48)  # auto-sized to largest layer

    out.dims_manual = True
    out.width, out.height = 10, 10
    tree.update_live_canvas_dimensions()
    assert (tree.width, tree.height) == (10, 10)


def test_effective_dimensions_with_visible_crop():
    tree = LayerTree()
    out = tree.add_output_texture(name="A", width=64, height=64, group="Outputs")
    out.layers = [ImportLayer(image=make_solid_image(64, 64, RED))]

    crop = CropLayer(width=32, height=16)
    out.layers.insert(0, crop)
    assert out.get_effective_dimensions() == (32, 16)
    assert out.get_visible_crop() is crop

    crop.visible = False
    assert out.get_visible_crop() is None
    assert out.get_effective_dimensions() == (64, 64)


def _crop_then_upscale_output(upscale_above_crop: bool):
    """A 64x64 image, cropped to 32x32, upscaled 2x, on a document-sized canvas."""
    from slip.layers.upscale_layer import UpscaleLayer

    tree = LayerTree()
    out = tree.add_output_texture(name="A", width=64, height=64, group="Outputs")
    image, crop, upscale = ImportLayer(image=make_solid_image(64, 64, RED)), CropLayer(width=32, height=32), UpscaleLayer(scale_x=2.0, scale_y=2.0)
    out.layers = [upscale, crop, image] if upscale_above_crop else [crop, upscale, image]
    return out


def test_upscale_after_crop_is_twice_the_cropped_size():
    out = _crop_then_upscale_output(upscale_above_crop=True)
    assert out.get_effective_dimensions() == (64, 64)  # 64 -> crop 32 -> 2x


def test_crop_above_upscale_cuts_the_enlarged_image():
    out = _crop_then_upscale_output(upscale_above_crop=False)
    assert out.get_effective_dimensions() == (32, 32)  # 64 -> 2x 128 -> crop 32


def test_exported_pixels_match_the_effective_dimensions():
    for upscale_above_crop in (True, False):
        out = _crop_then_upscale_output(upscale_above_crop)
        spec = RenderSpec.from_layers(out.layers, out.width, out.height)
        img = render_final(spec)
        assert (img.width(), img.height()) == out.get_effective_dimensions()
        assert tuple(image_array(img)[img.height() // 2, img.width() // 2]) == RED


def test_upscale_without_crop_exports_the_larger_size():
    from slip.layers.upscale_layer import UpscaleLayer

    spec = RenderSpec.from_layers([UpscaleLayer(scale_x=2.0, scale_y=1.5), ImportLayer(image=make_solid_image(16, 16, RED))], 16, 16)
    img = render_final(spec)
    assert (img.width(), img.height()) == (32, 24)
    assert (render(spec).width(), render(spec).height()) == (16, 16)  # the viewport keeps the document size


def test_ico_export_holds_every_size_up_to_the_output(qapp, tmp_path):
    from PySide6.QtGui import QImageReader

    tree = LayerTree()
    out = tree.add_output_texture(name="Icon", width=64, height=64, group="Outputs")
    out.layers = [ImportLayer(image=make_solid_image(64, 64, RED))]
    path = str(tmp_path / "icon.ico")
    assert ProjectIO.export_output(tree, out, path)
    reader = QImageReader(path)
    sizes = []
    for index in range(reader.imageCount()):
        reader.jumpToImage(index)
        sizes.append(reader.read().width())
    assert sizes == [16, 24, 32, 48, 64]


def test_headless_export_writes_every_target(qapp, tmp_path):
    from slip.app import export_projects

    project = tmp_path / "project.slip"
    project.write_text(
        "Outputs:\n"
        "  - name: Shape\n    type: output_vector\n    export_path: shape.svg\n    width: 32\n    height: 32\n"
        "    layers:\n      - name: Box\n        type: rect\n        size: [16, 16]\n"
        "  - name: Picture\n    type: output_texture\n    export_path: shape.ico\n    width: 32\n    height: 32\n"
        "    layers:\n      - name: Shape (RT)\n        type: render_texture\n        output_name: Shape\n",
        encoding="utf-8",
    )
    assert export_projects([str(project)]) == 0
    assert "<path" in (tmp_path / "shape.svg").read_text(encoding="utf-8")
    assert (tmp_path / "shape.ico").stat().st_size > 0
    assert export_projects([]) == 2
