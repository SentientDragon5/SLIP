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


def discover_layer_types() -> list[type[BaseLayer]]:
    """Scan the layers directory and discover all concrete BaseLayer subclasses with menu metadata."""
    layer_classes = []
    layers_dir = os.path.dirname(__file__)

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
