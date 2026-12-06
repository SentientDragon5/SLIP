"""Tests for the shared image math helpers."""

import numpy as np
from PySide6.QtGui import QImage

from slip.layers.image_math import bgra_view, rec601_luma


def test_bgra_view_aliases_the_premultiplied_bgra_buffer():
    img = QImage(2, 1, QImage.Format_ARGB32_Premultiplied)
    arr = bgra_view(img)
    assert arr.shape == (1, 2, 4)
    arr[0, 0] = [10, 20, 30, 40]
    stored = np.frombuffer(img.constBits(), dtype=np.uint8).reshape(1, 2, 4)
    assert stored[0, 0].tolist() == [10, 20, 30, 40]


def test_rec601_luma_preserves_shape_and_scale():
    rgb = np.array([[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]], dtype=np.float32)
    lum = rec601_luma(rgb)
    assert lum.shape == (1, 2)
    np.testing.assert_allclose(lum, [[0.299, 0.587]], atol=1e-6)
    np.testing.assert_allclose(rec601_luma(rgb * 255.0), lum * 255.0, atol=1e-4)
