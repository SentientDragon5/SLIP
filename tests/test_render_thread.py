"""
SLIP Render Thread Tests: request ordering, coalescing, liveness, and failure
survival. Uses the real Qt event loop (offscreen) so queued cross-thread signal
delivery is exercised exactly as in the app.
"""

import time

import numpy as np
import pytest

from helpers import BLUE, GREEN, RED, image_array, make_solid_image
from slip.core.render_spec import RenderSpec
from slip.core.render_thread import RenderThread
from slip.core.renderer import SlipRenderer
from slip.layers.exposure_layer import ExposureLayer
from slip.layers.import_layer import ImportLayer


def make_import_layer(bgra, size=12, **transform) -> ImportLayer:
    layer = ImportLayer(image=make_solid_image(size, size, bgra))
    for key, value in transform.items():
        setattr(layer, key, value)
    return layer


def make_spec(layers, size=32, seq_of_interest=None):
    return RenderSpec.from_layers(layers, size, size)


def wait_for(predicate, qapp, timeout_s=5.0):
    """Pump the GUI event loop until predicate() is true or timeout expires."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        qapp.processEvents()
        if predicate():
            return True
        time.sleep(0.005)
    return False


class RenderRecorder:
    """Collects render_done/render_failed deliveries from a RenderThread."""

    def __init__(self, thread: RenderThread):
        self.done = []    # (seq, np.ndarray)
        self.failed = []  # (seq, message)
        thread.render_done.connect(self._on_done)
        thread.render_failed.connect(self._on_failed)

    def _on_done(self, comp, seq):
        self.done.append((seq, image_array(comp)))

    def _on_failed(self, message, seq):
        self.failed.append((seq, message))

    def last_done_seq(self):
        return self.done[-1][0] if self.done else None


def test_submit_renders_spec_and_matches_direct_render(qapp):
    layers = [make_import_layer(RED)]
    spec = RenderSpec.from_layers(layers, 32, 32)

    thread = RenderThread()
    recorder = RenderRecorder(thread)
    thread.start()
    try:
        thread.submit(spec, 1)
        assert wait_for(lambda: len(recorder.done) >= 1, qapp)
        assert recorder.done[0][0] == 1

        expected = image_array(SlipRenderer.render(spec))
        np.testing.assert_array_equal(recorder.done[0][1], expected)
    finally:
        thread.stop()
        thread.wait(2000)


def test_coalescing_keeps_only_newest_queued_request(qapp):
    """Requests queued while the thread has not started processing are coalesced;
    the newest submission is never dropped."""
    spec_a = RenderSpec.from_layers([make_import_layer(RED)], 32, 32)
    spec_b = RenderSpec.from_layers([make_import_layer(GREEN)], 32, 32)
    spec_c = RenderSpec.from_layers([make_import_layer(BLUE)], 32, 32)

    thread = RenderThread()
    recorder = RenderRecorder(thread)
    thread.submit(spec_a, 1)
    thread.submit(spec_b, 2)
    thread.submit(spec_c, 3)
    thread.start()
    try:
        assert wait_for(lambda: len(recorder.done) >= 1, qapp)
        deadline = time.monotonic() + 0.3
        while time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.005)

        assert [seq for seq, _ in recorder.done] == [3]
        assert (recorder.done[0][1][16, 16] == BLUE).all()
    finally:
        thread.stop()
        thread.wait(2000)


def test_request_during_render_is_eventually_rendered(qapp):
    """A request submitted while a render is running must never be swallowed:
    the thread always converges to the newest submitted state (liveness)."""
    # Slow first render: oversized document with several layers
    slow_layers = [make_import_layer(RED, size=512, scale_x=1.0) for _ in range(6)]
    slow_spec = RenderSpec.from_layers(slow_layers, 512, 512)

    # Distinctive follow-up request: blue over red at center
    fast_spec = RenderSpec.from_layers(
        [make_import_layer(RED), make_import_layer(BLUE)], 32, 32
    )
    expected_fast = image_array(SlipRenderer.render(fast_spec))

    thread = RenderThread()
    recorder = RenderRecorder(thread)
    thread.start()
    try:
        thread.submit(slow_spec, 1)
        thread.submit(fast_spec, 2)

        def converged():
            return recorder.done and recorder.done[-1][0] == 2

        assert wait_for(converged, qapp, timeout_s=10.0)
        np.testing.assert_array_equal(recorder.done[-1][1], expected_fast)
        # Whatever happened to request 1, its seq (if delivered) precedes seq 2
        delivered_seqs = [seq for seq, _ in recorder.done]
        assert delivered_seqs == sorted(delivered_seqs)
    finally:
        thread.stop()
        thread.wait(2000)


def test_render_failure_does_not_kill_thread(qapp, monkeypatch):
    real_render = SlipRenderer.render.__func__
    call_count = [0]

    def flaky_render(cls, spec, **kwargs):
        call_count[0] += 1
        if call_count[0] == 1:
            raise RuntimeError("injected failure")
        return real_render(cls, spec, **kwargs)

    monkeypatch.setattr(SlipRenderer, "render", classmethod(flaky_render))

    good_spec = RenderSpec.from_layers([make_import_layer(RED)], 32, 32)

    thread = RenderThread()
    recorder = RenderRecorder(thread)
    thread.start()
    try:
        thread.submit(good_spec, 1)   # will fail (injected)

        assert wait_for(lambda: bool(recorder.failed), qapp)
        assert [seq for seq, _ in recorder.failed] == [1]

        thread.submit(good_spec, 2)   # thread must have survived and still render
        assert wait_for(lambda: bool(recorder.done), qapp)
        assert [seq for seq, _ in recorder.done] == [2]
    finally:
        thread.stop()
        thread.wait(2000)


def test_stop_terminates_idle_thread(qapp):
    thread = RenderThread()
    thread.start()
    thread.stop()
    assert thread.wait(2000)
    assert not thread.isRunning()
