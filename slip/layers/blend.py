"""
Layer blending on the CPU.

QPainter composites the modes it has (`BLEND_MODES` maps them). Add, Subtract
and Clip have no QPainter mode: the layer is painted into a transparent image
first and combined with NumPy, using the same formulas as the GPU blend shader
(`_QUAD_FRAGMENT_SHADER` in slip/core/gpu_engine.py), so CPU and GPU agree.
"""

from collections.abc import Callable

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter

from slip.layers.image_math import bgra_view

# Name -> QPainter composition mode, or None when NumPy blends it. The order is
# the GPU shader's u_blend_mode index.
BLEND_MODES: dict[str, QPainter.CompositionMode | None] = {
    "Normal": QPainter.CompositionMode_SourceOver,
    "Multiply": QPainter.CompositionMode_Multiply,
    "Screen": QPainter.CompositionMode_Screen,
    "Overlay": QPainter.CompositionMode_Overlay,
    "Darken": QPainter.CompositionMode_Darken,
    "Lighten": QPainter.CompositionMode_Lighten,
    "Difference": QPainter.CompositionMode_Difference,
    "Add": None,  # backdrop + source, clamped (linear dodge)
    "Subtract": None,  # backdrop - source, clamped at black
    "Clip": None,  # keep the backdrop only where this layer has alpha
}

# Separable blend functions on straight-alpha colors (W3C compositing spec form).
_SEPARABLE = {
    "Add": lambda source, backdrop: np.minimum(source + backdrop, 1.0),
    "Subtract": lambda source, backdrop: np.maximum(backdrop - source, 0.0),
}


def paint_blended(target: QImage, blend_mode: str, opacity: float, paint: Callable[[QPainter], None]):
    """Run `paint(painter)` onto `target` with `blend_mode` and `opacity`."""
    if blend_mode not in BLEND_MODES:
        raise ValueError(f"Unknown blend mode {blend_mode!r}; expected one of {', '.join(BLEND_MODES)}")
    qt_mode = BLEND_MODES[blend_mode]
    if qt_mode is not None:
        painter = QPainter(target)
        painter.setOpacity(opacity)
        painter.setCompositionMode(qt_mode)
        paint(painter)
        painter.end()
        return

    layer = QImage(target.size(), QImage.Format_ARGB32_Premultiplied)
    layer.fill(Qt.transparent)
    painter = QPainter(layer)
    painter.setOpacity(opacity)
    paint(painter)
    painter.end()
    combine(target, layer, blend_mode, opacity)


def combine(target: QImage, layer: QImage, blend_mode: str, opacity: float):
    """Blend `layer` (premultiplied, opacity already applied) into `target` in place."""
    if target.format() != QImage.Format_ARGB32_Premultiplied or layer.format() != QImage.Format_ARGB32_Premultiplied:
        raise ValueError("NumPy blending needs premultiplied ARGB32 images")
    destination_view = bgra_view(target)
    destination = destination_view.astype(np.float32) / 255.0
    source = bgra_view(layer).astype(np.float32) / 255.0
    source_alpha = source[..., 3:4]
    destination_alpha = destination[..., 3:4]

    if blend_mode == "Clip":
        # Opacity fades between no clip (1) and the layer's own alpha.
        result = destination * (1.0 - opacity + source_alpha)
    else:
        blend = _SEPARABLE[blend_mode]
        straight_source = np.divide(source[..., :3], source_alpha, out=np.zeros_like(source[..., :3]), where=source_alpha > 0)
        straight_backdrop = np.divide(
            destination[..., :3], destination_alpha, out=np.zeros_like(destination[..., :3]), where=destination_alpha > 0
        )
        result = np.empty_like(destination)
        result[..., :3] = (
            source[..., :3] * (1.0 - destination_alpha)
            + destination[..., :3] * (1.0 - source_alpha)
            + source_alpha * destination_alpha * blend(straight_source, straight_backdrop)
        )
        result[..., 3:4] = source_alpha + destination_alpha * (1.0 - source_alpha)
    destination_view[...] = np.clip(result * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)
