"""Pivot and anchors: one layer-to-parent transform shared by renderers, GPU and gizmo."""

import numpy as np
import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QTransform
from PySide6.QtWidgets import QGraphicsSceneMouseEvent, QLabel

from helpers import GREEN, RED, image_array, make_solid_image
from slip.core.layer_tree import LayerTree
from slip.core.render_spec import RenderSpec
from slip.core.renderer import SlipRenderer
from slip.layers import create_layer_from_dict
from slip.layers.group_layer import GroupLayer
from slip.layers.import_layer import ImportLayer
from slip.ui.inspector_widgets import apply_anchor_preset

DOC_W, DOC_H = 40, 30


def red_square(size=10, **layout) -> ImportLayer:
    layer = ImportLayer(image=make_solid_image(size, size, RED))
    for key, value in layout.items():
        setattr(layer, key, value)
    return layer


def opaque_box(layer, doc_w=DOC_W, doc_h=DOC_H) -> tuple[int, int, int, int]:
    """(left, top, right, bottom) of the opaque pixels after rendering the layer alone."""
    alpha = image_array(SlipRenderer.render(RenderSpec.from_layers([layer], doc_w, doc_h), include_background=False))[:, :, 3]
    ys, xs = np.nonzero(alpha > 128)
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def test_defaults_center_the_layer_like_before():
    assert opaque_box(red_square()) == (15, 10, 25, 20)
    assert opaque_box(red_square(x=3.0, y=-2.0)) == (18, 8, 28, 18)


def test_top_left_anchor_and_pivot_put_the_layer_in_the_corner():
    layer = red_square()
    apply_anchor_preset(layer, [0.0, 0.0], [0.0, 0.0])
    assert opaque_box(layer) == (0, 0, 10, 10)
    layer.x, layer.y = 2.0, 3.0  # position is measured from the anchor
    assert opaque_box(layer) == (2, 3, 12, 13)


def test_bottom_right_anchor_follows_the_canvas_size():
    layer = red_square()
    apply_anchor_preset(layer, [1.0, 1.0], [1.0, 1.0])
    assert opaque_box(layer) == (30, 20, 40, 30)
    assert opaque_box(layer, 60, 50) == (50, 40, 60, 50)


def test_full_rect_stretches_over_the_parent():
    layer = red_square()
    apply_anchor_preset(layer, [0.0, 0.0], [1.0, 1.0])
    assert opaque_box(layer) == (0, 0, DOC_W, DOC_H)
    layer.scale_x = 0.5  # scale multiplies the stretched span, around the pivot
    assert opaque_box(layer) == (10, 0, 30, DOC_H)


def test_top_wide_stretches_one_axis_only():
    layer = red_square()
    apply_anchor_preset(layer, [0.0, 0.0], [1.0, 0.0])
    assert opaque_box(layer) == (0, 0, DOC_W, 10)


def test_pivot_is_the_rotation_center():
    layer = red_square(pivot=[0.0, 0.0], rotation=90.0)
    # The top-left corner stays on the canvas center; the square swings to its left.
    assert opaque_box(layer) == (10, 15, 20, 25)


def test_children_of_a_group_anchor_to_the_canvas_and_move_with_it():
    child = red_square()
    apply_anchor_preset(child, [0.0, 0.0], [0.0, 0.0])
    group = GroupLayer()
    group.layers = [child]
    group.x = 5.0
    assert opaque_box(group) == (5, 0, 15, 10)
    assert group.content_rect(DOC_W, DOC_H).getRect() == (0.0, 0.0, 10.0, 10.0)


def test_yaml_keeps_defaults_out_and_round_trips_layout():
    assert not {"pivot", "anchor_min", "anchor_max"} & set(red_square().to_dict())
    entry = {"name": "Logo", "type": "import_layer", "pivot": [1, 0], "anchor_min": [1, 0], "anchor_max": 1}
    layer = create_layer_from_dict(entry)
    assert (layer.pivot, layer.anchor_min, layer.anchor_max) == ([1.0, 0.0], [1.0, 0.0], [1.0, 1.0])
    assert layer.to_dict()["anchor_max"] == [1.0, 1.0]
    assert layer.clone().anchor_min == [1.0, 0.0]


@pytest.mark.parametrize("layout", [
    {"pivot": [0.0, 1.0], "anchor_min": [0.0, 1.0], "anchor_max": [0.0, 1.0], "x": 3.0, "rotation": 20.0},
    {"anchor_min": [0.0, 0.0], "anchor_max": [1.0, 1.0], "scale_x": 0.8},
])
def test_gpu_quad_uses_the_same_layout(layout):
    from test_gpu_parity import GpuRenderer_render, requires_gpu, _gpu_available

    if not _gpu_available():
        pytest.skip("no usable ModernGL context")
    layer = red_square(size=16, **layout)
    spec = RenderSpec.from_layers([layer], DOC_W, DOC_H)
    diff = np.abs(image_array(SlipRenderer.render(spec)).astype(int) - image_array(GpuRenderer_render(spec)).astype(int))
    assert diff.max() <= 2, f"max channel diff {diff.max()}"


# --- Gizmo ---------------------------------------------------------------------

class FakeCanvas:
    def __init__(self, layer_tree=None):
        self.layer_tree = layer_tree or LayerTree(DOC_W, DOC_H)

    def window(self):
        return None


def drag(gizmo, start_scene: QPointF, end_scene: QPointF, modifiers=Qt.NoModifier):
    def event(kind, scene_pos):
        e = QGraphicsSceneMouseEvent(kind)
        e.setButton(Qt.LeftButton)
        e.setScenePos(scene_pos)
        e.setPos(gizmo.mapFromScene(scene_pos))
        e.setModifiers(modifiers)
        return e

    gizmo.mousePressEvent(event(QEvent.GraphicsSceneMousePress, start_scene))
    gizmo.mouseMoveEvent(event(QEvent.GraphicsSceneMouseMove, end_scene))


def make_gizmo(layer, layer_tree=None):
    from slip.ui.gizmo import TransformGizmoItem

    gizmo = TransformGizmoItem(FakeCanvas(layer_tree))
    gizmo.set_target_layer(layer)
    return gizmo


def test_gizmo_sits_on_the_pivot_and_frames_the_layer(qapp):
    layer = red_square(pivot=[0.0, 0.0])
    apply_anchor_preset(layer, [0.0, 0.0], [0.0, 0.0])
    gizmo = make_gizmo(layer)
    origin = gizmo.mapToScene(QPointF(0.0, 0.0))
    assert (origin.x(), origin.y()) == (-DOC_W / 2, -DOC_H / 2)  # canvas top left in scene
    assert gizmo._get_local_bounds().getRect() == (0.0, 0.0, 10.0, 10.0)


def test_dragging_the_pivot_keeps_the_image_still(qapp):
    layer = red_square(rotation=30.0, scale_x=2.0)
    before = opaque_box(layer)
    gizmo = make_gizmo(layer)
    corner = layer.local_to_parent(DOC_W, DOC_H).map(QPointF(0.0, 0.0)) - QPointF(DOC_W / 2, DOC_H / 2)
    drag(gizmo, gizmo.mapToScene(QPointF(0.0, 0.0)), corner, Qt.AltModifier)
    assert layer.pivot == pytest.approx([0.0, 0.0], abs=1e-3)
    assert opaque_box(layer) == before


def test_plain_drag_on_the_pivot_moves_the_layer(qapp):
    layer = red_square()
    gizmo = make_gizmo(layer)
    pivot = gizmo.mapToScene(QPointF(0.0, 0.0))
    drag(gizmo, pivot, pivot + QPointF(5.0, 3.0))
    assert layer.pivot == [0.5, 0.5]
    assert (layer.x, layer.y) == pytest.approx((5.0, 3.0))


def test_alt_drag_anywhere_in_the_box_moves_the_pivot(qapp):
    layer = red_square()
    before = opaque_box(layer)
    gizmo = make_gizmo(layer)
    top_left_area = gizmo.mapToScene(QPointF(-3.0, -3.0))  # inside the box, off the handles
    drag(gizmo, top_left_area, top_left_area, Qt.AltModifier)
    assert layer.pivot == pytest.approx([0.2, 0.2], abs=1e-3)
    assert opaque_box(layer) == before


def test_gizmo_hints_follow_the_part_under_the_mouse(qapp):
    from slip.ui.gizmo import TransformGizmoItem

    gizmo = make_gizmo(red_square(size=60))
    bounds = gizmo._get_local_bounds()
    assert gizmo._hit_test(QPointF(-20.0, -20.0)) == TransformGizmoItem.MODE_MOVE_FREE
    assert gizmo._hit_test(QPointF(-20.0, -20.0), Qt.AltModifier) == TransformGizmoItem.MODE_PIVOT
    assert gizmo._hit_test(QPointF(-3.0, -3.0)) == TransformGizmoItem.MODE_MOVE_FREE
    assert gizmo._hit_test(QPointF(-3.0, -3.0), Qt.AltModifier) == TransformGizmoItem.MODE_PIVOT
    assert gizmo._hit_test(QPointF(bounds.right(), bounds.center().y()), Qt.AltModifier) == TransformGizmoItem.MODE_SCALE_E
    assert ("Alt+LMB", "Move pivot") in TransformGizmoItem.HINTS[TransformGizmoItem.MODE_MOVE_FREE]


def test_handles_resize_the_frame_and_keep_the_opposite_edge_for_any_pivot(qapp):
    layer = red_square(pivot=[0.2, 0.5])
    width = layer.width
    gizmo = make_gizmo(layer)
    bounds = gizmo._get_local_bounds()
    east_handle = gizmo.mapToScene(QPointF(bounds.right(), bounds.center().y()))
    drag(gizmo, east_handle, east_handle + QPointF(10.0, 0.0))
    assert (layer.width, layer.scale_x, layer.scale_y) == (width * 2, 1.0, 1.0)  # size, not scale
    assert opaque_box(layer)[0] == 18  # the west edge stays put


def _child_in_transformed_group():
    child = red_square()
    group = GroupLayer()
    group.layers = [child]
    group.x, group.rotation, group.scale_x, group.scale_y = 4.0, 90.0, 2.0, 2.0
    tree = LayerTree(DOC_W, DOC_H)
    tree.add_layer(group)
    return tree, group, child


def test_gizmo_frames_a_child_of_a_transformed_group(qapp):
    tree, group, child = _child_in_transformed_group()
    gizmo = make_gizmo(child, tree)
    child_to_scene = (child.local_to_parent(DOC_W, DOC_H) * group.local_to_parent(DOC_W, DOC_H)
                      * QTransform.fromTranslate(-DOC_W / 2, -DOC_H / 2))
    bounds = gizmo._get_local_bounds()
    for local_corner, frame_corner in ((bounds.topLeft(), QPointF(0, 0)), (bounds.bottomRight(), QPointF(10, 10))):
        expected = child_to_scene.map(frame_corner)
        actual = gizmo.mapToScene(local_corner)
        assert (actual.x(), actual.y()) == pytest.approx((expected.x(), expected.y()))


def test_moving_a_child_of_a_transformed_group_follows_the_mouse(qapp):
    tree, _group, child = _child_in_transformed_group()
    gizmo = make_gizmo(child, tree)
    start = gizmo.mapToScene(QPointF(0.0, 0.0))
    drag(gizmo, start, start + QPointF(10.0, 0.0))
    # The group is rotated 90 degrees and scaled 2x: 10 px right on screen is 5 px up in the group.
    assert (child.x, child.y) == pytest.approx((0.0, -5.0))
    moved = gizmo.mapToScene(QPointF(0.0, 0.0))
    assert (moved.x(), moved.y()) == pytest.approx((start.x() + 10.0, start.y()))


def test_dragging_a_rect_in_the_window_moves_it(qapp):
    """Real canvas (with snapping), not the fake one: a drag inside the box moves the layer."""
    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest
    from slip.ui.main_window import SlipMainWindow

    window = SlipMainWindow()
    window.resize(1200, 800)
    window.show()
    layer = create_layer_from_dict({"type": "Rect"})
    layer = window.add_layer(layer) or layer
    window.layer_tree.set_selection([layer], primary=layer)
    qapp.processEvents()
    canvas, gizmo = window.canvas, window.canvas.gizmo
    bounds = gizmo._get_local_bounds()
    start = canvas.mapFromScene(gizmo.mapToScene(bounds.center() + QPointF(bounds.width() / 4, bounds.height() / 4)))
    QTest.mousePress(canvas.viewport(), Qt.LeftButton, Qt.NoModifier, start)
    for step in range(1, 6):
        QTest.mouseMove(canvas.viewport(), start + QPoint(10 * step, 0))
    QTest.mouseRelease(canvas.viewport(), Qt.LeftButton, Qt.NoModifier, start + QPoint(50, 0))
    try:
        assert layer.x > 10.0 and abs(layer.y) < 1.0
        hint_bar = window.status_bar.hint_bar
        QTest.mouseMove(canvas.viewport(), start + QPoint(50, 0))  # hovering the box after the drag
        assert ("LMB", "Move") in hint_bar.hints
        assert hint_bar.sizeHint().width() > 100
    finally:
        window.undo_stack.setClean()
        window.close()


# --- Rect layer ------------------------------------------------------------------

def test_rect_defaults_to_a_white_fill_of_the_whole_canvas():
    from slip.layers.rect_layer import RectLayer

    rect = RectLayer()
    pixels = image_array(SlipRenderer.render(RenderSpec.from_layers([rect], DOC_W, DOC_H), include_background=False))
    assert (pixels == 255).all()
    assert rect.to_dict() == {"name": "Rect", "type": "rect"}


@pytest.mark.parametrize("segments, corner_alpha_max", [(1, 0), (16, 0)])
def test_rect_bevel_cuts_the_corners(segments, corner_alpha_max):
    from slip.layers.rect_layer import RectLayer

    rect = create_layer_from_dict({"name": "Card", "type": "rect", "size": [20, 10], "bevel": 4,
                                   "bevel_segments": segments, "color": "#FF0000"})
    pixels = image_array(SlipRenderer.render(RenderSpec.from_layers([rect], DOC_W, DOC_H), include_background=False))
    assert opaque_box(rect) == (10, 10, 30, 20)
    assert pixels[10, 10, 3] <= corner_alpha_max  # the corner pixel is cut away
    assert tuple(pixels[15, 20]) == (0, 0, 255, 255)  # red, opaque in the middle
    assert tuple(pixels[10, 20]) == (0, 0, 255, 255)  # the top edge between the corners is untouched
    assert rect.to_dict()["size"] == [20, 10]


def test_rect_bevels_one_corner_and_round_trips():
    rect = create_layer_from_dict({"name": "Tab", "type": "rect", "size": [20, 10], "bevel_top_left": 4})
    pixels = image_array(SlipRenderer.render(RenderSpec.from_layers([rect], DOC_W, DOC_H), include_background=False))
    assert pixels[10, 10, 3] == 0  # top-left corner cut
    assert pixels[10, 29, 3] == 255 and pixels[19, 29, 3] == 255 and pixels[19, 10, 3] == 255  # the others square
    assert rect.to_dict() == {"name": "Tab", "type": "rect", "size": [20, 10], "bevel_top_left": 4.0}
    rect.update_from_dict({"name": "Tab", "type": "rect", "bevel": 3, "bevel_bottom_right": 1})
    assert (rect.bevel_top_left, rect.bevel_top_right, rect.bevel_bottom_right, rect.bevel_bottom_left) == (3, 3, 1, 3)
    rect.bevel_bottom_right = 3.0
    assert rect.to_dict()["bevel"] == 3 and "bevel_top_left" not in rect.to_dict()


def test_border_paints_inside_the_edge():
    rect = create_layer_from_dict({"name": "Box", "type": "rect", "size": [20, 20], "color": "#FF0000",
                                   "border_width": 3, "border_color": "#0000FF"})
    pixels = image_array(SlipRenderer.render(RenderSpec.from_layers([rect], DOC_W, DOC_H), include_background=False))
    assert tuple(pixels[15, 20]) == (0, 0, 255, 255)  # red fill in the middle (BGRA)
    assert tuple(pixels[15, 11]) == (255, 0, 0, 255)  # blue border just inside the left edge
    assert pixels[15, 9, 3] == 0  # nothing outside the edge


def test_rect_follows_the_canvas_and_does_not_size_it():
    from slip.core.layer_tree import LayerTree
    from slip.layers.rect_layer import RectLayer

    rect = RectLayer()
    assert rect.frame_size(64, 48) == (64.0, 48.0)
    tree = LayerTree(8, 8)
    tree.add_output_texture("Main", width=8, height=8)
    tree.add_layer(rect)
    assert tree.compute_effective_canvas_dimensions() is None


def test_bevel_segments_go_from_a_flat_cut_to_a_round_corner():
    import math

    def corner_distance(segments):  # 10 px bevel, a point 3 px outside the corner's 45-degree spot
        rect = create_layer_from_dict({"name": "R", "type": "rect", "size": [40, 40], "bevel": 10, "bevel_segments": segments})
        offset = 10 - 10 / math.sqrt(2) - 3 / math.sqrt(2)
        return float(rect.shape_distance(np.array([offset]), np.array([offset]), 40.0, 40.0)[0])

    flat = create_layer_from_dict({"name": "R", "type": "rect", "size": [40, 40], "bevel": 10})
    assert float(flat.shape_distance(np.array([5.0]), np.array([5.0]), 40.0, 40.0)[0]) == pytest.approx(0.0)  # on the cut
    assert corner_distance(64) == pytest.approx(3.0, abs=0.01)  # many segments: the circle
    assert corner_distance(2) == pytest.approx(3.0)  # an even count has a vertex on the arc at 45 degrees


def test_rect_inspector_links_the_corner_bevels(qapp):
    from slip.ui.field_editors import LinkedValuesEdit

    rect = create_layer_from_dict({"name": "R", "type": "rect", "bevel_top_left": 4})
    widget = rect.create_inspector_widget()
    edit = widget.findChild(LinkedValuesEdit)
    assert [spin.parent().findChild(QLabel).text() for spin in edit.spins] == ["TL", "TR", "BL", "BR"]
    assert edit.values() == [4.0, 0.0, 0.0, 0.0] and not edit.is_locked
    edit.spins[3].setValue(2.0)  # unlinked: one corner
    assert (rect.bevel_top_left, rect.bevel_bottom_right) == (4.0, 2.0)
    edit.set_locked(True)  # linking takes the first value
    assert [getattr(rect, f"bevel_{c}") for c in ("top_left", "top_right", "bottom_left", "bottom_right")] == [4.0] * 4
    edit.spins[1].setValue(6.0)
    assert edit.values() == [6.0] * 4 and rect.bevel_bottom_left == 6.0
    assert create_layer_from_dict(rect.to_dict()).bevel_top_right == 6.0


def test_rect_draws_on_the_gpu_like_the_cpu():
    from test_gpu_parity import GpuRenderer_render, _gpu_available

    if not _gpu_available():
        pytest.skip("no usable ModernGL context")
    rect = create_layer_from_dict({"name": "Card", "type": "rect", "size": [24, 14], "bevel": 5,
                                   "bevel_segments": 8, "rotation": 12.0, "color": "#40C0FF"})
    spec = RenderSpec.from_layers([rect], DOC_W, DOC_H)
    diff = np.abs(image_array(SlipRenderer.render(spec)).astype(int) - image_array(GpuRenderer_render(spec)).astype(int))
    # Both evaluate the shape at each canvas pixel (no image resampling), so even rotated they agree everywhere.
    assert diff.max() <= 2


def test_rect_feather_is_centered_on_the_edge():
    from slip.layers.rect_layer import RectLayer

    rect = RectLayer()
    rect.width, rect.height, rect.feather = 20, 20, 10.0
    alpha = rect.coverage(40, 40)
    assert alpha[20, 20] == 1.0  # center: fully inside
    assert alpha[20, 10] == pytest.approx(0.5 + 0.5 / 11.0)  # pixel center 0.5 px inside the edge
    assert alpha[20, 4] == 0.0 and alpha[20, 6] > 0.0  # fades out ~5.5 px beyond the edge


def test_handles_scale_a_layer_whose_frame_is_not_its_own(qapp):
    group = GroupLayer()
    group.layers = [red_square(size=20)]
    gizmo = make_gizmo(group)
    bounds = gizmo._get_local_bounds()
    east_handle = gizmo.mapToScene(QPointF(bounds.right(), bounds.center().y() + 3.0))
    drag(gizmo, east_handle, east_handle + QPointF(20.0, 0.0))
    assert group.scale_x == pytest.approx(2.0)  # a group's frame is its parent's: it scales


def test_handles_scale_an_axis_stretched_between_anchors(qapp):
    layer = red_square(size=20)
    apply_anchor_preset(layer, [0.0, 0.5], [1.0, 0.5])  # stretched horizontally
    width = layer.width
    gizmo = make_gizmo(layer)
    bounds = gizmo._get_local_bounds()
    east_handle = gizmo.mapToScene(QPointF(bounds.right(), bounds.center().y() + 3.0))
    drag(gizmo, east_handle, east_handle + QPointF(DOC_W / 2, 0.0))
    assert layer.width == width and layer.scale_x == pytest.approx(1.5)  # the span has no size of its own


def test_an_import_layer_saves_its_drawn_size(qapp):
    layer = red_square(size=10)
    assert "size" not in layer.to_dict()
    layer.resize_frame(24, 12)
    data = layer.to_dict()
    assert data["size"] == [24, 12]
    copy = ImportLayer(image=layer.image)
    copy.update_from_dict(data)
    assert (copy.width, copy.height) == (24, 12)
    copy.update_from_dict({key: value for key, value in data.items() if key != "size"})
    assert (copy.width, copy.height) == (10, 10)  # left out: the image's own size
