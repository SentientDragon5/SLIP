"""Shared test helpers for building and inspecting test images."""

import os
import re
from pathlib import Path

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


# --- Rendering and golden images ------------------------------------------------

GOLDEN_DIR = Path(__file__).parent / "golden"
UPDATE_GOLDENS_ENV = "SLIP_UPDATE_GOLDENS"  # "1": rewrite the goldens a run compares with; review the diff
_golden_calls: dict[str, int] = {}


def render(spec, include_background: bool = False, apply_output_crop: bool = False) -> QImage:
    """The display image of a spec, from the GUI thread's GPU renderer."""
    from slip.core.gpu_engine import gui_thread_renderer

    return gui_thread_renderer().render(spec, include_background, apply_output_crop)


def render_final(spec, include_background: bool = True, apply_output_crop: bool = True) -> QImage:
    """A spec as exported, in its declared format, from the GUI thread's GPU renderer."""
    from slip.core.gpu_engine import gui_thread_renderer

    return gui_thread_renderer().render_final(spec, include_background, apply_output_crop)


def adjusted(layer, image: QImage) -> np.ndarray:
    """Premultiplied BGRA pixels of `layer` applied over `image`, rendered on the GPU."""
    from slip.core.render_spec import RenderSpec
    from slip.layers.import_layer import ImportLayer

    spec = RenderSpec.from_layers([layer, ImportLayer(image=image)], image.width(), image.height())
    return image_array(render(spec))


def rendered(layer, width: int, height: int) -> np.ndarray:
    """Premultiplied RGBA floats (0..1) of `layer` alone on a width x height canvas."""
    from slip.core.render_spec import RenderSpec

    bgra = image_array(render(RenderSpec.from_layers([layer], width, height))).astype(np.float64) / 255.0
    return bgra[..., (2, 1, 0, 3)]


def _golden_path() -> Path:
    """tests/golden/<test file>/<test name>[_<n>].png: numbered by call within one test."""
    test_id = os.environ["PYTEST_CURRENT_TEST"].rsplit(" ", 1)[0]
    file_part, test_part = test_id.split("::", 1)
    name = re.sub(r"[^A-Za-z0-9_.-]+", "_", test_part).strip("_")
    calls = _golden_calls.get(test_id, 0)
    _golden_calls[test_id] = calls + 1
    if calls:
        name = f"{name}_{calls}"
    return GOLDEN_DIR / Path(file_part).stem / f"{name}.png"


def assert_matches_golden(image: QImage, tolerance: int = 2, msg: str = ""):
    """Compare a rendered image with its golden PNG, premultiplied, channel by channel.
    With SLIP_UPDATE_GOLDENS=1 the golden is rewritten instead."""
    path = _golden_path()
    if os.environ.get(UPDATE_GOLDENS_ENV) == "1":
        path.parent.mkdir(parents=True, exist_ok=True)
        assert image.convertToFormat(QImage.Format_ARGB32).save(str(path)), f"could not write {path}"
        return
    assert path.is_file(), f"No golden image {path}: run with {UPDATE_GOLDENS_ENV}=1, then review it"
    expected = image_array(QImage(str(path)).convertToFormat(QImage.Format_ARGB32_Premultiplied)).astype(int)
    actual = image_array(image.convertToFormat(QImage.Format_ARGB32_Premultiplied)).astype(int)
    assert actual.shape == expected.shape, f"{msg} size {actual.shape[1::-1]}, golden {expected.shape[1::-1]}"
    diff = np.abs(actual - expected).max()
    assert diff <= tolerance, f"{msg} max channel diff {diff} from {path.name}"
