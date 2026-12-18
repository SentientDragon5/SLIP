"""Draw layer: tiled pixels, strokes, undo, saving, rendering and the canvas paint tools."""

import numpy as np
import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QColor

from helpers import assert_matches_golden, image_array, render
from slip.core.render_spec import RenderSpec
from slip.layers import create_layer_from_dict
from slip.layers.draw import DrawLayer
from slip.ui.global_colors import global_colors
from slip.layers.draw.pixels import TILE_SIZE, PixelTiles, Stroke, disk_footprint, flood_mask, line_points, stamp_mask

WHITE, RED, BLACK = QColor(255, 255, 255), QColor(255, 0, 0), QColor(0, 0, 0)


def paint_dot(layer: DrawLayer, x: int, y: int, size: int = 1, color=WHITE) -> Stroke:
    stroke = Stroke(layer.pixels)
    stroke.paint(*stamp_mask([(x, y)], size), color)
    return stroke


def render_pixels(layers, size=(40, 30)):
    return image_array(render(RenderSpec.from_layers(layers, *size)))


# --- Geometry ----------------------------------------------------------------------

def test_line_points_cover_both_ends_without_gaps():
    points = line_points(0, 0, 5, 2)
    assert points[0] == (0, 0) and points[-1] == (5, 2) and len(points) == 6
    assert all(max(abs(a[0] - b[0]), abs(a[1] - b[1])) == 1 for a, b in zip(points, points[1:]))


def test_disk_footprints_are_hard_and_round():
    assert disk_footprint(1).tolist() == [[True]]
    assert disk_footprint(2).all()
    five = disk_footprint(5)
    assert five[2].all() and five[:, 2].all() and not five[0, 0] and five.sum() == 21


def test_flood_fills_one_connected_color():
    pixels = np.zeros((5, 5, 4), dtype=np.uint8)
    pixels[:, 2] = 255  # a wall down the middle
    mask = flood_mask(pixels, 0, 0)
    assert mask[:, :2].all() and not mask[:, 2:].any()


# --- Pixel storage -------------------------------------------------------------------

def test_tiles_are_created_where_painted_in_any_direction():
    pixels = PixelTiles()
    pixels.write(-3, TILE_SIZE - 1, np.full((2, 5, 4), 255, dtype=np.uint8))
    assert set(pixels.tiles) == {(-1, 0), (0, 0), (-1, 1), (0, 1)}
    assert pixels.tight_bounds() == (-3, TILE_SIZE - 1, 2, TILE_SIZE + 1)
    assert pixels.read(-3, TILE_SIZE - 1, 2, TILE_SIZE + 1).min() == 255
    pixels.write(-3, TILE_SIZE - 1, np.zeros((2, 5, 4), dtype=np.uint8))
    assert pixels.tiles == {}  # emptied tiles are dropped


def test_a_stroke_does_not_build_up_where_it_crosses_itself():
    layer = DrawLayer()
    half_red = QColor(255, 0, 0, 128)
    stroke = Stroke(layer.pixels)
    for _ in range(3):
        stroke.paint(*stamp_mask([(2, 2)], 1), half_red)
    assert layer.pixels.read(2, 2, 3, 3)[0, 0].tolist() == [0, 0, 128, 128]  # premultiplied BGRA


def test_eraser_clears_and_reset_returns_to_the_start():
    layer = DrawLayer()
    paint_dot(layer, 4, 4, size=3)
    eraser = Stroke(layer.pixels)
    eraser.paint(*stamp_mask([(4, 4)], 1), None)
    assert layer.pixels.read(4, 4, 5, 5)[0, 0, 3] == 0 and layer.pixels.read(3, 4, 4, 5)[0, 0, 3] == 255
    eraser.reset()
    assert layer.pixels.read(4, 4, 5, 5)[0, 0, 3] == 255


# --- Undo and identity --------------------------------------------------------------------

def test_stroke_command_undoes_and_redoes_the_tiles():
    from slip.layers.draw.tools import StrokeCommand

    layer = DrawLayer()
    stroke = paint_dot(layer, 1, 1, size=3)
    command = StrokeCommand("Paint", layer.pixels, stroke.before, stroke.after())
    command.redo()  # the first redo is the stroke itself
    command.undo()
    assert layer.pixels.tiles == {} and layer.image.isNull()
    command.redo()
    assert layer.pixels.read(1, 1, 2, 2)[0, 0, 3] == 255 and not layer.image.isNull()


def test_a_deleted_draw_layer_comes_back_with_its_unsaved_pixels():
    layer = DrawLayer("Sketch")
    paint_dot(layer, 3, 3)
    rebuilt = create_layer_from_dict(layer.to_dict())  # what undoing a deletion does
    assert rebuilt is not layer and rebuilt.pixels is layer.pixels
    assert rebuilt.pixels.owner is rebuilt


def test_a_copy_gets_its_own_pixels():
    layer = DrawLayer()
    paint_dot(layer, 3, 3)
    copy = layer.clone()
    assert copy.id != layer.id
    paint_dot(copy, 10, 10)
    assert layer.pixels.read(10, 10, 11, 11)[0, 0, 3] == 0


# --- Saving -------------------------------------------------------------------------------

def test_saving_writes_a_cropped_png_that_loads_back(tmp_path):
    layer = DrawLayer("Sketch")
    paint_dot(layer, -5, 7, size=3, color=RED)
    assert layer.save_png(str(tmp_path))
    assert layer.origin == [-6, 6] and layer.file_path.endswith(".png")
    data = layer.to_dict()
    data["id"] = "another-session"  # reopened later: the id is not in memory
    loaded = create_layer_from_dict(data)
    assert np.array_equal(loaded.pixels.read(-8, 4, 0, 10), layer.pixels.read(-8, 4, 0, 10))


def test_erasing_everything_forgets_the_saved_png(tmp_path):
    layer = DrawLayer()
    stroke = paint_dot(layer, 1, 1)
    layer.save_png(str(tmp_path))
    stroke.reset()
    assert not layer.save_png(str(tmp_path)) and "path" not in layer.to_dict()


def test_project_save_writes_draw_layers_into_textures(tmp_path, qapp):
    from slip.core.layer_tree import LayerTree
    from slip.core.project_io import ProjectIO

    tree = LayerTree(32, 32)
    layer = DrawLayer("Ink")
    layer.pin_frame(32, 32)
    paint_dot(layer, 4, 4, size=2)
    tree.add_layer(layer)
    project = tmp_path / "Art" / "project.slip"
    project.parent.mkdir()
    assert ProjectIO.save_project(tree, str(project))
    assert list((project.parent / "textures").glob("Ink_*.png"))
    assert "textures/Ink_" in project.read_text()


# --- Rendering ----------------------------------------------------------------------------

def test_pixels_render_in_layer_space_and_past_the_frame():
    layer = DrawLayer()
    layer.pin_frame(40, 30)
    paint_dot(layer, 0, 0, color=RED)
    paint_dot(layer, 45, 5, color=RED)  # past the frame's right edge
    assert tuple(render_pixels([layer])[0, 0]) == (0, 0, 255, 255)
    layer.x = -10.0  # moving the layer brings the far pixel into view
    pixels = render_pixels([layer])
    assert tuple(pixels[5, 35]) == (0, 0, 255, 255) and pixels[0, 0, 3] == 0


def test_resizing_the_canvas_does_not_move_the_drawing_off_its_frame():
    layer = DrawLayer()
    layer.pin_frame(40, 30)
    paint_dot(layer, 0, 0, color=RED)
    bigger = render_pixels([layer], size=(60, 50))
    assert tuple(bigger[10, 10]) == (0, 0, 255, 255)  # still the frame's top left, frame centered


def test_draw_layer_renders():
    layer = DrawLayer()
    layer.pin_frame(40, 30)
    paint_dot(layer, 10, 8, size=5, color=RED)
    paint_dot(layer, 45, 20, size=3)  # past the frame's right edge, brought into view by the move
    layer.x, layer.rotation = -10.0, 10.0
    spec = RenderSpec.from_layers([layer], 40, 30)
    image = render(spec)
    assert image_array(image)[..., 3].astype(bool).sum() > 20  # both dots on the canvas
    assert_matches_golden(image)


# --- Canvas tools -------------------------------------------------------------------------

@pytest.fixture
def painting_window(qapp):
    from slip.ui.main_window import SlipMainWindow

    global_colors().set_color_1(WHITE)
    global_colors().set_color_2(BLACK)
    window = SlipMainWindow()
    window.resize(1200, 800)
    window.show()
    window.layer_tree.set_canvas_size(64, 48)
    layer = window.add_layer(DrawLayer.create_layer(window))
    window.layer_tree.set_selection([layer], primary=layer)
    window.canvas.resetTransform()
    window.canvas.scale(8.0, 8.0)  # several screen pixels per document pixel: clicks land on whole pixels
    window.canvas.centerOn(0.0, 0.0)
    qapp.processEvents()
    yield window, layer
    window.undo_stack.setClean()
    window.close()


def canvas_point(window, x: float, y: float) -> QPoint:
    """Viewport position of document pixel (x, y)'s center."""
    return window.canvas.mapFromScene(QPointF(x + 0.5 - 32, y + 0.5 - 24))


def drag(window, points, modifiers=Qt.NoModifier):
    from PySide6.QtTest import QTest

    viewport = window.canvas.viewport()
    QTest.mousePress(viewport, Qt.LeftButton, modifiers, canvas_point(window, *points[0]))
    for point in points[1:]:
        QTest.mouseMove(viewport, canvas_point(window, *point))
    QTest.mouseRelease(viewport, Qt.LeftButton, modifiers, canvas_point(window, *points[-1]))


def alpha_at(layer, x, y):
    return int(layer.pixels.read(x, y, x + 1, y + 1)[0, 0, 3])


def test_a_new_draw_layer_selects_the_brush_and_hides_the_gizmo(painting_window):
    window, layer = painting_window
    assert layer.width == 64 and layer.height == 48
    assert window.canvas.tools.tool.NAME == "brush"  # the draw layer's own first tool
    assert not window.canvas.gizmo.isVisible()
    assert window.tool_options.parentWidget() is window.dock_canvas.widget()  # the tools sit on the canvas


def test_brush_strokes_paint_and_undo_in_one_step(painting_window):
    window, layer = painting_window
    drag(window, [(10, 10), (14, 10), (20, 10)])
    assert all(alpha_at(layer, x, 10) == 255 for x in range(10, 21))
    assert window.undo_stack.undoText() == f"Paint {layer.name}"
    window.undo_stack.undo()
    assert layer.pixels.tiles == {}


def test_shift_click_draws_a_line_from_the_last_point(painting_window):
    window, layer = painting_window
    drag(window, [(5, 5)])
    drag(window, [(5, 15)], Qt.ShiftModifier)
    assert all(alpha_at(layer, 5, y) == 255 for y in range(5, 16))


def test_line_tool_previews_and_keeps_only_the_final_line(painting_window):
    window, layer = painting_window
    window.canvas.tools.set_tool("line")
    drag(window, [(2, 2), (30, 30), (12, 2)])
    assert alpha_at(layer, 12, 2) == 255 and alpha_at(layer, 20, 20) == 0


def test_fill_and_eraser_toggle(painting_window):
    window, layer = painting_window
    tools = window.canvas.tools
    tools.set_tool("fill")
    drag(window, [(1, 1)])
    assert alpha_at(layer, 63, 47) == 255 and alpha_at(layer, 64, 47) == 0  # the frame, not past it
    tools.set_tool("eraser")
    drag(window, [(3, 3)])
    assert alpha_at(layer, 3, 3) == 0
    tools.set_tool("eraser")  # E again: back to the previous tool
    assert tools.tool.NAME == "fill"


def test_alt_click_picks_the_composited_color(painting_window, qapp):
    window, layer = painting_window
    colors = global_colors()
    colors.set_color_1(RED)
    drag(window, [(8, 8)])
    # The composite the canvas shows, rendered here rather than waiting for the render thread.
    window.canvas._last_composite_img = render(RenderSpec.from_layers(window.layer_tree.root_layers, 64, 48))
    colors.set_color_1(WHITE)
    drag(window, [(20, 20)], Qt.AltModifier)  # transparent: keeps the color
    assert colors.color_1.name() == "#ffffff"
    drag(window, [(8, 8)], Qt.AltModifier)
    assert colors.color_1.name() == "#ff0000"


def test_tool_shortcuts_need_canvas_focus(painting_window):
    from PySide6.QtTest import QTest

    window, _ = painting_window
    tools = window.canvas.tools
    window.canvas.setFocus()
    global_colors().set_color_1(WHITE)
    global_colors().set_color_2(BLACK)
    QTest.keyClick(window.canvas, Qt.Key_L)
    QTest.keyClick(window.canvas, Qt.Key_BracketRight)
    QTest.keyClick(window.canvas, Qt.Key_X)
    settings = tools.tool.settings
    assert tools.tool.NAME == "line" and settings.size == 2 and global_colors().color_1.name() == "#000000"


def test_tool_bar_shows_the_selected_layers_tools(painting_window):
    from PySide6.QtTest import QTest
    from slip.layers.rect_layer import RectLayer
    from slip.layers.exposure_layer import ExposureLayer

    window, layer = painting_window
    bar, tools = window.tool_options, window.canvas.tools
    shown = lambda: [b.property("tool") for b in bar.tool_buttons.buttons()]
    options = lambda: [w for w in bar._options_by_settings.values() if not w.isHidden()]
    transform_tools = ["select", "move", "rotate", "scale", "pivot"]
    assert shown() == transform_tools + ["brush", "eraser", "line", "fill"] and len(options()) == 1
    assert [[tool.NAME for tool in group] for group in tools.tool_groups()] == [
        ["select"], ["move", "rotate", "scale", "pivot"], ["brush", "eraser", "line", "fill"]]  # one group per class

    rect = window.add_layer(RectLayer())
    window.layer_tree.set_selection([rect], primary=rect)
    assert shown() == transform_tools and tools.tool.NAME == "select" and options() == []

    adjustment = window.add_layer(ExposureLayer())
    window.layer_tree.set_selection([adjustment], primary=adjustment)
    assert shown() == ["select"]  # no transform: only the canvas's own tool

    window.layer_tree.set_selection([], primary=None)
    assert shown() == ["select"]
    window.canvas.setFocus()
    QTest.keyClick(window.canvas, Qt.Key_B)  # layer tools need their layer selected
    QTest.keyClick(window.canvas, Qt.Key_G)
    assert tools.tool.NAME == "select" and tools.modal is None

    window.layer_tree.set_selection([layer], primary=layer)
    assert tools.tool.NAME == "brush" and len(options()) == 1


def test_draw_layer_size_is_editable_and_leaves_the_pixels_alone(painting_window):
    from slip.ui.field_editors import Vector2Edit

    window, layer = painting_window
    layer.pin_frame(64, 64)
    layer.pixels.tiles  # the drawing exists independently of the frame
    widget = layer.create_inspector_widget()
    size_edit = next(edit for edit in widget.findChildren(Vector2Edit) if edit.spin_x.suffix() == " px"
                     and edit.spin_x.minimum() == 0.0)
    size_edit.set_locked(False)
    size_edit.spin_x.setValue(128)
    size_edit.spin_y.setValue(32)
    assert (layer.width, layer.height) == (128, 32) and layer.is_overridden("size")
    layer.resize_frame(300, 200)  # what the canvas handles call
    assert layer.frame_size(64, 64) == (300.0, 200.0)


def test_adding_a_second_draw_layer_switches_to_the_brush(painting_window):
    from slip.layers.draw.layer import DrawLayer

    window, layer = painting_window
    tools = window.canvas.tools
    tools.set_tool("select")
    other = window.add_layer(DrawLayer.create_layer(window))
    assert window.layer_tree.primary_layer is other and tools.tool.NAME == "brush"
    tools.set_tool("eraser")
    window.layer_tree.set_selection([layer], primary=layer)
    assert tools.tool.NAME == "eraser"  # one of the draw tools is already active: kept


def test_the_color_picker_popup_swallows_the_click_that_closes_it(qapp):
    from PySide6.QtCore import Qt
    from slip.ui.field_editors.color_picker import ColorPickerDialog

    assert ColorPickerDialog().testAttribute(Qt.WA_NoMouseReplay)
