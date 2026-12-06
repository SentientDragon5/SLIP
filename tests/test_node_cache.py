"""Node cache: a frame re-runs only the nodes whose inputs changed, within the byte budget."""

import numpy as np
import pytest

from helpers import image_array, make_gradient_image, render
from slip.core import gpu_engine
from slip.core.gpu_engine import GpuRenderer
from slip.core.render_spec import RenderSpec
from slip.layers.exposure_layer import ExposureLayer
from slip.layers.import_layer import ImportLayer
from slip.layers.saturation_layer import SaturationLayer


@pytest.fixture
def cached_renderer():
    renderer = GpuRenderer(cache_budget_bytes=gpu_engine.NODE_CACHE_BUDGET_BYTES)
    yield renderer
    renderer.release()


@pytest.fixture
def runs(monkeypatch):
    """The kinds of the nodes each frame runs, in order."""
    ran = []
    for kind, executor in list(gpu_engine._EXECUTORS.items()):
        def counting(self, node, *inputs, _executor=executor):
            ran.append((node.kind, getattr(node.view, "name", "")))
            return _executor(self, node, *inputs)
        monkeypatch.setitem(gpu_engine._EXECUTORS, kind, counting)
    return ran


def stack():
    """Top first: Exposure 'top', Saturation 'middle', an image."""
    return [ExposureLayer(name="top", exposure=0.3), SaturationLayer(name="middle", saturation=1.5),
            ImportLayer(name="image", image=make_gradient_image(32, 24))]


def frame(renderer, layers):
    return image_array(renderer.render(RenderSpec.from_layers(layers, 32, 24)))


def test_editing_the_top_layer_reruns_only_its_node(cached_renderer, runs):
    layers = stack()
    frame(cached_renderer, layers)
    assert len(runs) == 5  # empty, image upload, place, saturation, exposure
    runs.clear()
    layers[0].exposure = 0.8
    edited = frame(cached_renderer, layers)
    assert runs == [("filter", "top")]
    np.testing.assert_array_equal(edited, image_array(render(RenderSpec.from_layers(layers, 32, 24))))


def test_an_unchanged_frame_runs_nothing_and_an_edit_below_reruns_what_is_above(cached_renderer, runs):
    layers = stack()
    frame(cached_renderer, layers)
    runs.clear()
    frame(cached_renderer, stack())  # equal values in new layer objects
    assert runs == []
    layers[1].saturation = 0.5
    frame(cached_renderer, layers)
    assert runs == [("filter", "middle"), ("filter", "top")]


def test_going_back_to_earlier_values_hits_the_cache(cached_renderer, runs):
    layers = stack()
    before = frame(cached_renderer, layers)
    layers[0].exposure = 2.0
    frame(cached_renderer, layers)
    runs.clear()
    layers[0].exposure = 0.3
    np.testing.assert_array_equal(frame(cached_renderer, layers), before)
    assert runs == []


def test_the_budget_bounds_what_stays_between_frames(qapp):
    one_texture = 32 * 24 * 16
    small = GpuRenderer(cache_budget_bytes=2 * one_texture)
    none = GpuRenderer()
    try:
        layers = stack()
        frame(small, layers)
        frame(none, layers)
        assert small._node_cache_bytes <= 2 * one_texture and len(small._node_cache) == 2
        assert none._node_cache_bytes == 0 and not none._node_cache
        np.testing.assert_array_equal(frame(small, layers), frame(none, layers))
    finally:
        small.release()
        none.release()
