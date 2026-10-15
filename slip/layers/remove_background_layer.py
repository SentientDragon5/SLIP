"""
SLIP Remove Background Layer: Color keying and background transparency filter.
"""

import numpy as np
from PySide6.QtGui import QImage, QColor
from slip.layers.base_layer import BaseLayer


class RemoveBackgroundLayer(BaseLayer):
    """Filter layer keying out a specified background color with feathering."""

    LAYER_TYPE = "Remove Background"
    CLI_FLAG = "--add_remove_bg"
    MENU_PARENT = ("&Color",)
    MENU_LABEL = "&Remove Background"
    MENU_SHORTCUT = None

    def __init__(self, name: str = "Remove Background", key_color: str | QColor = "#FFFFFF", tolerance: float = 0.15, feather: float = 0.05):
        super().__init__(name=name)
        self.key_color = QColor(key_color) if isinstance(key_color, str) else key_color
        self.tolerance = float(tolerance)  # 0.0 to 1.0 (color distance threshold)
        self.feather = float(feather)      # 0.0 to 0.5 (edge smoothing)

    @classmethod
    def create_layer(cls, parent_widget=None):
        return cls(name="Remove Background")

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
        alpha_factor = arr[:, :, 3].astype(np.float32) / 255.0
        # In premultiplied images, channels cannot exceed alpha
        arr[:, :, 0] = np.minimum(arr[:, :, 0], arr[:, :, 3])
        arr[:, :, 1] = np.minimum(arr[:, :, 1], arr[:, :, 3])
        arr[:, :, 2] = np.minimum(arr[:, :, 2], arr[:, :, 3])

        return img

    def __repr__(self) -> str:
        return f"<RemoveBackgroundLayer '{self.name}' key={self.key_color.name()} tol={self.tolerance:.2f}>"
