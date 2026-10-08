import numpy as np
from PySide6.QtGui import QImage
from slip.layers.base_layer import BaseLayer


class ExposureLayer(BaseLayer):
    """Adjustment layer controlling Exposure (EV), Offset, and Gamma."""

    LAYER_TYPE = "Exposure"
    CLI_FLAG = "--add_exposure"
    MENU_PARENT = ("&Layer", "&New Adjustment Layer")
    MENU_LABEL = "&Exposure..."
    MENU_SHORTCUT = None

    def __init__(self, name: str = "Exposure", exposure: float = 0.0, offset: float = 0.0, gamma: float = 1.0):
        super().__init__(name=name)
        self.exposure = float(exposure)  # EV value (-10.0 to +10.0)
        self.offset = float(offset)      # Black level offset (-1.0 to +1.0)
        self.gamma = float(gamma)        # Gamma correction (0.01 to 10.0)

    @classmethod
    def create_layer(cls, parent_widget=None):
        """Create a new default Exposure adjustment layer."""
        return cls(name="Exposure")

    def apply(self, img: QImage) -> QImage:
        """Apply exposure, offset, and gamma adjustment to a QImage in-place."""
        if not self.visible or self.opacity <= 0.0:
            return img

        # Compute 256-entry lookup table (LUT)
        x = np.arange(256, dtype=np.float32) / 255.0
        scale = float(2.0 ** self.exposure)
        gam = max(0.001, float(self.gamma))
        lut = np.clip((x * scale + self.offset), 0.0, 1.0) ** (1.0 / gam)
        lut_u8 = (lut * 255.0 + 0.5).astype(np.uint8)

        w, h = img.width(), img.height()
        if w <= 0 or h <= 0:
            return img

        ptr = img.bits()
        # In Format_ARGB32_Premultiplied (little endian), channel order is BGRA
        arr = np.frombuffer(ptr, dtype=np.uint8).reshape((h, w, 4))

        if self.opacity >= 0.999:
            arr[:, :, :3] = lut_u8[arr[:, :, :3]]
        else:
            orig = arr[:, :, :3]
            adj = lut_u8[orig]
            blended = (orig.astype(np.float32) * (1.0 - self.opacity) + adj.astype(np.float32) * self.opacity + 0.5)
            arr[:, :, :3] = np.clip(blended, 0, 255).astype(np.uint8)

        return img

    def __repr__(self) -> str:
        return f"<ExposureLayer '{self.name}' exp={self.exposure:+.2f} off={self.offset:+.2f} gam={self.gamma:.2f}>"
