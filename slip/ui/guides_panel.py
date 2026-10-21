"""
SLIP Guides Panel: Dockable tab for configuring compositional overlays.
Provides toggles for Rule of Thirds, Golden Ratio, Golden Spiral,
Center Cross, Harmonic Diagonals, and appearance styling.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QCheckBox,
    QComboBox, QSlider, QPushButton, QColorDialog, QGroupBox
)
from slip.ui.theme import (
    COLOR_BG_INPUT, COLOR_BORDER, COLOR_BORDER_LIGHT,
    COLOR_HIGHLIGHT, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY,
    INSPECTOR_HEADER_STYLE, BUTTON_STYLE
)
from slip.ui.inspector_widgets import make_reset_btn, inspector_row, inspector_header


class GuidesPanel(QWidget):
    """Dockable panel controlling composition guide overlays on the canvas."""

    def __init__(self, canvas_view, parent=None):
        super().__init__(parent)
        self.canvas_view = canvas_view
        self.overlay = getattr(canvas_view, "guides_overlay", None)

        self.setAttribute(Qt.WA_StyledBackground, True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(10)

        # 1. Master Toggle
        self.master_cb = QCheckBox("Enable Composition Guides")
        self.master_cb.setChecked(True)
        self.master_cb.setStyleSheet(f"font-weight: 600; color: {COLOR_TEXT_PRIMARY}; font-size: 12px;")
        self.master_cb.toggled.connect(self._on_master_toggled)
        layout.addWidget(self.master_cb)

        # 2. Composition Overlays Group
        guides_group = QGroupBox("Overlays")
        guides_group.setStyleSheet(f"""
            QGroupBox {{
                color: {COLOR_TEXT_PRIMARY};
                font-weight: 600;
                font-size: 11px;
                border: 1px solid {COLOR_BORDER};
                border-radius: 4px;
                margin-top: 8px;
                padding-top: 10px;
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                left: 8px;
                padding: 0 4px;
            }}
        """)
        gl = QVBoxLayout(guides_group)
        gl.setContentsMargins(8, 8, 8, 8)
        gl.setSpacing(6)

        # Rule of Thirds
        self.cb_thirds = QCheckBox("Rule of Thirds (3×3 Grid)")
        self.cb_thirds.setChecked(True)
        self.cb_thirds.setStyleSheet("color: #EDEFF4; font-size: 11px;")
        self.cb_thirds.toggled.connect(self._on_change)
        gl.addWidget(self.cb_thirds)

        # Focal Points
        self.cb_points = QCheckBox("Show Focal Intersection Points")
        self.cb_points.setChecked(True)
        self.cb_points.setStyleSheet("color: #8E95A5; font-size: 10px; margin-left: 18px;")
        self.cb_points.toggled.connect(self._on_change)
        gl.addWidget(self.cb_points)

        # Golden Ratio (Phi Grid)
        self.cb_golden = QCheckBox("Golden Ratio (Phi Grid 1:0.618)")
        self.cb_golden.setChecked(False)
        self.cb_golden.setStyleSheet("color: #EDEFF4; font-size: 11px;")
        self.cb_golden.toggled.connect(self._on_change)
        gl.addWidget(self.cb_golden)

        # Golden Spiral
        spiral_row = QWidget()
        srl = QHBoxLayout(spiral_row)
        srl.setContentsMargins(0, 0, 0, 0)
        srl.setSpacing(6)

        self.cb_spiral = QCheckBox("Golden Spiral (Fibonacci)")
        self.cb_spiral.setChecked(False)
        self.cb_spiral.setStyleSheet("color: #EDEFF4; font-size: 11px;")
        self.cb_spiral.toggled.connect(self._on_change)
        srl.addWidget(self.cb_spiral, 1)

        self.combo_spiral = QComboBox()
        self.combo_spiral.addItems(["Top-Left", "Top-Right", "Bottom-Left", "Bottom-Right"])
        self.combo_spiral.setStyleSheet(f"""
            QComboBox {{
                background-color: {COLOR_BG_INPUT};
                border: 1px solid {COLOR_BORDER};
                border-radius: 3px;
                color: {COLOR_TEXT_PRIMARY};
                font-size: 10px;
                padding: 2px 4px;
            }}
        """)
        self.combo_spiral.currentTextChanged.connect(self._on_change)
        srl.addWidget(self.combo_spiral)
        gl.addWidget(spiral_row)

        # Center Crosshair
        self.cb_cross = QCheckBox("Center Crosshair Axes")
        self.cb_cross.setChecked(False)
        self.cb_cross.setStyleSheet("color: #EDEFF4; font-size: 11px;")
        self.cb_cross.toggled.connect(self._on_change)
        gl.addWidget(self.cb_cross)

        # Harmonic Diagonals
        self.cb_diag = QCheckBox("Harmonic Diagonals")
        self.cb_diag.setChecked(False)
        self.cb_diag.setStyleSheet("color: #EDEFF4; font-size: 11px;")
        self.cb_diag.toggled.connect(self._on_change)
        gl.addWidget(self.cb_diag)

        layout.addWidget(guides_group)

        # 3. Appearance Styling Group
        style_group = QGroupBox("Appearance")
        style_group.setStyleSheet(guides_group.styleSheet())
        sl = QVBoxLayout(style_group)
        sl.setContentsMargins(8, 8, 8, 8)
        sl.setSpacing(6)

        # Color
        color_row = QWidget()
        crl = QHBoxLayout(color_row)
        crl.setContentsMargins(0, 0, 0, 0)
        crl.setSpacing(6)
        c_lbl = QLabel("Color")
        c_lbl.setStyleSheet("color: #8E95A5; font-size: 11px;")
        crl.addWidget(c_lbl)

        self.color_btn = QPushButton(" #4C8BF5 ")
        self.color_btn.setFixedHeight(22)
        self.color_btn.setStyleSheet("QPushButton { background-color: #4C8BF5; color: #FFFFFF; font-weight: 600; border: 1px solid #363A48; border-radius: 3px; }")
        self.color_btn.clicked.connect(self._pick_color)
        crl.addWidget(self.color_btn, 1)

        self.color_reset = make_reset_btn(self._reset_color, "Reset Color to Studio Blue")
        crl.addWidget(self.color_reset)
        sl.addWidget(color_row)

        # Opacity Slider
        op_row = QWidget()
        opl = QHBoxLayout(op_row)
        opl.setContentsMargins(0, 0, 0, 0)
        opl.setSpacing(6)
        op_lbl = QLabel("Opacity")
        op_lbl.setStyleSheet("color: #8E95A5; font-size: 11px;")
        opl.addWidget(op_lbl)

        self.op_slider = QSlider(Qt.Horizontal)
        self.op_slider.setRange(10, 100)
        self.op_slider.setValue(65)
        self.op_slider.valueChanged.connect(self._on_opacity_changed)
        opl.addWidget(self.op_slider, 1)

        self.op_val_lbl = QLabel("65%")
        self.op_val_lbl.setFixedWidth(32)
        self.op_val_lbl.setStyleSheet("color: #EDEFF4; font-size: 11px;")
        opl.addWidget(self.op_val_lbl)
        sl.addWidget(op_row)

        # Line Style (Solid vs Dashed)
        style_row = QWidget()
        stl = QHBoxLayout(style_row)
        stl.setContentsMargins(0, 0, 0, 0)
        stl.setSpacing(6)
        st_lbl = QLabel("Line Style")
        st_lbl.setStyleSheet("color: #8E95A5; font-size: 11px;")
        stl.addWidget(st_lbl)

        self.combo_style = QComboBox()
        self.combo_style.addItems(["Dashed", "Solid"])
        self.combo_style.setStyleSheet(self.combo_spiral.styleSheet())
        self.combo_style.currentTextChanged.connect(self._on_style_changed)
        stl.addWidget(self.combo_style, 1)
        sl.addWidget(style_row)

        layout.addWidget(style_group)
        layout.addStretch()

        self._current_color = QColor(COLOR_HIGHLIGHT)

    def bind_overlay(self, overlay):
        """Bind panel to CanvasView GuidesOverlayItem."""
        self.overlay = overlay
        self._apply_to_overlay()

    def _on_master_toggled(self, checked: bool):
        if self.overlay:
            self.overlay.enabled = checked
            self.overlay.update()

    def _on_change(self):
        self._apply_to_overlay()

    def _on_opacity_changed(self, val: int):
        self.op_val_lbl.setText(f"{val}%")
        if self.overlay:
            self.overlay.opacity_val = float(val) / 100.0
            self.overlay.update()

    def _on_style_changed(self, text: str):
        if self.overlay:
            self.overlay.line_style = Qt.SolidLine if text == "Solid" else Qt.DashLine
            self.overlay.update()

    def _pick_color(self):
        dlg = QColorDialog(self._current_color, self)
        if dlg.exec():
            c = dlg.selectedColor()
            self._current_color = c
            h = c.name().upper()
            lum = (c.red() * 299 + c.green() * 587 + c.blue() * 114) / 1000
            fg = "#000000" if lum > 128 else "#FFFFFF"
            self.color_btn.setText(f" {h} ")
            self.color_btn.setStyleSheet(f"QPushButton {{ background-color: {h}; color: {fg}; font-weight: 600; border: 1px solid #363A48; border-radius: 3px; }}")
            self.color_reset.setVisible(c != QColor(COLOR_HIGHLIGHT))
            if self.overlay:
                self.overlay.color = c
                self.overlay.update()

    def _reset_color(self):
        self._current_color = QColor(COLOR_HIGHLIGHT)
        self.color_btn.setText(f" {COLOR_HIGHLIGHT} ")
        self.color_btn.setStyleSheet(f"QPushButton {{ background-color: {COLOR_HIGHLIGHT}; color: #FFFFFF; font-weight: 600; border: 1px solid #363A48; border-radius: 3px; }}")
        self.color_reset.setVisible(False)
        if self.overlay:
            self.overlay.color = self._current_color
            self.overlay.update()

    def _apply_to_overlay(self):
        if not self.overlay:
            return
        self.overlay.enabled = self.master_cb.isChecked()
        self.overlay.show_rule_of_thirds = self.cb_thirds.isChecked()
        self.overlay.show_third_points = self.cb_points.isChecked()
        self.overlay.show_golden_ratio = self.cb_golden.isChecked()
        self.overlay.show_golden_spiral = self.cb_spiral.isChecked()
        self.overlay.spiral_orientation = self.combo_spiral.currentText()
        self.overlay.show_center_cross = self.cb_cross.isChecked()
        self.overlay.show_diagonals = self.cb_diag.isChecked()
        self.overlay.color = self._current_color
        self.overlay.opacity_val = float(self.op_slider.value()) / 100.0
        self.overlay.line_style = Qt.SolidLine if self.combo_style.currentText() == "Solid" else Qt.DashLine
        self.overlay.update()
