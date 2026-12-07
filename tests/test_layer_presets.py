"""Layer presets: typing a preset's name in the quick-add palette adds that layer, named and set up."""

import pytest

from slip.layers import discover_layer_types, is_menu_creatable
from slip.layers.shape_layer import ShapeLayer
from slip.ui.quick_add_palette import entry_score, layer_entry, preset_entries


def _palette_entries():
    classes = [cls for cls in discover_layer_types() if is_menu_creatable(cls)]
    return [*(layer_entry(cls) for cls in classes), *(entry for cls in classes for entry in preset_entries(cls))]


@pytest.mark.parametrize("query, label", [("circle", "Circle"), ("star", "Star"), ("square", "Square")])
def test_typing_a_preset_name_ranks_it_first(qapp, query, label):
    best = max(_palette_entries(), key=lambda entry: entry_score(query, entry))
    assert best.label == label


def test_presets_make_named_layers_with_their_values(qapp):
    star = ShapeLayer.from_preset(next(p for p in ShapeLayer.PRESETS if p.name == "Star"))
    assert (star.name, star.shape, star.width, star.height) == ("Star", "Star", 256, 256)
    for cls in discover_layer_types():
        for preset in cls.PRESETS:
            assert cls.from_preset(preset).name == preset.name
