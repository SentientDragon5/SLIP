"""
SLIP Image Loader: Background Asynchronous Texture & Image Loading.
Loads image files asynchronously on background threads to keep the UI smooth and responsive,
with progress notifications, cache management, and thread safety.
"""

import os
from PySide6.QtCore import QObject, Signal, QRunnable, QThreadPool, Slot
from PySide6.QtGui import QImage


class _ImageLoadWorkerSignals(QObject):
    finished = Signal(str, QImage)
    failed = Signal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)


class _ImageLoadWorker(QRunnable):
    """Worker task executed on background thread pool to load QImage from disk."""

    def __init__(self, file_path: str, signals: _ImageLoadWorkerSignals):
        super().__init__()
        self.file_path = file_path
        self.signals = signals

    def run(self):
        try:
            if not os.path.isfile(self.file_path):
                self.signals.failed.emit(self.file_path, "File not found")
                return

            img = QImage(self.file_path)
            if img.isNull():
                self.signals.failed.emit(self.file_path, "Failed to decode image data")
                return

            self.signals.finished.emit(self.file_path, img)
        except Exception as e:
            try:
                self.signals.failed.emit(self.file_path, str(e))
            except RuntimeError:
                pass


class ImageLoader(QObject):
    """Thread-safe background image loader singleton with progress reporting and caching."""

    _instance = None

    loading_started = Signal(str)
    loading_finished = Signal(str, QImage)
    loading_failed = Signal(str, str)
    active_jobs_changed = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.thread_pool = QThreadPool.globalInstance()
        self._cache: dict[str, tuple[float, QImage]] = {}  # path -> (mtime, image)
        self._active_jobs: set[str] = set()
        self._active_workers: dict[str, tuple[_ImageLoadWorker, _ImageLoadWorkerSignals]] = {}

    @classmethod
    def instance(cls) -> "ImageLoader":
        if cls._instance is None:
            cls._instance = ImageLoader()
        return cls._instance

    def get_cached(self, file_path: str) -> QImage | None:
        """Return cached QImage if file has not been modified since last load."""
        norm_path = os.path.abspath(file_path)
        if norm_path in self._cache and os.path.isfile(norm_path):
            cached_mtime, img = self._cache[norm_path]
            try:
                if os.path.getmtime(norm_path) == cached_mtime:
                    return img
            except OSError:
                pass
        return None

    def load_async(self, file_path: str, on_finished=None):
        """Request background asynchronous loading of an image."""
        if not file_path:
            return

        norm_path = os.path.abspath(file_path)

        # Check cache
        cached = self.get_cached(norm_path)
        if cached is not None and not cached.isNull():
            if on_finished:
                on_finished(cached)
            return

        if norm_path in self._active_jobs:
            # Already queued or loading
            return

        self._active_jobs.add(norm_path)
        self.loading_started.emit(norm_path)
        self.active_jobs_changed.emit(len(self._active_jobs))

        signals = _ImageLoadWorkerSignals(self)

        @Slot(str, QImage)
        def _on_success(path, img):
            self._active_workers.pop(path, None)
            try:
                mtime = os.path.getmtime(path)
            except OSError:
                mtime = 0
            self._cache[path] = (mtime, img)
            self._active_jobs.discard(path)
            self.loading_finished.emit(path, img)
            self.active_jobs_changed.emit(len(self._active_jobs))
            if on_finished:
                on_finished(img)
            signals.deleteLater()

        @Slot(str, str)
        def _on_err(path, err):
            self._active_workers.pop(path, None)
            self._active_jobs.discard(path)
            self.loading_failed.emit(path, err)
            self.active_jobs_changed.emit(len(self._active_jobs))
            signals.deleteLater()

        signals.finished.connect(_on_success)
        signals.failed.connect(_on_err)

        worker = _ImageLoadWorker(norm_path, signals)
        self._active_workers[norm_path] = (worker, signals)
        self.thread_pool.start(worker)
