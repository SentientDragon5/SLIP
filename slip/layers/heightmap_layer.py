"""
SLIP Heightmap Layer: Converts input imagery to grayscale heightmap.
"""

import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QWidget, QVBoxLayout
from slip.layers.base_layer import BaseLayer
from slip.layers.image_math import bgra_view, blend_opacity, rec601_luma
from slip.ui.inspector_widgets import (
    inspector_header, inspector_spin_row, inspector_checkbox_row
)


class HeightmapLayer(BaseLayer):
    """Adjustment layer converting input imagery to grayscale heightmap."""

    LAYER_TYPE = "Heightmap"
    SHADER_FILE = "heightmap.frag"
    ICON_NAME = "layer_heightmap"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20h16"/><path d="M4 16l4-8 4 4 4-8 4 12"/></svg>'
    CLI_FLAG = "--add_heightmap"
    MENU_PARENT = ("&Filter",)
    MENU_LABEL = "&Heightmap (Luminance)"
    MENU_SHORTCUT = None
    LAYER_PROPERTIES = ("strength", "invert")

    def __init__(
        self,
        name: str = "Heightmap",
        strength: float = 1.0,
        invert: bool = False
    ):
        super().__init__(name=name)
        self.strength = float(strength)
        self.invert = bool(invert)

    @classmethod
    def create_layer(cls, parent_widget=None):
        return cls(name="Heightmap")

    def create_inspector_widget(self, parent=None) -> QWidget:
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(inspector_header("Heightmap (Luminance)"))

        def set_str(v):
            self.strength = v
            self.changed.emit()

        layout.addWidget(
            inspector_spin_row(
                "Strength", 0.0, 5.0, 0.1, 1.0, "",
                lambda: self.strength, set_str, 2, with_slider=True
            )
        )

        def set_inv(v):
            self.invert = bool(v)
            self.changed.emit()

        layout.addWidget(
            inspector_checkbox_row(
                "Invert", "Invert Height", lambda: self.invert, set_inv, False
            )
        )

        return widget

    def apply(self, img: QImage) -> QImage:
        """Convert input buffer to grayscale heightmap."""
        if not self.visible or self.opacity <= 0.0:
            return img

        w, h = img.width(), img.height()
        if w <= 0 or h <= 0:
            return img

        arr = bgra_view(img)
        rgb = arr[:, :, 2::-1].astype(np.float32)

        lum = rec601_luma(rgb)
        if self.invert:
            lum = 255.0 - lum
        lum = np.clip(lum * self.strength, 0.0, 255.0)

        op = float(self.opacity)
        if op < 1.0:
            arr[:, :, 2::-1] = np.clip(
                blend_opacity(rgb, lum[..., None], op) + 0.5, 0, 255
            ).astype(np.uint8)
        else:
            # Truncation (not rounding) mirrors the GPU shader's exact path.
            arr[:, :, 2::-1] = lum[..., None].astype(np.uint8)

        return img

    def apply_float(self, arr):
        """Float mirror of apply(): Rec.601 luma, optional invert, strength, opacity blend."""
        rgb = arr[:, :, :3]
        lum = rec601_luma(rgb)
        if self.invert:
            lum = 1.0 - lum
        lum = np.clip(lum * self.strength, 0.0, 1.0)
        arr[:, :, :3] = blend_opacity(rgb, lum[..., None], float(self.opacity))

    def __repr__(self) -> str:
        return f"<HeightmapLayer '{self.name}' strength={self.strength:.2f} invert={self.invert}>"

