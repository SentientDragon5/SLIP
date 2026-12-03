"""
SLIP Remove Background Layer: Color keying and background transparency filter.
"""

import numpy as np
from PySide6.QtGui import QImage, QColor
from slip.layers.base_layer import BaseLayer
from slip.layers.image_math import bgra_view, blend_opacity
from slip.layers.properties import Prop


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
    PROPERTIES = (
        Prop("key_color", "color", "#FFFFFF", "Background color made transparent.",
             section="Remove Background"),
        Prop("tolerance", "float", 0.15, "How far a color may be from the key color and still be removed.",
             min=0.0, max=1.0, step=0.01, decimals=3),
        Prop("feather", "float", 0.05, "Width of the soft edge between removed and kept areas.",
             min=0.0, max=0.5, step=0.01, decimals=3),
    )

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

        arr = bgra_view(img)
        rgb = arr[:, :, 2::-1].astype(np.float32)

        kr = float(self.key_color.red())
        kg = float(self.key_color.green())
        kb = float(self.key_color.blue())

        # Normalized Euclidean distance in RGB space (0.0 to 1.0)
        dist = np.sqrt(
            (rgb[:, :, 0] - kr) ** 2 + (rgb[:, :, 1] - kg) ** 2 + (rgb[:, :, 2] - kb) ** 2
        ) / 441.673

        # Mask: 0 = transparent (matching key color), 1 = opaque
        feather = max(0.001, self.feather)
        mask = np.clip((dist - self.tolerance) / feather, 0.0, 1.0)

        # Modulate alpha channel with layer opacity
        current_alpha = arr[:, :, 3].astype(np.float32)
        arr[:, :, 3] = np.clip(
            blend_opacity(current_alpha, current_alpha * mask, self.opacity) + 0.5, 0, 255
        ).astype(np.uint8)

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
        arr[:, :, 3] = blend_opacity(current_alpha, current_alpha * mask, self.opacity)

    def __repr__(self) -> str:
        return f"<RemoveBackgroundLayer '{self.name}' key={self.key_color.name()} tol={self.tolerance:.2f}>"

