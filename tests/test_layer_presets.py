"""Layer presets: typing a preset's name in the quick-add palette adds that layer, named and set up."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from test_canvas_tools import window  # noqa: F401  (a main window fixture)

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


@pytest.mark.parametrize("query, shape, sides, name", [
    ("triangle", "Polygon", 3, "Triangle"), ("hexagon", "Polygon", 6, "Hexagon"), ("dodecagon", "Polygon", 12, "Dodecagon"),
    ("12 gon", "Polygon", 12, "12-gon"), ("17-gon", "Polygon", 17, "17-gon"), ("9sided", "Polygon", 9, "9-gon"),
    ("7 point star", "Star", 7, "7-point Star"),
])
def test_typed_polygons_make_that_shape(qapp, query, shape, sides, name):
    from slip.ui.quick_add_palette import typed_preset_entries

    preset = next((p for p in ShapeLayer.PRESETS if p.name.lower() == query), None) or ShapeLayer.parse_preset(query)
    layer = ShapeLayer.from_preset(preset)
    assert (layer.name, layer.shape, layer.sides) == (name, shape, sides)
    if query[0].isdigit():
        assert [entry.label for entry in typed_preset_entries(ShapeLayer, query)] == [name]


def test_counts_outside_the_sides_range_make_nothing(qapp):
    assert ShapeLayer.parse_preset("2 gon") is None and ShapeLayer.parse_preset("100 gon") is None
    assert ShapeLayer.parse_preset("hexagon").values["sides"] == 6 and ShapeLayer.parse_preset("blob") is None


def test_the_palette_lists_a_typed_count_first_and_adds_it(window):
    palette = window.quick_add_palette
    palette.show_palette()
    palette.search_edit.setText("12 gon")
    assert palette.list_widget.item(0).data(Qt.UserRole).label == "12-gon"
    QTest.keyClick(palette, Qt.Key_Return)
    layer = window.layer_tree.primary_layer
    assert (layer.name, layer.shape, layer.sides) == ("12-gon", "Polygon", 12)


@pytest.mark.parametrize("sides, name", [(5, "Pentagon"), (9, "Nonagon"), (10, "Decagon"), (13, "Triskaidecagon"),
                                         (14, "Tetrakaidecagon"), (20, "Icosagon"), (21, "Icosikaihenagon"),
                                         (30, "Triacontagon"), (36, "Triacontakaihexagon"), (64, "Hexacontakaitetragon")])
def test_polygon_names_are_generated_for_any_count(sides, name):
    from slip.layers.shape_layer import polygon_name

    assert polygon_name(sides) == name
    assert ShapeLayer.parse_preset(name.lower()).values["sides"] == sides


def test_the_palette_finds_the_draw_layer_as_paint_layer(qapp):
    from slip.layers.draw.layer import DrawLayer

    entry = layer_entry(DrawLayer)
    assert entry_score("paint layer", entry) > 0 and entry_score("paint", entry) > 0
