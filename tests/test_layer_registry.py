"""
Layer registry and fail-fast serialization tests.

The registry is the imported BUILTIN_LAYER_CLASSES list; unknown layer type
strings raise ValueError instead of silently producing no-op layers.
"""

import pytest

from slip.layers import discover_layer_types, create_layer_from_dict
from slip.layers.base_layer import BaseLayer
from slip.layers.crop_layer import CropLayer
from slip.core.texture_format import TextureFormat


def test_discover_layer_types_returns_builtin_registry():
    types = {cls.LAYER_TYPE for cls in discover_layer_types()}
    # Non-menu layers are in the registry too (drag-drop/YAML creatable)
    assert "Upscale" in types
    assert "Render Texture" in types
    assert "Crop" in types


def test_known_type_strings_map_to_classes():
    assert isinstance(create_layer_from_dict({"type": "crop", "name": "C"}), CropLayer)
    assert type(create_layer_from_dict({"type": "solid", "name": "S"})) is BaseLayer


def test_unknown_layer_type_raises_fail_fast():
    with pytest.raises(ValueError, match="blur_gaussian"):
        create_layer_from_dict({"type": "blur_gaussian", "name": "Mystery"})


def test_texture_format_from_dict_rejects_invalid_data():
    with pytest.raises(ValueError):
        TextureFormat.from_dict({"bit_depth": 12})
