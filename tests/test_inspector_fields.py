"""Inspector uses the standardized field editors for paired dimensions."""

from slip.core.layer_tree import LayerTree
from slip.ui.field_editors.vector_edit import Vector2Edit
from slip.ui.inspector import Inspector


def test_canvas_dimensions_use_vector2_edit(qapp):
    tree = LayerTree(64, 48)
    inspector = Inspector()
    inspector.set_output_texture(tree.active_output)
    assert isinstance(inspector.out_size_edit, Vector2Edit)
    assert not hasattr(inspector, "out_w_spin")
    assert inspector.out_size_edit.spin_x.value() == 64.0
    assert inspector.out_size_edit.spin_y.value() == 48.0
