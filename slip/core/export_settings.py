"""SLIP Export Settings: how an Output Texture's image file is compressed.

The options GIMP offers when exporting each format, as far as Qt can write them
(GIMP's JPEG chroma subsampling, smoothing and DCT method, and WebP's alpha
quality, have no Qt option). Each is a Prop with a default; an output keeps the
ones the user edited (`OutputTexture.export_overrides`) and writes them as
`export:` in the project. The defaults are high quality but lossy where the
format allows: JPEG and WebP at quality 90, PNG at its smallest (PNG is lossless
at every level).
"""

import math

from PySide6.QtGui import QImage, QImageWriter

from slip.layers.properties import Prop

TIFF_COMPRESSIONS = ("None", "LZW")  # the order is Qt's compression value

EXPORT_SETTINGS = (
    Prop("png_compression", "int", 9,
         "PNG compression level: 0 writes fastest and largest, 9 smallest. Every level keeps every pixel.",
         min=0, max=9, step=1, label="Compression"),
    Prop("quality", "int", 90,
         "JPEG and WebP quality: 100 is best and largest, lower is smaller with more artifacts. 90 is high quality.",
         min=0, max=100, step=1),
    Prop("jpeg_progressive", "bool", True,
         "Progressive JPEG: shows blurry first, then sharpens while loading; usually a little smaller.",
         label="Progressive"),
    Prop("jpeg_optimize", "bool", True,
         "Optimized Huffman tables: a smaller JPEG with the same pixels.", label="Optimize"),
    Prop("webp_lossless", "bool", False,
         "Lossless WebP: keeps every pixel (a larger file); Quality is not used.", label="Lossless"),
    Prop("tiff_compression", "choice", "LZW",
         "TIFF compression (32-bit float outputs are written as TIFF): LZW is lossless and smaller than None.",
         choices=TIFF_COMPRESSIONS, label="Compression"),
)
EXPORT_SETTINGS_BY_NAME = {setting.name: setting for setting in EXPORT_SETTINGS}

# The settings each Qt save format uses, in inspector order.
SETTINGS_BY_FORMAT = {
    "PNG": ("png_compression",),
    "JPEG": ("quality", "jpeg_progressive", "jpeg_optimize"),
    "WEBP": ("webp_lossless", "quality"),
    "TIFF": ("tiff_compression",),
    "ICO": (),  # PNG frames at Qt's default compression
}


def default_export_settings() -> dict:
    return {setting.name: setting.default for setting in EXPORT_SETTINGS}


def settings_for_format(save_format: str, values: dict) -> tuple[Prop, ...]:
    """The settings a save format uses; WebP's Quality hides while Lossless is on."""
    names = SETTINGS_BY_FORMAT[save_format]
    if save_format == "WEBP" and values["webp_lossless"]:
        names = tuple(name for name in names if name != "quality")
    return tuple(EXPORT_SETTINGS_BY_NAME[name] for name in names)


def validate_export_setting(name: str, value):
    """The value, checked against its Prop; raises ValueError for an unknown name or a bad value."""
    setting = EXPORT_SETTINGS_BY_NAME.get(name)
    if setting is None:
        raise ValueError(f"Unknown export setting {name!r}; expected one of {tuple(EXPORT_SETTINGS_BY_NAME)}")
    if setting.kind == "bool":
        if not isinstance(value, bool):
            raise ValueError(f"Export setting {name} must be true or false, got {value!r}")
        return value
    if setting.kind == "choice":
        if value not in setting.choices:
            raise ValueError(f"Export setting {name} must be one of {setting.choices}, got {value!r}")
        return value
    if isinstance(value, bool) or not isinstance(value, (int, float)) or int(value) != value:
        raise ValueError(f"Export setting {name} must be a whole number, got {value!r}")
    if not setting.min <= value <= setting.max:
        raise ValueError(f"Export setting {name} must be {setting.min:g} to {setting.max:g}, got {value}")
    return int(value)


def write_image(image: QImage, file_path: str, save_format: str, values: dict) -> bool:
    """Save `image` in `save_format` with the export settings `values` (every setting by name)."""
    writer = QImageWriter(file_path, save_format.encode())
    if save_format == "PNG":
        # Qt's PNG writer takes the level through quality: level = (100 - quality) * 9 / 91.
        writer.setQuality(100 - math.ceil(values["png_compression"] * 91 / 9))
    elif save_format == "JPEG":
        writer.setQuality(values["quality"])
        writer.setProgressiveScanWrite(values["jpeg_progressive"])
        writer.setOptimizedWrite(values["jpeg_optimize"])
    elif save_format == "WEBP":
        writer.setQuality(100 if values["webp_lossless"] else min(values["quality"], 99))  # Qt: 100 is lossless
    elif save_format == "TIFF":
        writer.setCompression(TIFF_COMPRESSIONS.index(values["tiff_compression"]))
    if not writer.write(image):
        raise OSError(f"Could not write {file_path}: {writer.errorString()}")
    return True
