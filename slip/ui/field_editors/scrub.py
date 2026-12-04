"""Drag-to-scrub speed shared by every number field and slider."""

from PySide6.QtCore import Qt

PIXELS_PER_STEP = 6.0  # number fields: one singleStep per this many pixels of drag
SLIDER_PIXELS_PER_RANGE = 600.0  # sliders: dragging this far covers the full range
FINE_FACTOR = 0.1  # hold Shift
COARSE_FACTOR = 10.0  # hold Ctrl (number fields; sliders snap to their step instead)


def fine_factor(modifiers) -> float:
    return FINE_FACTOR if modifiers & Qt.ShiftModifier else 1.0
