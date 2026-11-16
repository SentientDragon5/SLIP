"""
SLIP Crop Layer Tests: pixel-dimension editing, clamping, and aspect presets.
"""

import pytest
from slip.layers.crop_layer import CropLayer


def test_set_size_sets_pixel_dimensions_and_emits():
    crop = CropLayer(width=16, height=16)
    events = []
    crop.changed.connect(lambda: events.append(1))

    crop.set_size(64.4, 48.2)
    assert (crop.width, crop.height) == (64, 48)
    assert len(events) == 1


def test_set_size_clamps_to_minimum():
    crop = CropLayer(width=16, height=16)
    crop.set_size(0, -5)
    assert (crop.width, crop.height) == (1, 1)


def test_set_size_updates_crop_rect():
    crop = CropLayer(width=16, height=16)
    crop.set_size(40, 20)
    left, top, cw, ch = crop.get_crop_rect(100, 100)
    assert (cw, ch) == (40.0, 20.0)
    # Centered on the 100x100 source, no offset
    assert (left, top) == (30.0, 40.0)


def test_aspect_preset_adjusts_width_from_height():
    crop = CropLayer(width=16, height=16)
    crop.set_size(100, 100)
    crop.set_aspect_preset("16:9 (Widescreen)")
    assert crop.height == 100
    assert crop.width == round(100 * 16 / 9)


def test_freeform_preset_does_not_force_dimensions():
    crop = CropLayer(width=16, height=16)
    crop.set_size(33, 77)
    crop.set_aspect_preset("Freeform")
    assert (crop.width, crop.height) == (33, 77)


def test_size_serialization_roundtrip():
    crop = CropLayer(width=16, height=16)
    crop.set_size(320, 200)
    d = crop.to_dict()
    restored = CropLayer.from_dict(d)
    assert (restored.width, restored.height) == (320, 200)
