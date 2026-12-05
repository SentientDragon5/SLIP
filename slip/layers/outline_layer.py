"""
SLIP Outline Layer: strokes the edge of the image below's alpha.

The stroke is a morphological dilation (Outside), erosion (Inside) or both
(Center) of the alpha channel by a footprint of `width` pixels: a circle, a
square or a diamond (the crisp pixel-art shapes). Outside draws the stroke
behind the image, Inside and Center draw it over. The footprint is the same on
the CPU and the GPU, and the alpha max / min are exact, so the two agree.
"""

import math

import numpy as np
from PySide6.QtGui import QColor, QImage

from slip.layers.base_layer import BaseLayer
from slip.layers.image_math import bgra_view
from slip.layers.properties import Prop

POSITIONS = ("Outside", "Inside", "Center")
SHAPES = ("Circle", "Square", "Diamond")
MAX_OUTLINE_WIDTH = 32


def footprint_half_width(radius: int, row_offset: int, shape: str) -> int:
    """Half the footprint's width (in pixels) on the row `row_offset` from its center."""
    if shape == "Square":
        return radius
    if shape == "Diamond":
        return radius - abs(row_offset)
    return math.isqrt(radius * radius - row_offset * row_offset)


def dilate(values: np.ndarray, radius: int, shape: str, outside: float) -> np.ndarray:
    """Max of `values` over the footprint around each pixel; pixels past the edge read `outside`.

    Rows of the footprint are horizontal runs, so the max of each run width is
    built once (widening by one pixel per step) and shifted to every row that
    has that width: O(radius) passes instead of one per footprint pixel.
    """
    height, width = values.shape
    padded = np.full((height + 2 * radius, width + 2 * radius), outside, dtype=values.dtype)
    padded[radius:radius + height, radius:radius + width] = values
    rows_by_half_width = {}
    for row_offset in range(-radius, radius + 1):
        rows_by_half_width.setdefault(footprint_half_width(radius, row_offset, shape), []).append(row_offset)
    result = np.zeros_like(values)
    run_max = padded[:, radius:radius + width].copy()
    for half_width in range(radius + 1):
        if half_width:
            np.maximum(run_max, padded[:, radius - half_width:radius - half_width + width], out=run_max)
            np.maximum(run_max, padded[:, radius + half_width:radius + half_width + width], out=run_max)
        for row_offset in rows_by_half_width.get(half_width, ()):
            np.maximum(result, run_max[radius + row_offset:radius + row_offset + height], out=result)
    return result


class OutlineLayer(BaseLayer):
    """Filter layer stroking the outline of the image below."""

    LAYER_TYPE = "Outline"
    SHADER_FILE = "outline.frag"
    ICON_NAME = "layer_outline"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round"><path d="M12 3l8 6-3 11H7L4 9z"/><path d="M12 8l3.5 2.6-1.3 4.9H9.8L8.5 10.6z" stroke-dasharray="2 2"/></svg>'
    CLI_FLAG = "--add_outline"
    MENU_PARENT = ("&Filter",)
    MENU_LABEL = "&Outline"
    MENU_SHORTCUT = None
    PROPERTIES = (
        Prop("color", "color", "#000000", "Color of the stroke; its alpha scales the stroke's opacity.",
             section="Outline"),
        Prop("width", "int", 1, "Stroke width in pixels.", min=1, max=MAX_OUTLINE_WIDTH, step=1, suffix=" px"),
        Prop("position", "choice", "Outside", "Outside strokes behind the image, Inside over its edge, "
             "Center straddles the edge.", choices=POSITIONS),
        Prop("shape", "choice", "Circle", "Footprint of the stroke: round corners (Circle), or the crisp "
             "pixel-art Square and Diamond.", choices=SHAPES),
    )

    def __init__(self, name: str = "Outline"):
        super().__init__(name=name)
        self.color = QColor("#000000")
        self.width = 1
        self.position = "Outside"
        self.shape = "Circle"

    @classmethod
    def create_layer(cls, parent_widget=None):
        return cls()

    def _strength(self) -> float:
        return QColor(self.color).alphaF() * self.opacity

    def _stroke(self, premultiplied_rgb: np.ndarray, alpha: np.ndarray, dilated: np.ndarray,
                eroded: np.ndarray, stroke_rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Premultiplied rgb and alpha with the stroke drawn (behind for Outside, over otherwise)."""
        strength = np.float32(self._strength())
        if self.position == "Outside":
            coverage = (dilated * strength * (1.0 - alpha))[..., None]
            return premultiplied_rgb + stroke_rgb * coverage, alpha + coverage[..., 0]
        inner = alpha if self.position == "Inside" else dilated
        coverage = ((inner - eroded) * strength)[..., None]
        return stroke_rgb * coverage + premultiplied_rgb * (1.0 - coverage), coverage[..., 0] + alpha * (1.0 - coverage[..., 0])

    def _dilated_eroded(self, alpha: np.ndarray, opaque: float) -> tuple[np.ndarray, np.ndarray]:
        radius = int(self.width)
        dilated = dilate(alpha, radius, self.shape, 0)
        eroded = opaque - dilate(opaque - alpha, radius, self.shape, opaque)  # min, past the edge transparent
        return dilated, eroded

    def apply(self, img: QImage) -> QImage:
        if not self.visible or self._strength() <= 0.0 or img.width() <= 0 or img.height() <= 0:
            return img
        arr = bgra_view(img)
        dilated, eroded = self._dilated_eroded(arr[..., 3], 255)
        color = QColor(self.color)
        stroke_bgr = np.array([color.blueF(), color.greenF(), color.redF()], dtype=np.float32)
        rgb, alpha = self._stroke(arr[..., :3].astype(np.float32) / 255.0, arr[..., 3].astype(np.float32) / 255.0,
                                  dilated.astype(np.float32) / 255.0, eroded.astype(np.float32) / 255.0, stroke_bgr)
        arr[..., :3] = np.clip(rgb * 255.0 + 0.5, 0, 255).astype(np.uint8)
        arr[..., 3] = np.clip(alpha * 255.0 + 0.5, 0, 255).astype(np.uint8)
        return img

    def apply_float(self, arr):
        """Float mirror of apply() on straight RGBA."""
        if self._strength() <= 0.0:
            return
        alpha = arr[..., 3].copy()
        dilated, eroded = self._dilated_eroded(alpha, 1.0)
        color = QColor(self.color)
        stroke_rgb = np.array([color.redF(), color.greenF(), color.blueF()], dtype=np.float32)
        rgb, out_alpha = self._stroke(arr[..., :3] * alpha[..., None], alpha, dilated, eroded, stroke_rgb)
        safe_alpha = np.where(out_alpha > 0.0, out_alpha, 1.0)[..., None]
        arr[..., :3] = np.clip(rgb / safe_alpha, 0.0, 1.0)
        arr[..., 3] = np.clip(out_alpha, 0.0, 1.0)

    def __repr__(self) -> str:
        return f"<OutlineLayer '{self.name}' {self.position} {self.width}px>"
