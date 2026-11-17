"""
SLIP Heightmap Layer: Converts input imagery to grayscale heightmap.
"""

import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QWidget, QVBoxLayout
from slip.layers.base_layer import BaseLayer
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

        ptr = img.bits()
        arr = np.frombuffer(ptr, dtype=np.uint8).reshape((h, w, 4))
        
        # Calculate Luminance
        b = arr[:, :, 0].astype(np.float32)
        g = arr[:, :, 1].astype(np.float32)
        r = arr[:, :, 2].astype(np.float32)
        
        # Standard perceptual weights
        lum = (0.114 * b + 0.587 * g + 0.299 * r)
        
        # Apply strength and invert
        if self.invert:
            lum = 255.0 - lum
            
        lum = lum * self.strength
        lum = np.clip(lum, 0.0, 255.0)
        
        # Apply opacity
        op = float(self.opacity)
        if op < 1.0:
            # Interpolate between original and grayscale
            arr[:, :, 0] = np.clip(b * (1.0 - op) + lum * op + 0.5, 0, 255).astype(np.uint8)
            arr[:, :, 1] = np.clip(g * (1.0 - op) + lum * op + 0.5, 0, 255).astype(np.uint8)
            arr[:, :, 2] = np.clip(r * (1.0 - op) + lum * op + 0.5, 0, 255).astype(np.uint8)
        else:
            arr[:, :, 0] = lum.astype(np.uint8)
            arr[:, :, 1] = lum.astype(np.uint8)
            arr[:, :, 2] = lum.astype(np.uint8)

        return img

    def apply_float(self, arr):
        """Float mirror of apply(): Rec.601 luma, optional invert, strength, opacity blend."""
        rgb = arr[:, :, :3]
        lum = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]

        if self.invert:
            lum = 1.0 - lum

        lum = np.clip(lum * self.strength, 0.0, 1.0)

        op = float(self.opacity)
        if op < 1.0:
            arr[:, :, :3] = rgb * (1.0 - op) + lum[..., None] * op
        else:
            arr[:, :, :3] = lum[..., None]

    def __repr__(self) -> str:
        return f"<HeightmapLayer '{self.name}' strength={self.strength:.2f} invert={self.invert}>"

