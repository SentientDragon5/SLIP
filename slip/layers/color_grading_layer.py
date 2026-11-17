"""
SLIP Color Grading Layer: Professional Lift/Gamma/Gain and 3-Way Color Balance.
"""

import numpy as np
from PySide6.QtGui import QImage, QColor
from PySide6.QtWidgets import QWidget, QVBoxLayout
from slip.layers.base_layer import BaseLayer
from slip.ui.inspector_widgets import (
    inspector_header, inspector_spin_row, inspector_color_row
)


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
    LAYER_PROPERTIES = (
        "lift", "gamma", "gain", "temperature",
        "shadows_tint", "highlights_tint"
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

    def create_inspector_widget(self, parent=None) -> QWidget:
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(inspector_header("Lift / Gamma / Gain"))

        def set_lift(v):
            self.lift = v
            self.changed.emit()

        layout.addWidget(inspector_spin_row("Lift (Shadows)", -0.5, 0.5, 0.02, 0.0, "", lambda: self.lift, set_lift, 2))

        def set_gamma(v):
            self.gamma = max(0.1, v)
            self.changed.emit()

        layout.addWidget(inspector_spin_row("Gamma (Mid)", 0.2, 3.0, 0.05, 1.0, "", lambda: self.gamma, set_gamma, 2))

        def set_gain(v):
            self.gain = max(0.0, v)
            self.changed.emit()

        layout.addWidget(inspector_spin_row("Gain (High)", 0.0, 3.0, 0.05, 1.0, "", lambda: self.gain, set_gain, 2))

        layout.addWidget(inspector_header("Tonal Balance & Temperature"))

        def set_temp(v):
            self.temperature = v
            self.changed.emit()

        layout.addWidget(inspector_spin_row("Temperature", -1.0, 1.0, 0.05, 0.0, "", lambda: self.temperature, set_temp, 2))

        def set_shadows(c):
            self.shadows_tint = c
            self.changed.emit()

        layout.addWidget(inspector_color_row("Shadow Tint", lambda: self.shadows_tint, set_shadows, QColor("#000000"), widget))

        def set_highs(c):
            self.highlights_tint = c
            self.changed.emit()

        layout.addWidget(inspector_color_row("Highlight Tint", lambda: self.highlights_tint, set_highs, QColor("#FFFFFF"), widget))

        return widget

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

        ptr = img.bits()
        arr = np.frombuffer(ptr, dtype=np.uint8).reshape((h, w, 4))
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

        b = arr[:, :, 0].astype(np.float32) / 255.0
        g = arr[:, :, 1].astype(np.float32) / 255.0
        r = arr[:, :, 2].astype(np.float32) / 255.0

        # 1. Lift, Gamma, Gain tonal curve
        inv_gamma = 1.0 / self.gamma
        r = np.power(np.clip(r * self.gain + self.lift, 0.0, 1.0), inv_gamma)
        g = np.power(np.clip(g * self.gain + self.lift, 0.0, 1.0), inv_gamma)
        b = np.power(np.clip(b * self.gain + self.lift, 0.0, 1.0), inv_gamma)

        # 2. Temperature adjustment (Warm: +R, -B; Cool: +B, -R)
        if abs(self.temperature) > 1e-4:
            temp_shift = self.temperature * 0.15
            r = np.clip(r + temp_shift, 0.0, 1.0)
            b = np.clip(b - temp_shift, 0.0, 1.0)
        if has_shadow_tint or has_high_tint:
            lum = 0.299 * r + 0.587 * g + 0.114 * b
            if has_shadow_tint:
                # Tint shadows (weight highest at lum=0)
                shadow_weight = np.clip((1.0 - lum) ** 2.0, 0.0, 1.0)
                sr, sg, sb = self.shadows_tint.red() / 255.0, self.shadows_tint.green() / 255.0, self.shadows_tint.blue() / 255.0
                r = np.clip(r + (sr - lum) * shadow_weight * 0.5, 0.0, 1.0)
                g = np.clip(g + (sg - lum) * shadow_weight * 0.5, 0.0, 1.0)
                b = np.clip(b + (sb - lum) * shadow_weight * 0.5, 0.0, 1.0)

            if has_high_tint:
                # Tint highlights (weight highest at lum=1)
                high_weight = np.clip(lum ** 2.0, 0.0, 1.0)
                hr, hg, hb = self.highlights_tint.red() / 255.0, self.highlights_tint.green() / 255.0, self.highlights_tint.blue() / 255.0
                r = np.clip(r + (hr - lum) * high_weight * 0.5, 0.0, 1.0)
                g = np.clip(g + (hg - lum) * high_weight * 0.5, 0.0, 1.0)
                b = np.clip(b + (hb - lum) * high_weight * 0.5, 0.0, 1.0)

        # 4. Layer opacity blend
        op = self.opacity
        if op < 1.0:
            orig_b = arr[:, :, 0].astype(np.float32)
            orig_g = arr[:, :, 1].astype(np.float32)
            orig_r = arr[:, :, 2].astype(np.float32)
            arr[:, :, 0] = np.clip(orig_b * (1.0 - op) + (b * 255.0) * op + 0.5, 0, 255).astype(np.uint8)
            arr[:, :, 1] = np.clip(orig_g * (1.0 - op) + (g * 255.0) * op + 0.5, 0, 255).astype(np.uint8)
            arr[:, :, 2] = np.clip(orig_r * (1.0 - op) + (r * 255.0) * op + 0.5, 0, 255).astype(np.uint8)
        else:
            arr[:, :, 0] = np.clip(b * 255.0 + 0.5, 0, 255).astype(np.uint8)
            arr[:, :, 1] = np.clip(g * 255.0 + 0.5, 0, 255).astype(np.uint8)
            arr[:, :, 2] = np.clip(r * 255.0 + 0.5, 0, 255).astype(np.uint8)

        return img

    def apply_float(self, arr):
        """Float mirror of apply(): lift/gamma/gain curve, temperature shift, shadow/highlight tints."""
        rgb = arr[:, :, :3]
        has_shadow_tint = self.shadows_tint != QColor("#000000")
        has_high_tint = self.highlights_tint != QColor("#FFFFFF")

        # 1. Lift, Gamma, Gain tonal curve
        inv_gamma = 1.0 / self.gamma
        x = np.power(np.clip(rgb * self.gain + self.lift, 0.0, 1.0), inv_gamma)

        # 2. Temperature adjustment (Warm: +R, -B; Cool: +B, -R)
        if abs(self.temperature) > 1e-4:
            temp_shift = self.temperature * 0.15
            x[:, :, 0] = np.clip(x[:, :, 0] + temp_shift, 0.0, 1.0)
            x[:, :, 2] = np.clip(x[:, :, 2] - temp_shift, 0.0, 1.0)

        if has_shadow_tint or has_high_tint:
            lum = 0.299 * x[:, :, 0] + 0.587 * x[:, :, 1] + 0.114 * x[:, :, 2]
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

        # 3. Layer opacity blend
        op = float(self.opacity)
        if op < 1.0:
            arr[:, :, :3] = rgb * (1.0 - op) + x * op
        else:
            arr[:, :, :3] = x

    def __repr__(self) -> str:
        return f"<ColorGradingLayer '{self.name}' lift={self.lift:.2f} gamma={self.gamma:.2f} gain={self.gain:.2f}>"
