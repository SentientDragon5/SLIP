"""
SLIP Auto Horizon Layer: detects a horizon and exposes it as a guide.

Like CropLayer, this layer does not paint into the composite. It owns a guide
(the detected horizon line) and can override the output transform at the export
boundary: the final composite is rotated to level the detected horizon. The
guide is drawn on the canvas and can be used for snapping/alignment.
"""

import math

import numpy as np
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QCheckBox, QPushButton, QLabel,
)

from slip.layers.base_layer import BaseLayer
from slip.ui.field_editors import DraggableDoubleSpinBox
from slip.ui.inspector_widgets import inspector_header, inspector_row, make_reset_btn
from slip.layers.properties import Prop


def detect_horizon_angle(img: QImage, max_width: int = 256) -> tuple[float, float]:
    """Estimate the dominant near-horizontal edge angle in degrees.

    Returns (angle, confidence). For each column the strongest vertical-gradient
    band marks the horizon; a least-squares fit of its y position recovers the
    tilt. Vectorized NumPy on a small preview copy keeps large documents cheap.
    """
    if img is None or img.isNull() or img.width() <= 1 or img.height() <= 1:
        return 0.0, 0.0

    scale = min(1.0, float(max_width) / max(1, img.width()))
    sw = max(2, int(round(img.width() * scale)))
    sh = max(2, int(round(img.height() * scale)))
    small = img.scaled(sw, sh, Qt.KeepAspectRatio, Qt.FastTransformation)
    arr = np.frombuffer(small.constBits(), dtype=np.uint8).reshape(sh, sw, 4)
    lum = (
        0.299 * arr[:, :, 2].astype(np.float32)
        + 0.587 * arr[:, :, 1].astype(np.float32)
        + 0.114 * arr[:, :, 0].astype(np.float32)
    ) / 255.0

    gy, _ = np.gradient(lum)
    # Per column, locate the strongest near-horizontal edge by the centroid of
    # vertical-gradient energy. Fitting y(x) recovers tilts that local gradient
    # orientation misses on aliased (stair-stepped) lines.
    energy = np.abs(gy) ** 2
    row_weights = energy.sum(axis=0)
    valid = row_weights > 1e-3
    xs = np.arange(sw, dtype=np.float64)[valid]
    if xs.size < max(4, sw // 8):
        return 0.0, 0.0
    ys = (energy * np.arange(sh, dtype=np.float64)[:, None]).sum(axis=0) / (
        row_weights + 1e-9
    )
    ys = ys[valid]
    slope, _ = np.polyfit(xs, ys, 1)
    angle = math.degrees(math.atan(float(slope)))
    confidence = min(1.0, float(xs.size) / float(sw))
    return float(angle), float(confidence)


class HorizonLayer(BaseLayer):
    """Non-rendering guide layer that can level the final output composite."""

    LAYER_TYPE = "Horizon"
    CLI_FLAG = "--add_horizon"
    MENU_PARENT = ("&Layer",)
    MENU_LABEL = "&Auto Horizon Guide"
    MENU_SHORTCUT = None
    ICON_NAME = "layer_horizon"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"><path d="M2 12h20"/><path d="M4 6l4 6"/><path d="M16 18l4-6"/></svg>'
    PROPERTIES = (
        Prop("angle", "float", 0.0, "Horizon tilt in degrees; the output is rotated by this to level it.",
             min=-90.0, max=90.0, suffix=" deg"),
        Prop("manual", "bool", False, "Keep the set angle instead of updating it from detection."),
        Prop("guide_visible", "bool", True, "Show the horizon guide line on the canvas."),
        Prop("apply_to_output", "bool", True, "Level the output (overrides the output rotation)."),
        Prop("guide_color", "color", "#4C8BF5", "Color of the guide line."),
    )
    always_on_top = False

    def __init__(
        self,
        name: str = "Horizon",
        angle: float = 0.0,
        manual: bool = False,
        guide_visible: bool = True,
        apply_to_output: bool = True,
        guide_color: str = "#4C8BF5",
    ):
        super().__init__(name=name)
        self.angle = float(angle)
        self.manual = bool(manual)
        self.guide_visible = bool(guide_visible)
        self.apply_to_output = bool(apply_to_output)
        self.guide_color = str(guide_color)
        self.confidence = 0.0

    @classmethod
    def create_layer(cls, parent=None) -> "HorizonLayer":
        return cls()

    def apply(self, target: QImage) -> QImage:
        """No in-frame paint; the guide is an overlay and an output-boundary transform."""
        return target

    # ------------------------------------------------------------------
    # Guide geometry
    # ------------------------------------------------------------------

    def get_guide_line(self, width: int, height: int, length_scale: float = 1.5):
        """Return the horizon line endpoints in top-left document coordinates."""
        cx, cy = width / 2.0, height / 2.0
        half = max(width, height) * length_scale / 2.0
        rad = math.radians(self.angle)
        dx, dy = math.cos(rad) * half, math.sin(rad) * half
        return QPointF(cx - dx, cy - dy), QPointF(cx + dx, cy + dy)

    def get_level_angle(self) -> float:
        """Rotation applied at the output boundary (0 when disabled)."""
        if not self.visible or self.opacity <= 0.0 or not self.apply_to_output:
            return 0.0
        return float(self.angle)

    def get_output_size(self, width: int, height: int) -> tuple[int, int]:
        """Bounding dimensions after levelling, mirroring apply_horizon()."""
        rad = math.radians(self.get_level_angle())
        c, s = abs(math.cos(rad)), abs(math.sin(rad))
        return (
            max(1, int(math.ceil(width * c + height * s))),
            max(1, int(math.ceil(width * s + height * c))),
        )

    def apply_horizon(self, source: QImage) -> QImage:
        """Rotate the composite about its centre to level the detected horizon."""
        angle = self.get_level_angle()
        if abs(angle) < 1e-4:
            return source
        sw, sh = source.width(), source.height()
        if sw <= 0 or sh <= 0:
            return source
        out_w, out_h = self.get_output_size(sw, sh)
        result = QImage(out_w, out_h, QImage.Format_ARGB32_Premultiplied)
        result.fill(Qt.transparent)
        painter = QPainter(result)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.translate(out_w / 2.0, out_h / 2.0)
        painter.rotate(-angle)
        painter.drawImage(-sw / 2.0, -sh / 2.0, source)
        painter.end()
        return result

    # ------------------------------------------------------------------
    # Detection
    # ------------------------------------------------------------------

    def detect(self, image: QImage) -> float:
        """Run detection and store the result unless the angle is manually locked."""
        angle, confidence = detect_horizon_angle(image)
        self.confidence = confidence
        if not self.manual and abs(angle - self.angle) > 1e-3:
            self.angle = angle
            self.changed.emit()
        return angle

    # ------------------------------------------------------------------
    # Inspector
    # ------------------------------------------------------------------

    def create_inspector_widget(self, parent=None) -> QWidget:
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(inspector_header("Horizon Guide"))

        angle_spin = DraggableDoubleSpinBox(minimum=-90.0, maximum=90.0, decimals=2, suffix=" deg")
        angle_spin.setValue(self.angle)
        angle_reset = make_reset_btn(
            lambda: (angle_spin.setValue(0.0), self._set_angle(0.0)), "Reset Horizon Angle"
        )
        angle_reset.setVisible(abs(self.angle) > 1e-3)
        angle_spin.valueChanged.connect(self._set_angle)
        layout.addWidget(inspector_row("Angle", angle_spin, angle_reset))

        detect_btn = QPushButton("Detect from Preview")
        detect_btn.clicked.connect(lambda: self._detect_from_preview(widget))
        layout.addWidget(detect_btn)

        self.confidence_lbl = QLabel(
            f"Confidence: {self.confidence:.0%}" if self.confidence else "Not detected yet"
        )
        self.confidence_lbl.setStyleSheet("color: #8E94A5; font-size: 10px;")
        layout.addWidget(self.confidence_lbl)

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

        manual_cb = QCheckBox("Manual angle (do not auto-update)")
        manual_cb.setChecked(self.manual)
        manual_cb.toggled.connect(self._set_manual)
        layout.addWidget(check_row(manual_cb, False, "Manual angle"))

        guide_cb = QCheckBox("Show guide on canvas")
        guide_cb.setChecked(self.guide_visible)
        guide_cb.toggled.connect(self._set_guide_visible)
        layout.addWidget(check_row(guide_cb, True, "Guide visibility"))

        output_cb = QCheckBox("Level output (override output rotation)")
        output_cb.setChecked(self.apply_to_output)
        output_cb.toggled.connect(self._set_apply_to_output)
        layout.addWidget(check_row(output_cb, True, "Output leveling"))

        hint = QLabel("Levels the final composite like Crop redefines its bounds.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #8E94A5; font-size: 10px;")
        layout.addWidget(hint)
        return widget

    def _set_angle(self, value):
        self.angle = float(value)
        self.changed.emit()

    def _set_manual(self, value):
        self.manual = bool(value)
        self.changed.emit()

    def _set_guide_visible(self, value):
        self.guide_visible = bool(value)
        self.changed.emit()

    def _set_apply_to_output(self, value):
        self.apply_to_output = bool(value)
        self.changed.emit()

    def _detect_from_preview(self, widget):
        win = widget.window()
        canvas = getattr(win, "canvas", None)
        img = getattr(canvas, "_last_composite_img", None)
        if img is None or img.isNull():
            return
        self.detect(img)
        self.confidence_lbl.setText(f"Confidence: {self.confidence:.0%}")

    def __repr__(self) -> str:
        return f"<HorizonLayer '{self.name}' angle={self.angle:.2f} manual={self.manual}>"
