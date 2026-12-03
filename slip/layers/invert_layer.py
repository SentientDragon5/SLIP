"""
SLIP Invert Layer: Photographic negative and channel inversion adjustment layer.
"""

import numpy as np
from PySide6.QtGui import QImage
from slip.layers.base_layer import BaseLayer
from slip.layers.image_math import bgra_view
from slip.layers.properties import Prop


class InvertLayer(BaseLayer):
    """Adjustment layer for inverting color channels (negative effect)."""

    LAYER_TYPE = "Invert"
    SHADER_FILE = "invert.frag"
    ICON_NAME = "layer_invert"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"><rect x="3" y="3" width="18" height="18" rx="2"/><polygon points="3,3 21,3 21,21" fill="{color}"/></svg>'
    CLI_FLAG = "--add_invert"
    MENU_PARENT = ("&Color",)
    MENU_LABEL = "&Invert"
    MENU_SHORTCUT = None
    PROPERTIES = (
        Prop("strength", "float", 1.0, "Mix between the original (0) and fully inverted (1) image.",
             min=0.0, max=1.0, section="Inversion Settings"),
        Prop("invert_r", "bool", True, "Invert the red channel.", label="Red Channel", check_text="Invert Red"),
        Prop("invert_g", "bool", True, "Invert the green channel.", label="Green Channel", check_text="Invert Green"),
        Prop("invert_b", "bool", True, "Invert the blue channel.", label="Blue Channel", check_text="Invert Blue"),
    )

    def __init__(
        self,
        name: str = "Invert",
        strength: float = 1.0,
        invert_r: bool = True,
        invert_g: bool = True,
        invert_b: bool = True
    ):
        super().__init__(name=name)
        self.strength = float(strength)
        self.invert_r = bool(invert_r)
        self.invert_g = bool(invert_g)
        self.invert_b = bool(invert_b)

    @classmethod
    def create_layer(cls, parent_widget=None):
        return cls()

    def apply(self, img: QImage) -> QImage:
        """Apply channel inversion."""
        if not self.visible or self.opacity <= 0.0 or self.strength <= 0.0:
            return img

        w, h = img.width(), img.height()
        if w <= 0 or h <= 0:
            return img

        arr = bgra_view(img)
        blend = float(self.strength * self.opacity)

        channels = []
        if self.invert_b: channels.append(0)
        if self.invert_g: channels.append(1)
        if self.invert_r: channels.append(2)
        if not channels:
            return img

        # Compute 256-entry lookup table (O(1) memory, zero float allocations)
        if blend >= 0.999:
            for ch in channels:
                arr[:, :, ch] = 255 - arr[:, :, ch]
        else:
            x = np.arange(256, dtype=np.float32)
            lut = np.clip(x * (1.0 - 2.0 * blend) + 255.0 * blend + 0.5, 0, 255).astype(np.uint8)
            for ch in channels:
                arr[:, :, ch] = lut[arr[:, :, ch]]

        return img

    def apply_float(self, arr):
        """Float mirror of apply(): per-channel linear inversion blend x*(1-2k)+k."""
        blend = float(self.strength * self.opacity)
        channels = []
        if self.invert_r: channels.append(0)
        if self.invert_g: channels.append(1)
        if self.invert_b: channels.append(2)
        if not channels:
            return
        for ch in channels:
            arr[:, :, ch] = np.clip(arr[:, :, ch] * (1.0 - 2.0 * blend) + blend, 0.0, 1.0)

    def __repr__(self) -> str:
        return f"<InvertLayer '{self.name}' strength={self.strength:.2f}>"
