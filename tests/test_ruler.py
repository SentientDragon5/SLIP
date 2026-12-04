"""Canvas rulers: readable tick steps, document-pixel origin, and visibility."""

from PySide6.QtCore import Qt

from slip.core.layer_tree import LayerTree
from slip.ui.canvas import CanvasView
from slip.ui.ruler import RULER_THICKNESS, major_step
from slip.ui.stray_window_guard import show_standalone


def test_major_step_is_a_round_number_at_least_sixty_screen_pixels():
    assert major_step(1.0) == 100
    assert major_step(0.5) == 200
    assert major_step(0.1) == 1000
    assert major_step(10.0) == 10
    assert major_step(40.0) == 2


def test_rulers_measure_from_the_canvas_top_left(qapp):
    view = CanvasView(layer_tree=LayerTree(400, 300))
    view.resize(800, 600)
    show_standalone(view)
    view.resetTransform()
    view.centerOn(0, 0)
    ruler = view.horizontal_ruler
    assert ruler.isVisible()
    assert ruler.height() == RULER_THICKNESS
    # The viewport center shows the canvas center: x = 200 document pixels.
    assert abs(ruler._document_coordinate(view.viewport().width() // 2) - 200) <= 1

    view.set_rulers_visible(False)
    assert not ruler.isVisible()
    assert view.viewport().geometry().y() == view.frameWidth()


def test_rulers_hidden_without_a_document(qapp):
    view = CanvasView(layer_tree=LayerTree())  # no output texture yet: the welcome screen shows
    show_standalone(view)
    assert not view.vertical_ruler.isVisible()
