"""
SLIP Skin Tone Layer: targeted hue/saturation band adjustment for warm skin tones.

Selects pixels whose hue falls in a warm band (reds through yellows) with enough
saturation, then boosts saturation and adds a subtle warm push. Vectorized CPU
implementation with a bit-compatible GLSL mirror for the GPU renderer.
"""

import numpy as np
from PySide6.QtGui import QImage

from slip.layers.base_layer import BaseLayer
from slip.layers.image_math import bgra_view, blend_opacity, rec601_luma
from slip.layers.properties import Prop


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
    PROPERTIES = (
        Prop("hue_center", "float", 25.0, "Center of the targeted hue band, in degrees on the color wheel.",
             min=0.0, max=360.0, step=1.0, decimals=1, section="Skin Tone / Warmth"),
        Prop("hue_range", "float", 40.0, "Width of the targeted hue band, in degrees.",
             min=1.0, max=180.0, step=1.0, decimals=1),
        Prop("min_saturation", "float", 0.15, "Pixels less saturated than this are left alone.",
             min=0.0, max=1.0),
        Prop("saturation", "float", 0.3, "Saturation change inside the band (negative reduces).",
             min=-1.0, max=2.0, label="Saturation Boost"),
        Prop("warmth", "float", 0.25, "Shift toward warm (positive) or cool (negative) inside the band.",
             min=-1.0, max=1.0),
        Prop("strength", "float", 1.0, "Overall amount of the adjustment.", min=0.0, max=2.0),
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
