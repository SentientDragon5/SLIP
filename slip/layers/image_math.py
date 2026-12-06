"""
SLIP shared image math for layer implementations.

QImage buffer views and the Rec.601 luma weights (the GLSL side is in
`slip/layers/shaders/common.glsl`).
"""

import numpy as np
from PySide6.QtGui import QImage


def bgra_view(img: QImage) -> np.ndarray:
    """Uint8 (height, width, 4) view of a premultiplied BGRA QImage.

    Format_ARGB32_Premultiplied stores little-endian BGRA. The array aliases the
    QImage's own buffer, so `img` must outlive the view.
    """
    return np.frombuffer(img.bits(), dtype=np.uint8).reshape((img.height(), img.width(), 4))


def rec601_luma(rgb: np.ndarray) -> np.ndarray:
    """Rec.601 luma (0.299/0.587/0.114) of an RGB array whose last axis is RGB.

    The caller's scale is preserved.
    """
    return 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]


