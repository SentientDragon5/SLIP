"""Inspector uses the standardized field editors for paired dimensions."""

import pytest
from slip.core.layer_tree import LayerTree
from slip.ui.field_editors.vector_edit import Vector2Edit
from slip.ui.inspector import Inspector
from slip.ui.stray_window_guard import show_standalone


def test_canvas_dimensions_use_vector2_edit(qapp):
    tree = LayerTree(64, 48)
    inspector = Inspector()
    inspector.set_output_texture(tree.active_output)
    assert isinstance(inspector.out_size_edit, Vector2Edit)
    assert not hasattr(inspector, "out_w_spin")
    assert inspector.out_size_edit.spin_x.value() == 64.0
    assert inspector.out_size_edit.spin_y.value() == 48.0


@pytest.mark.parametrize("panel_width", [200, 260])
def test_every_layer_inspector_fits_without_horizontal_scrolling(qapp, panel_width):
    from slip.core.layer_tree import LayerTree
    from slip.layers import discover_layer_types
    from slip.ui.inspector import Inspector

    inspector = Inspector()
    inspector.layer_tree = LayerTree(64, 64)
    inspector.resize(panel_width, 900)
    show_standalone(inspector)
    overflowing = []
    for layer_class in discover_layer_types():
        if layer_class.__name__ == "OutputTextureLayer":
            continue
        inspector.set_layer(layer_class())
        qapp.processEvents()
        if inspector.content.width() > inspector.scroll_area.viewport().width():
            overflowing.append(layer_class.__name__)
    inspector.close()
    assert overflowing == []
