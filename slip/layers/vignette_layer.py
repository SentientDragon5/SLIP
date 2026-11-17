"""
SLIP Vignette Layer: Artistic edge falloff darkening/lightening with radial falloff.
"""

import numpy as np
from PySide6.QtGui import QImage, QColor
from PySide6.QtWidgets import QWidget, QVBoxLayout
from slip.layers.base_layer import BaseLayer
from slip.ui.inspector_widgets import (
    inspector_header, inspector_spin_row, inspector_color_row
)


class VignetteLayer(BaseLayer):
    """Filter layer applying optical vignette shading towards image corners."""

    LAYER_TYPE = "Vignette"
    SHADER_FILE = "vignette.frag"
    ICON_NAME = "layer_vignette"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"><rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="12" cy="12" r="6" stroke-dasharray="2 2"/></svg>'
    CLI_FLAG = "--add_vignette"
    MENU_PARENT = ("&Filter",)
    MENU_LABEL = "&Vignette"
    MENU_SHORTCUT = None
    LAYER_PROPERTIES = ("amount", "radius", "softness", "roundness", "feather", "color")

    def __init__(
        self,
        name: str = "Vignette",
        amount: float = 0.6,
        radius: float = 0.8,
        softness: float = 0.5,
        roundness: float = 0.0,
        feather: float = 0.5,
        color: str | QColor = "#000000"
    ):
        super().__init__(name=name)
        self.amount = float(amount)      # -1.0 (lightening) to 1.0 (darkening)
        self.radius = max(0.05, float(radius))    # 0.05 to 2.5
        self.softness = max(0.01, float(softness))  # 0.01 to 1.0
        self.roundness = float(roundness)  # -1.0 (stretched/rectangular) to +1.0 (perfectly circular)
        self.feather = max(0.01, float(feather))  # 0.01 to 1.0 (falloff steepness)
        self.color = QColor(color) if isinstance(color, str) else color

    @classmethod
    def create_layer(cls, parent_widget=None):
        return cls()

    def create_inspector_widget(self, parent=None) -> QWidget:
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(inspector_header("Vignette Settings"))

        def set_amt(v):
            self.amount = v
            self.changed.emit()

        layout.addWidget(inspector_spin_row("Amount", -1.0, 1.0, 0.05, 0.6, "", lambda: self.amount, set_amt, 2))

        def set_rad(v):
            self.radius = max(0.05, v)
            self.changed.emit()

        layout.addWidget(inspector_spin_row("Radius", 0.05, 2.5, 0.05, 0.8, "", lambda: self.radius, set_rad, 2))

        def set_soft(v):
            self.softness = max(0.01, v)
            self.changed.emit()

        layout.addWidget(inspector_spin_row("Softness", 0.01, 1.0, 0.05, 0.5, "", lambda: self.softness, set_soft, 2))

        def set_round(v):
            self.roundness = v
            self.changed.emit()

        layout.addWidget(inspector_spin_row("Roundness", -1.0, 1.0, 0.05, 0.0, "", lambda: self.roundness, set_round, 2))

        def set_feat(v):
            self.feather = max(0.01, v)
            self.changed.emit()

        layout.addWidget(inspector_spin_row("Feather", 0.01, 1.0, 0.05, 0.5, "", lambda: self.feather, set_feat, 2))

        def set_col(c):
            self.color = c
            self.changed.emit()

        layout.addWidget(inspector_color_row("Color", lambda: self.color, set_col, QColor("#000000"), widget))

        return widget

    def apply(self, img: QImage) -> QImage:
        """Apply radial vignette shading."""
        if not self.visible or self.opacity <= 0.0 or abs(self.amount) < 1e-4:
            return img

        w, h = img.width(), img.height()
        if w <= 0 or h <= 0:
            return img

        aspect = w / float(h) if h > 0 else 1.0
        # Normalized coordinates from center [-1, 1]
        y_coords = np.linspace(-1.0, 1.0, h, dtype=np.float32)[:, None]
        # When roundness == 0: conform to canvas aspect ratio (elliptical)
        # When roundness > 0: interpolate towards 1:1 circular aspect ratio
        # When roundness < 0: interpolate towards flattened/wide rectangular stretch
        x_aspect = (1.0 - self.roundness) * aspect + self.roundness * 1.0
        x_coords = np.linspace(-x_aspect, x_aspect, w, dtype=np.float32)[None, :]

        # Distance metric
        dist = np.sqrt(x_coords ** 2 + y_coords ** 2)

        # Smooth falloff mask calculated with softness and feather
        inner = self.radius * (1.0 - self.softness * 0.5)
        outer = self.radius + self.softness * (0.2 + self.feather * 0.8)
        if outer <= inner:
            outer = inner + 0.01

        mask = np.clip((dist - inner) / (outer - inner), 0.0, 1.0)
        # Apply smoothstep for natural falloff
        mask = mask * mask * (3.0 - 2.0 * mask)
        # Feather power shaping
        if abs(self.feather - 0.5) > 0.01:
            power = np.exp((0.5 - self.feather) * 2.0)
            mask = np.power(mask, power)

        falloff = mask * abs(self.amount) * self.opacity

        ptr = img.bits()
        arr = np.frombuffer(ptr, dtype=np.uint8).reshape((h, w, 4))
        b = arr[:, :, 0].astype(np.float32)
        g = arr[:, :, 1].astype(np.float32)
        r = arr[:, :, 2].astype(np.float32)

        tc_b = float(self.color.blue())
        tc_g = float(self.color.green())
        tc_r = float(self.color.red())

        if self.amount > 0:
            # Darkening / tinting towards vignette color
            arr[:, :, 0] = np.clip(b * (1.0 - falloff) + tc_b * falloff + 0.5, 0, 255).astype(np.uint8)
            arr[:, :, 1] = np.clip(g * (1.0 - falloff) + tc_g * falloff + 0.5, 0, 255).astype(np.uint8)
            arr[:, :, 2] = np.clip(r * (1.0 - falloff) + tc_r * falloff + 0.5, 0, 255).astype(np.uint8)
        else:
            # Lightening / tinting outwards
            arr[:, :, 0] = np.clip(b + (255.0 - b) * falloff + 0.5, 0, 255).astype(np.uint8)
            arr[:, :, 1] = np.clip(g + (255.0 - g) * falloff + 0.5, 0, 255).astype(np.uint8)
            arr[:, :, 2] = np.clip(r + (255.0 - r) * falloff + 0.5, 0, 255).astype(np.uint8)

        return img

    def apply_float(self, arr):
        """Float mirror of apply(): radial smoothstep mask pulling toward the vignette color."""
        h, w = arr.shape[0], arr.shape[1]
        aspect = w / float(h) if h > 0 else 1.0
        y_coords = np.linspace(-1.0, 1.0, h, dtype=np.float32)[:, None]
        x_aspect = (1.0 - self.roundness) * aspect + self.roundness * 1.0
        x_coords = np.linspace(-x_aspect, x_aspect, w, dtype=np.float32)[None, :]

        dist = np.sqrt(x_coords ** 2 + y_coords ** 2)

        inner = self.radius * (1.0 - self.softness * 0.5)
        outer = self.radius + self.softness * (0.2 + self.feather * 0.8)
        if outer <= inner:
            outer = inner + 0.01

        mask = np.clip((dist - inner) / (outer - inner), 0.0, 1.0)
        mask = mask * mask * (3.0 - 2.0 * mask)
        if abs(self.feather - 0.5) > 0.01:
            power = np.exp((0.5 - self.feather) * 2.0)
            mask = np.power(mask, power)

        falloff = mask * abs(self.amount) * self.opacity
        tr, tg, tb = self.color.red() / 255.0, self.color.green() / 255.0, self.color.blue() / 255.0

        rgb = arr[:, :, :3]
        if self.amount > 0:
            # Darkening / tinting towards vignette color
            arr[:, :, :3] = rgb * (1.0 - falloff[..., None]) + np.array([tr, tg, tb], dtype=np.float32) * falloff[..., None]
        else:
            # Lightening / tinting outwards
            arr[:, :, :3] = rgb + (1.0 - rgb) * falloff[..., None]

    def __repr__(self) -> str:
        return f"<VignetteLayer '{self.name}' amount={self.amount:.2f} radius={self.radius:.2f}>"
