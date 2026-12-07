"""Export settings: compression and quality per Output Texture, their defaults (high quality,
lossy where the format allows), YAML, and the inspector rows for the format being written."""

import os

import pytest
from PySide6.QtGui import QImage

from helpers import BLUE, RED, make_solid_image
from slip.core.layer_tree import LayerTree
from slip.core.output_texture import OutputVector
from slip.core.project_io import ProjectIO
from slip.layers.import_layer import ImportLayer
from slip.layers.shape_layer import ShapeLayer


def make_tree() -> LayerTree:
    """One 256x256 output: a red field with a blue disk, a picture that compresses well."""
    tree = LayerTree()
    out = tree.add_output_texture(name="Card", width=256, height=256, group="Outputs")
    disk = ShapeLayer.from_dict({"name": "Disk", "size": [160, 160], "color": "#0000FF"})
    out.layers = [disk, ImportLayer(image=make_solid_image(256, 256, RED))]
    return tree


def export(tree, path) -> int:
    assert ProjectIO.export_output(tree, tree.output_textures[0], str(path))
    return os.path.getsize(path)


def test_png_defaults_to_the_smallest_level_and_stays_lossless(tmp_path):
    tree = make_tree()
    out = tree.output_textures[0]
    smallest = export(tree, tmp_path / "default.png")
    out.set_export_setting("png_compression", 0)
    stored = export(tree, tmp_path / "stored.png")
    assert smallest * 20 < stored  # level 0 stores the raw pixels
    assert QImage(str(tmp_path / "default.png")) == QImage(str(tmp_path / "stored.png"))


def test_jpeg_and_webp_quality_and_lossless_webp(tmp_path):
    tree = make_tree()
    out = tree.output_textures[0]
    high = export(tree, tmp_path / "high.jpg")
    out.set_export_setting("quality", 20)
    assert export(tree, tmp_path / "low.jpg") < high

    export(tree, tmp_path / "lossy.webp")
    out.set_export_setting("webp_lossless", True)
    export(tree, tmp_path / "exact.webp")
    export(tree, tmp_path / "exact.png")
    reference = QImage(str(tmp_path / "exact.png")).convertToFormat(QImage.Format_ARGB32)
    assert QImage(str(tmp_path / "exact.webp")).convertToFormat(QImage.Format_ARGB32) == reference
    assert QImage(str(tmp_path / "lossy.webp")).convertToFormat(QImage.Format_ARGB32) != reference


def test_edited_settings_round_trip_even_at_their_default():
    tree = make_tree()
    out = tree.output_textures[0]
    assert "export" not in out.to_dict()
    out.set_export_setting("quality", 90)  # edited, though it is the default
    out.set_export_setting("png_compression", 4)
    assert out.to_dict()["export"] == {"quality": 90, "png_compression": 4}

    restored = LayerTree()
    restored.from_dict(tree.to_dict())
    assert restored.output_textures[0].export_overrides == {"quality": 90, "png_compression": 4}

    data = tree.to_dict()
    del data["Outputs"][0]["export"]
    tree.from_dict(data)  # removed from the YAML: back to the defaults
    assert tree.output_textures[0].export_overrides == {}
    assert tree.output_textures[0].export_settings()["quality"] == 90


@pytest.mark.parametrize("name, value", [("speed", 1), ("quality", 101), ("png_compression", 2.5),
                                         ("webp_lossless", "yes"), ("tiff_compression", "Zip")])
def test_bad_settings_fail(name, value):
    out = make_tree().output_textures[0]
    with pytest.raises(ValueError):
        out.set_export_setting(name, value)


def test_an_output_vector_has_no_compression():
    with pytest.raises(ValueError, match="SVG"):
        OutputVector().set_export_setting("quality", 50)


# --- Inspector ---------------------------------------------------------------------------------

@pytest.fixture
def window(qapp, tmp_path):
    from slip.ui.main_window import SlipMainWindow

    window = SlipMainWindow()
    window.show()
    out = window.layer_tree.add_output_texture(name="Card", width=64, height=64, group="Outputs")
    out.layers = [ImportLayer(image=make_solid_image(64, 64, BLUE))]
    yield window, out
    window.undo_stack.setClean()
    window.close()


def shown_settings(window) -> list[str]:
    inspector = window.inspector
    return [] if inspector.out_compression_box.isHidden() else list(inspector._shown_export_settings)


def test_inspector_shows_the_settings_of_the_format_written(window, tmp_path, qapp):
    window, out = window
    window.inspector._current_output_tex = out
    for path, expected in ((None, ["png_compression"]),
                           ("card.jpg", ["quality", "jpeg_progressive", "jpeg_optimize"]),
                           ("card.webp", ["webp_lossless", "quality"])):
        out.export_path = str(tmp_path / path) if path else None
        window.inspector._rebuild_compression_rows()
        assert shown_settings(window) == expected

    out.set_export_setting("webp_lossless", True)
    window.inspector._commit_export_settings()
    assert shown_settings(window) == ["webp_lossless"]  # Lossless does not use Quality
    assert window.undo_stack.undoText() == "Set Export Settings (Card)"


def test_editing_a_row_overrides_and_its_reset_arrow_clears(window, qapp):
    from slip.ui.field_editors.spinbox import DraggableDoubleSpinBox
    from slip.ui.inspector_widgets import ResetButton

    window, out = window
    window.inspector._current_output_tex = out
    window.inspector._rebuild_compression_rows()
    rows = window.inspector.out_compression_rows
    assert out.export_overrides == {}  # building the rows edits nothing
    spin = rows.findChild(DraggableDoubleSpinBox)
    spin.setValue(3)
    spin.userEdited.emit()
    assert out.export_overrides == {"png_compression": 3}
    reset = rows.findChild(ResetButton)
    assert reset.isVisibleTo(rows)
    reset.click()
    assert out.export_overrides == {} and out.export_settings()["png_compression"] == 9
