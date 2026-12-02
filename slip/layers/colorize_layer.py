"""
SLIP Colorize Layer: Adjustment layer for tinting document with a target hue/color.
"""

import numpy as np
from PySide6.QtGui import QImage, QColor
from PySide6.QtWidgets import QWidget, QVBoxLayout
from slip.layers.base_layer import BaseLayer
from slip.layers.image_math import bgra_view, blend_opacity, rec601_luma
from slip.ui.inspector_widgets import inspector_header, inspector_spin_row, inspector_color_row


class ColorizeLayer(BaseLayer):
    """Adjustment layer tinting luminance with a single target color."""

    LAYER_TYPE = "Colorize"
    SHADER_FILE = "colorize.frag"
    ICON_NAME = "layer_colorize"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"><path d="M19 11l-8-8-8.5 8.5a2.12 2.12 0 0 0 0 3l5 5a2.12 2.12 0 0 0 3 0L19 11z"/><path d="M5 2c5 5 4 9 4 9"/><path d="M22 22l-3-3"/></svg>'
    CLI_FLAG = "--add_colorize"
    MENU_PARENT = ("&Color",)
    MENU_LABEL = "&Colorize"
    MENU_SHORTCUT = None
    LAYER_PROPERTIES = ("color", "strength")

    def __init__(self, name: str = "Colorize", color: str | QColor = "#4C8BF5", strength: float = 1.0):
        super().__init__(name=name)
        self.color = QColor(color) if isinstance(color, str) else color
        self.strength = float(strength)  # 0.0 to 1.0

    @classmethod
    def create_layer(cls, parent_widget=None):
        return cls(name="Colorize")

    def create_inspector_widget(self, parent=None) -> QWidget:
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(inspector_header("Colorize Adjustment"))

        def set_col(c):
            self.color = c
            self.changed.emit()

        layout.addWidget(inspector_color_row("Tint Color", lambda: self.color, set_col, QColor("#4C8BF5"), widget))

        def set_str(v):
            self.strength = v
            self.changed.emit()

        layout.addWidget(inspector_spin_row("Strength", 0.0, 1.0, 0.05, 1.0, "", lambda: self.strength, set_str, 2))
        return widget

    def apply(self, img: QImage) -> QImage:
        """Apply color tint across document luminance."""
        if not self.visible or self.opacity <= 0.0 or self.strength <= 0.0:
            return img

        w, h = img.width(), img.height()
        if w <= 0 or h <= 0:
            return img

        arr = bgra_view(img)
        rgb = arr[:, :, 2::-1].astype(np.float32)
        lum = rec601_luma(rgb)[..., None] * (1.0 / 255.0)
        blend = float(self.strength * self.opacity)

        target = np.array(
            [self.color.red(), self.color.green(), self.color.blue()], dtype=np.float32
        )

        arr[:, :, 2::-1] = np.clip(
            blend_opacity(rgb, lum * target, blend) + 0.5, 0, 255
        ).astype(np.uint8)

        return img

    def apply_float(self, arr):
        """Float mirror of apply(): rgb*(1-b) + lum*target*b with Rec.601 luma."""
        rgb = arr[:, :, :3]
        lum = rec601_luma(rgb)[..., None]
        blend = float(self.strength * self.opacity)
        target = np.array(
            [self.color.red() / 255.0, self.color.green() / 255.0, self.color.blue() / 255.0],
            dtype=np.float32,
        )
        arr[:, :, :3] = blend_opacity(rgb, lum * target, blend)

    def __repr__(self) -> str:
        return f"<ColorizeLayer '{self.name}' color={self.color.name()} strength={self.strength:.2f}>"

