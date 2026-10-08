"""
SLIP Canvas Settings: Document Dimensions and Background Color Inspector Tab.
"""

from PySide6.QtCore import Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QGroupBox, QFormLayout,
    QCheckBox, QPushButton, QColorDialog
)
from slip.ui.draggable_spinbox import DraggableSpinBox


class CanvasSettings(QWidget):
    """Panel for configuring canvas dimensions and background color."""
    sizeChanged = Signal(int, int)
    bgChanged = Signal(object)  # None for transparent, QColor for solid

    def __init__(self, parent=None):
        super().__init__(parent)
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

        self.width_spin = DraggableSpinBox()
        self.width_spin.setRange(1, 65536)
        self.width_spin.setValue(512)
        self.width_spin.setSuffix(" px")
        self.width_spin.valueChanged.connect(self._on_size_changed)
        size_layout.addRow("Width", self.width_spin)

        self.height_spin = DraggableSpinBox()
        self.height_spin.setRange(1, 65536)
        self.height_spin.setValue(512)
        self.height_spin.setSuffix(" px")
        self.height_spin.valueChanged.connect(self._on_size_changed)
        size_layout.addRow("Height", self.height_spin)
        layout.addWidget(size_box)

        # 2. Background
        bg_box = QGroupBox("Background")
        bg_layout = QFormLayout(bg_box)
        bg_layout.setContentsMargins(8, 10, 8, 8)
        bg_layout.setSpacing(6)

        self.trans_check = QCheckBox("Transparent")
        self.trans_check.setChecked(True)
        self.trans_check.toggled.connect(self._on_trans_toggled)
        bg_layout.addRow("Mode", self.trans_check)

        self.color_btn = QPushButton("Color...")
        self.color_btn.setEnabled(False)
        self.color_btn.clicked.connect(self._pick_color)
        self._update_color_btn()
        bg_layout.addRow("Color", self.color_btn)

        layout.addWidget(bg_box)
        layout.addStretch()

    def set_canvas_size(self, width: int, height: int):
        self._updating = True
        self.width_spin.setValue(width)
        self.height_spin.setValue(height)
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

    def _on_size_changed(self):
        if not self._updating:
            self.sizeChanged.emit(self.width_spin.value(), self.height_spin.value())

    def _on_trans_toggled(self, is_trans: bool):
        self.color_btn.setEnabled(not is_trans)
        if not self._updating:
            self.bgChanged.emit(None if is_trans else self._custom_color)

    def _pick_color(self):
        dlg = QColorDialog(self._custom_color, self)
        dlg.setOption(QColorDialog.ShowAlphaChannel, False)
        if dlg.exec():
            self._custom_color = dlg.selectedColor()
            self._update_color_btn()
            if not self._updating:
                self.bgChanged.emit(self._custom_color)

    def _update_color_btn(self):
        hex_col = self._custom_color.name()
        lum = (self._custom_color.red() * 299 + self._custom_color.green() * 587 + self._custom_color.blue() * 114) / 1000
        text_col = "#000000" if lum > 128 else "#FFFFFF"
        self.color_btn.setText(f" {hex_col.upper()} ")
        self.color_btn.setStyleSheet(f"""
            QPushButton {{ background-color: {hex_col}; color: {text_col}; font-weight: 600; border: 1px solid #363A48; border-radius: 3px; padding: 4px; }}
            QPushButton:disabled {{ background-color: #22242B; color: #555968; border: 1px solid #2B2E37; }}
        """)
