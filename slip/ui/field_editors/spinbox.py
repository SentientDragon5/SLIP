"""
SLIP Draggable Spinboxes: Blender-style number scrubbing with locked mouse cursor and modifiers.
"""

from PySide6.QtCore import Qt, QPoint, QEvent
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QDoubleSpinBox, QSpinBox


class ScrubMixin:
    """Mixin providing Blender-style click-and-drag horizontal number scrubbing."""

    def __init__(self, *args, sensitivity: float = 0.2, **kwargs):
        super().__init__(*args, **kwargs)
        self._dragging = False
        self._drag_start_pos = QPoint()
        self._sensitivity = sensitivity
        self.setCursor(Qt.SizeHorCursor)
        self.lineEdit().setCursor(Qt.SizeHorCursor)
        self.lineEdit().installEventFilter(self)

    def eventFilter(self, obj, event):
        if obj == self.lineEdit():
            etype = event.type()
            if etype == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
                self._drag_start_pos = event.globalPosition().toPoint()
                self._dragging = False

            elif etype == QEvent.MouseMove and (event.buttons() & Qt.LeftButton):
                dx = event.globalPosition().toPoint().x() - self._drag_start_pos.x()
                if not self._dragging and abs(dx) >= 3:
                    self._dragging = True
                    self.setCursor(Qt.SizeHorCursor)
                    self.lineEdit().deselect()

                if self._dragging and dx != 0:
                    step = self.singleStep()
                    if event.modifiers() & Qt.ShiftModifier:
                        step *= 0.1
                    elif event.modifiers() & Qt.ControlModifier:
                        step *= 5.0

                    delta = dx * step * self._sensitivity
                    if isinstance(self, QSpinBox):
                        idelta = int(round(delta))
                        if idelta == 0 and dx != 0:
                            idelta = 1 if dx > 0 else -1
                        self.setValue(self.value() + idelta)
                    else:
                        self.setValue(self.value() + delta)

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


class DraggableDoubleSpinBox(ScrubMixin, QDoubleSpinBox):
    """QDoubleSpinBox supporting Blender-style click-and-drag scrubbing."""


class DraggableSpinBox(ScrubMixin, QSpinBox):
    """QSpinBox supporting Blender-style click-and-drag scrubbing."""


# Field editor aliases
DoubleSpinBox = DraggableDoubleSpinBox
SpinBox = DraggableSpinBox
