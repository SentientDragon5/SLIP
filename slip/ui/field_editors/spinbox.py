"""
SLIP Draggable Spinboxes: Blender-style number scrubbing with locked mouse cursor and modifiers.
"""

from PySide6.QtCore import Qt, QPoint, QEvent
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QDoubleSpinBox, QSpinBox

from slip.ui.field_editors.scrub import PIXELS_PER_STEP, COARSE_FACTOR, fine_factor


class ScrubMixin:
    """Mixin providing Blender-style click-and-drag horizontal number scrubbing."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._dragging = False
        self._drag_start_pos = QPoint()
        self._scrub_remainder = 0.0  # drag not yet applied because it is below the field's resolution
        self.setCursor(Qt.SizeHorCursor)
        self.lineEdit().setCursor(Qt.SizeHorCursor)
        self.lineEdit().installEventFilter(self)

    def eventFilter(self, obj, event):
        if obj == self.lineEdit():
            etype = event.type()
            if etype == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
                self._drag_start_pos = event.globalPosition().toPoint()
                self._dragging = False
                self._scrub_remainder = 0.0

            elif etype == QEvent.MouseMove and (event.buttons() & Qt.LeftButton):
                dx = event.globalPosition().toPoint().x() - self._drag_start_pos.x()
                if not self._dragging and abs(dx) >= 3:
                    self._dragging = True
                    self.setCursor(Qt.SizeHorCursor)
                    self.lineEdit().deselect()

                if self._dragging and dx != 0:
                    speed = COARSE_FACTOR if event.modifiers() & Qt.ControlModifier else fine_factor(event.modifiers())
                    self._scrub_remainder += dx / PIXELS_PER_STEP * self.singleStep() * speed
                    resolution = 1 if isinstance(self, QSpinBox) else 10 ** -self.decimals()
                    whole_units = int(round(self._scrub_remainder / resolution, 6))  # round off float drift before truncating
                    if whole_units:
                        applied = whole_units * resolution
                        self._scrub_remainder -= applied
                        self.setValue(self.value() + applied)

                    QCursor.setPos(self._drag_start_pos)
                    return True

            elif etype == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton:
                if self._dragging:
                    self._dragging = False
                    self.setCursor(Qt.SizeHorCursor)
                    return True
                self.lineEdit().setCursor(Qt.IBeamCursor)
                self.lineEdit().selectAll()

            elif etype == QEvent.FocusOut:
                self.lineEdit().setCursor(Qt.SizeHorCursor)

        return super().eventFilter(obj, event)

    def wheelEvent(self, event):
        # The wheel never changes a value (too easy to edit by accident while
        # scrolling the inspector); the panel under the field scrolls instead.
        event.ignore()


class DraggableDoubleSpinBox(ScrubMixin, QDoubleSpinBox):
    """QDoubleSpinBox supporting Blender-style click-and-drag scrubbing."""


class DraggableSpinBox(ScrubMixin, QSpinBox):
    """QSpinBox supporting Blender-style click-and-drag scrubbing."""


# Field editor aliases
DoubleSpinBox = DraggableDoubleSpinBox
SpinBox = DraggableSpinBox
