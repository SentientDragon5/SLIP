import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QWidget, QVBoxLayout
from slip.layers.base_layer import BaseLayer
from slip.ui.inspector_widgets import inspector_header, inspector_spin_row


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
    LAYER_PROPERTIES = ("exposure", "offset", "gamma")

    def __init__(self, name: str = "Exposure", exposure: float = 0.0, offset: float = 0.0, gamma: float = 1.0):
        super().__init__(name=name)
        self.exposure = float(exposure)  # EV value (-10.0 to +10.0)
        self.offset = float(offset)      # Black level offset (-1.0 to +1.0)
        self.gamma = float(gamma)        # Gamma correction (0.01 to 10.0)

    @classmethod
    def create_layer(cls, parent_widget=None):
        """Create a new default Exposure adjustment layer."""
        return cls(name="Exposure")

    def create_inspector_widget(self, parent=None) -> QWidget:
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(inspector_header("Exposure Adjustment"))

        def set_exp(v):
            self.exposure = v
            self.changed.emit()

        layout.addWidget(inspector_spin_row("Exposure", -10.0, 10.0, 0.1, 0.0, " EV", lambda: self.exposure, set_exp, 2))

        def set_off(v):
            self.offset = v
            self.changed.emit()

        layout.addWidget(inspector_spin_row("Offset", -1.0, 1.0, 0.01, 0.0, "", lambda: self.offset, set_off, 3))

        def set_gam(v):
            self.gamma = v
            self.changed.emit()

        layout.addWidget(inspector_spin_row("Gamma", 0.01, 10.0, 0.05, 1.0, "", lambda: self.gamma, set_gam, 2))

        return widget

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

        ptr = img.bits()
        # In Format_ARGB32_Premultiplied (little endian), channel order is BGRA
        arr = np.frombuffer(ptr, dtype=np.uint8).reshape((h, w, 4))
        arr[:, :, :3] = lut_u8[arr[:, :, :3]]

        return img

    def apply_float(self, arr):
        """Float mirror of compute_lut_u8: clip(x * 2^ev + offset) ** (1/gamma), opacity blend."""
        scale = float(2.0 ** self.exposure)
        gam = max(0.001, float(self.gamma))
        x = np.clip(arr[:, :, :3] * scale + self.offset, 0.0, 1.0) ** (1.0 / gam)
        op = float(self.opacity)
        if op < 1.0:
            arr[:, :, :3] = arr[:, :, :3] * (1.0 - op) + x * op
        else:
            arr[:, :, :3] = x

    def __repr__(self) -> str:
        return f"<ExposureLayer '{self.name}' exp={self.exposure:+.2f} off={self.offset:+.2f} gam={self.gamma:.2f}>"

