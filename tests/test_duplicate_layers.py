"""Ctrl+D: duplicates sit just above their originals, with counted-up names, and become the selection."""

from slip.core.layer_tree import LayerTree
from slip.layers.group_layer import GroupLayer
from slip.layers.rect_layer import RectLayer


def test_duplicate_places_copies_above_and_counts_names_up(qapp):
    tree = LayerTree()
    tree.add_output_texture(name="Out", width=16, height=16)
    arm = tree.add_layer(RectLayer(name="Arm 1"))
    tree.set_selection([arm])
    [copy] = tree.duplicate_selection()
    assert copy.name == "Arm 2"
    assert [layer.name for layer in tree.root_layers] == ["Arm 2", "Arm 1"]
    assert tree.selected_layers == [copy]


def test_duplicating_a_group_copies_its_children_once_with_unique_names(qapp):
    tree = LayerTree()
    tree.add_output_texture(name="Out", width=16, height=16)
    group = tree.add_layer(GroupLayer(name="Body"))
    leg = RectLayer(name="Leg")
    group.layers = [leg]
    tree.set_selection([group, leg])  # the child is inside the selected group: only the group copies
    [copy] = tree.duplicate_selection()
    assert copy.name == "Body 1" and [child.name for child in copy.layers] == ["Leg 1"]
    names = [layer.name for layer in tree.all_layers()]
    assert len(names) == len(set(names)) == 4
    assert "Body 1" in tree.to_yaml()
