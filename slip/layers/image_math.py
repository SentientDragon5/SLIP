"""
SLIP shared image math for layer implementations.

Single source of truth for the Rec.601 luma weights, QImage buffer views, and
the opacity blend used by the adjustment layers on both the 8-bit premultiplied
path and the float precision stage. The GLSL mirrors in
`slip/layers/shaders/common.glsl` read the same definitions.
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

    The caller's scale is preserved: the 8-bit layers pass 0..255 floats, the
    float precision stage passes 0..1, and the grayscale export path passes 0..1.
    """
    return 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]


def blend_opacity(x: np.ndarray, target: np.ndarray, opacity: float | np.ndarray) -> np.ndarray:
    """Blend `target` over `x` by `opacity`: ``x * (1 - opacity) + target * opacity``.

    `opacity` may be a scalar or a per-pixel array (e.g. a vignette falloff).
    Scalar opacities of 0 or >= 1 short-circuit to `x` / `target`, keeping the
    common opaque case allocation-free and exact. Callers that need the 8-bit
    rounded result apply ``np.clip(... + 0.5, 0, 255).astype(np.uint8)``.
    """
    if np.ndim(opacity) == 0:
        if opacity >= 1.0:
            return target
        if opacity <= 0.0:
            return x
    return x * (1.0 - opacity) + target * opacity


def hue_and_saturation(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """HSV hue in degrees [0, 360) and saturation [0, 1] of a float RGB array (any scale)."""
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    delta = mx - mn
    safe = np.maximum(delta, 1e-6)

    hue = np.zeros_like(mx)
    is_r = (mx == r) & (delta > 0)
    is_g = (mx == g) & (delta > 0)
    is_b = (mx == b) & (delta > 0)
    hue[is_r] = np.mod((g - b)[is_r] / safe[is_r], 6.0)
    hue[is_g] = ((b - r) / safe)[is_g] + 2.0
    hue[is_b] = ((r - g) / safe)[is_b] + 4.0
    hue *= 60.0
    saturation = delta / np.maximum(mx, 1e-6)
    return hue, saturation


def hue_band_weight(hue: np.ndarray, center: float, half_width: float) -> np.ndarray:
    """1 at `center` degrees, easing (smoothstep) to 0 at `half_width` degrees away on the color wheel."""
    distance = np.abs(np.mod(hue - center + 180.0, 360.0) - 180.0)
    band = np.clip(1.0 - distance / half_width, 0.0, 1.0)
    return band * band * (3.0 - 2.0 * band)
