"""
SLIP Draggable Spinboxes: Blender-style number scrubbing with locked mouse cursor and modifiers.
"""

from PySide6.QtCore import Qt, QPoint, QEvent, Signal
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QDoubleSpinBox, QSpinBox

from slip.ui.field_editors.scrub import PIXELS_PER_STEP, COARSE_FACTOR, fine_factor


def trimmed_number(value: float, decimals: int, decimal_point: str = ".") -> str:
    """`value` to `decimals` places without trailing zeros: 12.00 -> '12', 12.50 -> '12.5'.
    Fields keep their full precision; only the shown text is shorter."""
    text = f"{value:.{decimals}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if text == "-0":
        text = "0"
    return text.replace(".", decimal_point)


class ScrubMixin:
    """Mixin providing Blender-style click-and-drag horizontal number scrubbing.

    `userEdited` (declared on each spin box class) fires once the user commits typed text
    (Enter or leaving the field), ends a scrub, or steps the number, even when the value ends
    up unchanged: any such edit is an override."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._dragging = False
        self._drag_start_pos = QPoint()
        self._scrub_remainder = 0.0  # drag not yet applied because it is below the field's resolution
        self.setCursor(Qt.SizeHorCursor)
        self.lineEdit().setCursor(Qt.SizeHorCursor)
        self.lineEdit().installEventFilter(self)
        self._typed = False  # text typed since the last commit
        self.lineEdit().textEdited.connect(self._on_typed)
        self.editingFinished.connect(self._commit_typed)

    def _on_typed(self, _text: str):
        self._typed = True

    def _commit_typed(self):
        if self._typed:
            self._typed = False
            self.userEdited.emit()

    def stepBy(self, steps: int):
        super().stepBy(steps)
        self.userEdited.emit()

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
                    self.userEdited.emit()
                    return True
                self.lineEdit().setCursor(Qt.IBeamCursor)
                self.lineEdit().selectAll()

            elif etype == QEvent.FocusOut:
                self.lineEdit().setCursor(Qt.SizeHorCursor)

        return super().eventFilter(obj, event)


class DraggableDoubleSpinBox(ScrubMixin, QDoubleSpinBox):
    """QDoubleSpinBox supporting Blender-style click-and-drag scrubbing; shows no trailing zeros."""

    userEdited = Signal()

    def textFromValue(self, value: float) -> str:
        return trimmed_number(value, self.decimals(), self.locale().decimalPoint())


class DraggableSpinBox(ScrubMixin, QSpinBox):
    """QSpinBox supporting Blender-style click-and-drag scrubbing."""

    userEdited = Signal()
