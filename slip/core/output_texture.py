"""SLIP Output Texture: a named layer-tree composition with canvas & export settings."""

from PySide6.QtGui import QColor, QImage
from slip.layers.base_layer import BaseLayer
from slip.layers.group_layer import GroupLayer
from slip.core.texture_format import TextureFormat

# Layer types whose full-strength effect renders single-channel (grayscale) output.
GRAYSCALE_LAYER_TYPES = frozenset({"Heightmap"})


class OutputTexture:
    """Represents an output texture composition: a collection of layers with canvas & export settings."""

    def __init__(
        self,
        name: str = "Output Texture",
        width: int = 512,
        height: int = 512,
        bg_color: QColor | None = None,
        export_path: str | None = None,
        layers: list[BaseLayer] | None = None,
        group: str = "Textures",
        is_canvas_established: bool = True,
        exports: bool = True,
        dims_manual: bool = False,
    ):
        self.name: str = name
        self.width: int = int(width) if width > 0 else 512
        self.height: int = int(height) if height > 0 else 512
        self.bg_color: QColor | None = bg_color
        self.export_path: str | None = export_path
        self.layers: list[BaseLayer] = list(layers) if layers is not None else []
        self.group: str = group or "Textures"
        self.is_canvas_established: bool = bool(is_canvas_established)
        self.exports: bool = bool(exports)
        self.dims_manual: bool = bool(dims_manual)
        self.texture_format: TextureFormat = TextureFormat()
        self.preview_image: QImage | None = None

    def all_layers(self) -> list[BaseLayer]:
        """Return a flat list of all layers in this output texture."""
        results = []
        def walk(layer_list):
            for l in layer_list:
                results.append(l)
                if isinstance(l, GroupLayer) and hasattr(l, "layers"):
                    walk(l.layers)
        walk(self.layers)
        return results

    def to_dict(self) -> dict:
        """Serialize this output texture to a dictionary, storing only overridden parameters."""
        d = {
            "name": self.name,
            "type": "output_texture",
        }
        if int(self.width) != 512:
            d["width"] = int(self.width)
        if int(self.height) != 512:
            d["height"] = int(self.height)
        if self.bg_color is not None:
            d["background"] = self.bg_color.name().upper()
        if self.export_path:
            d["export_path"] = self.export_path
        if not self.exports:
            d["exports"] = False
        if self.dims_manual:
            d["dims_manual"] = True
        fmt_dict = self.texture_format.to_dict()
        if fmt_dict:
            d["format"] = fmt_dict
        if self.layers:
            d["layers"] = [l.to_dict() for l in self.layers]
        return d

    def apply_export_flags(self, data: dict) -> bool:
        """Restore exports/dims_manual flags from a serialized dict; True when a value changed."""
        changed = False
        if "exports" in data:
            val = bool(data["exports"])
            if self.exports != val:
                self.exports = val
                changed = True
        if "dims_manual" in data:
            val = bool(data["dims_manual"])
            if self.dims_manual != val:
                self.dims_manual = val
                changed = True
        if "format" in data:
            new_fmt = TextureFormat.from_dict(data["format"])
            if new_fmt != self.texture_format:
                self.texture_format = new_fmt
                changed = True
        return changed

    def get_visible_crop(self) -> BaseLayer | None:
        """First visible, fully-effective Crop layer in this output, or None."""
        for l in self.all_layers():
            if (
                getattr(l, "LAYER_TYPE", None) == "Crop"
                and getattr(l, "visible", True)
                and getattr(l, "opacity", 1.0) > 0
            ):
                return l
        return None

    def get_effective_dimensions(self) -> tuple[int, int]:
        """Dimensions of this output's rendered result: crop window size when a visible crop exists, else canvas size."""
        crop = self.get_visible_crop()
        if crop is not None:
            crop_w, crop_h = crop.get_window_size()
            return max(1, int(round(crop_w))), max(1, int(round(crop_h)))
        return int(self.width), int(self.height)

    def is_grayscale_stack(self) -> bool:
        """True when the visible layer stack produces grayscale (single-channel) output."""
        for l in self.all_layers():
            if not getattr(l, "visible", True) or getattr(l, "opacity", 1.0) <= 0:
                continue
            layer_type = getattr(l, "LAYER_TYPE", None)
            if layer_type in GRAYSCALE_LAYER_TYPES:
                return True
            # A full-strength desaturation also renders single-channel output
            if layer_type == "Saturation" and getattr(l, "saturation", 1.0) <= 1e-4:
                return True
        return False

    def get_effective_format(self) -> TextureFormat:
        """Declared format with stack-driven overrides applied (layers win over manual)."""
        manual = self.texture_format
        channels = "R" if self.is_grayscale_stack() else manual.channels
        return TextureFormat(channels=channels, bit_depth=manual.bit_depth, color_space=manual.color_space)

