"""
SLIP Render Thread: Persistent Background Compositor.

Owns all composite rendering for the session. The GUI thread submits immutable
RenderSpecs; results arrive via signals queued back to the GUI thread. Pending
requests are coalesced (an older queued request is replaced) but the newest
submission is never dropped, so the preview always converges to the latest
document state. This thread is also where the GPU context will live in Phase 2.
"""

import threading
import traceback

from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QImage

from slip.core.renderer import SlipRenderer
from slip.core.render_spec import RenderSpec


class RenderThread(QThread):
    """Persistent compositor thread: submit(spec, seq) in, render_done/failed out.

    Lifetime: create, start(), submit(), then stop() before destruction.
    Exceptions inside a render are reported via render_failed; the thread keeps
    running so later requests still render.

    GPU rendering (Phase 2 pilot): when use_gpu is enabled, frames try the
    GPU engine first. A frame containing layers without shader ports falls
    back to CPU silently for that frame; any other GPU failure permanently
    disables the GPU path for the session (fail fast, never silent).
    """

    render_done = Signal(object, int)   # (QImage, seq)
    render_failed = Signal(str, int)    # (message, seq)
    gpu_fallback = Signal(str)          # user-visible notice when GPU is disabled
    gpu_notice = Signal(str)            # informational GPU status (e.g. activation)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.use_gpu = False
        self._gpu_state = None  # GpuRenderer | False (disabled) | None (not created yet)
        self._lock = threading.Lock()
        self._work_available = threading.Condition(self._lock)
        self._pending_spec: RenderSpec | None = None
        self._pending_seq: int = 0
        self._has_pending: bool = False
        self._stopping: bool = False

    def set_use_gpu(self, enabled: bool):
        """Toggle the GPU path; re-enabling after a failure allows a fresh attempt."""
        self.use_gpu = bool(enabled)
        if self.use_gpu and self._gpu_state is False:
            self._gpu_state = None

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
                    comp = self._render_frame(spec)
                    self.render_done.emit(comp, seq)
                except Exception as e:
                    self.render_failed.emit(f"{e}\n{traceback.format_exc()}", seq)
        finally:
            gpu = self._gpu_state
            self._gpu_state = False
            if gpu is not None and hasattr(gpu, "release"):
                gpu.release()

    def _render_frame(self, spec: RenderSpec) -> QImage:
        """Render with the GPU when enabled (with fallback), otherwise on CPU."""
        if self.use_gpu:
            gpu = self._ensure_gpu_renderer()
            if gpu is not None:
                try:
                    from slip.core.gpu_engine import UnsupportedLayerError

                    return gpu.render(spec)
                except UnsupportedLayerError:
                    pass  # per-frame fallback: layer not ported to shaders yet
                except Exception as e:
                    first_line = str(e).splitlines()[0]
                    self._disable_gpu(f"GPU render failed: {first_line} — CPU fallback active")
        return SlipRenderer.render(spec)

    def _ensure_gpu_renderer(self):
        """Create the GPU renderer lazily on this thread; None means use CPU."""
        if self._gpu_state is False:
            return None
        if self._gpu_state is None:
            try:
                from slip.core.gpu_engine import GpuRenderer

                self._gpu_state = GpuRenderer()
            except ImportError as e:
                self._disable_gpu(f"GPU renderer unavailable: {e} — install requirements.txt")
                return None
            except Exception as e:
                self._disable_gpu(f"GPU renderer unavailable: {e}")
                return None
            self.gpu_notice.emit(self._gpu_activation_notice(self._gpu_state))
        return self._gpu_state

    @staticmethod
    def _gpu_activation_notice(gpu) -> str:
        """One-time status notice naming the adapter the GL context bound to."""
        message = f"GPU renderer active: {gpu.renderer_name}"
        if gpu.gpu_preference_newly_set:
            message += " — restart SLIP to route rendering to the discrete GPU"
        return message

    def _disable_gpu(self, message: str):
        """Permanently disable the GPU path for the session and notify the GUI."""
        gpu = self._gpu_state
        self._gpu_state = False
        if gpu is not None and hasattr(gpu, "release"):
            gpu.release()
        self.gpu_fallback.emit(message)
