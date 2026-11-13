"""
SLIP Layers Package: Dynamic Layer Registry and Discovery.
"""

import os
import importlib
import inspect
from slip.layers.base_layer import BaseLayer, get_unique_layer_name
from slip.layers.transform_layer import TransformLayer
from slip.layers.import_layer import ImportLayer
from slip.layers.group_layer import GroupLayer
from slip.layers.exposure_layer import ExposureLayer
from slip.layers.saturation_layer import SaturationLayer
from slip.layers.colorize_layer import ColorizeLayer
from slip.layers.remove_background_layer import RemoveBackgroundLayer
from slip.layers.color_grading_layer import ColorGradingLayer
from slip.layers.tint_layer import TintLayer
from slip.layers.brightness_contrast_layer import BrightnessContrastLayer
from slip.layers.invert_layer import InvertLayer
from slip.layers.vignette_layer import VignetteLayer
from slip.layers.guides_layer import GuidesLayer
from slip.layers.crop_layer import CropLayer
from slip.layers.black_point_layer import BlackPointLayer
from slip.layers.normal_map_layer import NormalMapLayer
from slip.layers.heightmap_layer import HeightmapLayer

BUILTIN_LAYER_CLASSES = [
    ImportLayer,
    GroupLayer,
    CropLayer,
    ExposureLayer,
    SaturationLayer,
    ColorizeLayer,
    RemoveBackgroundLayer,
    ColorGradingLayer,
    TintLayer,
    BrightnessContrastLayer,
    InvertLayer,
    VignetteLayer,
    GuidesLayer,
    BlackPointLayer,
    NormalMapLayer,
    HeightmapLayer,
]


def discover_layer_types() -> list[type[BaseLayer]]:
    """Scan the layers directory and discover all concrete BaseLayer subclasses with menu metadata."""
    layer_classes = list(BUILTIN_LAYER_CLASSES)
    layers_dir = os.path.dirname(__file__)

    if os.path.isdir(layers_dir):
        for fname in os.listdir(layers_dir):
            if fname.endswith(".py") and fname not in ("__init__.py", "base_layer.py", "transform_layer.py"):
                mod_name = f"slip.layers.{fname[:-3]}"
                try:
                    mod = importlib.import_module(mod_name)
                    for attr_name in dir(mod):
                        attr = getattr(mod, attr_name)
                        if (
                            inspect.isclass(attr)
                            and issubclass(attr, BaseLayer)
                            and attr not in (BaseLayer, TransformLayer)
                            and getattr(attr, "MENU_PARENT", None) is not None
                        ):
                            if attr not in layer_classes:
                                layer_classes.append(attr)
                except Exception as e:
                    print(f"[SLIP] Error loading layer module {mod_name}: {e}")

    return layer_classes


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


def create_layer_from_dict(d: dict, layer_classes: list[type[BaseLayer]] = None) -> BaseLayer | None:
    """Instantiate a concrete layer or group hierarchy from a serialized dictionary."""
    if not isinstance(d, dict):
        return None

    if layer_classes is None:
        layer_classes = discover_layer_types()

    type_str = str(d.get("type", "")).lower().replace(" ", "_")

    # Match class
    target_cls = None
    if type_str in ("group", "group_layer", "folder"):
        target_cls = GroupLayer
    elif type_str in ("image", "import", "import_layer", "image_layer"):
        target_cls = ImportLayer
    elif type_str in ("transform", "transform_layer"):
        target_cls = TransformLayer
    elif type_str in ("solid", "base", "base_layer", "solid_layer"):
        target_cls = BaseLayer
    else:
        for cls in layer_classes:
            cand1 = getattr(cls, "LAYER_TYPE", "").lower().replace(" ", "_")
            cand2 = cls.__name__.lower()
            cand3 = cand2.replace("layer", "")
            if type_str in (cand1, cand2, cand3):
                target_cls = cls
                break

    if target_cls is None:
        # Default fallback
        target_cls = BaseLayer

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

