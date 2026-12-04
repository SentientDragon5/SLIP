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


def test_crop_rejects_pivot_and_anchors(qapp):
    from slip.core.layer_tree import LayerTree

    tree = LayerTree(64, 48)
    tree.add_layer(CropLayer(width=32, height=24))
    yaml_text = tree.to_yaml()
    assert "pivot" not in yaml_text and "anchor" not in yaml_text
    assert tree.validate_yaml(yaml_text) == []

    with_pivot = yaml_text.replace("height: 24", "height: 24\n        pivot: [0, 0]")
    assert with_pivot != yaml_text
    problems = [e["problem"] for e in tree.validate_yaml(with_pivot)]
    assert any("pivot" in problem for problem in problems)
