"""SLIP Before/After comparison: split-screen and onion-skin canvas item."""

from dataclasses import dataclass, field

from PySide6.QtCore import Qt, QRectF, QLineF, Signal
from PySide6.QtGui import QImage, QPainter, QPen, QColor
from PySide6.QtWidgets import QGraphicsItem

from slip.ui.theme import COLOR_HIGHLIGHT


@dataclass
class ComparisonState:
    """Which layers are hidden for the comparison render and how it is shown."""

    bypass_all: bool = False
    bypass_active: bool = False
    mode: str = "off"  # off | split | onion
    split_position: float = 0.5


def comparison_layers(layers, state: ComparisonState, primary_layer=None):
    """Return the layer list used for the comparison (bypassed) image."""
    result = list(layers or [])
    if state.bypass_all:
        # Raw source: keep only the bottom-most raster layer.
        rasters = [
            l for l in result
            if getattr(l, "LAYER_TYPE", None) in ("Import Layer", "Render Texture")
        ]
        result = [rasters[-1]] if rasters else []
    if state.bypass_active and primary_layer is not None:
        result = [l for l in result if l is not primary_layer]
    return result


class ComparisonItem(QGraphicsItem):
    """Draws the comparison image over the full composite (split or onion)."""

    positionChanged = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setZValue(1)  # above composite (0), below crop/horizon overlays
        self.setFlag(QGraphicsItem.ItemUsesExtendedStyleOption, True)
        self.setAcceptedMouseButtons(Qt.LeftButton)
        self._full = QImage()
        self._compare = QImage()
        self._state = ComparisonState()
        self._dragging = False

    def set_state(self, state: ComparisonState):
        self._state = state
        self.update()

    def set_images(self, full: QImage, compare: QImage):
        self._full = full.copy() if not full.isNull() else QImage()
        self._compare = compare.copy() if not compare.isNull() else QImage()
        self.update()

    def compare_image(self) -> QImage:
        return self._compare

    def boundingRect(self) -> QRectF:
        w = max(1, self._full.width())
        h = max(1, self._full.height())
        return QRectF(-w / 2.0, -h / 2.0, w, h)

    def paint(self, painter: QPainter, option, widget=None):
        if self._state.mode == "off" or self._full.isNull() or self._compare.isNull():
            return
        rect = self.boundingRect()
        exposed = option.exposedRect if option is not None else rect
        if not exposed.isEmpty():
            painter.setClipRect(exposed)

        if self._state.mode == "onion":
            painter.drawImage(rect, self._full)
            painter.setOpacity(0.45)
            painter.drawImage(rect, self._compare)
            painter.setOpacity(1.0)
            return

        # Split: comparison on the left of the divider, full image on the right.
        split_x = rect.left() + rect.width() * self._state.split_position
        painter.drawImage(rect, self._full)
        painter.save()
        painter.setClipRect(
            QRectF(rect.left(), rect.top(), split_x - rect.left(), rect.height())
        )
        painter.drawImage(rect, self._compare)
        painter.restore()

        pen = QPen(QColor(COLOR_HIGHLIGHT), 2.0)
        pen.setCosmetic(True)
        painter.setPen(pen)
        painter.drawLine(QLineF(split_x, rect.top(), split_x, rect.bottom()))

    def mousePressEvent(self, event):
        if self._state.mode == "split" and event.button() == Qt.LeftButton:
            self._dragging = True
            self.grabMouse()
            self._update_position(event.scenePos().x())
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging:
            self._update_position(event.scenePos().x())
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._dragging:
            self._dragging = False
            self.ungrabMouse()
            return
        super().mouseReleaseEvent(event)

    def _update_position(self, scene_x: float):
        rect = self.boundingRect()
        if rect.width() <= 0:
            return
        position = (scene_x - rect.left()) / rect.width()
        position = min(0.98, max(0.02, float(position)))
        if abs(position - self._state.split_position) > 1e-4:
            self._state.split_position = position
            self.positionChanged.emit(position)
            self.update()
