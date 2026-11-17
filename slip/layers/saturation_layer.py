"""
SLIP Saturation Layer: Adjustment layer for saturation and vibrance.
"""

import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QWidget, QVBoxLayout
from slip.layers.base_layer import BaseLayer
from slip.ui.inspector_widgets import inspector_header, inspector_spin_row


class SaturationLayer(BaseLayer):
    """Adjustment layer controlling color saturation (0% grayscale to 300% boost)."""

    LAYER_TYPE = "Saturation"
    SHADER_FILE = "saturation.frag"
    ICON_NAME = "layer_saturation"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"><path d="M12 2.69l5.66 5.66a8 8 0 1 1-11.31 0z"/><path d="M12 22.5A7.5 7.5 0 0 0 19.5 15c0-2-1-4-3-6L12 4.5v18z" fill="{color}"/></svg>'
    CLI_FLAG = "--add_saturation"
    MENU_PARENT = ("&Color",)
    MENU_LABEL = "&Saturation"
    MENU_SHORTCUT = None
    LAYER_PROPERTIES = ("saturation",)

    def __init__(self, name: str = "Saturation", saturation: float = 1.0):
        super().__init__(name=name)
        self.saturation = float(saturation)  # 0.0 = Grayscale, 1.0 = Normal, 2.0+ = Boosted

    @classmethod
    def create_layer(cls, parent_widget=None):
        return cls(name="Saturation")

    def create_inspector_widget(self, parent=None) -> QWidget:
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(inspector_header("Saturation Adjustment"))

        def set_sat(v):
            self.saturation = v
            self.changed.emit()

        layout.addWidget(inspector_spin_row("Saturation", 0.0, 5.0, 0.05, 1.0, "x", lambda: self.saturation, set_sat, 2))
        return widget

    def apply(self, img: QImage) -> QImage:
        """Apply saturation adjustment in-place using vectorized luminance interpolation."""
        if not self.visible or self.opacity <= 0.0 or abs(self.saturation - 1.0) < 1e-4:
            return img

        w, h = img.width(), img.height()
        if w <= 0 or h <= 0:
            return img

        ptr = img.bits()
        # In Format_ARGB32_Premultiplied (little endian), channel order is BGRA
        arr = np.frombuffer(ptr, dtype=np.uint8).reshape((h, w, 4))
        bgr = arr[:, :, :3].astype(np.float32)
        # Standard Rec.601 perceptual luminance weights: B=0.114, G=0.587, R=0.299
        lum = 0.114 * bgr[:, :, 0:1] + 0.587 * bgr[:, :, 1:2] + 0.299 * bgr[:, :, 2:3]
        s = 1.0 + (self.saturation - 1.0) * self.opacity
        arr[:, :, :3] = np.clip(lum + s * (bgr - lum) + 0.5, 0, 255).astype(np.uint8)

        return img

    def apply_float(self, arr):
        """Float mirror of apply(): Rec.601 luma interpolation with opacity-scaled amount."""
        rgb = arr[:, :, :3]
        lum = (0.299 * rgb[:, :, 0:1] + 0.587 * rgb[:, :, 1:2] + 0.114 * rgb[:, :, 2:3])
        s = 1.0 + (self.saturation - 1.0) * self.opacity
        arr[:, :, :3] = lum + s * (rgb - lum)

    def __repr__(self) -> str:
        return f"<SaturationLayer '{self.name}' sat={self.saturation:.2f}>"

