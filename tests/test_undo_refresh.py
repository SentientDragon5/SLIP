"""
SLIP Undo/Redo Refresh Tests: undo/redo must restore document state AND
re-trigger the canvas preview refresh path (regression guard for stale
previews after Ctrl+Z).
"""

import pytest
from PySide6.QtWidgets import QApplication

from helpers import BLUE, GREEN, make_solid_image
from slip.layers.exposure_layer import ExposureLayer
from slip.layers.import_layer import ImportLayer
from slip.ui.main_window import SlipMainWindow


@pytest.fixture
def main_window(qapp):
    """Offscreen main window with one output texture ready to receive layers."""
    win = SlipMainWindow()
    win.layer_tree.add_output_texture("Undo Test", width=32, height=32)
    yield win
    win.undo_stack.clear()  # avoid the modal save-changes prompt on close
    win.close()
    win.deleteLater()


@pytest.fixture
def preview_spy(main_window):
    """Count canvas preview refreshes after setup (undo restore must add more)."""
    win = main_window
    renders = []
    original = win.canvas.render_composite

    def spy(*args, **kwargs):
        renders.append(1)
        return original(*args, **kwargs)

    win.canvas.render_composite = spy
    return win, renders


def _setup_exposure_layer(win):
    layer = ExposureLayer(name="exp", exposure=0.3)
    win.layer_tree.add_layer(layer)
    win.commit_undo("Setup")
    return layer


def test_property_change_undo_restores_and_refreshes(preview_spy):
    win, renders = preview_spy
    _setup_exposure_layer(win)
    layer = win.layer_tree.all_layers()[0]
    renders.clear()

    layer.exposure = 0.9
    win.commit_undo("Modify Exposure")
    renders.clear()

    win.undo_stack.undo()

    assert win.layer_tree.all_layers()[0].exposure == pytest.approx(0.3)
    assert renders, "undo of a property change must refresh the canvas preview"


def test_property_change_redo_restores_and_refreshes(preview_spy):
    win, renders = preview_spy
    _setup_exposure_layer(win)
    layer = win.layer_tree.all_layers()[0]
    layer.exposure = 0.9
    win.commit_undo("Modify Exposure")

    win.undo_stack.undo()
    assert win.layer_tree.all_layers()[0].exposure == pytest.approx(0.3)
    renders.clear()

    win.undo_stack.redo()

    assert win.layer_tree.all_layers()[0].exposure == pytest.approx(0.9)
    assert renders, "redo must refresh the canvas preview"


def test_transform_undo_restores_and_refreshes(preview_spy):
    win, renders = preview_spy
    layer = ImportLayer(image=make_solid_image(16, 16, BLUE), name="img")
    win.layer_tree.add_layer(layer)
    win.commit_undo("Add Layer")
    renders.clear()

    layer.x = 5.0
    win.commit_undo("Move Layer")
    renders.clear()

    layer.x = 9.0
    win.commit_undo("Move Layer Again")
    win.undo_stack.undo()

    assert win.layer_tree.all_layers()[0].x == pytest.approx(5.0)
    assert renders, "undo of a transform must refresh the canvas preview"


def test_reorder_undo_restores_and_refreshes(preview_spy):
    win, renders = preview_spy
    win.layer_tree.add_layer(ImportLayer(image=make_solid_image(16, 16, BLUE), name="layer_a"))
    win.layer_tree.add_layer(ImportLayer(image=make_solid_image(16, 16, GREEN), name="layer_b"))
    win.commit_undo("Add Layers")
    renders.clear()

    names_before = [l.name for l in win.layer_tree.root_layers]
    win.layer_tree.move_layer(win.layer_tree.root_layers[0], 1)
    win.commit_undo("Reorder")
    assert [l.name for l in win.layer_tree.root_layers] != names_before

    win.undo_stack.undo()

    assert [l.name for l in win.layer_tree.root_layers] == names_before
    assert renders, "undo of a reorder must refresh the canvas preview"
