"""
SLIP Layers Package: Dynamic Layer Registry and Discovery.
"""

import os
from slip.layers.base_layer import BaseLayer, get_unique_layer_name
from slip.layers.transform_layer import TransformLayer
from slip.layers.import_layer import ImportLayer
from slip.layers.group_layer import GroupLayer
from slip.layers.rect_layer import RectLayer
from slip.layers.shape_layer import ShapeLayer
from slip.layers.noise_layer import NoiseLayer
from slip.layers.polygon_layer import PolygonLayer
from slip.layers.draw import DrawLayer
from slip.layers.text_layer import TextLayer
from slip.layers.exposure_layer import ExposureLayer
from slip.layers.saturation_layer import SaturationLayer
from slip.layers.vibrance_layer import VibranceLayer
from slip.layers.colorize_layer import ColorizeLayer
from slip.layers.remove_background_layer import RemoveBackgroundLayer
from slip.layers.color_grading_layer import ColorGradingLayer
from slip.layers.skin_tone_layer import SkinToneLayer
from slip.layers.tint_layer import TintLayer
from slip.layers.brightness_contrast_layer import BrightnessContrastLayer
from slip.layers.invert_layer import InvertLayer
from slip.layers.vignette_layer import VignetteLayer
from slip.layers.guides_layer import GuidesLayer
from slip.layers.horizon_layer import HorizonLayer
from slip.layers.crop_layer import CropLayer
from slip.layers.black_point_layer import BlackPointLayer
from slip.layers.normal_map_layer import NormalMapLayer
from slip.layers.outline_layer import OutlineLayer
from slip.layers.dither_layer import DitherLayer
from slip.layers.heightmap_layer import HeightmapLayer
from slip.layers.upscale_layer import UpscaleLayer
from slip.layers.output_texture_layer import OutputTextureLayer
from slip.layers.custom_layer import layer_class_for_script

BUILTIN_LAYER_CLASSES = [
    ImportLayer,
    GroupLayer,
    RectLayer,
    ShapeLayer,
    NoiseLayer,
    PolygonLayer,
    DrawLayer,
    TextLayer,
    CropLayer,
    UpscaleLayer,
    OutputTextureLayer,
    ExposureLayer,
    SaturationLayer,
    VibranceLayer,
    ColorizeLayer,
    RemoveBackgroundLayer,
    ColorGradingLayer,
    SkinToneLayer,
    TintLayer,
    BrightnessContrastLayer,
    InvertLayer,
    VignetteLayer,
    GuidesLayer,
    HorizonLayer,
    BlackPointLayer,
    NormalMapLayer,
    OutlineLayer,
    DitherLayer,
    HeightmapLayer,
]


def discover_layer_types() -> list[type[BaseLayer]]:
    """All registered concrete layer classes (the authoritative registry).

    Kept as a function for API stability with menu/CLI discovery callers;
    the redundant filesystem re-scan was removed - every layer class is
    already imported and listed in BUILTIN_LAYER_CLASSES.
    """
    return list(BUILTIN_LAYER_CLASSES)


def is_menu_creatable(layer_class: type[BaseLayer]) -> bool:
    """True when a layer can be created from the menus / quick-add palette.

    Layers without menu metadata (Render Texture, BaseLayer) are added via
    drag-drop or YAML only and must not surface in creation UI.
    """
    return bool(getattr(layer_class, "MENU_LABEL", None)) and bool(getattr(layer_class, "MENU_PARENT", None))


def get_layer_class_for_file(file_path: str, layer_classes: list[type[BaseLayer]] = None) -> type[BaseLayer] | None:
    """Find the matching layer class for a given file path based on supported file extensions."""
    if layer_classes is None:
        layer_classes = discover_layer_types()

    ext = os.path.splitext(file_path)[1].lower()
    for cls in layer_classes:
        supported = [e.lower() for e in getattr(cls, "FILE_EXTENSIONS", ())]
        if ext in supported:
            return cls
    return None


def layer_class_for_type(type_name: str, layer_classes: list[type[BaseLayer]] = None) -> type[BaseLayer] | None:
    """Resolve a YAML layer `type` string to its layer class, or None if unknown."""
    if layer_classes is None:
        layer_classes = discover_layer_types()

    type_str = str(type_name).lower().replace(" ", "_")
    if type_str in ("group", "group_layer", "folder"):
        return GroupLayer
    if type_str in ("image", "import", "import_layer", "image_layer"):
        return ImportLayer
    if type_str in ("transform", "transform_layer"):
        return TransformLayer
    if type_str in ("solid", "base", "base_layer", "solid_layer"):
        return BaseLayer
    for cls in layer_classes:
        cand1 = getattr(cls, "LAYER_TYPE", "").lower().replace(" ", "_")
        cand2 = cls.__name__.lower()
        cand3 = cand2.replace("layer", "")
        if type_str in (cand1, cand2, cand3):
            return cls
    return None


def layer_class_for_dict(d: dict, layer_classes: list[type[BaseLayer]] = None) -> type[BaseLayer] | None:
    """The class a serialized layer dict describes (its script's class for custom layers), or None."""
    type_str = str(d.get("type", "")).lower().replace(" ", "_")
    if "script" in d:
        return layer_class_for_script(str(d["script"]), type_str)
    return layer_class_for_type(type_str, layer_classes if layer_classes is not None else discover_layer_types())


def create_layer_from_dict(d: dict, layer_classes: list[type[BaseLayer]] = None) -> BaseLayer | None:
    """Instantiate a concrete layer or group hierarchy from a serialized dictionary."""
    if not isinstance(d, dict):
        return None

    if layer_classes is None:
        layer_classes = discover_layer_types()

    target_cls = layer_class_for_dict(d, layer_classes)
    type_str = str(d.get("type", "")).lower().replace(" ", "_")
    if target_cls is None:
        raise ValueError(
            f"Unknown layer type '{type_str}' in serialized layer data "
            f"(name: {d.get('name', '<unnamed>')!r})"
        )

    layer = target_cls.from_dict(d)

    # If it is a group, recursively construct children
    if isinstance(layer, GroupLayer) and "layers" in d and isinstance(d["layers"], list):
        children = []
        for child_dict in d["layers"]:
            child = create_layer_from_dict(child_dict, layer_classes)
            if child:
                children.append(child)
        layer.layers = children

    return layer

