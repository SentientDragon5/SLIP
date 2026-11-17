"""
SLIP Texture Format: declared pixel format of an Output Texture (render texture).

An Output Texture declares the storage format of its rendered result the way a
game-engine render texture does: channel layout (R/RG/RGB/RGBA), bit depth
(8 / 16 / 32-bit float), and color space encoding (sRGB / Linear). The compositing
working space is always 8-bit sRGB premultiplied (identical to the historical
behavior); the declared format governs:

- precision of the adjustment chain (bit depths > 8 composite through a float32
  stage so stacked adjustments do not quantize between passes),
- the final buffer's channel layout and quantization at the output boundary,
- the color-space encoding applied when the texture is stored (export) and when
  it is sampled by another Output Texture (render-texture sampling decodes back
  into the sRGB working space).
"""

import numpy as np
from dataclasses import dataclass
from PySide6.QtGui import QImage

CHANNELS_OPTIONS: tuple[str, ...] = ("R", "RG", "RGB", "RGBA")
BIT_DEPTH_OPTIONS: tuple[int, ...] = (8, 16, 32)
COLOR_SPACE_OPTIONS: tuple[str, ...] = ("sRGB", "Linear")

CHANNEL_COUNTS: dict[str, int] = {"R": 1, "RG": 2, "RGB": 3, "RGBA": 4}


@dataclass(frozen=True)
class TextureFormat:
    """Declared storage format of an output texture. Immutable value type."""

    channels: str = "RGBA"
    bit_depth: int = 8
    color_space: str = "sRGB"

    def __post_init__(self):
        if self.channels not in CHANNELS_OPTIONS:
            raise ValueError(f"Unknown channels {self.channels!r}; expected one of {CHANNELS_OPTIONS}")
        if self.bit_depth not in BIT_DEPTH_OPTIONS:
            raise ValueError(f"Unknown bit depth {self.bit_depth}; expected one of {BIT_DEPTH_OPTIONS}")
        if self.color_space not in COLOR_SPACE_OPTIONS:
            raise ValueError(f"Unknown color space {self.color_space!r}; expected one of {COLOR_SPACE_OPTIONS}")

    @property
    def channel_count(self) -> int:
        return CHANNEL_COUNTS[self.channels]

    def describe(self) -> str:
        """Human-readable one-liner, e.g. "RGBA 8-bit sRGB"."""
        depth = f"{self.bit_depth}-bit float" if self.bit_depth == 32 else f"{self.bit_depth}-bit"
        return f"{self.channels} {depth} {self.color_space}"

    def to_dict(self) -> dict | None:
        """Serialize only non-default values; None when the format is fully default."""
        d: dict = {}
        if self.channels != "RGBA":
            d["channels"] = self.channels
        if self.bit_depth != 8:
            d["bit_depth"] = self.bit_depth
        if self.color_space != "sRGB":
            d["color_space"] = self.color_space
        return d or None

    @classmethod
    def from_dict(cls, data: dict | None) -> "TextureFormat":
        if not data:
            return cls()
        return cls(
            channels=str(data.get("channels", "RGBA")),
            bit_depth=int(data.get("bit_depth", 8)),
            color_space=str(data.get("color_space", "sRGB")),
        )


def final_qimage_format(fmt: TextureFormat) -> "QImage.Format":
    """Canonical QImage format for the declared storage format.

    QImage has no 2-channel layout, so RG stores blue as zero inside an RGB
    container; 32-bit float has no grayscale container either, so R stays in
    the float RGBA container with G/B zeroed.
    """
    F = QImage.Format
    if fmt.bit_depth == 16:
        return {"R": F.Format_Grayscale16, "RG": F.Format_RGBX64, "RGB": F.Format_RGBX64, "RGBA": F.Format_RGBA64}[fmt.channels]
    if fmt.bit_depth == 32:
        return F.Format_RGBA32FPx4
    return {"R": F.Format_Grayscale8, "RG": F.Format_RGB32, "RGB": F.Format_RGB32, "RGBA": F.Format_ARGB32}[fmt.channels]


def export_file_format(fmt: TextureFormat, requested: str) -> tuple[str, str]:
    """Resolve (Qt save format, corrected extension) for storing a declared format.

    PNG carries 8/16-bit; 32-bit float requires TIFF (PNG has no float storage).
    `requested` is the upper-case Qt image format chosen by extension.
    """
    if fmt.bit_depth == 32:
        return "TIFF", ".tif"
    return requested, None


# sRGB<->linear transfer: exact IEC 61966-2-1 curve, vectorized over float [0,1].

def srgb_to_linear(x: np.ndarray) -> np.ndarray:
    """sRGB electro-optical transfer to linear light. Vectorized, float in/out."""
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4).astype(np.float32)


def linear_to_srgb(x: np.ndarray) -> np.ndarray:
    """Linear light to sRGB opto-electrical transfer. Vectorized, float in/out."""
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(np.clip(x, 0.0, None), 1.0 / 2.4) - 0.055).astype(np.float32)


# 256-entry uint8 lookup tables for byte-domain conversions (cheap boundary ops).

def _build_u8_table(transfer) -> np.ndarray:
    x = np.arange(256, dtype=np.float32) / 255.0
    return np.clip(transfer(x) * 255.0 + 0.5, 0, 255).astype(np.uint8)


_SRGB_TO_LINEAR_U8 = None
_LINEAR_TO_SRGB_U8 = None


def srgb_to_linear_u8_table() -> np.ndarray:
    """256-entry uint8 LUT: sRGB-encoded byte value -> linear byte value (quantized)."""
    global _SRGB_TO_LINEAR_U8
    if _SRGB_TO_LINEAR_U8 is None:
        _SRGB_TO_LINEAR_U8 = _build_u8_table(srgb_to_linear)
    return _SRGB_TO_LINEAR_U8


def linear_to_srgb_u8_table() -> np.ndarray:
    """256-entry uint8 LUT: linear byte value -> sRGB-encoded byte value (quantized)."""
    global _LINEAR_TO_SRGB_U8
    if _LINEAR_TO_SRGB_U8 is None:
        _LINEAR_TO_SRGB_U8 = _build_u8_table(linear_to_srgb)
    return _LINEAR_TO_SRGB_U8


def rec601_luma(rgb: np.ndarray) -> np.ndarray:
    """Rec. 601 luma (0.299/0.587/0.114) of an RGB float array in [0,1], last axis is RGB.

    Same perceptual weights the grayscale-producing layers use, so a rendered
    R-channel output matches what a Heightmap/grayscale stack produces.
    """
    return 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]
