"""
SLIP Color Grading Layer: Professional Lift/Gamma/Gain and 3-Way Color Balance.
"""

import numpy as np
from PySide6.QtGui import QImage, QColor
from slip.layers.base_layer import BaseLayer
from slip.layers.image_math import bgra_view, blend_opacity, rec601_luma
from slip.layers.properties import Prop


class ColorGradingLayer(BaseLayer):
    """3-Way Color Grading adjustment layer with lift, gamma, gain, temperature, and tonal tints."""

    LAYER_TYPE = "Color Grading"
    SHADER_FILE = "color_grading.frag"
    ICON_NAME = "layer_color_grading"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="7.5" r="4.5"/><circle cx="7.5" cy="15.5" r="4.5"/><circle cx="16.5" cy="15.5" r="4.5"/></svg>'
    CLI_FLAG = "--add_color_grading"
    MENU_PARENT = ("&Color",)
    MENU_LABEL = "&Color Grading"
    MENU_SHORTCUT = None
    PROPERTIES = (
        Prop("lift", "float", 0.0, "Raises or lowers the shadows.", min=-0.5, max=0.5, step=0.02,
             label="Lift (Shadows)", section="Lift / Gamma / Gain"),
        Prop("gamma", "float", 1.0, "Midtone curve; above 1 brightens midtones.", min=0.2, max=3.0,
             label="Gamma (Mid)"),
        Prop("gain", "float", 1.0, "Multiplies the highlights.", min=0.0, max=3.0, label="Gain (High)"),
        Prop("temperature", "float", 0.0, "Cool/blue (negative) to warm/amber (positive) white balance shift.",
             min=-1.0, max=1.0, section="Tonal Balance & Temperature"),
        Prop("shadows_tint", "color", "#000000", "Color pushed into the shadows (black is neutral).",
             label="Shadow Tint"),
        Prop("highlights_tint", "color", "#FFFFFF", "Color pushed into the highlights (white is neutral).",
             label="Highlight Tint"),
    )

    def __init__(
        self,
        name: str = "Color Grading",
        lift: float = 0.0,
        gamma: float = 1.0,
        gain: float = 1.0,
        temperature: float = 0.0,
        shadows_tint: str | QColor = "#000000",
        highlights_tint: str | QColor = "#FFFFFF"
    ):
        super().__init__(name=name)
        self.lift = float(lift)              # Shadows bias: -0.5 to 0.5
        self.gamma = max(0.1, float(gamma))  # Midtones curve: 0.2 to 3.0
        self.gain = max(0.0, float(gain))    # Highlights multiplier: 0.0 to 3.0
        self.temperature = float(temperature)  # -1.0 (cool/blue) to 1.0 (warm/amber)
        self.shadows_tint = QColor(shadows_tint) if isinstance(shadows_tint, str) else shadows_tint
        self.highlights_tint = QColor(highlights_tint) if isinstance(highlights_tint, str) else highlights_tint

    @classmethod
    def create_layer(cls, parent_widget=None):
        return cls()

    def apply(self, img: QImage) -> QImage:
        """Apply vectorized color grading adjustments in-place."""
        if not self.visible or self.opacity <= 0.0:
            return img

        w, h = img.width(), img.height()
        if w <= 0 or h <= 0:
            return img

        # Check if default (no-op)
        is_default = (
            abs(self.lift) < 1e-4
            and abs(self.gamma - 1.0) < 1e-4
            and abs(self.gain - 1.0) < 1e-4
            and abs(self.temperature) < 1e-4
            and self.shadows_tint == QColor("#000000")
            and self.highlights_tint == QColor("#FFFFFF")
        )
        if is_default:
            return img

        arr = bgra_view(img)
        has_shadow_tint = self.shadows_tint != QColor("#000000")
        has_high_tint = self.highlights_tint != QColor("#FFFFFF")

        # Fast path: 256-entry LUT (over 25x faster, avoids pixel-by-pixel np.power on full image)
        if not has_shadow_tint and not has_high_tint:
            x = np.arange(256, dtype=np.float32) / 255.0
            inv_gamma = 1.0 / self.gamma
            base = np.power(np.clip(x * self.gain + self.lift, 0.0, 1.0), inv_gamma)

            temp_shift = self.temperature * 0.15 if abs(self.temperature) > 1e-4 else 0.0
            r_curve = np.clip(base + temp_shift, 0.0, 1.0)
            g_curve = base
            b_curve = np.clip(base - temp_shift, 0.0, 1.0)

            op = self.opacity
            if op < 1.0:
                lut_r = np.clip(x * (1.0 - op) + r_curve * op, 0.0, 1.0) * 255.0 + 0.5
                lut_g = np.clip(x * (1.0 - op) + g_curve * op, 0.0, 1.0) * 255.0 + 0.5
                lut_b = np.clip(x * (1.0 - op) + b_curve * op, 0.0, 1.0) * 255.0 + 0.5
            else:
                lut_r = r_curve * 255.0 + 0.5
                lut_g = g_curve * 255.0 + 0.5
                lut_b = b_curve * 255.0 + 0.5

            lut_r = np.clip(lut_r, 0, 255).astype(np.uint8)
            lut_g = np.clip(lut_g, 0, 255).astype(np.uint8)
            lut_b = np.clip(lut_b, 0, 255).astype(np.uint8)

            arr[:, :, 2] = lut_r[arr[:, :, 2]]
            arr[:, :, 1] = lut_g[arr[:, :, 1]]
            arr[:, :, 0] = lut_b[arr[:, :, 0]]
            return img

        rgb_u8 = arr[:, :, 2::-1].astype(np.float32)
        x = np.power(np.clip(rgb_u8 / 255.0 * self.gain + self.lift, 0.0, 1.0), 1.0 / self.gamma)

        # Temperature adjustment (Warm: +R, -B; Cool: +B, -R)
        if abs(self.temperature) > 1e-4:
            temp_shift = self.temperature * 0.15
            x[:, :, 0] = np.clip(x[:, :, 0] + temp_shift, 0.0, 1.0)
            x[:, :, 2] = np.clip(x[:, :, 2] - temp_shift, 0.0, 1.0)
        if has_shadow_tint or has_high_tint:
            lum = rec601_luma(x)
            if has_shadow_tint:
                # Tint shadows (weight highest at lum=0)
                shadow_weight = np.clip((1.0 - lum) ** 2.0, 0.0, 1.0)
                sr, sg, sb = self.shadows_tint.red() / 255.0, self.shadows_tint.green() / 255.0, self.shadows_tint.blue() / 255.0
                x[:, :, 0] = np.clip(x[:, :, 0] + (sr - lum) * shadow_weight * 0.5, 0.0, 1.0)
                x[:, :, 1] = np.clip(x[:, :, 1] + (sg - lum) * shadow_weight * 0.5, 0.0, 1.0)
                x[:, :, 2] = np.clip(x[:, :, 2] + (sb - lum) * shadow_weight * 0.5, 0.0, 1.0)

            if has_high_tint:
                # Tint highlights (weight highest at lum=1)
                high_weight = np.clip(lum ** 2.0, 0.0, 1.0)
                hr, hg, hb = self.highlights_tint.red() / 255.0, self.highlights_tint.green() / 255.0, self.highlights_tint.blue() / 255.0
                x[:, :, 0] = np.clip(x[:, :, 0] + (hr - lum) * high_weight * 0.5, 0.0, 1.0)
                x[:, :, 1] = np.clip(x[:, :, 1] + (hg - lum) * high_weight * 0.5, 0.0, 1.0)
                x[:, :, 2] = np.clip(x[:, :, 2] + (hb - lum) * high_weight * 0.5, 0.0, 1.0)

        arr[:, :, 2::-1] = np.clip(
            blend_opacity(rgb_u8, x * 255.0, self.opacity) + 0.5, 0, 255
        ).astype(np.uint8)

        return img

    def apply_float(self, arr):
        """Float mirror of apply(): lift/gamma/gain curve, temperature shift, shadow/highlight tints."""
        rgb = arr[:, :, :3]
        has_shadow_tint = self.shadows_tint != QColor("#000000")
        has_high_tint = self.highlights_tint != QColor("#FFFFFF")

        x = np.power(np.clip(rgb * self.gain + self.lift, 0.0, 1.0), 1.0 / self.gamma)

        if abs(self.temperature) > 1e-4:
            temp_shift = self.temperature * 0.15
            x[:, :, 0] = np.clip(x[:, :, 0] + temp_shift, 0.0, 1.0)
            x[:, :, 2] = np.clip(x[:, :, 2] - temp_shift, 0.0, 1.0)

        if has_shadow_tint or has_high_tint:
            lum = rec601_luma(x)
            if has_shadow_tint:
                shadow_weight = np.clip((1.0 - lum) ** 2.0, 0.0, 1.0)
                sr, sg, sb = self.shadows_tint.red() / 255.0, self.shadows_tint.green() / 255.0, self.shadows_tint.blue() / 255.0
                x[:, :, 0] = np.clip(x[:, :, 0] + (sr - lum) * shadow_weight * 0.5, 0.0, 1.0)
                x[:, :, 1] = np.clip(x[:, :, 1] + (sg - lum) * shadow_weight * 0.5, 0.0, 1.0)
                x[:, :, 2] = np.clip(x[:, :, 2] + (sb - lum) * shadow_weight * 0.5, 0.0, 1.0)

            if has_high_tint:
                high_weight = np.clip(lum ** 2.0, 0.0, 1.0)
                hr, hg, hb = self.highlights_tint.red() / 255.0, self.highlights_tint.green() / 255.0, self.highlights_tint.blue() / 255.0
                x[:, :, 0] = np.clip(x[:, :, 0] + (hr - lum) * high_weight * 0.5, 0.0, 1.0)
                x[:, :, 1] = np.clip(x[:, :, 1] + (hg - lum) * high_weight * 0.5, 0.0, 1.0)
                x[:, :, 2] = np.clip(x[:, :, 2] + (hb - lum) * high_weight * 0.5, 0.0, 1.0)

        arr[:, :, :3] = blend_opacity(rgb, x, float(self.opacity))

    def __repr__(self) -> str:
        return f"<ColorGradingLayer '{self.name}' lift={self.lift:.2f} gamma={self.gamma:.2f} gain={self.gain:.2f}>"
