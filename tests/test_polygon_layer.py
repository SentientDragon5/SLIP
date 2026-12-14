"""Polygon layer: coverage, validation, YAML and the Edit Points tool (goldens in test_gpu_render.py)."""

import pytest
from PySide6.QtCore import Qt

from helpers import rendered
from test_canvas_tools import click, drag, window  # noqa: F401  (the canvas window fixture and mouse helpers)
from slip.layers import create_layer_from_dict
from slip.layers.polygon_layer import MAX_POINTS, PolygonLayer

SQUARE = [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]]


def polygon(**settings) -> PolygonLayer:
    return create_layer_from_dict({"name": "P", "type": "polygon", "size": [40, 40], **settings})


def alpha(layer):
    return rendered(layer, 40, 40)[..., 3]


def test_a_unit_square_fills_its_frame():
    assert (alpha(polygon(points=SQUARE)) == 1.0).all()
    inset = alpha(polygon(points=[[0.25, 0.25], [0.75, 0.25], [0.75, 0.75], [0.25, 0.75]]))
    assert inset[20, 20] == 1.0 and inset[20, 10] == 1.0 and inset[20, 9] == 0.0  # edge on the pixel boundary


def test_crossing_edges_use_even_odd():
    bow_tie = alpha(polygon(points=[[0.0, 0.0], [1.0, 1.0], [1.0, 0.0], [0.0, 1.0]]))
    assert bow_tie[20, 30] == 1.0  # inside the right wing
    assert bow_tie[5, 20] == 0.0  # above the crossing


@pytest.mark.parametrize("points, message", [
    ([[0, 0], [1, 1]], "3 to"),
    ([[0, 0]] * (MAX_POINTS + 1), "3 to"),
    ([[0, 0], [1, 1], [1]], "pairs"),
    ("square", "pairs"),
])
def test_bad_points_raise(points, message):
    with pytest.raises(ValueError, match=message):
        polygon(points=points)


def test_points_round_trip_through_yaml_and_clone():
    layer = polygon(points=[[0.1, 0.2], [0.9, 0.3], [0.5, 0.95], [0.2, 0.8]])
    again = create_layer_from_dict(layer.to_dict())
    assert again.points == layer.points
    copy = layer.clone()
    copy.points[0][0] = 0.5
    assert layer.points[0][0] == 0.1


# --- Gizmo vertex editing --------------------------------------------------

DOC_W, DOC_H = 100, 100


@pytest.fixture
def square(window):
    """A square polygon in the 200 x 100 window canvas: vertices at document (80, 30), (120, 30), (120, 70), (80, 70)."""
    layer = polygon(points=[[0.25, 0.25], [0.75, 0.25], [0.75, 0.75], [0.25, 0.75]], size=[80, 80])
    window.add_layer(layer)
    window.canvas.tools.set_tool("polygon_points")
    return layer


def test_polygon_layer_offers_the_edit_points_tool_after_the_transform_tools(window, square):
    groups = [[tool.NAME for tool in group] for group in window.canvas.tools.tool_groups()]
    assert groups == [["select"], ["move", "rotate", "scale", "pivot"], ["polygon_points"]]


def test_dragging_a_vertex_moves_only_that_vertex(window, square):
    drag(window, (80, 30), (70, 26))
    flat = [value for point in square.points for value in point]
    assert flat == pytest.approx([0.125, 0.2, 0.75, 0.25, 0.75, 0.75, 0.25, 0.75], abs=0.01)
    assert (square.x, square.y) == (0.0, 0.0)


def test_dragging_a_vertex_of_a_rotated_layer_follows_the_mouse(window, square):
    square.rotation = 90.0  # about the center (100, 50): vertex 0 sits top right, at (120, 30)
    drag(window, (120, 30), (130, 30))
    assert square.points[0] == pytest.approx([0.25, 0.125], abs=0.01)


def test_a_dragged_vertex_snaps_to_the_canvas_center(window, square):
    drag(window, (80, 30), (99, 26))
    assert square.points[0][0] == pytest.approx(0.5, abs=0.001)


def test_clicking_an_edge_adds_a_vertex_and_drags_it(window, square):
    drag(window, (90, 30), (90, 20))
    assert len(square.points) == 5
    assert square.points[1] == pytest.approx([0.375, 0.125], abs=0.01)
    assert square.points[0] == [0.25, 0.25] and square.points[2] == [0.75, 0.25]


def test_ctrl_click_removes_a_vertex_but_keeps_three(window, square):
    click(window, 120, 70, Qt.ControlModifier)
    assert square.points == [[0.25, 0.25], [0.75, 0.25], [0.25, 0.75]]
    click(window, 80, 30, Qt.ControlModifier)
    assert len(square.points) == 3


def test_an_edit_is_one_undo_step(window, square):
    drag(window, (80, 30), (70, 26))
    assert window.undo_stack.undoText() == f"Edit Points {square.name}"
    window.undo_stack.undo()
    assert square.points[0] == [0.25, 0.25]


def test_the_overlay_follows_the_active_tool(window, square):
    overlay = window.canvas.tools.tool.overlay
    assert overlay.isVisible() and len(overlay._vertices) == 4
    window.canvas.tools.set_tool("select")
    assert not overlay.isVisible()


def test_inspector_has_a_row_per_vertex_and_edits_move_them(qapp):
    from slip.ui.field_editors import Vector2Edit

    layer = polygon(points=[[0, 0], [1, 0], [1, 1], [0, 1]])
    widget = layer.create_inspector_widget()
    vertex_edits = [edit for edit in widget.findChildren(Vector2Edit) if edit.spin_x.singleStep() == 0.01]
    assert [(edit.spin_x.value(), edit.spin_y.value()) for edit in vertex_edits] == [(0, 0), (1, 0), (1, 1), (0, 1)]
    vertex_edits[2].spin_x.setValue(0.5)
    assert layer.points[2] == [0.5, 1.0] and layer.is_overridden("points")
    layer.points.append([0.5, 0.5])  # a vertex added on the canvas adds a row
    layer.changed.emit()
    assert len([e for e in widget.findChildren(Vector2Edit) if e.spin_x.singleStep() == 0.01]) == 5
