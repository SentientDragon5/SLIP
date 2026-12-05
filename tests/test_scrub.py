"""Drag-to-scrub speed: one step per PIXELS_PER_STEP pixels, Shift finer, slow drags still add up."""

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent, QWheelEvent
from PySide6.QtWidgets import QApplication, QComboBox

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

    combo = QComboBox()
    combo.addItems(["a", "b", "c"])
    combo.setCurrentIndex(1)
    wheel(combo)
    assert combo.currentIndex() == 1


def test_the_wheel_over_a_field_is_left_for_its_panel(qapp):
    """The guard keeps the wheel from the field and leaves it ignored: Qt then propagates a real
    (spontaneous) wheel event to the parent scroll area, as for any widget ignoring the wheel."""
    combo = QComboBox()
    combo.addItems(["a", "b"])
    event_down = QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(0, 0), QPoint(0, -120),
                             Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
    QApplication.sendEvent(combo, event_down)
    assert combo.currentIndex() == 0 and not event_down.isAccepted()
