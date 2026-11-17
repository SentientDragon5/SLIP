"""
SLIP Tint Layer: Photographic and artistic color tinting with luminosity preservation.
"""

import numpy as np
from PySide6.QtGui import QImage, QColor
from PySide6.QtWidgets import QWidget, QVBoxLayout
from slip.layers.base_layer import BaseLayer
from slip.ui.inspector_widgets import (
    inspector_header, inspector_spin_row, inspector_color_row, inspector_checkbox_row
)


class TintLayer(BaseLayer):
    """Adjustment layer for tinting image tones with optional luminance preservation."""

    LAYER_TYPE = "Tint"
    SHADER_FILE = "tint.frag"
    ICON_NAME = "layer_tint"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"><path d="M12 2.69l5.66 5.66a8 8 0 1 1-11.31 0z"/><circle cx="12" cy="14" r="2" fill="{color}"/></svg>'
    CLI_FLAG = "--add_tint"
    MENU_PARENT = ("&Color",)
    MENU_LABEL = "&Tint"
    MENU_SHORTCUT = None
    LAYER_PROPERTIES = ("color", "strength", "preserve_luminosity")

    def __init__(
        self,
        name: str = "Tint",
        color: str | QColor = "#4C8BF5",
        strength: float = 0.5,
        preserve_luminosity: bool = True
    ):
        super().__init__(name=name)
        self.color = QColor(color) if isinstance(color, str) else color
        self.strength = float(strength)  # 0.0 to 1.0
        self.preserve_luminosity = bool(preserve_luminosity)

    @classmethod
    def create_layer(cls, parent_widget=None):
        return cls()

    def create_inspector_widget(self, parent=None) -> QWidget:
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(inspector_header("Tint Settings"))

        def set_col(c):
            self.color = c
            self.changed.emit()

        layout.addWidget(inspector_color_row("Tint Color", lambda: self.color, set_col, QColor("#4C8BF5"), widget))

        def set_str(v):
            self.strength = v
            self.changed.emit()

        layout.addWidget(inspector_spin_row("Strength", 0.0, 1.0, 0.05, 0.5, "", lambda: self.strength, set_str, 2))

        def set_lum(v):
            self.preserve_luminosity = v
            self.changed.emit()

        layout.addWidget(inspector_checkbox_row("Luminosity", "Preserve Original Luma", lambda: self.preserve_luminosity, set_lum, True))

        return widget

    def apply(self, img: QImage) -> QImage:
        """Apply color tint across composite buffer."""
        if not self.visible or self.opacity <= 0.0 or self.strength <= 0.0:
            return img

        w, h = img.width(), img.height()
        if w <= 0 or h <= 0:
            return img

        ptr = img.bits()
        arr = np.frombuffer(ptr, dtype=np.uint8).reshape((h, w, 4))
        bgr = arr[:, :, :3].astype(np.float32)

        tc_b = float(self.color.blue())
        tc_g = float(self.color.green())
        tc_r = float(self.color.red())
        blend = float(self.strength * self.opacity)

        if self.preserve_luminosity:
            orig_lum = 0.114 * bgr[:, :, 0:1] + 0.587 * bgr[:, :, 1:2] + 0.299 * bgr[:, :, 2:3]
            tint_lum = max(1.0, 0.114 * tc_b + 0.587 * tc_g + 0.299 * tc_r)
            scale = orig_lum * (1.0 / tint_lum)
            target = np.array([tc_b, tc_g, tc_r], dtype=np.float32)
            tinted = np.clip(scale * target, 0.0, 255.0)
        else:
            tinted = np.array([tc_b, tc_g, tc_r], dtype=np.float32)

        arr[:, :, :3] = np.clip(bgr * (1.0 - blend) + tinted * blend + 0.5, 0, 255).astype(np.uint8)

        return img

    def apply_float(self, arr):
        """Float mirror of apply(): luma-preserving tint scale, or flat tint mix."""
        rgb = arr[:, :, :3]
        tr, tg, tb = self.color.red() / 255.0, self.color.green() / 255.0, self.color.blue() / 255.0
        blend = float(self.strength * self.opacity)

        if self.preserve_luminosity:
            orig_lum = 0.299 * rgb[:, :, 0:1] + 0.587 * rgb[:, :, 1:2] + 0.114 * rgb[:, :, 2:3]
            tint_lum = max(1.0 / 255.0, 0.299 * tr + 0.587 * tg + 0.114 * tb)
            scale = orig_lum * (1.0 / tint_lum)
            target = np.array([tr, tg, tb], dtype=np.float32)
            tinted = np.clip(scale * target, 0.0, 1.0)
        else:
            tinted = np.array([tr, tg, tb], dtype=np.float32)

        arr[:, :, :3] = rgb * (1.0 - blend) + tinted * blend

    def __repr__(self) -> str:
        return f"<TintLayer '{self.name}' color={self.color.name()} strength={self.strength:.2f}>"
