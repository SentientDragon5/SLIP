"""
SLIP Vector Edit: Godot-style stacked numeric coordinate field editor.
Features:
- Stacked X (red accent) and Y (green accent) draggable spinboxes
- Optional aspect ratio lock button linking X and Y proportionally
- Signals: valueChanged(float, float)
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy
from slip.ui.icons import get_icon
from slip.ui.theme import (
    COLOR_BG_INPUT, COLOR_BORDER, COLOR_BORDER_LIGHT,
    COLOR_HIGHLIGHT, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY,
    COLOR_HIGHLIGHT_MUTED,
)
from slip.ui.field_editors.spinbox import DraggableDoubleSpinBox


class Vector2Edit(QWidget):
    """Godot-style Vector2 editor with X (red) stacked over Y (green), plus aspect lock."""
    valueChanged = Signal(float, float)

    def __init__(self, suffix="", single_step=1.0, has_link=False, min_val=-10000.0, max_val=10000.0, x_label="X", y_label="Y", parent=None):
        super().__init__(parent)
        self.has_link = has_link
        self.is_locked = bool(has_link)
        self._ratio = 1.0
        self._updating = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        boxes = QVBoxLayout()
        boxes.setContentsMargins(0, 0, 0, 0)
        boxes.setSpacing(3)

        self._wrap_x, self.spin_x = self._sub_box(x_label, "#E06C75", suffix, single_step, min_val, max_val, self._on_x)
        self._wrap_y, self.spin_y = self._sub_box(y_label, "#98C379", suffix, single_step, min_val, max_val, self._on_y)
        boxes.addWidget(self._wrap_x)
        boxes.addWidget(self._wrap_y)
        layout.addLayout(boxes, 1)

        if has_link:
            self.link_btn = QPushButton(self)
            self.link_btn.setFixedSize(22, 51)
            self.link_btn.setCursor(Qt.PointingHandCursor)
            self.link_btn.clicked.connect(self._toggle_lock)
            self._update_link()
            layout.addWidget(self.link_btn)

    def _sub_box(self, label, color, suffix, step, min_val, max_val, slot):
        w = QWidget()
        w.setFixedHeight(24)
        w.setStyleSheet(f"QWidget {{ background-color: {COLOR_BG_INPUT}; border: 1px solid {COLOR_BORDER}; border-radius: 3px; }} QWidget:hover {{ border-color: {COLOR_BORDER_LIGHT}; }}")
        wl = QHBoxLayout(w)
        wl.setContentsMargins(6, 0, 4, 0)
        wl.setSpacing(4)

        lbl = QLabel(label)
        lbl.setStyleSheet(f"color: {color}; font-weight: 700; font-size: 10px; border: none; background: transparent;")
        spin = DraggableDoubleSpinBox()
        # Ignore the size hint so narrow docks can shrink the field (the value
        # text scrolls instead of forcing the inspector wider than the window).
        spin.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        spin.setRange(min_val, max_val)
        spin.setSingleStep(step)
        spin.setDecimals(2)
        if suffix:
            spin.setSuffix(suffix)
        spin.setStyleSheet(f"background: transparent; border: none; padding: 0px; color: {COLOR_TEXT_PRIMARY};")
        spin.valueChanged.connect(slot)

        wl.addWidget(lbl)
        wl.addWidget(spin, 1)
        return w, spin

    def set_locked(self, locked: bool):
        """Set the aspect-ratio lock state explicitly (e.g. driven by a preset)."""
        self.is_locked = bool(locked) if self.has_link else False
        if self.is_locked:
            vx, vy = self.spin_x.value(), self.spin_y.value()
            self._ratio = (vy / vx) if abs(vx) > 1e-6 else 1.0
        self._update_link()

    def _toggle_lock(self):
        self.is_locked = not self.is_locked
        if self.is_locked:
            vx, vy = self.spin_x.value(), self.spin_y.value()
            self._ratio = (vy / vx) if abs(vx) > 1e-6 else 1.0
        self._update_link()

    def _update_link(self):
        icon = "chain_linked" if self.is_locked else "chain_unlinked"
        color = COLOR_HIGHLIGHT if self.is_locked else COLOR_TEXT_SECONDARY
        bg = COLOR_HIGHLIGHT_MUTED if self.is_locked else "transparent"
        border = COLOR_HIGHLIGHT if self.is_locked else COLOR_BORDER
        self.link_btn.setIcon(get_icon(icon, color, 14))
        self.link_btn.setToolTip(f"Lock Aspect Ratio ({'Locked' if self.is_locked else 'Unlocked'})")
        self.link_btn.setStyleSheet(f"QPushButton {{ background-color: {bg}; border: 1px solid {border}; border-radius: 4px; padding: 2px; }}")

    def _on_x(self, val: float):
        if not self._updating:
            if self.has_link and self.is_locked:
                self._updating = True
                self.spin_y.setValue(val * self._ratio)
                self._updating = False
            self.valueChanged.emit(self.spin_x.value(), self.spin_y.value())

    def _on_y(self, val: float):
        if not self._updating:
            if self.has_link and self.is_locked:
                self._updating = True
                self.spin_x.setValue((val / self._ratio) if abs(self._ratio) > 1e-6 else val)
                self._updating = False
            self.valueChanged.emit(self.spin_x.value(), self.spin_y.value())

    def set_values(self, x: float, y: float):
        self._updating = True
        self.spin_x.setValue(x)
        self.spin_y.setValue(y)
        self._ratio = (y / x) if abs(x) > 1e-6 else 1.0
        self._updating = False
