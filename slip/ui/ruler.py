"""
Canvas rulers (Photoshop-style): a strip along the top and left of the canvas
view showing document pixels, 0 at the canvas's top left corner. They follow pan
and zoom because the view repaints them whenever its viewport repaints.
"""

import math

from PySide6.QtCore import Qt, QPoint, QRectF
from PySide6.QtGui import QPainter, QColor, QFont
from PySide6.QtWidgets import QWidget

from slip.ui.theme import COLOR_BG_PANEL, COLOR_BORDER, COLOR_TEXT_SECONDARY, COLOR_TEXT_MUTED

RULER_THICKNESS = 18
MIN_LABEL_SPACING_PX = 60  # labelled ticks at least this far apart on screen
MIN_MINOR_SPACING_PX = 6


def major_step(zoom: float) -> float:
    """Smallest 1/2/5 x 10^n document-pixel step that is MIN_LABEL_SPACING_PX apart on screen."""
    target = MIN_LABEL_SPACING_PX / zoom
    magnitude = 10 ** math.floor(math.log10(target))
    for multiple in (1, 2, 5, 10):
        if multiple * magnitude >= target:
            return multiple * magnitude
    return 10 * magnitude


class CanvasRuler(QWidget):
    def __init__(self, canvas_view, orientation: Qt.Orientation):
        super().__init__(canvas_view)
        self.canvas_view = canvas_view
        self.orientation = orientation
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def _document_coordinate(self, screen_offset: int) -> float:
        """Document pixel under `screen_offset` along this ruler (it lines up with the viewport edge)."""
        view = self.canvas_view
        if self.orientation == Qt.Horizontal:
            return view.mapToScene(QPoint(screen_offset, 0)).x() + view.canvas_width / 2.0
        return view.mapToScene(QPoint(0, screen_offset)).y() + view.canvas_height / 2.0

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(COLOR_BG_PANEL))
        horizontal = self.orientation == Qt.Horizontal
        length = self.width() if horizontal else self.height()

        zoom = self.canvas_view.get_zoom_factor()
        step = major_step(zoom)
        minor_divisions = 10 if step * zoom / 10 >= MIN_MINOR_SPACING_PX else 5
        minor_step = step / minor_divisions

        start = self._document_coordinate(0)
        end = self._document_coordinate(length)
        low, high = min(start, end), max(start, end)
        painter.setFont(QFont(self.font().family(), 7))
        decimals = max(0, -math.floor(math.log10(step)))

        first_tick = math.floor(low / minor_step)
        last_tick = math.ceil(high / minor_step)
        for index in range(first_tick, last_tick + 1):
            value = index * minor_step
            position = (value - start) / (end - start) * length if end != start else 0.0
            is_major = index % minor_divisions == 0
            is_half = minor_divisions == 10 and index % 5 == 0
            tick_length = RULER_THICKNESS if is_major else (RULER_THICKNESS * 0.45 if is_half else RULER_THICKNESS * 0.25)
            painter.setPen(QColor(COLOR_TEXT_MUTED if not is_major else COLOR_TEXT_SECONDARY))
            if horizontal:
                painter.drawLine(int(position), RULER_THICKNESS, int(position), int(RULER_THICKNESS - tick_length))
            else:
                painter.drawLine(RULER_THICKNESS, int(position), int(RULER_THICKNESS - tick_length), int(position))
            if is_major:
                label = f"{value:.{decimals}f}"
                painter.setPen(QColor(COLOR_TEXT_SECONDARY))
                if horizontal:
                    painter.drawText(QRectF(position + 3, 0, 80, RULER_THICKNESS * 0.6), Qt.AlignLeft | Qt.AlignVCenter, label)
                else:
                    painter.save()
                    painter.translate(0, position - 3)
                    painter.rotate(-90)
                    painter.drawText(QRectF(0, 0, 80, RULER_THICKNESS * 0.6), Qt.AlignLeft | Qt.AlignVCenter, label)
                    painter.restore()

        painter.setPen(QColor(COLOR_BORDER))
        if horizontal:
            painter.drawLine(0, self.height() - 1, self.width(), self.height() - 1)
        else:
            painter.drawLine(self.width() - 1, 0, self.width() - 1, self.height())
        painter.end()
