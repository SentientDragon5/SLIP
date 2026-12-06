"""
SLIP Render Thread: Persistent Background Compositor.

Owns composite rendering for its consumer (the canvas, or the output previews).
The GUI thread submits immutable RenderSpecs; results arrive via signals queued
back to the GUI thread. Pending requests are coalesced (an older queued request
is replaced) but the newest submission is never dropped, so the preview always
converges to the latest document state. The thread owns its own GL context
(slip.core.gpu_engine), created on its first frame.
"""

import threading
import traceback

from PySide6.QtCore import QThread, Signal

from slip.core.render_spec import RenderSpec


class RenderThread(QThread):
    """Persistent compositor thread: submit(spec, seq) in, render_done/failed out.

    Lifetime: create, start(), submit(), then stop() before destruction.
    Exceptions inside a render, including an OpenGL context that cannot start,
    are reported via render_failed; the thread keeps running so later requests
    still render.
    """

    render_done = Signal(object, int)   # (QImage, seq)
    render_failed = Signal(str, int)    # (message, seq)
    gpu_notice = Signal(str)            # informational GPU status (e.g. a restart hint)
    renderer_named = Signal(str)        # the GL renderer frames are drawn with, once created

    def __init__(self, parent=None, cache_budget_bytes: int = 0):
        """cache_budget_bytes: GPU memory kept for node results between frames (see gpu_engine)."""
        super().__init__(parent)
        self._gpu = None  # GpuRenderer, created on this thread by the first frame
        self._cache_budget_bytes = cache_budget_bytes
        self._lock = threading.Lock()
        self._work_available = threading.Condition(self._lock)
        self._pending_spec: RenderSpec | None = None
        self._pending_seq: int = 0
        self._has_pending: bool = False
        self._stopping: bool = False

    def submit(self, spec: RenderSpec, seq: int):
        """Queue a render request, replacing any request queued but not started."""
        with self._work_available:
            self._pending_spec = spec
            self._pending_seq = seq
            self._has_pending = True
            self._work_available.notify()

    def stop(self):
        """Signal the run loop to exit. Idempotent."""
        with self._work_available:
            self._stopping = True
            self._work_available.notify()

    def run(self):
        try:
            while True:
                with self._work_available:
                    while not self._has_pending and not self._stopping:
                        self._work_available.wait()
                    if self._stopping:
                        return
                    spec = self._pending_spec
                    seq = self._pending_seq
                    self._pending_spec = None
                    self._has_pending = False

                try:
                    self.render_done.emit(self._renderer().render(spec), seq)
                except Exception as e:
                    self.render_failed.emit(f"{e}\n{traceback.format_exc()}", seq)
        finally:
            if self._gpu is not None:
                self._gpu.release()
                self._gpu = None

    def _renderer(self):
        """This thread's GPU renderer (created on the first frame, on this thread)."""
        if self._gpu is None:
            from slip.core.gpu_engine import GpuRenderer

            self._gpu = GpuRenderer(self._cache_budget_bytes)
            self.renderer_named.emit(self._gpu.renderer_name)
            if self._gpu.gpu_preference_newly_set:
                self.gpu_notice.emit("Restart SLIP to route rendering to the discrete GPU")
        return self._gpu
