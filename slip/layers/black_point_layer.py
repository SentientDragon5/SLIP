"""
SLIP Black Point Adjustment Layer: Independent Black Point and Shadow Threshold Calibration.
Provides high-performance vectorized 256-level LUT color remapping for calibration of deep shadows
and black clipping/lifting, independent of global exposure.
"""

import numpy as np
from PySide6.QtGui import QImage
from slip.layers.base_layer import BaseLayer
from slip.layers.image_math import bgra_view, blend_opacity
from slip.layers.properties import Prop


class BlackPointLayer(BaseLayer):
    """Adjustment layer controlling Black Point, Lift, and Shadow Roll-off."""

    LAYER_TYPE = "BlackPoint"
    SHADER_FILE = "lut.frag"
    ICON_NAME = "layer_exposure"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"><path d="M12 2v20"/><path d="M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/></svg>'
    CLI_FLAG = "--add_black_point"
    MENU_PARENT = ("&Color",)
    MENU_LABEL = "&Black Point"
    MENU_SHORTCUT = None
    PROPERTIES = (
        Prop("black_point", "float", 0.0, "Shadow threshold: raises (crushes) or lowers the point that maps to black.",
             min=-0.5, max=0.5, step=0.01, decimals=3, section="Black Point Calibration"),
        Prop("lift", "float", 0.0, "Minimum output level (pedestal) applied to the darkest tones.",
             min=-0.5, max=0.5, step=0.01, decimals=3, label="Shadow Lift"),
    )

    def __init__(self, name: str = "Black Point", black_point: float = 0.0, lift: float = 0.0):
        super().__init__(name=name)
        self.black_point = float(black_point)  # -0.5 to 0.5 (Shadow threshold / crush)
        self.lift = float(lift)                # -0.5 to 0.5 (Minimum pedestal level / floor)

    @classmethod
    def create_layer(cls, parent_widget=None):
        """Create a new default Black Point adjustment layer."""
        return cls(name="Black Point")

    def apply(self, img: QImage) -> QImage:
        """Apply black point calibration using high-speed 256-LUT."""
        if not self.visible or self.opacity <= 0.0:
            return img
        if abs(self.black_point) < 1e-4 and abs(self.lift) < 1e-4:
            return img

        lut_u8 = self.compute_lut_u8(self.black_point, self.lift, self.opacity)

        w, h = img.width(), img.height()
        if w <= 0 or h <= 0:
            return img

        arr = bgra_view(img)
        arr[:, :, :3] = lut_u8[arr[:, :, :3]]

        return img

    @classmethod
    def compute_lut_u8(cls, black_point: float, lift: float, opacity: float) -> np.ndarray:
        """256-entry uint8 lookup table shared by the CPU renderer and GPU LUT texture."""
        x = np.arange(256, dtype=np.float32) / 255.0
        bp = float(black_point)
        lift = float(lift)

        denom = max(0.001, 1.0 - bp)
        # Remap [bp, 1.0] -> [0.0, 1.0], then apply pedestal lift
        scaled = np.clip((x - bp) / denom, 0.0, 1.0)
        lut = np.clip(scaled * (1.0 - lift) + lift, 0.0, 1.0)

        if opacity >= 0.999:
            return (lut * 255.0 + 0.5).astype(np.uint8)
        orig_u8 = np.arange(256, dtype=np.float32)
        return np.clip(orig_u8 * (1.0 - opacity) + (lut * 255.0) * opacity + 0.5, 0, 255).astype(np.uint8)

    def apply_float(self, arr):
        """Float mirror of compute_lut_u8: remap [bp, 1] -> [0, 1], pedestal lift, opacity blend."""
        bp = float(self.black_point)
        lift = float(self.lift)
        denom = max(0.001, 1.0 - bp)
        x = np.clip((arr[:, :, :3] - bp) / denom, 0.0, 1.0) * (1.0 - lift) + lift
        x = np.clip(x, 0.0, 1.0)
        arr[:, :, :3] = blend_opacity(arr[:, :, :3], x, float(self.opacity))

    def __repr__(self) -> str:
        return f"<BlackPointLayer '{self.name}' bp={self.black_point:+.3f} lift={self.lift:+.3f}>"

