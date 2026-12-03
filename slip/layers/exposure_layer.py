import numpy as np
from PySide6.QtGui import QImage
from slip.layers.base_layer import BaseLayer
from slip.layers.image_math import bgra_view, blend_opacity
from slip.layers.properties import Prop


class ExposureLayer(BaseLayer):
    """Adjustment layer controlling Exposure (EV), Offset, and Gamma."""

    LAYER_TYPE = "Exposure"
    SHADER_FILE = "lut.frag"
    ICON_NAME = "layer_exposure"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="5"/><line x1="12" y1="1" x2="12" y2="3"/><line x1="12" y1="21" x2="12" y2="23"/><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"/><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"/><line x1="1" y1="12" x2="3" y2="12"/><line x1="21" y1="12" x2="23" y2="12"/><line x1="4.22" y1="19.78" x2="5.64" y2="18.36"/><line x1="18.36" y1="5.64" x2="19.78" y2="4.22"/></svg>'
    CLI_FLAG = "--add_exposure"
    MENU_PARENT = ("&Color",)
    MENU_LABEL = "&Exposure"
    MENU_SHORTCUT = None
    PROPERTIES = (
        Prop("exposure", "float", 0.0, "Brightness in photographic stops; +1 doubles the light, -1 halves it.",
             min=-10.0, max=10.0, step=0.1, suffix=" EV", section="Exposure Adjustment"),
        Prop("offset", "float", 0.0, "Adds a constant to every channel, moving the black level.",
             min=-1.0, max=1.0, step=0.01, decimals=3),
        Prop("gamma", "float", 1.0, "Midtone curve; values above 1 brighten midtones, below 1 darken them.",
             min=0.01, max=10.0),
    )

    def __init__(self, name: str = "Exposure", exposure: float = 0.0, offset: float = 0.0, gamma: float = 1.0):
        super().__init__(name=name)
        self.exposure = float(exposure)  # EV value (-10.0 to +10.0)
        self.offset = float(offset)      # Black level offset (-1.0 to +1.0)
        self.gamma = float(gamma)        # Gamma correction (0.01 to 10.0)

    @classmethod
    def create_layer(cls, parent_widget=None):
        """Create a new default Exposure adjustment layer."""
        return cls(name="Exposure")

    @classmethod
    def compute_lut_u8(cls, exposure: float, offset: float, gamma: float, opacity: float) -> np.ndarray:
        """256-entry uint8 LUT with opacity pre-blended (shared by CPU and GPU paths)."""
        x = np.arange(256, dtype=np.float32)
        scale = float(2.0 ** exposure)
        gam = max(0.001, float(gamma))
        lut = np.clip(((x / 255.0) * scale + offset), 0.0, 1.0) ** (1.0 / gam)

        if opacity >= 0.999:
            return (lut * 255.0 + 0.5).astype(np.uint8)
        return np.clip(x * (1.0 - opacity) + (lut * 255.0) * opacity + 0.5, 0, 255).astype(np.uint8)

    def apply(self, img: QImage) -> QImage:
        """Apply exposure, offset, and gamma adjustment to a QImage with high-speed LUT."""
        if not self.visible or self.opacity <= 0.0:
            return img

        lut_u8 = self.compute_lut_u8(self.exposure, self.offset, self.gamma, self.opacity)

        w, h = img.width(), img.height()
        if w <= 0 or h <= 0:
            return img

        arr = bgra_view(img)
        arr[:, :, :3] = lut_u8[arr[:, :, :3]]

        return img

    def apply_float(self, arr):
        """Float mirror of compute_lut_u8: clip(x * 2^ev + offset) ** (1/gamma), opacity blend."""
        scale = float(2.0 ** self.exposure)
        gam = max(0.001, float(self.gamma))
        x = np.clip(arr[:, :, :3] * scale + self.offset, 0.0, 1.0) ** (1.0 / gam)
        arr[:, :, :3] = blend_opacity(arr[:, :, :3], x, float(self.opacity))

    def __repr__(self) -> str:
        return f"<ExposureLayer '{self.name}' exp={self.exposure:+.2f} off={self.offset:+.2f} gam={self.gamma:.2f}>"

