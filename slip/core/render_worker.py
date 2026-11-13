"""
SLIP Background Render Worker: Asynchronous Headless Compositor.
Decoupled from GUI viewports, rendering multi-layer compositions in a background thread.
"""

import traceback

from PySide6.QtCore import QRunnable, QObject, Signal
from PySide6.QtGui import QColor, QImage
from slip.core.renderer import SlipRenderer
from slip.layers.base_layer import BaseLayer


class RenderWorkerSignals(QObject):
    """Signals for background rendering task."""
    finished = Signal(object, int)  # (QImage, request_id)
    error = Signal(str, int)


class AsyncRenderTask(QRunnable):
    """Worker task executing SlipRenderer.render on QThreadPool."""

    def __init__(
        self,
        signals: RenderWorkerSignals,
        layers: list[BaseLayer],
        width: int,
        height: int,
        bg_color: QColor | None = None,
        request_id: int = 0
    ):
        super().__init__()
        self.signals = signals
        # Snapshot references to root layers
        self.layers = list(layers) if layers else []
        self.width = width
        self.height = height
        self.bg_color = bg_color
        self.request_id = request_id

    def run(self):
        try:
            if self.width <= 0 or self.height <= 0:
                return

            comp = SlipRenderer.render(
                self.layers,
                self.width,
                self.height,
                bg_color=self.bg_color,
                include_background=False
            )
            self.signals.finished.emit(comp, self.request_id)
        except Exception as e:
            try:
                self.signals.error.emit(f"{e}\n{traceback.format_exc()}", self.request_id)
            except RuntimeError:
                pass
