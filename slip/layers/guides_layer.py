"""
SLIP Guides Layer: Non-destructive Composition Guides as a Canvas Layer.
Supports Rule of Thirds, Golden Ratio, Golden Spiral, Diagonals, Harmonic Armature, and Center Cross.
Always renders on top of the image layer stack.
"""

import math
from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QImage, QPainter, QColor, QPen, QBrush, QPainterPath
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QCheckBox, QComboBox, QSlider, QSpinBox, QPushButton
)
from slip.ui.field_editors import ColorPickerDialog, Color, DraggableSpinBox
from slip.layers.base_layer import BaseLayer
from slip.ui.inspector_widgets import inspector_header, inspector_row, make_reset_btn
from slip.ui.theme import (
    COLOR_HIGHLIGHT, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY,
    COLOR_TEXT_MUTED, COLOR_BORDER, COLOR_BG_INPUT
)
from slip.layers.properties import Prop


class GuidesLayer(BaseLayer):
    """Composition Guides layer rendering golden spirals, rule of thirds, diagonals, etc."""

    LAYER_TYPE = "guides"
    MENU_PARENT = ("&Layer",)
    MENU_LABEL = "&Composition Guides"
    # Normal layer rendering in stack order so composition guides apply at that point in the stack
    always_on_top = False

    PROPERTIES = (
        Prop("show_rule_of_thirds", "bool", True, "Draw the rule-of-thirds grid."),
        Prop("show_third_points", "bool", True, "Mark the four thirds focal points."),
        Prop("show_golden_ratio", "bool", False, "Draw the golden ratio (phi) grid."),
        Prop("show_golden_spiral", "bool", False, "Draw the golden (Fibonacci) spiral."),
        Prop("spiral_orientation", "choice", "Top-Left", "Corner the golden spiral starts from.",
             choices=("Top-Left", "Top-Right", "Bottom-Left", "Bottom-Right")),
        Prop("show_center_cross", "bool", False, "Draw a cross through the center."),
        Prop("show_diagonals", "bool", False, "Draw the harmonic diagonals."),
        Prop("show_harmonic_armature", "bool", False, "Draw the harmonic armature."),
        Prop("guide_color", "color", "#4A9EFF", "Color of the guide lines."),
        Prop("line_style", "choice", "Solid", "Stroke style of the guide lines.", choices=("Solid", "Dashed", "Dotted")),
        Prop("line_width", "int", 1, "Guide line thickness in pixels.", min=1, max=10, step=1),
    )

    ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" width="16" height="16">
  <rect x="1.5" y="1.5" width="13" height="13" rx="1.5" fill="none" stroke="#4A9EFF" stroke-width="1.2"/>
  <line x1="5.8" y1="1.5" x2="5.8" y2="14.5" stroke="#4A9EFF" stroke-width="0.9" stroke-dasharray="1.5 1"/>
  <line x1="10.2" y1="1.5" x2="10.2" y2="14.5" stroke="#4A9EFF" stroke-width="0.9" stroke-dasharray="1.5 1"/>
  <line x1="1.5" y1="5.8" x2="14.5" y2="5.8" stroke="#4A9EFF" stroke-width="0.9" stroke-dasharray="1.5 1"/>
  <line x1="1.5" y1="10.2" x2="14.5" y2="10.2" stroke="#4A9EFF" stroke-width="0.9" stroke-dasharray="1.5 1"/>
</svg>"""

    def __init__(self, name="Guides", **kwargs):
        super().__init__(name=name)
        self.show_rule_of_thirds = kwargs.get("show_rule_of_thirds", True)
        self.show_third_points = kwargs.get("show_third_points", True)
        self.show_golden_ratio = kwargs.get("show_golden_ratio", False)
        self.show_golden_spiral = kwargs.get("show_golden_spiral", False)
        self.spiral_orientation = kwargs.get("spiral_orientation", "Top-Left")
        self.show_center_cross = kwargs.get("show_center_cross", False)
        self.show_diagonals = kwargs.get("show_diagonals", False)
        self.show_harmonic_armature = kwargs.get("show_harmonic_armature", False)
        self.guide_color = kwargs.get("guide_color", "#4A9EFF")
        self.line_style = kwargs.get("line_style", "Solid")
        self.line_width = kwargs.get("line_width", 1)

    @classmethod
    def create_layer(cls, parent=None) -> "GuidesLayer":
        return cls()

    def apply(self, target: QImage):
        """Draw guidelines directly onto target composite image."""
        w = target.width()
        h = target.height()
        if w <= 0 or h <= 0:
            return

        painter = QPainter(target)
        painter.setRenderHint(QPainter.Antialiasing)

        c = QColor(self.guide_color)
        c.setAlphaF(max(0.01, min(1.0, self.opacity)))

        qt_style = Qt.SolidLine
        if self.line_style == "Dashed":
            qt_style = Qt.DashLine
        elif self.line_style == "Dotted":
            qt_style = Qt.DotLine

        pen = QPen(c, float(self.line_width), qt_style)
        pen.setCosmetic(True)
        painter.setPen(pen)

        fw, fh = float(w), float(h)

        # 1. Rule of Thirds
        if self.show_rule_of_thirds:
            x1, x2 = fw / 3.0, 2.0 * fw / 3.0
            y1, y2 = fh / 3.0, 2.0 * fh / 3.0

            painter.drawLine(QPointF(x1, 0), QPointF(x1, fh))
            painter.drawLine(QPointF(x2, 0), QPointF(x2, fh))
            painter.drawLine(QPointF(0, y1), QPointF(fw, y1))
            painter.drawLine(QPointF(0, y2), QPointF(fw, y2))

            if self.show_third_points:
                pt_pen = QPen(c, float(self.line_width) + 0.5, Qt.SolidLine)
                pt_pen.setCosmetic(True)
                painter.setPen(pt_pen)
                r = 4.0
                for pt in [QPointF(x1, y1), QPointF(x2, y1), QPointF(x1, y2), QPointF(x2, y2)]:
                    painter.drawEllipse(pt, r, r)
                    painter.drawLine(QPointF(pt.x() - r - 2, pt.y()), QPointF(pt.x() + r + 2, pt.y()))
                    painter.drawLine(QPointF(pt.x(), pt.y() - r - 2), QPointF(pt.x(), pt.y() + r + 2))
                painter.setPen(pen)

        # 2. Golden Ratio (Phi Grid: 1 : 0.618 : 1 => ~0.382 and ~0.618)
        if self.show_golden_ratio:
            phi = 0.6180339887
            inv_phi = 1.0 - phi  # ~0.381966
            gx1, gx2 = inv_phi * fw, phi * fw
            gy1, gy2 = inv_phi * fh, phi * fh

            phi_pen = QPen(pen)
            phi_pen.setStyle(Qt.DashDotLine)
            painter.setPen(phi_pen)
            painter.drawLine(QPointF(gx1, 0), QPointF(gx1, fh))
            painter.drawLine(QPointF(gx2, 0), QPointF(gx2, fh))
            painter.drawLine(QPointF(0, gy1), QPointF(fw, gy1))
            painter.drawLine(QPointF(0, gy2), QPointF(fw, gy2))
            painter.setPen(pen)

        # 3. Center Cross
        if self.show_center_cross:
            cx, cy = fw / 2.0, fh / 2.0
            painter.drawLine(QPointF(cx, 0), QPointF(cx, fh))
            painter.drawLine(QPointF(0, cy), QPointF(fw, cy))

        # 4. Harmonic Diagonals
        if self.show_diagonals:
            painter.drawLine(QPointF(0, 0), QPointF(fw, fh))
            painter.drawLine(QPointF(0, fh), QPointF(fw, 0))

        # 5. Harmonic Armature (Breton Reciprocal Diagonals)
        if self.show_harmonic_armature:
            painter.drawLine(QPointF(0, 0), QPointF(fw, fh))
            painter.drawLine(QPointF(0, fh), QPointF(fw, 0))
            painter.drawLine(QPointF(fw / 2.0, 0), QPointF(0, fh / 2.0))
            painter.drawLine(QPointF(fw / 2.0, 0), QPointF(fw, fh / 2.0))
            painter.drawLine(QPointF(fw / 2.0, fh), QPointF(0, fh / 2.0))
            painter.drawLine(QPointF(fw / 2.0, fh), QPointF(fw, fh / 2.0))

        # 6. Golden Spiral (Fibonacci Logarithmic Spiral)
        if self.show_golden_spiral:
            spiral_pen = QPen(c, float(self.line_width) + 0.5, Qt.SolidLine)
            spiral_pen.setCosmetic(True)
            painter.setPen(spiral_pen)
            self._draw_spiral(painter, fw, fh)

        painter.end()

    def _draw_spiral(self, painter: QPainter, w: float, h: float):
        rx, ry, rw, rh = 0.0, 0.0, w, h
        ori = self.spiral_orientation
        flip_x = "Right" in ori
        flip_y = "Bottom" in ori

        path = QPainterPath()
        first = True

        for step in range(8):
            phi = 0.6180339887
            mod = step % 4
            if mod == 0:
                cut = rw * (1.0 - phi)
                sq_rect = QRectF(rx + rw - cut, ry, cut, cut) if flip_x else QRectF(rx, ry, cut, cut)
                rx = rx if flip_x else rx + cut
                rw -= cut
                start_ang, span_ang = (0, 90) if flip_x else (180, -90)
            elif mod == 1:
                cut = rh * (1.0 - phi)
                sq_rect = QRectF(rx, ry + rh - cut, rw, cut) if flip_y else QRectF(rx, ry, rw, cut)
                ry = ry if flip_y else ry + cut
                rh -= cut
                start_ang, span_ang = (270, 90) if flip_y else (90, -90)
            elif mod == 2:
                cut = rw * (1.0 - phi)
                sq_rect = QRectF(rx, ry, cut, rh) if flip_x else QRectF(rx + rw - cut, ry, cut, rh)
                rw -= cut
                start_ang, span_ang = (180, 90) if flip_x else (0, -90)
            else:
                cut = rh * (1.0 - phi)
                sq_rect = QRectF(rx, ry, rw, cut) if flip_y else QRectF(rx, ry + rh - cut, rw, cut)
                rh -= cut
                start_ang, span_ang = (90, 90) if flip_y else (270, -90)

            arc_rect = QRectF(sq_rect.x(), sq_rect.y(), sq_rect.width() * 2, sq_rect.height() * 2)
            if first:
                path.arcMoveTo(arc_rect, start_ang)
                first = False
            path.arcTo(arc_rect, start_ang, span_ang)

        painter.drawPath(path)

    def create_inspector_widget(self, parent=None) -> QWidget:
        w = QWidget(parent)
        layout = QVBoxLayout(w)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        layout.addWidget(inspector_header("Composition Guides"))

        def check_row(cb, default: bool, label: str):
            reset = make_reset_btn(lambda: cb.setChecked(default), f"Reset {label}")
            reset.setVisible(cb.isChecked() != default)
            cb.toggled.connect(lambda state: reset.setVisible(bool(state) != default))
            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(6)
            row_layout.addWidget(cb, 1)
            row_layout.addWidget(reset)
            return row

        # Rule of Thirds
        cb_thirds = QCheckBox("Rule of Thirds")
        cb_thirds.setChecked(self.show_rule_of_thirds)
        def on_thirds(val):
            self.show_rule_of_thirds = val
            self.changed.emit()
        cb_thirds.toggled.connect(on_thirds)
        layout.addWidget(check_row(cb_thirds, True, "Rule of Thirds"))

        cb_points = QCheckBox("Thirds Focal Points")
        cb_points.setChecked(self.show_third_points)
        def on_points(val):
            self.show_third_points = val
            self.changed.emit()
        cb_points.toggled.connect(on_points)
        layout.addWidget(check_row(cb_points, True, "Thirds focal points"))

        # Golden Ratio
        cb_phi = QCheckBox("Golden Ratio (Phi Grid)")
        cb_phi.setChecked(self.show_golden_ratio)
        def on_phi(val):
            self.show_golden_ratio = val
            self.changed.emit()
        cb_phi.toggled.connect(on_phi)
        layout.addWidget(check_row(cb_phi, False, "Golden Ratio"))

        # Golden Spiral
        cb_spiral = QCheckBox("Golden Spiral (Fibonacci)")
        cb_spiral.setChecked(self.show_golden_spiral)
        def on_spiral(val):
            self.show_golden_spiral = val
            self.changed.emit()
        cb_spiral.toggled.connect(on_spiral)
        layout.addWidget(check_row(cb_spiral, False, "Golden Spiral"))

        # Spiral Orientation
        spiral_combo = QComboBox()
        spiral_combo.addItems(["Top-Left", "Top-Right", "Bottom-Left", "Bottom-Right"])
        spiral_combo.setCurrentText(self.spiral_orientation)
        def on_spiral_ori(val):
            self.spiral_orientation = val
            self.changed.emit()
        spiral_combo.currentTextChanged.connect(on_spiral_ori)
        spiral_reset = make_reset_btn(
            lambda: spiral_combo.setCurrentText("Top-Left"), "Reset spiral origin"
        )
        spiral_reset.setVisible(spiral_combo.currentText() != "Top-Left")
        spiral_combo.currentTextChanged.connect(
            lambda text: spiral_reset.setVisible(text != "Top-Left")
        )
        layout.addWidget(inspector_row("Spiral Origin", spiral_combo, spiral_reset))

        # Diagonals & Center Cross
        cb_center = QCheckBox("Center Cross")
        cb_center.setChecked(self.show_center_cross)
        def on_center(val):
            self.show_center_cross = val
            self.changed.emit()
        cb_center.toggled.connect(on_center)
        layout.addWidget(check_row(cb_center, False, "Center Cross"))

        cb_diag = QCheckBox("Harmonic Diagonals")
        cb_diag.setChecked(self.show_diagonals)
        def on_diag(val):
            self.show_diagonals = val
            self.changed.emit()
        cb_diag.toggled.connect(on_diag)
        layout.addWidget(check_row(cb_diag, False, "Harmonic diagonals"))

        cb_arm = QCheckBox("Harmonic Armature")
        cb_arm.setChecked(self.show_harmonic_armature)
        def on_arm(val):
            self.show_harmonic_armature = val
            self.changed.emit()
        cb_arm.toggled.connect(on_arm)
        layout.addWidget(check_row(cb_arm, False, "Harmonic armature"))

        layout.addWidget(inspector_header("Guide Style"))

        # Line Style
        style_combo = QComboBox()
        style_combo.addItems(["Solid", "Dashed", "Dotted"])
        style_combo.setCurrentText(self.line_style)
        def on_style(val):
            self.line_style = val
            self.changed.emit()
        style_combo.currentTextChanged.connect(on_style)
        style_reset = make_reset_btn(
            lambda: style_combo.setCurrentText("Solid"), "Reset line style"
        )
        style_reset.setVisible(style_combo.currentText() != "Solid")
        style_combo.currentTextChanged.connect(
            lambda text: style_reset.setVisible(text != "Solid")
        )
        layout.addWidget(inspector_row("Line Style", style_combo, style_reset))

        # Line Width
        width_spin = DraggableSpinBox()
        width_spin.setRange(1, 10)
        width_spin.setValue(self.line_width)
        def on_width(val):
            self.line_width = val
            self.changed.emit()
        width_spin.valueChanged.connect(on_width)
        width_reset = make_reset_btn(lambda: width_spin.setValue(1), "Reset line width")
        width_reset.setVisible(width_spin.value() != 1)
        width_spin.valueChanged.connect(lambda value: width_reset.setVisible(value != 1))
        layout.addWidget(inspector_row("Line Width", width_spin, width_reset))

        # Color
        color_btn = QPushButton(self.guide_color)
        color_btn.setStyleSheet(f"background-color: {self.guide_color}; color: #000000; font-weight: bold; border-radius: 3px;")
        def on_pick_color():
            dlg = ColorPickerDialog(self.guide_color, color_btn.window())
            pos = color_btn.mapToGlobal(color_btn.rect().bottomLeft())
            screen = color_btn.screen().geometry() if hasattr(color_btn, "screen") and color_btn.screen() else None
            if screen and pos.y() + 290 > screen.bottom():
                pos = color_btn.mapToGlobal(color_btn.rect().topLeft())
                pos.setY(pos.y() - 290)
            dlg.move(pos)

            def on_c(new_c):
                self.guide_color = new_c.to_hex(with_alpha=False)
                color_btn.setText(self.guide_color)
                qc = new_c.to_qcolor()
                lum = (qc.red() * 299 + qc.green() * 587 + qc.blue() * 114) / 1000
                fg = "#000000" if lum > 128 else "#FFFFFF"
                color_btn.setStyleSheet(f"background-color: {self.guide_color}; color: {fg}; font-weight: bold; border-radius: 3px;")
                color_reset.setVisible(self.guide_color.upper() != "#4A9EFF")
                self.changed.emit()

            dlg.colorChanged.connect(on_c)
            dlg.exec()
        color_btn.clicked.connect(on_pick_color)

        def reset_color():
            self.guide_color = "#4A9EFF"
            color_btn.setText(self.guide_color)
            color_btn.setStyleSheet(
                f"background-color: {self.guide_color}; color: #000000; font-weight: bold; border-radius: 3px;"
            )
            self.changed.emit()

        color_reset = make_reset_btn(reset_color, "Reset guide color")
        color_reset.setVisible(self.guide_color.upper() != "#4A9EFF")
        layout.addWidget(inspector_row("Color", color_btn, color_reset))

        return w
