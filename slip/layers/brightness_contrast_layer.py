"""
SLIP Brightness & Contrast Layer: Real-time tonal adjustment with 256-level LUT.
"""

import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QWidget, QVBoxLayout
from slip.layers.base_layer import BaseLayer
from slip.ui.inspector_widgets import inspector_header, inspector_spin_row


class BrightnessContrastLayer(BaseLayer):
    """Adjustment layer for Brightness and Contrast with 256-entry lookup table."""

    LAYER_TYPE = "Brightness Contrast"
    SHADER_FILE = "lut.frag"
    ICON_NAME = "layer_brightness"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M12 3a9 9 0 0 1 0 18z" fill="{color}"/></svg>'
    CLI_FLAG = "--add_brightness_contrast"
    MENU_PARENT = ("&Color",)
    MENU_LABEL = "&Brightness & Contrast"
    MENU_SHORTCUT = None
    LAYER_PROPERTIES = ("brightness", "contrast")

    def __init__(self, name: str = "Brightness Contrast", brightness: float = 0.0, contrast: float = 0.0):
        super().__init__(name=name)
        self.brightness = float(brightness)  # -1.0 to 1.0
        self.contrast = float(contrast)      # -1.0 to 1.0

    @classmethod
    def create_layer(cls, parent_widget=None):
        return cls()

    def create_inspector_widget(self, parent=None) -> QWidget:
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(inspector_header("Brightness & Contrast"))

        def set_b(v):
            self.brightness = v
            self.changed.emit()

        layout.addWidget(inspector_spin_row("Brightness", -1.0, 1.0, 0.05, 0.0, "", lambda: self.brightness, set_b, 2))

        def set_c(v):
            self.contrast = v
            self.changed.emit()

        layout.addWidget(inspector_spin_row("Contrast", -1.0, 1.0, 0.05, 0.0, "", lambda: self.contrast, set_c, 2))
        return widget

    def apply(self, img: QImage) -> QImage:
        """Apply brightness and contrast using precomputed 256-entry lookup table."""
        if not self.visible or self.opacity <= 0.0:
            return img

        if abs(self.brightness) < 1e-4 and abs(self.contrast) < 1e-4:
            return img

        w, h = img.width(), img.height()
        if w <= 0 or h <= 0:
            return img

        lut = self.compute_lut_u8(self.brightness, self.contrast, self.opacity)

        ptr = img.bits()
        arr = np.frombuffer(ptr, dtype=np.uint8).reshape((h, w, 4))
        # Apply LUT to Blue, Green, Red channels (BGRA) in-place
        arr[:, :, :3] = lut[arr[:, :, :3]]

        return img

    def apply_float(self, arr):
        """Float mirror of compute_lut_u8: contrast factor about mid, brightness offset, opacity blend."""
        c = max(-0.99, min(0.99, self.contrast))
        factor = (1.01 * (c + 1.0)) / (1.01 * (1.0 - c))
        x = np.clip((arr[:, :, :3] - 0.5) * factor + 0.5 + self.brightness, 0.0, 1.0)
        op = float(self.opacity)
        if op < 1.0:
            arr[:, :, :3] = arr[:, :, :3] * (1.0 - op) + x * op
        else:
            arr[:, :, :3] = x

    @classmethod
    def compute_lut_u8(cls, brightness: float, contrast: float, opacity: float) -> np.ndarray:
        """256-entry uint8 lookup table shared by the CPU renderer and GPU LUT texture."""
        # Contrast factor formula: factor = (1.01 * (contrast + 1.0)) / (1.01 * (1.0 - contrast))
        c = max(-0.99, min(0.99, contrast))
        factor = (1.01 * (c + 1.0)) / (1.01 * (1.0 - c))
        b_offset = brightness * 255.0

        x = np.arange(256, dtype=np.float32)
        lut_vals = np.clip((x - 128.0) * factor + 128.0 + b_offset, 0.0, 255.0)

        op = float(opacity)
        if op < 1.0:
            return np.clip(x * (1.0 - op) + lut_vals * op + 0.5, 0, 255).astype(np.uint8)
        return np.clip(lut_vals + 0.5, 0, 255).astype(np.uint8)

    def __repr__(self) -> str:
        return f"<BrightnessContrastLayer '{self.name}' brightness={self.brightness:.2f} contrast={self.contrast:.2f}>"
