"""
SLIP Black Point Adjustment Layer: Independent Black Point and Shadow Threshold Calibration.
Provides high-performance vectorized 256-level LUT color remapping for calibration of deep shadows
and black clipping/lifting, independent of global exposure.
"""

import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QWidget, QVBoxLayout
from slip.layers.base_layer import BaseLayer
from slip.ui.inspector_widgets import inspector_header, inspector_spin_row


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
    LAYER_PROPERTIES = ("black_point", "lift")

    def __init__(self, name: str = "Black Point", black_point: float = 0.0, lift: float = 0.0):
        super().__init__(name=name)
        self.black_point = float(black_point)  # -0.5 to 0.5 (Shadow threshold / crush)
        self.lift = float(lift)                # -0.5 to 0.5 (Minimum pedestal level / floor)

    @classmethod
    def create_layer(cls, parent_widget=None):
        """Create a new default Black Point adjustment layer."""
        return cls(name="Black Point")

    def create_inspector_widget(self, parent=None) -> QWidget:
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(inspector_header("Black Point Calibration"))

        def set_bp(v):
            self.black_point = v
            self.changed.emit()

        layout.addWidget(inspector_spin_row("Black Point", -0.5, 0.5, 0.01, 0.0, "", lambda: self.black_point, set_bp, 3))

        def set_lift(v):
            self.lift = v
            self.changed.emit()

        layout.addWidget(inspector_spin_row("Shadow Lift", -0.5, 0.5, 0.01, 0.0, "", lambda: self.lift, set_lift, 3))

        return widget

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

        ptr = img.bits()
        # In Format_ARGB32_Premultiplied (little endian), channel order is BGRA
        arr = np.frombuffer(ptr, dtype=np.uint8).reshape((h, w, 4))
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
        op = float(self.opacity)
        if op < 1.0:
            arr[:, :, :3] = arr[:, :, :3] * (1.0 - op) + x * op
        else:
            arr[:, :, :3] = x

    def __repr__(self) -> str:
        return f"<BlackPointLayer '{self.name}' bp={self.black_point:+.3f} lift={self.lift:+.3f}>"

