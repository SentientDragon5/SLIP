"""SLIP Output Texture: a named layer-tree composition with canvas & export settings."""

from dataclasses import replace

from PySide6.QtGui import QColor, QImage
from slip.layers.base_layer import BaseLayer, layer_dict
from slip.layers.group_layer import GroupLayer
from slip.layers.crop_layer import CropLayer
from slip.core.texture_format import TextureFormat
from slip.core.export_settings import EXPORT_SETTINGS, validate_export_setting

# Layer types whose full-strength effect renders single-channel (grayscale) output.
GRAYSCALE_LAYER_TYPES = frozenset({"Heightmap"})

# Fields a project can override on top of the LayerTree's default output format.
FORMAT_FIELDS = ("channels", "bit_depth", "color_space")


class OutputTexture:
    """Represents an output texture composition: a collection of layers with canvas & export settings.
    "Texture" means raster: it renders and exports pixels (OutputVector exports SVG)."""

    YAML_TYPE = "output_texture"
    DEFAULT_NAME = "Output Texture"
    ICON_NAME = "output_texture"
    EXPORT_EXTENSION = ".png"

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
        # Export compression settings the user edited (slip/core/export_settings.py), kept even
        # at their default until reset; the rest take their Prop's default.
        self.export_overrides: dict[str, object] = {}
        self.preview_image: QImage | None = None

    @property
    def texture_format(self) -> TextureFormat:
        """Declared format: LayerTree default with this output's overrides applied."""
        return replace(self._default_format, **self.format_overrides)

    @texture_format.setter
    def texture_format(self, fmt: TextureFormat):
        """Assigning a format records each field that differs from the default as an override."""
        self.set_overrides_from_format(fmt)

    def get_default_format(self) -> TextureFormat:
        return self._default_format

    def set_default_format(self, fmt: TextureFormat):
        """Adopt a new document default; overrides stay overrides, even those that now match it."""
        self._default_format = fmt

    def set_format_override(self, field: str, value):
        """Override one format field, kept even at the default value until reset."""
        if field not in FORMAT_FIELDS:
            raise ValueError(f"Unknown format field {field!r}")
        # Validate through TextureFormat before storing.
        replace(self._default_format, **{**self.format_overrides, field: value})
        self.format_overrides[field] = value

    def reset_format_override(self, field: str):
        self.format_overrides.pop(field, None)

    def set_overrides_from_format(self, fmt: TextureFormat):
        """Record every field of `fmt` that differs from the document default."""
        self.format_overrides = {
            k: getattr(fmt, k) for k in FORMAT_FIELDS
            if getattr(fmt, k) != getattr(self._default_format, k)
        }

    def export_settings(self) -> dict:
        """Every export setting by name: the edited ones, then the defaults."""
        return {setting.name: self.export_overrides.get(setting.name, setting.default) for setting in EXPORT_SETTINGS}

    def set_export_setting(self, name: str, value):
        """Edit one export setting; it stays overridden, even at its default, until reset."""
        self.export_overrides[name] = validate_export_setting(name, value)

    def reset_export_setting(self, name: str):
        self.export_overrides.pop(name, None)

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
            "type": self.YAML_TYPE,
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
        if self.export_overrides:
            d["export"] = dict(self.export_overrides)
        if self.layers:
            d["layers"] = [layer_dict(l) for l in self.layers]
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
        export_data = data.get("export") or {}  # left out: every setting at its default
        if not isinstance(export_data, dict):
            raise ValueError(f"Output '{self.name}': export must be a mapping of settings, got {export_data!r}")
        previous, self.export_overrides = self.export_overrides, {}
        for name, value in export_data.items():
            self.set_export_setting(name, value)
        return changed or self.export_overrides != previous

    def get_visible_crop(self) -> CropLayer | None:
        """First visible, fully-effective crop (Crop or Horizon) in this output, or None."""
        for l in self.all_layers():
            if isinstance(l, CropLayer) and l.visible and l.opacity > 0:
                return l
        return None

    def get_effective_dimensions(self) -> tuple[int, int]:
        """Dimensions of this output's rendered result.

        A visible crop (Crop or Horizon) defines the output window.
        """
        crop = self.get_visible_crop()
        if crop is not None:
            crop_w, crop_h = crop.get_window_size(int(self.width), int(self.height))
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



class OutputVector(OutputTexture):
    """An output whose layers are shapes, exported as SVG (slip/core/svg_export.py). The canvas
    previews it through the GPU like any output; it has no pixel format."""

    YAML_TYPE = "output_vector"
    DEFAULT_NAME = "Output Vector"
    ICON_NAME = "output_vector"
    EXPORT_EXTENSION = ".svg"

    def __init__(self, name: str = "Output Vector", **kwargs):
        super().__init__(name=name, **kwargs)

    def set_format_override(self, field: str, value):
        raise ValueError(f"Output Vector '{self.name}' is SVG: it has no pixel format ({field})")

    def set_export_setting(self, name: str, value):
        raise ValueError(f"Output Vector '{self.name}' is SVG: it has no image compression ({name})")


OUTPUT_TYPES = {output_class.YAML_TYPE: output_class for output_class in (OutputTexture, OutputVector)}
