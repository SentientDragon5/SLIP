"""
SLIP Slider: Standard filled numeric slider bar widget.
Features:
- Solid background with proportional accent-fill bar
- Optional label on the left (e.g. 'H', 'Opacity')
- Formatted numeric value on the right (or centered if no label) with decimals and suffix
- Horizontal scrubbing with SizeHorCursor
- Shift+Drag for fine adjustment (0.1x speed)
- Ctrl+Drag for step snapping
- Mouse wheel adjustment
- Double-click inline QLineEdit for direct numeric entry (Enter to commit, Escape to cancel)
- Configurable corner rounding (all, top, bottom, none)
- Dual-access .value property (usable as float or callable: val = w.value or val = w.value())
"""

from PySide6.QtCore import Qt, Signal, QRectF, QPointF
from PySide6.QtGui import QPainter, QPainterPath, QColor, QPen, QFont, QKeyEvent, QWheelEvent
from PySide6.QtWidgets import QWidget, QLineEdit, QSizePolicy
from slip.ui.theme import COLOR_HIGHLIGHT, COLOR_BORDER, COLOR_BG_INPUT


class _FloatCallable(float):
    """Float subclass that can also be called as a method: float(w.value) or w.value()."""
    def __call__(self):
        return float(self)


class Slider(QWidget):
    """Standard stacked or standalone numeric slider with colored fill bar and scrub interaction."""

    valueChanged = Signal(float)

    def __init__(
        self,
        label: str = "",
        min_val: float = 0.0,
        max_val: float = 1.0,
        default_val: float = 0.0,
        step: float = 0.01,
        decimals: int | None = None,
        suffix: str = "",
        corner_mode: str = "all",
        height: int | None = None,
        fill_color: QColor | str = "#4772B3",
        bg_color: QColor | str | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self._label = label
        self._min = float(min_val)
        self._max = float(max_val)
        self._step = float(step)
        self._default = float(default_val)
        self._corner_mode = corner_mode  # "all", "top", "bottom", "none"
        self._suffix = suffix

        is_stacked = corner_mode in ("top", "bottom", "none")
        self._decimals = int(3 if is_stacked else 2) if decimals is None else int(decimals)
        actual_height = int(18 if is_stacked else 22) if height is None else int(height)
        actual_bg = ("#545454" if is_stacked else "#2B2D35") if bg_color is None else bg_color

        self._val = float(default_val)
        self._fill_color = QColor(fill_color)
        self._bg_color = QColor(actual_bg)
        self._border_color = QColor("#383838" if is_stacked else "#22242B")
        self._hover = False
        self._is_dragging = False
        self._drag_start_x = 0.0
        self._drag_start_val = 0.0

        self.setFixedHeight(actual_height)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.SizeHorCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        # Inline edit on double-click
        self.line_edit = QLineEdit(self)
        self.line_edit.setStyleSheet(f"""
            QLineEdit {{
                background-color: {COLOR_BG_INPUT};
                color: #FFFFFF;
                border: 1px solid {COLOR_HIGHLIGHT};
                border-radius: 3px;
                padding: 0 4px;
                font-size: 11px;
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            }}
        """)
        self.line_edit.hide()
        self.line_edit.returnPressed.connect(self._finish_edit)
        self.line_edit.editingFinished.connect(self._finish_edit)

    # -------------------------------------------------------------------------
    # Value Accessors
    # -------------------------------------------------------------------------

    @property
    def value(self) -> _FloatCallable:
        return _FloatCallable(self._val)

    @value.setter
    def value(self, v: float):
        self.setValue(v)

    def setValue(self, v: float):
        clamped = max(self._min, min(self._max, float(v))) if self._max > self._min else max(self._min, float(v))
        if abs(clamped - self._val) > 1e-7:
            self._val = clamped
            self.update()
            self.valueChanged.emit(self._val)
        else:
            self._val = clamped
            self.update()

    def setRange(self, min_val: float, max_val: float):
        self._min = float(min_val)
        self._max = float(max_val)
        self.setValue(self._val)

    def setSingleStep(self, step: float):
        self._step = float(step)

    def setDecimals(self, decimals: int):
        self._decimals = int(decimals)
        self.update()

    def setSuffix(self, suffix: str):
        self._suffix = suffix
        self.update()

    # Compatibility attributes with DraggableDoubleSpinBox
    def decimals(self) -> int:
        return self._decimals

    def minimum(self) -> float:
        return self._min

    def maximum(self) -> float:
        return self._max

    # -------------------------------------------------------------------------
    # Layout & Painting
    # -------------------------------------------------------------------------

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.line_edit.setGeometry(self.rect())

    def _get_path(self, w: float, h: float) -> QPainterPath:
        path = QPainterPath()
        r = 3.5
        if self._corner_mode == "top":
            path.moveTo(0, h)
            path.lineTo(0, r)
            path.quadTo(0, 0, r, 0)
            path.lineTo(w - r, 0)
            path.quadTo(w, 0, w, r)
            path.lineTo(w, h)
            path.closeSubpath()
        elif self._corner_mode == "bottom":
            path.moveTo(0, 0)
            path.lineTo(w, 0)
            path.lineTo(w, h - r)
            path.quadTo(w, h, w - r, h)
            path.lineTo(r, h)
            path.quadTo(0, h, 0, h - r)
            path.closeSubpath()
        elif self._corner_mode == "all":
            path.addRoundedRect(QRectF(0, 0, w, h), r, r)
        else:
            path.addRect(QRectF(0, 0, w, h))
        return path

    def enterEvent(self, event):
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        path = self._get_path(w, h)

        # 1. Base background
        bg = self._bg_color.lighter(108) if self._hover and not self._is_dragging else self._bg_color
        p.fillPath(path, bg)

        # 2. Blue proportional fill bar
        ratio = 0.0
        if self._max > self._min:
            ratio = max(0.0, min(1.0, (self._val - self._min) / (self._max - self._min)))
        if ratio > 0.0:
            fill_w = w * ratio
            p.save()
            p.setClipPath(path)
            fill_c = self._fill_color.lighter(110) if self._is_dragging else self._fill_color
            p.fillRect(QRectF(0, 0, fill_w, h), fill_c)
            p.restore()

        # 3. 1px border
        border_c = QColor("#4C8BF5") if self._is_dragging else (QColor("#454958") if self._hover else self._border_color)
        p.strokePath(path, QPen(border_c, 1.0))

        # 4. Text Display
        # Label on left if present
        if self._label:
            p.setFont(QFont("-apple-system, BlinkMacSystemFont, Segoe UI, Roboto", 8, QFont.Bold))
            p.setPen(QColor("#E1E4EA"))
            p.drawText(QRectF(8, 0, 50, h), Qt.AlignLeft | Qt.AlignVCenter, self._label)

        # Value text on right (or centered if no label)
        p.setFont(QFont("-apple-system, BlinkMacSystemFont, Segoe UI, Roboto", 8, QFont.DemiBold))
        p.setPen(QColor("#FFFFFF"))

        if self._decimals == 0:
            val_str = f"{int(round(self._val))}{self._suffix}"
        else:
            val_str = f"{self._val:.{self._decimals}f}{self._suffix}"

        if self._label:
            p.drawText(QRectF(w - 76, 0, 68, h), Qt.AlignRight | Qt.AlignVCenter, val_str)
        else:
            p.drawText(QRectF(0, 0, w, h), Qt.AlignCenter, val_str)

        p.end()

    # -------------------------------------------------------------------------
    # Mouse & Keyboard Interaction
    # -------------------------------------------------------------------------

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.setFocus()
            self._is_dragging = True
            pos = event.position() if hasattr(event, "position") else event.pos()
            self._drag_start_x = pos.x()
            self._drag_start_val = self._val
            self.update()
            event.accept()

    def mouseMoveEvent(self, event):
        if self._is_dragging:
            pos = event.position() if hasattr(event, "position") else event.pos()
            dx = pos.x() - self._drag_start_x
            span = self._max - self._min if self._max > self._min else 1.0

            # Normal: ~200px across full range; Shift: 0.1x fine scrub
            speed = 0.1 if (event.modifiers() & Qt.ShiftModifier) else 1.0
            step = (span / 200.0) * speed
            new_val = self._drag_start_val + dx * step

            # Ctrl: Snap to step
            if event.modifiers() & Qt.ControlModifier:
                step_unit = self._step if self._step > 0 else 1.0
                new_val = round(new_val / step_unit) * step_unit

            self.setValue(new_val)
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._is_dragging = False
            self.update()
            event.accept()

    def wheelEvent(self, event: QWheelEvent):
        # Hovering must not change the value: the wheel only adjusts a focused
        # fill bar. Clicking (or double-clicking) gives it focus.
        if not (self.hasFocus() or self.line_edit.hasFocus()):
            event.ignore()
            return
        delta = event.angleDelta().y()
        if delta != 0:
            step_unit = self._step if self._step > 0 else (1.0 if self._decimals == 0 else 0.05)
            if event.modifiers() & Qt.ShiftModifier:
                step_unit *= 0.1
            direction = 1.0 if delta > 0 else -1.0
            self.setValue(self._val + direction * step_unit)
            event.accept()
            return
        super().wheelEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            if self._decimals == 0:
                self.line_edit.setText(f"{int(round(self._val))}")
            else:
                self.line_edit.setText(f"{self._val:.{self._decimals}f}")
            self.line_edit.show()
            self.line_edit.setFocus()
            self.line_edit.selectAll()
            event.accept()

    def keyPressEvent(self, event: QKeyEvent):
        if self.line_edit.isVisible() and event.key() == Qt.Key_Escape:
            self.line_edit.hide()
            self.update()
            event.accept()
            return
        super().keyPressEvent(event)

    def _finish_edit(self):
        if not self.line_edit.isVisible():
            return
        txt = self.line_edit.text().strip().rstrip("%").strip()
        try:
            v = float(txt)
            self.setValue(v)
        except ValueError:
            pass
        self.line_edit.hide()
        self.update()


class FloatSliderSpinBox(Slider):
    """Standard filled slider with numeric readout and inline entry (compatibility subclass)."""

    def __init__(self, min_val: float = 0.0, max_val: float = 100.0, step: float = 1.0,
                 default_val: float = 0.0, decimals: int = 2, suffix: str = "", parent=None):
        super().__init__(
            label="",
            min_val=min_val,
            max_val=max_val,
            default_val=default_val,
            step=step,
            decimals=decimals,
            suffix=suffix,
            corner_mode="all",
            height=24,
            parent=parent
        )
