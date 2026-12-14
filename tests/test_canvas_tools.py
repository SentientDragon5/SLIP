"""The canvas's own tools: picking layers, box select, and moving, rotating, scaling and
moving the pivot of the whole selection by dragging or by G / R / S following the mouse."""

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest

from slip.layers.rect_layer import RectLayer

DOC_W, DOC_H = 200, 100


@pytest.fixture
def window(qapp):
    from slip.ui.main_window import SlipMainWindow

    window = SlipMainWindow()
    window.resize(1200, 800)
    window.show()
    window.layer_tree.set_canvas_size(DOC_W, DOC_H)
    window.layer_tree.active_output.dims_manual = True  # layers added later do not resize it
    window.canvas.resetTransform()
    window.canvas.scale(4.0, 4.0)
    window.canvas.centerOn(0.0, 0.0)
    qapp.processEvents()
    yield window
    window.undo_stack.setClean()
    window.close()


def add_rect(window, name: str, center_x: float, center_y: float) -> RectLayer:
    """A 20 px square whose center (its pivot) sits at document (center_x, center_y)."""
    layer = RectLayer()
    layer.name = name
    layer.width = layer.height = 20
    layer.x, layer.y = center_x - DOC_W / 2, center_y - DOC_H / 2
    return window.add_layer(layer)


def view_point(window, x: float, y: float) -> QPoint:
    return window.canvas.mapFromScene(QPointF(x - DOC_W / 2, y - DOC_H / 2))


def click(window, x, y, modifiers=Qt.NoModifier, button=Qt.LeftButton):
    QTest.mouseClick(window.canvas.viewport(), button, modifiers, view_point(window, x, y))


def drag(window, start, end, modifiers=Qt.NoModifier):
    viewport = window.canvas.viewport()
    QTest.mousePress(viewport, Qt.LeftButton, modifiers, view_point(window, *start))
    middle = ((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)
    hover(window, *middle, buttons=Qt.LeftButton)
    hover(window, *end, buttons=Qt.LeftButton)
    QTest.mouseRelease(viewport, Qt.LeftButton, modifiers, view_point(window, *end))


def hover(window, x, y, buttons=Qt.NoButton):
    """A mouse move sent to the canvas (QTest.mouseMove moves the real cursor, which the screen clamps)."""
    viewport = window.canvas.viewport()
    position = QPointF(view_point(window, x, y))
    QApplication.sendEvent(viewport, QMouseEvent(QEvent.MouseMove, position, viewport.mapToGlobal(position),
                                                 Qt.NoButton, buttons, Qt.NoModifier))


def pivot(window, layer) -> tuple[float, float]:
    point = layer.pivot_in_parent(DOC_W, DOC_H)
    return round(point.x(), 1), round(point.y(), 1)


@pytest.fixture
def two_rects(window):
    left = add_rect(window, "Left", 50, 50)
    right = add_rect(window, "Right", 150, 50)
    window.layer_tree.set_selection([], primary=None)
    return left, right


def test_click_selects_shift_adds_ctrl_toggles_empty_clears(window, two_rects):
    left, right = two_rects
    tree = window.layer_tree
    assert window.canvas.tools.tool.NAME == "select"
    click(window, 50, 50)
    assert tree.selected_layers == [left]
    click(window, 150, 50, Qt.ShiftModifier)
    assert tree.selected_layers == [right, left] and tree.primary_layer is right
    click(window, 50, 50, Qt.ControlModifier)
    assert tree.selected_layers == [right]
    click(window, 100, 90)
    assert tree.selected_layers == []


def test_box_select_and_multi_selection_shows_outlines_not_the_gizmo(window, two_rects):
    left, right = two_rects
    drag(window, (30, 30), (170, 70))
    assert set(window.layer_tree.selected_layers) == {left, right}
    assert not window.canvas.gizmo.isVisible()
    assert len(window.canvas.selection_outline._outlines) == 2


def test_select_tool_drags_the_whole_selection(window, two_rects):
    left, right = two_rects
    window.layer_tree.set_selection([left, right], primary=left)
    drag(window, (50, 50), (60, 70))
    assert pivot(window, left) == (60, 70) and pivot(window, right) == (160, 70)
    assert window.undo_stack.undoText() == "Move 2 Layers"
    window.undo_stack.undo()
    assert pivot(window, window.layer_tree.root_layers[1]) == (50, 50)


def test_rotate_tool_turns_the_selection_around_its_middle(window, two_rects):
    left, right = two_rects
    window.layer_tree.set_selection([left, right], primary=left)
    window.canvas.tools.set_tool("rotate")
    drag(window, (150, 50), (100, 0))  # a quarter turn counterclockwise around (100, 50)
    assert pivot(window, left) == (100, 100) and pivot(window, right) == (100, 0)
    assert left.rotation == pytest.approx(-90.0, abs=0.5) and right.rotation == pytest.approx(-90.0, abs=0.5)


def test_scale_tool_resizes_around_the_pivot(window, two_rects):
    left, _ = two_rects
    window.layer_tree.set_selection([left], primary=left)
    window.canvas.tools.set_tool("scale")
    drag(window, (60, 50), (70, 50))  # twice as far from the pivot
    assert (left.width, left.height) == (40, 40) and pivot(window, left) == (50, 50)


def test_pivot_tool_moves_the_pivot_not_the_pixels(window, two_rects):
    left, _ = two_rects
    window.layer_tree.set_selection([left], primary=left)
    before = window.canvas.selection_outline  # outlines follow, the box does not move
    window.canvas.tools.set_tool("pivot")
    drag(window, (50, 50), (40, 40))
    assert left.pivot == [0.0, 0.0] and pivot(window, left) == (40, 40)
    assert before is window.canvas.selection_outline


def test_g_follows_the_mouse_enter_confirms_esc_cancels(window, two_rects):
    left, _ = two_rects
    tools = window.canvas.tools
    window.layer_tree.set_selection([left], primary=left)
    window.canvas.setFocus()
    QTest.keyClick(window.canvas, Qt.Key_G)
    assert tools.tool.NAME == "move" and tools.modal is not None
    tools.cancel_modal()
    assert tools.start_modal(window.canvas.mapToScene(view_point(window, 50, 50)))
    hover(window, 70, 60)
    assert pivot(window, left) == (70, 60)
    QTest.keyClick(window.canvas, Qt.Key_Return)
    assert tools.modal is None and window.undo_stack.undoText() == "Move Left"

    window.canvas.tools.set_tool("rotate")
    assert tools.start_modal(window.canvas.mapToScene(view_point(window, 90, 60)))
    hover(window, 70, 80)
    assert left.rotation != 0.0
    QTest.keyClick(window.canvas, Qt.Key_Escape)
    assert left.rotation == 0.0 and pivot(window, left) == (70, 60)


def test_right_click_cancels_and_left_click_confirms_scale(window, two_rects):
    left, _ = two_rects
    tools = window.canvas.tools
    window.layer_tree.set_selection([left], primary=left)
    tools.set_tool("scale")
    tools.start_modal(window.canvas.mapToScene(view_point(window, 60, 50)))
    hover(window, 70, 50)
    assert left.width == 40
    click(window, 70, 50, button=Qt.RightButton)
    assert left.width == 20 and tools.modal is None
    tools.start_modal(window.canvas.mapToScene(view_point(window, 60, 50)))
    hover(window, 70, 50)
    click(window, 70, 50)
    assert left.width == 40 and window.undo_stack.undoText() == "Scale Left"


def test_h_toggles_visibility_in_the_layer_list(window, two_rects):
    left, _ = two_rects
    window.layer_tree.set_selection([left], primary=left)
    tree_widget = window.layer_hierarchy.tree
    tree_widget.setFocus()
    QTest.keyClick(tree_widget, Qt.Key_H)
    assert not left.visible


def selection_drag(window, kind, start):
    from slip.ui.transform_tools import TransformDrag

    return TransformDrag(window.layer_tree, kind, QPointF(*start), window.canvas)


def test_move_tool_snaps_the_selection_and_ctrl_turns_it_off(window, two_rects):
    left, _right = two_rects
    window.layer_tree.set_selection([left], primary=left)
    window.canvas.tools.set_tool("move")
    drag(window, (50, 50), (99, 50))  # the box's center lands 1 px short of the canvas center
    assert pivot(window, left) == (100, 50)
    window.undo_stack.undo()
    held = selection_drag(window, "move", (50, 50))  # Ctrl during the drag (a press with Ctrl starts a box)
    held.follow(QPointF(99, 50), Qt.ControlModifier)
    assert pivot(window, left) == (99, 50)


def test_rotate_tool_snaps_to_cardinal_angles_and_alt_turns_it_off(window, two_rects):
    left, _right = two_rects
    window.layer_tree.set_selection([left], primary=left)
    window.canvas.tools.set_tool("rotate")
    drag(window, (70, 50), (51, 70))  # about 87 degrees
    assert left.rotation == 90.0
    window.undo_stack.undo()
    selection_drag(window, "rotate", (70, 50)).follow(QPointF(51, 70), Qt.AltModifier)
    assert 86.0 < left.rotation < 88.0


def test_scale_tool_snaps_the_box_edges(window, two_rects):
    left, _right = two_rects
    window.layer_tree.set_selection([left], primary=left)
    window.canvas.tools.set_tool("scale")
    drag(window, (70, 50), (148, 50))  # edges would land 1 px inside the canvas center and the left edge
    assert (left.width, left.height) == (100, 100)


def test_snap_guides_show_while_dragging_and_clear_after(window, two_rects):
    left, _right = two_rects
    window.layer_tree.set_selection([left], primary=left)
    held = selection_drag(window, "move", (50, 50))
    held.follow(QPointF(99, 50))
    assert window.canvas.snap_indicator._guides
    held.finish()
    assert window.canvas.snap_indicator._guides == []
