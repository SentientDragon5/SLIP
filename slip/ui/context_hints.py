"""
Context hints: the bottom-left of the status bar lists what the mouse and
modifier keys do right now (over the canvas, a gizmo handle, while dragging).

A hint is (keys, action), keys joined with '+': ("Alt+LMB", "Move pivot").
LMB / MMB / RMB draw as a mouse icon, every other key as a keycap.
"""

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QWidget

from slip.ui.icons import get_pixmap
from slip.ui.theme import COLOR_TEXT_MUTED, COLOR_TEXT_SECONDARY

Hint = tuple[str, str]

CANVAS_HINTS: tuple[Hint, ...] = (("MMB", "Pan"), ("Wheel", "Zoom"), ("Alt+Wheel", "Rotate view"))

MOUSE_ICONS = {"LMB": "mouse_left", "MMB": "mouse_middle", "RMB": "mouse_right"}
ICON_SIZE = 14
KEYCAP_PADDING = 4
KEY_GAP = 3  # between the keys of one hint
ACTION_GAP = 5  # between the keys and the action
HINT_GAP = 14  # between hints


class ContextHintBar(QWidget):
    """Paints the current hints; no child widgets, so updating it is cheap."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._hints: tuple[Hint, ...] = ()
        font = self.font()
        font.setPixelSize(11)
        self.setFont(font)

    @property
    def hints(self) -> tuple[Hint, ...]:
        return self._hints

    def set_hints(self, hints) -> None:
        hints = tuple(hints)
        if hints == self._hints:
            return
        self._hints = hints
        self.updateGeometry()
        self.update()

    def _key_width(self, key: str, metrics: QFontMetrics) -> int:
        if key in MOUSE_ICONS:
            return ICON_SIZE
        return metrics.horizontalAdvance(key) + 2 * KEYCAP_PADDING

    def sizeHint(self) -> QSize:
        metrics = self.fontMetrics()
        width = 0
        for index, (keys, action) in enumerate(self._hints):
            key_list = keys.split("+")
            width += sum(self._key_width(key, metrics) for key in key_list) + KEY_GAP * (len(key_list) - 1)
            width += ACTION_GAP + metrics.horizontalAdvance(action)
            width += HINT_GAP if index < len(self._hints) - 1 else 0
        return QSize(width + 8, 20)

    def minimumSizeHint(self) -> QSize:
        return QSize(0, 20)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        metrics = self.fontMetrics()
        mid_y = self.height() / 2.0
        cap_height = metrics.height() + 2
        x = 4.0
        for keys, action in self._hints:
            for key_index, key in enumerate(keys.split("+")):
                if key_index:
                    x += KEY_GAP
                width = self._key_width(key, metrics)
                if key in MOUSE_ICONS:
                    pixmap = get_pixmap(MOUSE_ICONS[key], COLOR_TEXT_SECONDARY, ICON_SIZE)
                    painter.drawPixmap(int(x), int(mid_y - ICON_SIZE / 2.0), pixmap)
                else:
                    cap = QRectF(x, mid_y - cap_height / 2.0, width, cap_height)
                    painter.setPen(QPen(QColor(COLOR_TEXT_MUTED), 1.0))
                    painter.setBrush(Qt.NoBrush)
                    painter.drawRoundedRect(cap.adjusted(0.5, 0.5, -0.5, -0.5), 3, 3)
                    painter.setPen(QColor(COLOR_TEXT_SECONDARY))
                    painter.drawText(cap, Qt.AlignCenter, key)
                x += width
            x += ACTION_GAP
            action_width = metrics.horizontalAdvance(action)
            painter.setPen(QColor(COLOR_TEXT_SECONDARY))
            painter.drawText(QRectF(x, 0, action_width + 1, self.height()), Qt.AlignVCenter | Qt.AlignLeft, action)
            x += action_width + HINT_GAP
        painter.end()


def show_hints(hints) -> None:
    """Show `hints` in the main window's status bar (no-op without one, e.g. in tests)."""
    from slip.ui.status_bar import SlipStatusBar

    status_bar = SlipStatusBar.instance()
    if status_bar is not None:
        status_bar.hint_bar.set_hints(hints)
