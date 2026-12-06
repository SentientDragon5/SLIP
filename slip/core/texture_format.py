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

from slip.layers.image_math import rec601_luma

CHANNELS_OPTIONS: tuple[str, ...] = ("R", "RG", "RGB", "RGBA")
BIT_DEPTH_OPTIONS: tuple[int, ...] = (8, 16, 32)
COLOR_SPACE_OPTIONS: tuple[str, ...] = ("sRGB", "Linear")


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


def encode_output(rgba: np.ndarray, fmt: TextureFormat) -> QImage:
    """Straight-alpha float RGBA (height, width, 4), top row first, in the declared storage
    format: channel layout, color-space encoding, then quantization into its QImage container."""
    if fmt.channels == "R":
        luma = rec601_luma(rgba[:, :, :3])[..., None]
        rgba = np.concatenate([luma, luma, luma, rgba[:, :, 3:4]], axis=-1)
    elif fmt.channels == "RG":
        zero = np.zeros_like(rgba[:, :, 2:3])
        rgba = np.concatenate([rgba[:, :, 0:2], zero, rgba[:, :, 3:4]], axis=-1)
    elif fmt.channels == "RGB":
        opaque = np.ones_like(rgba[:, :, 3:4])
        rgba = np.concatenate([rgba[:, :, :3], opaque], axis=-1)

    if fmt.color_space == "Linear":  # the working space is sRGB
        linear_rgb = srgb_to_linear(np.clip(rgba[:, :, :3], 0.0, 1.0))
        rgba = np.concatenate([linear_rgb, rgba[:, :, 3:4]], axis=-1).astype(np.float32)

    h, w = rgba.shape[0], rgba.shape[1]
    qfmt = final_qimage_format(fmt)
    F = QImage.Format
    img = QImage(w, h, qfmt)

    if fmt.bit_depth == 32:
        arr = np.frombuffer(img.bits(), dtype=np.float32).reshape((h, w, 4))
        arr[:] = np.clip(rgba, 0.0, 1.0)
        return img

    scale, dtype = (65535.0, np.uint16) if fmt.bit_depth == 16 else (255.0, np.uint8)
    quant = np.clip(rgba * scale + 0.5, 0, scale).astype(dtype)

    if qfmt in (F.Format_Grayscale8, F.Format_Grayscale16):
        np.frombuffer(img.bits(), dtype=dtype).reshape((h, w))[:] = quant[:, :, 0]
        return img

    arr = np.frombuffer(img.bits(), dtype=dtype).reshape((h, w, 4))
    if fmt.bit_depth == 16:
        # RGBA64/RGBX64 store R,G,B,A in memory order (no little-endian reversal like
        # the 32-bit ARGB containers). Qt ignores the X slot of RGBX64; write max.
        arr[:, :, :3] = quant[:, :, :3]
        arr[:, :, 3] = quant[:, :, 3] if qfmt == F.Format_RGBA64 else scale
        return img

    # Little-endian ARGB32/RGB32 containers store BGRA.
    arr[:] = quant[:, :, [2, 1, 0, 3]]
    return img
