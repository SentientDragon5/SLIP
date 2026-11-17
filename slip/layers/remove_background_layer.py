"""
SLIP Remove Background Layer: Color keying and background transparency filter.
"""

import numpy as np
from PySide6.QtGui import QImage, QColor
from PySide6.QtWidgets import QWidget, QVBoxLayout
from slip.layers.base_layer import BaseLayer
from slip.ui.inspector_widgets import inspector_header, inspector_spin_row, inspector_color_row


class RemoveBackgroundLayer(BaseLayer):
    """Filter layer keying out a specified background color with feathering."""

    LAYER_TYPE = "Remove Background"
    SHADER_FILE = "remove_background.frag"
    ICON_NAME = "layer_remove_bg"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"><path d="M18 6L6 18M6 6l12 12"/><rect x="2" y="2" width="20" height="20" rx="3" stroke-dasharray="3 3"/></svg>'
    CLI_FLAG = "--add_remove_bg"
    MENU_PARENT = ("&Color",)
    MENU_LABEL = "&Remove Background"
    MENU_SHORTCUT = None
    LAYER_PROPERTIES = ("key_color", "tolerance", "feather")

    def __init__(self, name: str = "Remove Background", key_color: str | QColor = "#FFFFFF", tolerance: float = 0.15, feather: float = 0.05):
        super().__init__(name=name)
        self.key_color = QColor(key_color) if isinstance(key_color, str) else key_color
        self.tolerance = float(tolerance)  # 0.0 to 1.0 (color distance threshold)
        self.feather = float(feather)      # 0.0 to 0.5 (edge smoothing)

    @classmethod
    def create_layer(cls, parent_widget=None):
        return cls(name="Remove Background")

    def create_inspector_widget(self, parent=None) -> QWidget:
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(inspector_header("Remove Background"))

        def set_key(c):
            self.key_color = c
            self.changed.emit()

        layout.addWidget(inspector_color_row("Key Color", lambda: self.key_color, set_key, QColor("#FFFFFF"), widget))

        def set_tol(v):
            self.tolerance = v
            self.changed.emit()

        layout.addWidget(inspector_spin_row("Tolerance", 0.0, 1.0, 0.01, 0.15, "", lambda: self.tolerance, set_tol, 3))

        def set_feather(v):
            self.feather = v
            self.changed.emit()

        layout.addWidget(inspector_spin_row("Feather", 0.0, 0.5, 0.01, 0.05, "", lambda: self.feather, set_feather, 3))
        return widget

    def apply(self, img: QImage) -> QImage:
        """Calculate color distance from key color and mask the alpha channel."""
        if not self.visible or self.opacity <= 0.0 or self.tolerance <= 0.0:
            return img

        w, h = img.width(), img.height()
        if w <= 0 or h <= 0:
            return img

        ptr = img.bits()
        arr = np.frombuffer(ptr, dtype=np.uint8).reshape((h, w, 4))
        b = arr[:, :, 0].astype(np.float32)
        g = arr[:, :, 1].astype(np.float32)
        r = arr[:, :, 2].astype(np.float32)

        kr = float(self.key_color.red())
        kg = float(self.key_color.green())
        kb = float(self.key_color.blue())

        # Normalized Euclidean distance in RGB space (0.0 to 1.0)
        dist = np.sqrt((r - kr) ** 2 + (g - kg) ** 2 + (b - kb) ** 2) / 441.673

        # Mask: 0 = transparent (matching key color), 1 = opaque
        feather = max(0.001, self.feather)
        mask = np.clip((dist - self.tolerance) / feather, 0.0, 1.0)

        # Modulate alpha channel with layer opacity
        current_alpha = arr[:, :, 3].astype(np.float32)
        target_alpha = current_alpha * mask
        blended_alpha = current_alpha * (1.0 - self.opacity) + target_alpha * self.opacity

        arr[:, :, 3] = np.clip(blended_alpha + 0.5, 0, 255).astype(np.uint8)

        # Premultiply RGB by new alpha to keep ARGB32_Premultiplied format consistent
        arr[:, :, 0] = np.minimum(arr[:, :, 0], arr[:, :, 3])
        arr[:, :, 1] = np.minimum(arr[:, :, 1], arr[:, :, 3])
        arr[:, :, 2] = np.minimum(arr[:, :, 2], arr[:, :, 3])

        return img

    def apply_float(self, arr):
        """Float mirror of apply(): color-distance keying masks alpha only (straight stage needs no premultiply)."""
        rgb = arr[:, :, :3]
        kr = self.key_color.red() / 255.0
        kg = self.key_color.green() / 255.0
        kb = self.key_color.blue() / 255.0

        # Same normalized distance as the u8 path (441.673 == 255 * sqrt(3))
        dist = np.sqrt((rgb[:, :, 0] - kr) ** 2 + (rgb[:, :, 1] - kg) ** 2 + (rgb[:, :, 2] - kb) ** 2) / np.sqrt(3.0)

        # Mask: 0 = transparent (matching key color), 1 = opaque
        feather = max(0.001, self.feather)
        mask = np.clip((dist - self.tolerance) / feather, 0.0, 1.0)

        # Modulate alpha channel with layer opacity
        current_alpha = arr[:, :, 3]
        target_alpha = current_alpha * mask
        arr[:, :, 3] = current_alpha * (1.0 - self.opacity) + target_alpha * self.opacity

    def __repr__(self) -> str:
        return f"<RemoveBackgroundLayer '{self.name}' key={self.key_color.name()} tol={self.tolerance:.2f}>"

