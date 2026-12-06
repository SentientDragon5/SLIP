"""
SLIP Vector Edit: Godot-style stacked numeric coordinate field editor.
Features:
- Stacked X (red accent) and Y (green accent) draggable spinboxes
- Optional aspect ratio lock button linking X and Y proportionally
- Signals: valueChanged(float, float)
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton, QSizePolicy
from slip.ui.icons import get_icon
from slip.ui.theme import (
    COLOR_BG_INPUT, COLOR_BORDER, COLOR_BORDER_LIGHT,
    COLOR_HIGHLIGHT, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY,
    COLOR_HIGHLIGHT_MUTED,
)
from slip.ui.field_editors.spinbox import DraggableDoubleSpinBox


def labeled_spin_box(label, color, suffix, step, min_val, max_val, slot):
    """A bordered box holding a colored axis label and a scrubbable number field."""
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


def style_link_button(button: QPushButton, locked: bool, tooltip: str):
    """Chain icon: linked and highlighted when locked, broken and muted when not."""
    color = COLOR_HIGHLIGHT if locked else COLOR_TEXT_SECONDARY
    bg = COLOR_HIGHLIGHT_MUTED if locked else "transparent"
    border = COLOR_HIGHLIGHT if locked else COLOR_BORDER
    button.setIcon(get_icon("chain_linked" if locked else "chain_unlinked", color, 14))
    button.setToolTip(tooltip)
    button.setStyleSheet(f"QPushButton {{ background-color: {bg}; border: 1px solid {border}; border-radius: 4px; padding: 2px; }}")


class Vector2Edit(QWidget):
    """Godot-style Vector2 editor with X (red) stacked over Y (green), plus aspect lock."""
    valueChanged = Signal(float, float)
    userEdited = Signal(int)  # axis the user typed or scrubbed in (0 x, 1 y), even to the same value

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

        self._wrap_x, self.spin_x = labeled_spin_box(x_label, "#E06C75", suffix, single_step, min_val, max_val, self._on_x)
        self._wrap_y, self.spin_y = labeled_spin_box(y_label, "#98C379", suffix, single_step, min_val, max_val, self._on_y)
        self.spin_x.userEdited.connect(lambda: self.userEdited.emit(0))
        self.spin_y.userEdited.connect(lambda: self.userEdited.emit(1))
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
        style_link_button(self.link_btn, self.is_locked, f"Lock Aspect Ratio ({'Locked' if self.is_locked else 'Unlocked'})")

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


class LinkedValuesEdit(QWidget):
    """Several related numbers in a grid (e.g. four corners) with a link button:
    while linked, editing one field sets all of them to that value."""
    valueChanged = Signal(list)
    userEdited = Signal(int)  # index of the field the user typed or scrubbed in

    def __init__(self, labels, columns=2, suffix="", single_step=1.0, min_val=0.0, max_val=10000.0, parent=None):
        super().__init__(parent)
        self.is_locked = False
        self._updating = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(3)
        self.spins = []
        for index, label in enumerate(labels):
            box, spin = labeled_spin_box(label, COLOR_TEXT_SECONDARY, suffix, single_step, min_val, max_val,
                                         lambda value, index=index: self._on_value(index, value))
            spin.userEdited.connect(lambda index=index: self.userEdited.emit(index))
            grid.addWidget(box, index // columns, index % columns)
            self.spins.append(spin)
        layout.addLayout(grid, 1)

        rows = (len(labels) + columns - 1) // columns
        self.link_btn = QPushButton(self)
        self.link_btn.setFixedSize(22, rows * 24 + (rows - 1) * 3)
        self.link_btn.setCursor(Qt.PointingHandCursor)
        self.link_btn.clicked.connect(lambda: self.set_locked(not self.is_locked))
        layout.addWidget(self.link_btn)
        self.set_locked(False)

    def values(self) -> list[float]:
        return [spin.value() for spin in self.spins]

    def set_values(self, values):
        self._updating = True
        for spin, value in zip(self.spins, values):
            spin.setValue(value)
        self._updating = False

    def set_locked(self, locked: bool):
        """Linking sets every field to the first one's value."""
        self.is_locked = bool(locked)
        style_link_button(self.link_btn, self.is_locked, f"Link Values ({'Linked' if self.is_locked else 'Unlinked'})")
        if self.is_locked and len(set(self.values())) > 1:
            self._on_value(0, self.spins[0].value())

    def _on_value(self, index: int, value: float):
        if self._updating:
            return
        if self.is_locked:
            self.set_values([value] * len(self.spins))
        self.valueChanged.emit(self.values())
