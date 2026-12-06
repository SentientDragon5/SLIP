"""
SLIP Render Pipeline Tests: snapshot immutability, materialized-view parity,
and spec-driven composite correctness.

These tests run without a QApplication; QImage/QPainter/QObject do not require one.
"""

import threading

import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter

from helpers import BLUE, GREEN, image_array, make_gradient_image, make_solid_image, RED, render
from slip.core.render_spec import LayerSnapshot, RenderSpec
from slip.layers.crop_layer import CropLayer
from slip.layers.exposure_layer import ExposureLayer
from slip.layers.group_layer import GroupLayer
from slip.layers.import_layer import ImportLayer


def make_import_layer(bgra, size=12, **transform) -> ImportLayer:
    layer = ImportLayer(image=make_solid_image(size, size, bgra))
    for key, value in transform.items():
        setattr(layer, key, value)
    return layer


# --- Snapshot immutability ----------------------------------------------

def test_snapshot_isolated_from_live_mutation():
    layer = ExposureLayer(name="exp", exposure=0.5, gamma=1.2)
    layer.opacity = 0.9
    snap = LayerSnapshot.from_layer(layer)

    layer.exposure = 9.0
    layer.gamma = 5.0
    layer.opacity = 0.1
    layer.name = "renamed"

    assert snap.state["exposure"] == 0.5
    assert snap.state["gamma"] == 1.2
    assert snap.state["opacity"] == 0.9
    assert snap.state["name"] == "exp"


def test_bg_color_is_copied_into_spec():
    color = QColor(255, 0, 0)
    spec = RenderSpec.from_layers([], 4, 4, color)
    color.setRgb(0, 0, 0)
    assert spec.bg_color.red() == 255


# --- Spec-driven composite behavior -------------------------------------

def _sample_document():
    """Document: [Exposure(foremost), Group(Import RED, Import BLUE), Import GREEN]."""
    exposure = ExposureLayer(exposure=0.4)
    group = GroupLayer(name="grp")
    group.layers = [make_import_layer(RED), make_import_layer(BLUE, x=4.0)]
    bottom = make_import_layer(GREEN, scale_x=2.0, scale_y=2.0)
    return [exposure, group, bottom]


def test_spec_render_reflects_state_at_snapshot_time():
    """Regression: rendering must reflect the state frozen in the spec, and a
    rebuilt spec must pick up later mutations (preview freshness)."""
    layers = _sample_document()

    spec_before = RenderSpec.from_layers(layers, 64, 64)
    img_before = render(spec_before)

    layers[0].exposure = 4.0  # live mutation AFTER the snapshot
    img_stale = render(spec_before)  # same spec re-rendered
    np.testing.assert_array_equal(image_array(img_before), image_array(img_stale))

    spec_after = RenderSpec.from_layers(layers, 64, 64)
    img_after = render(spec_after)
    assert not np.array_equal(image_array(img_before), image_array(img_after))


def test_spec_render_is_deterministic():
    layers = _sample_document()
    spec = RenderSpec.from_layers(layers, 64, 64)
    img_a = render(spec)
    img_b = render(spec)
    np.testing.assert_array_equal(image_array(img_a), image_array(img_b))


def test_always_on_top_renders_after_normal_layers():
    """A bottom-stacked layer flagged always_on_top must not be occluded."""
    top = make_import_layer(RED)                    # index 0: visually foremost, normal
    bottom = make_import_layer(BLUE)                # bottom, overlapping in center
    bottom.always_on_top = True                     # instance attribute override

    spec = RenderSpec.from_layers([top, bottom], 32, 32)
    arr = image_array(render(spec))

    assert tuple(arr[16, 16]) == BLUE  # center pixel belongs to the always-on-top layer


def test_apply_output_crop_uses_crop_layer_geometry():
    doc_layers = _sample_document()
    crop = CropLayer(width=8, height=6)
    spec = RenderSpec.from_layers(doc_layers + [crop], 64, 64)

    uncropped = render(spec)
    expected = crop.apply_crop(uncropped)

    cropped = render(spec, apply_output_crop=True)
    assert (cropped.width(), cropped.height()) == (8, 6)
    np.testing.assert_array_equal(image_array(cropped), image_array(expected))


def test_worker_thread_render_matches_gui_thread_render():
    """The race-fix core: a spec rendered on a worker thread while the GUI
    thread mutates live layers must be pixel-identical to a GUI-thread render
    of the same spec."""
    layers = _sample_document()
    spec = RenderSpec.from_layers(layers, 64, 64)

    gui_arr = image_array(render(spec))

    worker_arr: list[np.ndarray] = []
    thread = threading.Thread(target=lambda: worker_arr.append(image_array(render(spec))))
    thread.start()
    # Mutate live state from the "GUI" thread while the worker renders the frozen spec
    layers[0].exposure = 7.0
    layers[2].visible = False
    thread.join()

    np.testing.assert_array_equal(gui_arr, worker_arr[0])


def test_render_rejects_invalid_dimensions():
    spec = RenderSpec.from_layers(_sample_document(), 0, 64)
    assert render(spec).isNull()


def test_visible_and_opacity_gate_rendering():
    hidden = make_import_layer(RED)
    hidden.visible = False
    transparent = make_import_layer(RED, x=2.0)
    transparent.opacity = 0.0

    spec = RenderSpec.from_layers([hidden, transparent], 32, 32)
    arr = image_array(render(spec))

    assert arr[:, :, 3].max() == 0  # nothing rendered at all
