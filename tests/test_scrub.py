"""Drag-to-scrub speed: one step per PIXELS_PER_STEP pixels, Shift finer, slow drags still add up."""

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from slip.ui.field_editors import DraggableDoubleSpinBox, DraggableSpinBox
from slip.ui.field_editors.scrub import PIXELS_PER_STEP


def drag(spin, pixel_moves, modifiers=Qt.NoModifier):
    edit = spin.lineEdit()
    start = QPointF(100, 100)
    QApplication.sendEvent(edit, QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(5, 5), start, Qt.LeftButton, Qt.LeftButton, modifiers))
    spin._dragging = True  # skip the 3 px dead zone so the arithmetic is exact
    for dx in pixel_moves:
        # The cursor warps back to the start after each move, so every move is relative to it.
        point = QPointF(start.x() + dx, start.y())
        QApplication.sendEvent(edit, QMouseEvent(QEvent.Type.MouseMove, QPointF(5, 5), point, Qt.NoButton, Qt.LeftButton, modifiers))
    QApplication.sendEvent(edit, QMouseEvent(QEvent.Type.MouseButtonRelease, QPointF(5, 5), start, Qt.LeftButton, Qt.NoButton, modifiers))


def test_integer_field_needs_several_pixels_per_step(qapp):
    spin = DraggableSpinBox()
    spin.setRange(0, 100)
    drag(spin, [1] * int(PIXELS_PER_STEP * 3))
    assert spin.value() == 3


def test_shift_scrubs_finer_and_slow_drags_accumulate(qapp):
    spin = DraggableDoubleSpinBox()
    spin.setRange(0.0, 10.0)
    spin.setDecimals(2)
    spin.setSingleStep(0.1)
    drag(spin, [1] * int(PIXELS_PER_STEP * 10), Qt.ShiftModifier)
    assert abs(spin.value() - 0.1) < 1e-9


def wheel(widget):
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QWheelEvent

    event = QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(0, 0), QPoint(0, 120),
                        Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
    QApplication.sendEvent(widget, event)


def test_the_wheel_never_changes_a_value(qapp):
    from slip.ui.field_editors import Slider

    spin = DraggableDoubleSpinBox()
    spin.setRange(0.0, 10.0)
    spin.setValue(5.0)
    spin.setFocus()
    wheel(spin)
    wheel(spin.lineEdit())
    assert spin.value() == 5.0

    slider = Slider()
    start = slider.value()
    slider.setFocus()
    wheel(slider)
    assert slider.value() == start
