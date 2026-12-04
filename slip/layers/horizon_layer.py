"""
SLIP Horizon Layer: levels the layers below it and crops away the empty corners.

A Crop that rotates. In the stack it rotates the composite of every layer below
it about the document center, so the canvas shows the leveled image live. Its
crop window is level and, with auto crop on, the largest rectangle of the
document's aspect ratio that fits inside the rotated image, so the exported
output has no transparent corners. A level guide line (dragged vertically on the
canvas) is the reference to line the horizon up against.
"""

import math

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from slip.layers.crop_layer import CropLayer
from slip.layers.properties import Action, Prop
from slip.ui.inspector_widgets import inspector_action_buttons, inspector_header, inspector_property_rows
from slip.ui.theme import COLOR_TEXT_SECONDARY

MAX_LEVEL_ANGLE = 45.0


DETECT_MAX_TILT = 15.0  # degrees searched either way
DETECT_COARSE_STEP = 0.5
DETECT_FINE_STEP = 0.02


def _line_strengths(vertical_gradient: np.ndarray, angles_deg: np.ndarray) -> np.ndarray:
    """For each angle, the strongest straight line at that angle: the signed vertical
    gradient summed along every parallel line (a Hough projection), largest |sum|.

    A horizon is one long edge with the same sign everywhere (sky to sea), so it sums
    up; rocks and waves have short edges of both signs that cancel out."""
    height, width = vertical_gradient.shape
    rows, columns = np.mgrid[0:height, 0:width]
    centered_columns = (columns - width / 2.0).ravel()
    row_values = rows.ravel().astype(np.float64)
    weights = vertical_gradient.ravel()
    padding = int(math.ceil(width * math.tan(math.radians(np.abs(angles_deg).max())) / 2.0)) + 2
    strengths = np.empty(len(angles_deg))
    for index, angle in enumerate(angles_deg):
        line_index = np.rint(row_values - centered_columns * math.tan(math.radians(angle))).astype(np.int64)
        sums = np.bincount(line_index + padding, weights=weights, minlength=height + 2 * padding)
        strengths[index] = np.abs(sums).max()
    return strengths


def detect_horizon_angle(img: QImage, max_width: int = 512) -> tuple[float, float]:
    """Tilt of the image's strongest long straight near-horizontal edge, in degrees.

    Returns (angle, confidence). Positive angles mean the line descends to the right
    (y grows downward), so rotating by -angle levels it. Searches +-DETECT_MAX_TILT
    coarsely, then refines around the best angle. Confidence is how much the best
    angle stands out from the typical one (0 when nothing does).
    """
    if img is None or img.isNull() or img.width() <= 1 or img.height() <= 1:
        return 0.0, 0.0

    small = img.scaledToWidth(min(max_width, img.width()), Qt.SmoothTransformation).convertToFormat(
        QImage.Format_ARGB32
    )
    width, height = small.width(), small.height()
    pixels = np.frombuffer(small.constBits(), dtype=np.uint8).reshape(height, small.bytesPerLine())
    pixels = pixels[:, : width * 4].reshape(height, width, 4).astype(np.float32)
    luminance = (0.299 * pixels[:, :, 2] + 0.587 * pixels[:, :, 1] + 0.114 * pixels[:, :, 0]) / 255.0
    vertical_gradient = np.gradient(luminance, axis=0)

    coarse_angles = np.arange(-DETECT_MAX_TILT, DETECT_MAX_TILT + 1e-9, DETECT_COARSE_STEP)
    coarse_strengths = _line_strengths(vertical_gradient, coarse_angles)
    if coarse_strengths.max() < 1e-6:
        return 0.0, 0.0
    best_coarse = coarse_angles[coarse_strengths.argmax()]
    fine_angles = np.arange(best_coarse - DETECT_COARSE_STEP, best_coarse + DETECT_COARSE_STEP + 1e-9,
                            DETECT_FINE_STEP)
    best_angle = float(fine_angles[_line_strengths(vertical_gradient, fine_angles).argmax()])
    confidence = 1.0 - float(np.median(coarse_strengths) / coarse_strengths.max())
    return round(best_angle, 2), max(0.0, min(1.0, confidence))


def inscribed_size(width: float, height: float, angle_deg: float) -> tuple[float, float]:
    """Largest centered, axis-aligned rectangle with the aspect of `width` x `height`
    that fits inside that rectangle rotated by `angle_deg`."""
    rad = math.radians(angle_deg)
    c, s = abs(math.cos(rad)), abs(math.sin(rad))
    k = min(width / (width * c + height * s), height / (width * s + height * c))
    return width * k, height * k


class HorizonLayer(CropLayer):
    """Rotates the layers below it to level the horizon and crops away the empty corners."""

    LAYER_TYPE = "Horizon"
    CLI_FLAG = "--add_horizon"
    MENU_PARENT = ("&Layer",)
    MENU_LABEL = "&Horizon"
    MENU_SHORTCUT = None
    ICON_NAME = "layer_horizon"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"><path d="M2 12h20"/><path d="M4 6l4 6"/><path d="M16 18l4-6"/></svg>'
    SHOW_TRANSFORM_GIZMO = False  # the frame follows the rotation; the guide is the handle

    ACTIONS = (
        Action("detect", "Detect from Preview",
               "Measure the horizon in the image below and set the rotation that levels it. "
               "Use this instead of guessing the angle."),
    )
    PROPERTIES = (
        Prop("angle", "float", 0.0,
             "Degrees to rotate the layers below (positive is clockwise) so the horizon is level.",
             min=-MAX_LEVEL_ANGLE, max=MAX_LEVEL_ANGLE, step=0.1, suffix=" deg", label="Rotation",
             slider=True, section="Horizon"),
        Prop("auto_crop", "bool", True,
             "Crop to the largest rectangle of the document's aspect ratio inside the rotated "
             "image, so the output has no transparent corners.",
             check_text="Crop away empty corners"),
        Prop("guide_y", "float", 0.0,
             "Vertical offset of the level guide from the center, in pixels. Drag it on the canvas.",
             suffix=" px", label="Guide Offset"),
        Prop("guide_visible", "bool", True, "Show the level guide line on the canvas.",
             check_text="Show guide"),
        Prop("guide_color", "color", "#4C8BF5", "Color of the guide line."),
    )

    def __init__(self, name: str = "Horizon", angle: float = 0.0):
        super().__init__(name=name)
        self.angle = float(angle)
        self.auto_crop = True
        self.guide_y = 0.0
        self.guide_visible = True
        self.guide_color = QColor("#4C8BF5")
        self.confidence = 0.0

    @classmethod
    def create_layer(cls, parent_widget=None) -> "HorizonLayer":
        return cls()

    # ------------------------------------------------------------------
    # Rendering: rotate everything below, crop at the output boundary
    # ------------------------------------------------------------------

    def render(self, target: QImage, render_child_fn=None):
        """Rotate the composite so far about the document center, in place."""
        if abs(self.angle) < 1e-4 or target.width() <= 0 or target.height() <= 0:
            return
        source = target.copy()
        target.fill(Qt.transparent)
        painter = QPainter(target)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.translate(target.width() / 2.0, target.height() / 2.0)
        painter.rotate(self.angle)
        painter.translate(-target.width() / 2.0, -target.height() / 2.0)
        painter.drawImage(0, 0, source)
        painter.end()

    def get_window_size(self, doc_width: int, doc_height: int) -> tuple[float, float]:
        """The level crop window: the empty-corner-free rectangle, or the whole document."""
        if not self.auto_crop:
            return float(max(1, doc_width)), float(max(1, doc_height))
        width, height = inscribed_size(float(doc_width), float(doc_height), self.angle)
        return float(max(1, math.floor(width))), float(max(1, math.floor(height)))

    def get_guide_y(self, doc_width: int, doc_height: int) -> float:
        """Guide height in top-left document coordinates, kept inside the crop window."""
        _width, window_height = self.get_window_size(doc_width, doc_height)
        half = window_height / 2.0
        return doc_height / 2.0 + max(-half, min(half, self.guide_y))

    # ------------------------------------------------------------------
    # Detection
    # ------------------------------------------------------------------

    def detect(self, image_below: QImage) -> str:
        """Action: set the rotation that levels the strongest long near-horizontal
        edge in `image_below` (the composite under this layer, before leveling)."""
        tilt, self.confidence = detect_horizon_angle(image_below)
        self.angle = max(-MAX_LEVEL_ANGLE, min(MAX_LEVEL_ANGLE, -tilt))
        self.changed.emit()
        return f"Detected a {tilt:+.2f} deg horizon; rotation set to {self.angle:.2f} deg ({self.confidence:.0%} confidence)."

    # ------------------------------------------------------------------
    # Serialization: only Horizon's own keys (the crop window is derived)
    # ------------------------------------------------------------------

    def to_dict(self) -> dict:
        d = super().to_dict()
        d["type"] = "horizon"
        for derived_key in ("width", "height"):
            d.pop(derived_key, None)
        return d

    def clone(self) -> "HorizonLayer":
        new_layer = super().clone()
        new_layer.confidence = self.confidence
        return new_layer

    # ------------------------------------------------------------------
    # Inspector
    # ------------------------------------------------------------------

    def create_inspector_widget(self, parent=None) -> QWidget:
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(inspector_property_rows(self, HorizonLayer.PROPERTIES, widget))
        layout.addWidget(inspector_action_buttons(self, widget))
        confidence_label = QLabel(
            f"Confidence: {self.confidence:.0%}" if self.confidence else "Not detected yet"
        )
        confidence_label.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 10px;")
        layout.addWidget(confidence_label)

        layout.addWidget(inspector_header("Crop"))
        layout.addWidget(inspector_property_rows(
            self, (self.field_spec("dim_opacity"),), widget
        ))
        return widget

    def __repr__(self) -> str:
        return f"<HorizonLayer '{self.name}' angle={self.angle:.2f}>"
