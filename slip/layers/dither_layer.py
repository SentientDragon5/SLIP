"""
SLIP Dither Layer: ordered (Bayer) dithering to a few levels per channel.

Each channel is quantized to `levels` evenly spaced values; the threshold
between two levels varies per pixel with a 2x2, 4x4 or 8x8 Bayer matrix, so
in-between tones become a regular pattern. Ordered dithering needs no
neighbors (unlike error diffusion), so it runs per pixel on the GPU. The 8-bit
path works on integers, identically on the CPU and the GPU.
"""

import numpy as np
from PySide6.QtGui import QImage

from slip.layers.base_layer import BaseLayer
from slip.layers.image_math import bgra_view, blend_opacity
from slip.layers.properties import Prop

MATRICES = ("2x2", "4x4", "8x8")


def bayer_matrix(x: np.ndarray, y: np.ndarray, bits: int) -> np.ndarray:
    """Bayer index (0 .. 4**bits - 1) of each pixel: M(2n) = 4 M(n) + M(2), built from the low bits up."""
    index = np.zeros(np.broadcast(x, y).shape, dtype=np.int64)
    for bit in range(bits):
        x_bit, y_bit = (x >> bit) & 1, (y >> bit) & 1
        index = index * 4 + (((x_bit ^ y_bit) << 1) | y_bit)
    return index


class DitherLayer(BaseLayer):
    """Filter layer reducing the image below to a few dithered levels per channel."""

    LAYER_TYPE = "Dither"
    SHADER_FILE = "dither.frag"
    ICON_NAME = "layer_dither"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="{color}" stroke="{color}" stroke-width="1"><rect x="3" y="3" width="18" height="18" rx="2" fill="none" stroke-width="2"/><rect x="7" y="7" width="2" height="2"/><rect x="11" y="7" width="2" height="2"/><rect x="15" y="7" width="2" height="2"/><rect x="9" y="11" width="2" height="2"/><rect x="13" y="11" width="2" height="2"/><rect x="7" y="15" width="2" height="2"/><rect x="11" y="15" width="2" height="2"/><rect x="15" y="15" width="2" height="2"/></svg>'
    CLI_FLAG = "--add_dither"
    MENU_PARENT = ("&Filter",)
    MENU_LABEL = "&Dither"
    MENU_SHORTCUT = None
    PROPERTIES = (
        Prop("levels", "int", 2, "Values per channel after dithering (2 is one bit: on or off).",
             min=2, max=256, step=1, section="Dither"),
        Prop("matrix", "choice", "4x4", "Bayer matrix size: larger matrices give more in-between tones.",
             choices=MATRICES),
    )

    def __init__(self, name: str = "Dither"):
        super().__init__(name=name)
        self.levels = 2
        self.matrix = "4x4"

    @classmethod
    def create_layer(cls, parent_widget=None):
        return cls()

    def _bayer(self, height: int, width: int) -> tuple[np.ndarray, int]:
        """Bayer index per pixel and the matrix's cell count."""
        bits = MATRICES.index(self.matrix) + 1
        y, x = np.mgrid[0:height, 0:width]
        return bayer_matrix(x, y, bits), 4 ** bits

    def apply(self, img: QImage) -> QImage:
        if not self.visible or self.opacity <= 0.0 or img.width() <= 0 or img.height() <= 0:
            return img
        arr = bgra_view(img)
        steps = int(self.levels) - 1
        bayer, cells = self._bayer(img.height(), img.width())
        alpha = arr[..., 3].astype(np.int64)[..., None]
        premultiplied = arr[..., :3].astype(np.int64)
        # Integer math (shared with dither.frag): unpremultiply, pick the level, premultiply.
        straight = np.where(alpha > 0, np.minimum((premultiplied * 255 + alpha // 2) // np.maximum(alpha, 1), 255), 0)
        level = (straight * steps * 2 * cells + (2 * bayer[..., None] + 1) * 255) // (510 * cells)
        straight = (level * 510 + steps) // (2 * steps)
        dithered = (straight * alpha + 127) // 255
        if self.opacity >= 1.0:
            arr[..., :3] = dithered.astype(np.uint8)
        else:
            blended = blend_opacity(premultiplied.astype(np.float32), dithered.astype(np.float32), self.opacity)
            arr[..., :3] = np.clip(blended + 0.5, 0, 255).astype(np.uint8)
        return img

    def apply_float(self, arr):
        """Float mirror of apply() on straight RGBA."""
        if self.opacity <= 0.0:
            return
        steps = int(self.levels) - 1
        bayer, cells = self._bayer(arr.shape[0], arr.shape[1])
        threshold = ((bayer + 0.5) / cells).astype(np.float32)[..., None]
        dithered = np.clip(np.floor(arr[..., :3] * steps + threshold) / steps, 0.0, 1.0)
        arr[..., :3] = blend_opacity(arr[..., :3], dithered, self.opacity)

    def __repr__(self) -> str:
        return f"<DitherLayer '{self.name}' {self.levels} levels {self.matrix}>"
