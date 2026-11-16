"""Shared test helpers for building and inspecting test images."""

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

# Premultiplied BGRA tuples for opaque colors
RED = (25, 25, 232, 255)
BLUE = (232, 25, 25, 255)
GREEN = (25, 232, 25, 255)


def make_solid_image(width: int, height: int, bgra: tuple) -> QImage:
    """Create a premultiplied BGRA image filled with one opaque color."""
    img = QImage(width, height, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    arr = np.frombuffer(img.bits(), dtype=np.uint8).reshape(height, width, 4)
    arr[:] = bgra
    return img


def make_gradient_image(width: int, height: int) -> QImage:
    """Create an opaque RGB gradient image for adjustment-layer testing."""
    img = QImage(width, height, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    arr = np.frombuffer(img.bits(), dtype=np.uint8).reshape(height, width, 4)
    xs = np.arange(width, dtype=np.uint16)
    ys = np.arange(height, dtype=np.uint16)
    arr[:, :, 0] = (xs * 255 // max(1, width - 1)).astype(np.uint8)[None, :]  # B
    arr[:, :, 1] = (ys * 255 // max(1, height - 1)).astype(np.uint8)[:, None]  # G
    arr[:, :, 2] = ((xs[None, :] + ys[:, None]) % 256).astype(np.uint8)  # R
    arr[:, :, 3] = 255
    return img


def image_array(img: QImage) -> np.ndarray:
    """Copy the raw BGRA pixels of a QImage into a numpy array."""
    return np.frombuffer(img.bits(), dtype=np.uint8).reshape(
        img.height(), img.width(), 4
    ).copy()
