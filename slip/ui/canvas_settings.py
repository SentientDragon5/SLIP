"""
SLIP Canvas Settings: Document Dimensions and Background Color Inspector Tab.
"""

from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QWidget, QVBoxLayout, QGroupBox, QFormLayout, QCheckBox, QPushButton
from slip.ui.field_editors.spinbox import DraggableSpinBox


class CanvasSettings(QWidget):
    """Panel for configuring canvas dimensions and background color."""
    sizeChanged = Signal(int, int)
    bgChanged = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self._updating = False
        self._custom_color = QColor("#FFFFFF")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(10)

        # 1. Canvas Size
        size_box = QGroupBox("Canvas Size")
        size_layout = QFormLayout(size_box)
        size_layout.setContentsMargins(8, 10, 8, 8)
        size_layout.setSpacing(6)

        self.width_spin = self._make_spin(size_layout, "Width", self._on_size)
        self.height_spin = self._make_spin(size_layout, "Height", self._on_size)
        layout.addWidget(size_box)

        # 2. Background
        bg_box = QGroupBox("Background")
        bg_layout = QFormLayout(bg_box)
        bg_layout.setContentsMargins(8, 10, 8, 8)
        bg_layout.setSpacing(6)

        self.trans_check = QCheckBox("Transparent", checked=True)
        self.trans_check.toggled.connect(self._on_trans)
        bg_layout.addRow("Mode", self.trans_check)

        self.color_btn = QPushButton(" #FFFFFF ")
        self.color_btn.setEnabled(False)
        self.color_btn.clicked.connect(self._pick_color)
        self._update_color_btn()
        bg_layout.addRow("Color", self.color_btn)
        layout.addWidget(bg_box)

        layout.addStretch()
        self.setMinimumWidth(260)

    def sizeHint(self) -> QSize:
        return QSize(280, 440)

    def _make_spin(self, layout, label, slot):
        spin = DraggableSpinBox()
        spin.setRange(1, 65536)
        spin.setValue(512)
        spin.setSuffix(" px")
        spin.valueChanged.connect(slot)
        layout.addRow(label, spin)
        return spin

    def set_canvas_size(self, w: int, h: int):
        self._updating = True
        self.width_spin.setValue(w)
        self.height_spin.setValue(h)
        self._updating = False

    def set_canvas_bg(self, color: QColor | None):
        self._updating = True
        is_trans = color is None
        self.trans_check.setChecked(is_trans)
        self.color_btn.setEnabled(not is_trans)
        if not is_trans:
            self._custom_color = color
            self._update_color_btn()
        self._updating = False

    def _on_size(self):
        if not self._updating:
            self.sizeChanged.emit(self.width_spin.value(), self.height_spin.value())

    def _on_trans(self, is_trans: bool):
        self.color_btn.setEnabled(not is_trans)
        if not self._updating:
            self.bgChanged.emit(None if is_trans else self._custom_color)

    def _pick_color(self):
        from slip.ui.field_editors import ColorPickerDialog
        dlg = ColorPickerDialog(self._custom_color, self.color_btn.window())
        pos = self.color_btn.mapToGlobal(self.color_btn.rect().bottomLeft())
        screen = self.color_btn.screen().geometry() if hasattr(self.color_btn, "screen") and self.color_btn.screen() else None
        if screen and pos.y() + 290 > screen.bottom():
            pos = self.color_btn.mapToGlobal(self.color_btn.rect().topLeft())
            pos.setY(pos.y() - 290)
        dlg.move(pos)

        def on_changed(new_c):
            self._custom_color = new_c.to_qcolor()
            self._update_color_btn()
            if not self._updating:
                self.bgChanged.emit(self._custom_color)

        dlg.colorChanged.connect(on_changed)
        dlg.exec()

    def _update_color_btn(self):
        h = self._custom_color.name().upper()
        lum = (self._custom_color.red() * 299 + self._custom_color.green() * 587 + self._custom_color.blue() * 114) / 1000
        fg = "#000000" if lum > 128 else "#FFFFFF"
        self.color_btn.setText(f" {h} ")
        self.color_btn.setStyleSheet(f"QPushButton {{ background-color: {h}; color: {fg}; font-weight: 600; border: 1px solid #363A48; border-radius: 3px; padding: 4px; }} QPushButton:disabled {{ background-color: #22242B; color: #555968; border: 1px solid #2B2E37; }}")
