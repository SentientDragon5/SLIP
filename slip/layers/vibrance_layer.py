"""
SLIP Vibrance Layer: a saturation change weighted toward muted colors, after Lightroom's Vibrance.

Muted colors change the most and strongly saturated colors barely change, so a boost
livens a picture without clipping colors that were already vivid. A boost also
holds back on skin tones (orange hues) so faces do not turn orange. Negative values
mute the dull colors first and keep the vivid ones.
"""

import numpy as np
from PySide6.QtGui import QImage

from slip.layers.base_layer import BaseLayer
from slip.layers.image_math import bgra_view, hue_and_saturation, hue_band_weight, rec601_luma
from slip.layers.properties import Prop

SKIN_HUE = 25.0             # degrees: the orange of skin, as in SkinToneLayer's default band
SKIN_HUE_HALF_WIDTH = 40.0  # degrees
SKIN_PROTECTION = 0.5       # share of a boost held back on skin hues


class VibranceLayer(BaseLayer):
    """Adjustment layer: saturation weighted toward muted colors, sparing skin when boosting."""

    LAYER_TYPE = "Vibrance"
    SHADER_FILE = "vibrance.frag"
    ICON_NAME = "layer_vibrance"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10 4.5l-4.66 4.66a6.6 6.6 0 1 0 9.32 0z"/><path d="M19 2v5M16.5 4.5h5"/></svg>'
    CLI_FLAG = "--add_vibrance"
    MENU_PARENT = ("&Color",)
    MENU_LABEL = "&Vibrance"
    MENU_SHORTCUT = None
    PROPERTIES = (
        Prop("vibrance", "float", 0.0, "Saturation change weighted toward muted colors: -100 mutes dull colors "
             "first, +100 boosts them most and spares vivid colors and skin tones.",
             min=-100.0, max=100.0, step=1.0, decimals=0, section="Vibrance"),
    )

    def __init__(self, name: str = "Vibrance", vibrance: float = 0.0):
        super().__init__(name=name)
        self.vibrance = float(vibrance)

    @classmethod
    def create_layer(cls, parent_widget=None):
        return cls()

    def _is_noop(self) -> bool:
        return not self.visible or self.opacity <= 0.0 or abs(self.vibrance) < 1e-4

    def _vibrant(self, rgb: np.ndarray) -> np.ndarray:
        """Shared math on float RGB of any scale (0..255 on the 8-bit path, 0..1 on the float path)."""
        amount = self.vibrance / 100.0 * self.opacity
        hue, saturation = hue_and_saturation(rgb)
        weight = 1.0 - saturation
        if amount > 0.0:
            weight = weight * (1.0 - SKIN_PROTECTION * hue_band_weight(hue, SKIN_HUE, SKIN_HUE_HALF_WIDTH))
        luma = rec601_luma(rgb)[..., None]
        return luma + (rgb - luma) * (1.0 + amount * weight)[..., None]

    def apply(self, img: QImage) -> QImage:
        if self._is_noop() or img.width() <= 0 or img.height() <= 0:
            return img
        arr = bgra_view(img)
        rgb = arr[:, :, 2::-1].astype(np.float32)
        arr[:, :, 2::-1] = np.clip(self._vibrant(rgb) + 0.5, 0, 255).astype(np.uint8)
        return img

    def apply_float(self, arr):
        if self._is_noop():
            return
        arr[:, :, :3] = self._vibrant(arr[:, :, :3])

    def __repr__(self) -> str:
        return f"<VibranceLayer '{self.name}' vibrance={self.vibrance:.0f}>"
