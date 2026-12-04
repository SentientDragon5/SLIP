"""Polygon layer: distance, validation, YAML and the gizmo's vertex editing (GPU parity in test_gpu_parity.py)."""

import numpy as np
import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtWidgets import QGraphicsSceneMouseEvent

from slip.core.layer_tree import LayerTree
from slip.layers import create_layer_from_dict
from slip.layers.polygon_layer import MAX_POINTS, PolygonLayer

SQUARE = [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]]


def polygon(**settings) -> PolygonLayer:
    return create_layer_from_dict({"name": "P", "type": "polygon", "size": [40, 40], **settings})


def distance_at(layer, x, y, frame=40.0):
    return float(layer.shape_distance(np.array([x]), np.array([y]), frame, frame)[0])


def test_square_distance_is_negative_inside_and_exact():
    square = polygon(points=SQUARE)
    assert distance_at(square, 20, 20) == pytest.approx(-20.0)
    assert distance_at(square, 10, 20) == pytest.approx(-10.0)
    assert distance_at(square, 45, 20) == pytest.approx(5.0)
    assert distance_at(square, 43, 44) == pytest.approx(5.0)  # nearest is the corner


def test_crossing_edges_use_even_odd():
    bow_tie = polygon(points=[[0.0, 0.0], [1.0, 1.0], [1.0, 0.0], [0.0, 1.0]])
    assert distance_at(bow_tie, 30, 20) < 0  # inside the right wing
    assert distance_at(bow_tie, 20, 5) > 0  # above the crossing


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


class FakeCanvas:
    def __init__(self):
        self.layer_tree = LayerTree(DOC_W, DOC_H)

    def window(self):
        return None


def mouse(gizmo, kind, scene_pos, modifiers):
    event = QGraphicsSceneMouseEvent(kind)
    event.setButton(Qt.LeftButton)
    event.setScenePos(scene_pos)
    event.setPos(gizmo.mapFromScene(scene_pos))
    event.setModifiers(modifiers)
    return event


def click_drag(gizmo, start_doc, end_doc, modifiers=Qt.NoModifier):
    """Press at start, move to end, release; positions in document pixels."""
    to_scene = lambda point: QPointF(point[0] - DOC_W / 2, point[1] - DOC_H / 2)
    gizmo.mousePressEvent(mouse(gizmo, QEvent.GraphicsSceneMousePress, to_scene(start_doc), modifiers))
    gizmo.mouseMoveEvent(mouse(gizmo, QEvent.GraphicsSceneMouseMove, to_scene(end_doc), modifiers))
    gizmo.mouseReleaseEvent(mouse(gizmo, QEvent.GraphicsSceneMouseRelease, to_scene(end_doc), modifiers))


@pytest.fixture
def square_gizmo(qapp):
    from slip.ui.gizmo import TransformGizmoItem

    layer = polygon(points=[[0.25, 0.25], [0.75, 0.25], [0.75, 0.75], [0.25, 0.75]], size=[80, 80])
    gizmo = TransformGizmoItem(FakeCanvas())
    gizmo.set_target_layer(layer)
    return layer, gizmo  # frame spans document 10..90, vertices at 30 and 70


def test_dragging_a_vertex_moves_only_that_vertex(square_gizmo):
    layer, gizmo = square_gizmo
    click_drag(gizmo, (30, 30), (20, 26))
    assert layer.points == [[0.125, 0.2], [0.75, 0.25], [0.75, 0.75], [0.25, 0.75]]
    assert (layer.x, layer.y) == (0.0, 0.0)


def test_dragging_a_vertex_of_a_rotated_layer_follows_the_mouse(square_gizmo):
    layer, gizmo = square_gizmo
    layer.rotation = 90.0
    gizmo.set_target_layer(layer)
    click_drag(gizmo, (70, 30), (80, 30))  # rotated 90: the first vertex sits top right
    assert layer.points[0] == pytest.approx([0.25, 0.125])


def test_shift_click_on_an_edge_adds_a_vertex_and_drags_it(square_gizmo):
    layer, gizmo = square_gizmo
    click_drag(gizmo, (50, 30), (50, 20), Qt.ShiftModifier)
    assert layer.points == [[0.25, 0.25], [0.5, 0.125], [0.75, 0.25], [0.75, 0.75], [0.25, 0.75]]


def test_ctrl_click_removes_a_vertex_but_keeps_three(square_gizmo):
    layer, gizmo = square_gizmo
    click_drag(gizmo, (70, 70), (70, 70), Qt.ControlModifier)
    assert layer.points == [[0.25, 0.25], [0.75, 0.25], [0.25, 0.75]]
    click_drag(gizmo, (30, 30), (30, 30), Qt.ControlModifier)
    assert len(layer.points) == 3


def test_plain_drag_on_an_edge_moves_the_layer(square_gizmo):
    layer, gizmo = square_gizmo
    click_drag(gizmo, (50, 70), (55, 73))
    assert (layer.x, layer.y) == pytest.approx((5.0, 3.0))
    assert layer.points[0] == [0.25, 0.25]


def test_vertex_hints(square_gizmo):
    from slip.ui.gizmo import TransformGizmoItem

    _, gizmo = square_gizmo
    vertex = gizmo.mapFromScene(QPointF(30 - DOC_W / 2, 30 - DOC_H / 2))
    assert gizmo._hit_test(vertex) == TransformGizmoItem.MODE_VERTEX
    assert ("Ctrl+LMB", "Remove vertex") in TransformGizmoItem.HINTS[TransformGizmoItem.MODE_VERTEX]
    assert ("Shift+LMB", "Add vertex") in TransformGizmoItem.HINTS[TransformGizmoItem.MODE_EDGE]
