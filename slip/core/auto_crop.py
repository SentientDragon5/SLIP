"""SLIP Auto Crop: content-aware crop recommendation.

Finds the tightest window that keeps a chosen fraction of the image's visual
energy (gradient magnitude plus non-transparent coverage). Transparent borders
and flat margins are trimmed first. Used by the Crop inspector's "Recommend"
action; the algorithm is pure NumPy so it is cheap on large documents.
"""

from dataclasses import dataclass

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage


@dataclass(frozen=True)
class CropRecommendation:
    """Recommended window in top-left source pixel coordinates."""

    left: int
    top: int
    width: int
    height: int


def _tightest_window(profile: np.ndarray, coverage: float) -> tuple[int, int]:
    """Return [start, end) of the shortest run holding `coverage` of the energy."""
    length = profile.size
    cumulative = np.concatenate(([0.0], np.cumsum(profile)))
    total = float(cumulative[-1])
    if total <= 1e-9:
        return 0, length
    target = total * coverage
    best_start, best_end = 0, length
    end = 0
    for start in range(length):
        if end < start:
            end = start
        while end < length and cumulative[end + 1] - cumulative[start] < target:
            end += 1
        if end >= length:
            break
        if end - start < best_end - best_start:
            best_start, best_end = start, end + 1
    return best_start, best_end


def recommend_crop(
    image: QImage,
    coverage: float = 0.92,
    min_size: int = 16,
    aspect: float | None = None,
    max_width: int = 384,
) -> CropRecommendation:
    """Recommend a crop window for `image`.

    coverage: fraction of total visual energy the window must retain (0..1).
    aspect: optional output width/height ratio; the window is expanded about its
    centre to match it, clamped to the source bounds.
    """
    if image is None or image.isNull() or image.width() <= 0 or image.height() <= 0:
        return CropRecommendation(0, 0, 1, 1)

    src_w, src_h = image.width(), image.height()
    scale = min(1.0, float(max_width) / max(1, src_w))
    sw = max(2, int(round(src_w * scale)))
    sh = max(2, int(round(src_h * scale)))
    small = image.scaled(sw, sh, Qt.KeepAspectRatio, Qt.FastTransformation)
    arr = np.frombuffer(small.constBits(), dtype=np.uint8).reshape(sh, sw, 4)

    lum = (
        0.299 * arr[:, :, 2].astype(np.float32)
        + 0.587 * arr[:, :, 1].astype(np.float32)
        + 0.114 * arr[:, :, 0].astype(np.float32)
    ) / 255.0
    alpha = arr[:, :, 3].astype(np.float32) / 255.0
    gy, gx = np.gradient(lum)
    saliency = np.hypot(gx, gy) * alpha + alpha * 0.05

    x0, x1 = _tightest_window(saliency.sum(axis=0), coverage)
    y0, y1 = _tightest_window(saliency.sum(axis=1), coverage)

    # Scale the small-image window back to source coordinates with a 1% margin.
    margin_x = max(1, int(round(sw * 0.01)))
    margin_y = max(1, int(round(sh * 0.01)))
    left = max(0, x0 - margin_x)
    right = min(sw, x1 + margin_x)
    top = max(0, y0 - margin_y)
    bottom = min(sh, y1 + margin_y)

    left_s = int(round(left * src_w / sw))
    right_s = int(round(right * src_w / sw))
    top_s = int(round(top * src_h / sh))
    bottom_s = int(round(bottom * src_h / sh))

    left_s = max(0, min(left_s, src_w - 1))
    right_s = max(left_s + 1, min(right_s, src_w))
    top_s = max(0, min(top_s, src_h - 1))
    bottom_s = max(top_s + 1, min(bottom_s, src_h))

    width = right_s - left_s
    height = bottom_s - top_s
    min_size = max(1, min(min_size, min(src_w, src_h)))

    if aspect is not None and aspect > 0:
        if width / height < aspect:
            new_w = min(src_w, max(width, int(round(height * aspect))))
            new_h = max(min_size, int(round(new_w / aspect)))
            if new_h > src_h:
                new_h = src_h
                new_w = max(min_size, int(round(new_h * aspect)))
            width, height = new_w, new_h
        else:
            new_h = min(src_h, max(height, int(round(width / aspect))))
            new_w = max(min_size, int(round(new_h * aspect)))
            if new_w > src_w:
                new_w = src_w
                new_h = max(min_size, int(round(new_w / aspect)))
            width, height = new_w, new_h
        # Re-centre on the original window, clamped to bounds.
        cx = left_s + (right_s - left_s) / 2.0
        cy = top_s + (bottom_s - top_s) / 2.0
        left_s = int(round(min(max(0, cx - width / 2.0), src_w - width)))
        top_s = int(round(min(max(0, cy - height / 2.0), src_h - height)))

    width = max(min_size, min(width, src_w - left_s))
    height = max(min_size, min(height, src_h - top_s))
    left_s = min(left_s, src_w - width)
    top_s = min(top_s, src_h - height)
    return CropRecommendation(left_s, top_s, width, height)
