"""
SLIP Layers Package: Dynamic Layer Registry and Discovery.
"""

import os
import importlib
import inspect
from slip.layers.base_layer import BaseLayer


def discover_layer_types():
    """Scan the layers directory and discover all BaseLayer subclasses with menu metadata."""
    layer_classes = []
    layers_dir = os.path.dirname(__file__)

    for fname in os.listdir(layers_dir):
        if fname.endswith(".py") and fname not in ("__init__.py", "base_layer.py"):
            mod_name = f"slip.layers.{fname[:-3]}"
            try:
                mod = importlib.import_module(mod_name)
                for attr_name in dir(mod):
                    attr = getattr(mod, attr_name)
                    if inspect.isclass(attr) and issubclass(attr, BaseLayer) and attr is not BaseLayer:
                        if hasattr(attr, "MENU_PARENT") and hasattr(attr, "create_layer"):
                            layer_classes.append(attr)
            except Exception as e:
                print(f"Error loading layer module {mod_name}: {e}")

    return layer_classes
