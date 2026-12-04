"""Switching layers never opens a box on screen.

Rows decide whether their reset arrow shows before the row exists; a parentless
button that is shown opens as its own window. The conftest guard fails any test
that shows such a window, so this test only has to switch through every layer
type with every numeric property moved off its default (reset arrows visible).
"""

from slip.layers import discover_layer_types, create_layer_from_dict
from slip.ui.main_window import SlipMainWindow
from slip.ui.inspector_widgets import make_reset_btn, inspector_row
from PySide6.QtWidgets import QLabel


def non_default_value(prop):
    if prop.kind in ("float", "int") and isinstance(prop.default, (int, float)):
        upper = prop.max if prop.max is not None else prop.default + 10
        lower = prop.min if prop.min is not None else prop.default - 10
        value = prop.default + (upper - prop.default) / 2 if upper > prop.default else lower
        return int(value) if prop.kind == "int" else value
    if prop.kind == "bool":
        return not prop.default
    return None


def test_reset_button_waits_for_its_row_before_showing(qapp):
    reset = make_reset_btn(lambda: None)
    reset.setVisible(True)  # value differs from default, decided before the row exists
    assert reset.isHidden()  # no parent yet: showing now would open a window
    row = inspector_row("Value", QLabel("1"), reset)
    assert not reset.isHidden()
    assert reset.window() is row


def test_switching_through_every_layer_type_shows_no_stray_window(qapp):
    window = SlipMainWindow()
    window.resize(1200, 800)
    window.show()
    layers = []
    for cls in discover_layer_types():
        if not getattr(cls, "LAYER_TYPE", None) or getattr(cls, "FILE_EXTENSIONS", ()):
            continue
        entry = {"type": cls.LAYER_TYPE}
        for prop in getattr(cls, "PROPERTIES", ()):
            value = non_default_value(prop)
            if value is not None:
                entry[prop.name] = value
        layer = create_layer_from_dict(entry)
        if layer is not None:
            layers.append(window.add_layer(layer) or layer)
    assert len(layers) > 10
    for layer in layers:
        window.layer_tree.set_selection([layer], primary=layer)
        qapp.processEvents()
    window.undo_stack.setClean()  # nothing to save: closing must not ask
    window.close()
