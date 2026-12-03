"""SLIP Output Texture: a named layer-tree composition with canvas & export settings."""

from dataclasses import replace

from PySide6.QtGui import QColor, QImage
from slip.layers.base_layer import BaseLayer
from slip.layers.group_layer import GroupLayer
from slip.core.texture_format import TextureFormat

# Layer types whose full-strength effect renders single-channel (grayscale) output.
GRAYSCALE_LAYER_TYPES = frozenset({"Heightmap"})

# Fields a project can override on top of the LayerTree's default output format.
FORMAT_FIELDS = ("channels", "bit_depth", "color_space")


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
        # Document-level default (owned by LayerTree) plus only the fields the
        # user explicitly overrode. This keeps YAML to a minimal override map.
        self._default_format = TextureFormat()
        self.format_overrides: dict[str, object] = {}
        self.preview_image: QImage | None = None

    @property
    def texture_format(self) -> TextureFormat:
        """Declared format: LayerTree default with this output's overrides applied."""
        return replace(self._default_format, **self.format_overrides)

    @texture_format.setter
    def texture_format(self, fmt: TextureFormat):
        """Legacy assignment: record each field that differs from the default."""
        self.set_overrides_from_format(fmt)

    def get_default_format(self) -> TextureFormat:
        return self._default_format

    def set_default_format(self, fmt: TextureFormat):
        """Adopt a new document default, dropping overrides that now match it."""
        self._default_format = fmt
        self.format_overrides = {
            k: v for k, v in self.format_overrides.items()
            if v != getattr(fmt, k)
        }

    def set_format_override(self, field: str, value):
        """Override one format field; setting it back to the default clears it."""
        if field not in FORMAT_FIELDS:
            raise ValueError(f"Unknown format field {field!r}")
        # Validate through TextureFormat before storing.
        replace(self._default_format, **{**self.format_overrides, field: value})
        if value == getattr(self._default_format, field):
            self.format_overrides.pop(field, None)
        else:
            self.format_overrides[field] = value

    def reset_format_override(self, field: str):
        self.format_overrides.pop(field, None)

    def set_overrides_from_format(self, fmt: TextureFormat):
        """Record every field of `fmt` that differs from the document default."""
        self.format_overrides = {
            k: getattr(fmt, k) for k in FORMAT_FIELDS
            if getattr(fmt, k) != getattr(self._default_format, k)
        }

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
        if self.format_overrides:
            d["format"] = dict(self.format_overrides)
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
            fmt_data = data["format"]
            new_fmt = TextureFormat.from_dict(fmt_data)
            before = dict(self.format_overrides)
            for field in FORMAT_FIELDS:
                if field in fmt_data:
                    self.set_format_override(field, getattr(new_fmt, field))
            if self.format_overrides != before:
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

    def get_visible_horizon(self) -> BaseLayer | None:
        """First visible Horizon guide that levels the output, or None."""
        for l in self.all_layers():
            if (
                getattr(l, "LAYER_TYPE", None) == "Horizon"
                and getattr(l, "visible", True)
                and getattr(l, "opacity", 1.0) > 0
                and getattr(l, "apply_to_output", True)
            ):
                return l
        return None

    def get_effective_dimensions(self) -> tuple[int, int]:
        """Dimensions of this output's rendered result.

        Crop defines the output window (top priority); otherwise a visible
        Horizon guide rotates the output and expands its bounding box.
        """
        crop = self.get_visible_crop()
        if crop is not None:
            crop_w, crop_h = crop.get_window_size()
            return max(1, int(round(crop_w))), max(1, int(round(crop_h)))
        horizon = self.get_visible_horizon()
        if horizon is not None:
            return horizon.get_output_size(int(self.width), int(self.height))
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

