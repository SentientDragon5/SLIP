"""
SLIP Skin Tone Layer: targeted hue/saturation band adjustment for warm skin tones.

Selects pixels whose hue falls in a warm band (reds through yellows) with enough
saturation, then boosts saturation and adds a subtle warm push. Vectorized CPU
implementation with a bit-compatible GLSL mirror for the GPU renderer.
"""

import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QWidget, QVBoxLayout

from slip.layers.base_layer import BaseLayer
from slip.layers.image_math import bgra_view, blend_opacity, rec601_luma
from slip.ui.inspector_widgets import inspector_header, inspector_spin_row


def _hsv(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Hue in degrees [0,360) and saturation [0,1] of a float RGB array."""
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    delta = mx - mn
    safe = np.maximum(delta, 1e-6)

    hue = np.zeros_like(mx)
    is_r = (mx == r) & (delta > 0)
    is_g = (mx == g) & (delta > 0)
    is_b = (mx == b) & (delta > 0)
    hue[is_r] = np.mod((g - b)[is_r] / safe[is_r], 6.0)
    hue[is_g] = ((b - r) / safe)[is_g] + 2.0
    hue[is_b] = ((r - g) / safe)[is_b] + 4.0
    hue *= 60.0
    saturation = delta / np.maximum(mx, 1e-6)
    return hue, saturation


class SkinToneLayer(BaseLayer):
    """Warm skin-tone warmth/saturation adjustment in a targeted hue band."""

    LAYER_TYPE = "Skin Tone"
    SHADER_FILE = "skin_tone.frag"
    ICON_NAME = "layer_skin_tone"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M8 14c1.5 2 6.5 2 8 0"/><circle cx="9" cy="10" r="1" fill="{color}"/><circle cx="15" cy="10" r="1" fill="{color}"/></svg>'
    CLI_FLAG = "--add_skin_tone"
    MENU_PARENT = ("&Color",)
    MENU_LABEL = "&Skin Tone / Warmth"
    MENU_SHORTCUT = None
    LAYER_PROPERTIES = (
        "hue_center", "hue_range", "saturation", "warmth", "strength", "min_saturation",
    )

    def __init__(
        self,
        name: str = "Skin Tone",
        hue_center: float = 25.0,
        hue_range: float = 40.0,
        saturation: float = 0.3,
        warmth: float = 0.25,
        strength: float = 1.0,
        min_saturation: float = 0.15,
    ):
        super().__init__(name=name)
        self.hue_center = float(hue_center)
        self.hue_range = max(1.0, float(hue_range))
        self.saturation = float(saturation)
        self.warmth = float(warmth)
        self.strength = float(strength)
        self.min_saturation = max(0.0, float(min_saturation))

    @classmethod
    def create_layer(cls, parent=None) -> "SkinToneLayer":
        return cls()

    def create_inspector_widget(self, parent=None) -> QWidget:
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(inspector_header("Skin Tone / Warmth"))

        def bind(prop, label, lo, hi, step, digits=2):
            def setter(v):
                setattr(self, prop, float(v))
                self.changed.emit()
            layout.addWidget(inspector_spin_row(
                label, lo, hi, step, getattr(self, prop), "", lambda p=prop: getattr(self, p), setter, digits
            ))

        bind("hue_center", "Hue Center", 0.0, 360.0, 1.0, 1)
        bind("hue_range", "Hue Range", 1.0, 180.0, 1.0, 1)
        bind("min_saturation", "Min Saturation", 0.0, 1.0, 0.05)
        bind("saturation", "Saturation Boost", -1.0, 2.0, 0.05)
        bind("warmth", "Warmth", -1.0, 1.0, 0.05)
        bind("strength", "Strength", 0.0, 2.0, 0.05)
        return widget

    def _is_noop(self) -> bool:
        return (
            not self.visible or self.opacity <= 0.0 or self.strength <= 0.0
            or (abs(self.saturation) < 1e-4 and abs(self.warmth) < 1e-4)
        )

    def _select_and_adjust(self, rgb: np.ndarray) -> np.ndarray:
        """Shared adjustment math on float RGB (0..255 u8 path or 0..1 float path)."""
        hue, sat = _hsv(rgb)
        distance = np.abs(np.mod(hue - self.hue_center + 180.0, 360.0) - 180.0)
        band = np.clip(1.0 - distance / self.hue_range, 0.0, 1.0)
        smooth = band * band * (3.0 - 2.0 * band)
        gate_width = max(0.05, 0.4 - self.min_saturation)
        sat_gate = np.clip((sat - self.min_saturation) / gate_width, 0.0, 1.0)
        weight = smooth * sat_gate * self.strength

        lum = rec601_luma(rgb)
        scale = 1.0 + self.saturation * weight
        result = lum[..., None] + (rgb - lum[..., None]) * scale[..., None]
        result[..., 0] += self.warmth * 0.12 * weight
        result[..., 2] -= self.warmth * 0.12 * weight
        return result

    def apply(self, img: QImage) -> QImage:
        if self._is_noop():
            return img
        w, h = img.width(), img.height()
        if w <= 0 or h <= 0:
            return img

        arr = bgra_view(img)
        rgb = arr[:, :, 2::-1].astype(np.float32)
        adjusted = self._select_and_adjust(rgb)
        arr[:, :, 2::-1] = np.clip(
            blend_opacity(rgb, adjusted, self.opacity) + 0.5, 0, 255
        ).astype(np.uint8)
        return img

    def apply_float(self, arr):
        if self._is_noop():
            return
        rgb = arr[:, :, :3]
        adjusted = self._select_and_adjust(rgb)
        arr[:, :, :3] = blend_opacity(rgb, adjusted, self.opacity)

    def __repr__(self) -> str:
        return f"<SkinToneLayer '{self.name}' hue={self.hue_center:.0f} warmth={self.warmth:.2f}>"
