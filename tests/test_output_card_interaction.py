"""Output card clicks: select on release, open on double click, drag selects nothing."""

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QDrag, QMouseEvent

from slip.core.layer_tree import LayerTree
from slip.ui.variables_panel import OutputTextureCardWidget, VariablesPanel


def click(card, position, handler):
    local_position = QPointF(*position)
    event = QMouseEvent(
        QEvent.Type.MouseButtonPress, local_position, card.mapToGlobal(local_position),
        Qt.LeftButton, Qt.LeftButton, Qt.NoModifier,
    )
    getattr(card, handler)(event)


def make_card():
    tree = LayerTree()
    out = tree.add_output_texture(name="A", width=32, height=32)
    card = OutputTextureCardWidget(out, True, tree)
    return tree, out, card


def test_single_click_selects_only_on_release(qapp):
    tree, out, card = make_card()
    selected, opened = [], []
    card.selected.connect(selected.append)
    card.openRequested.connect(opened.append)

    click(card, (30, 30), "mousePressEvent")
    assert selected == []  # press alone must not select
    click(card, (30, 30), "mouseReleaseEvent")
    assert selected == [out]
    assert opened == []
    assert tree.active_output is out


def test_double_click_requests_open(qapp):
    tree, out, card = make_card()
    opened = []
    card.openRequested.connect(opened.append)
    click(card, (30, 30), "mouseDoubleClickEvent")
    assert opened == [out]


def test_drag_releasing_outside_does_not_select(qapp, monkeypatch):
    monkeypatch.setattr(QDrag, "exec", lambda self, *args, **kwargs: 0)
    tree, out, card = make_card()
    selected = []
    card.selected.connect(selected.append)

    click(card, (30, 30), "mousePressEvent")
    click(card, (300, 300), "mouseMoveEvent")
    click(card, (300, 300), "mouseReleaseEvent")
    assert selected == []


def test_panel_single_click_does_not_switch_active_output(qapp):
    tree = LayerTree(32, 32)
    first = tree.active_output
    second = tree.add_output_texture(name="Second", width=32, height=32, select=False)
    panel = VariablesPanel(tree)
    panel._on_output_card_selected(second)
    assert tree.active_output is first
    assert panel._selected_output is second
    panel._on_output_open_requested(second)
    assert tree.active_output is second
