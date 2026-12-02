"""SLIP Preview Thread: GPU-backed compositor for output-texture thumbnails.

A dedicated instance of RenderThread with the GPU path enabled. Preview frames
are small, so the GPU finishes them quickly; unsupported layers fall back to
the CPU renderer per frame. Keeping this work off the GUI thread avoids the
synchronous compositing stall the Variables panel used to cause on refresh.
"""

from slip.core.render_thread import RenderThread


class PreviewThread(RenderThread):
    """RenderThread preconfigured for GPU-backed thumbnail compositing."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.set_use_gpu(True)
