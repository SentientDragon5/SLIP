"""
SLIP Renderer: Headless Compositing Pipeline.
Decoupled from GUI viewports, capable of running headlessly in tests, CLI, and real-time canvas viewports.

Precision model: the compositing working space is always 8-bit sRGB premultiplied
(Format_ARGB32_Premultiplied) — identical to the historical behavior — so painting,
blending, and GPU parity are unchanged. When the output's declared format has bit
depth > 8, consecutive full-frame adjustment layers run through a float32 straight
RGBA stage (no quantization between adjustments); raster layers flush the stage
back to the 8-bit surface. `render()` returns the 8-bit display buffer;
`render_final()` converts the working result into the output's declared storage
format (channel layout, bit depth, color-space encoding) for export.
"""

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter, QColor, QPixmap, QBrush
from slip.core.render_spec import RenderSpec
from slip.layers.base_layer import BaseLayer
from slip.core.texture_format import (
    TextureFormat,
    final_qimage_format,
    export_file_format,
    srgb_to_linear,
)
from slip.layers.image_math import bgra_view, rec601_luma


def iter_composite_layers(views):
    """Yield renderable layers in compositing order: normal stack then always-on-top.

    Single source of truth for layer ordering and visibility/opacity gating,
    shared by the CPU renderer and the GPU engine.
    """
    normal_views = [v for v in views if not getattr(v, "always_on_top", False)]
    top_views = [v for v in views if getattr(v, "always_on_top", False)]
    for view in list(reversed(normal_views)) + list(reversed(top_views)):
        if getattr(view, "visible", True) and getattr(view, "opacity", 1.0) > 0.0:
            yield view


class SlipRenderer:
    """Headless rendering engine compositing a Layer hierarchy into an image buffer."""

    _CHECKER_CACHE: dict[int, QBrush] = {}

    @classmethod
    def create_checker_brush(cls, tile_size: int = 8) -> QBrush:
        """Create and cache Aseprite-style checkerboard sized proportionally."""
        if tile_size in cls._CHECKER_CACHE:
            return cls._CHECKER_CACHE[tile_size]
        tile = QPixmap(tile_size * 2, tile_size * 2)
        p = QPainter(tile)
        c1, c2 = QColor("#2A2D36"), QColor("#1E2028")
        p.fillRect(0, 0, tile_size, tile_size, c1)
        p.fillRect(tile_size, tile_size, tile_size, tile_size, c1)
        p.fillRect(tile_size, 0, tile_size, tile_size, c2)
        p.fillRect(0, tile_size, tile_size, tile_size, c2)
        p.end()
        brush = QBrush(tile)
        cls._CHECKER_CACHE[tile_size] = brush
        return brush

    @classmethod
    def get_bg_brush(cls, width: int, height: int, bg_color: QColor | None) -> QBrush:
        """Get the background brush (checkerboard or solid color)."""
        if bg_color is not None:
            return QBrush(bg_color)
        min_dim = min(width, height) if (width > 0 and height > 0) else 32
        tile_size = 4 if min_dim <= 32 else (8 if min_dim <= 256 else 16)
        return cls.create_checker_brush(tile_size)

    @classmethod
    def render_layer(cls, layer, target: QImage):
        """Recursively render a single materialized layer view into the target buffer."""
        if not getattr(layer, "visible", True) or getattr(layer, "opacity", 1.0) <= 0.0:
            return
        layer.render(target, render_child_fn=cls.render_layer)

    @classmethod
    def render(
        cls,
        spec: RenderSpec,
        target: QImage | None = None,
        include_background: bool = False,
        apply_output_crop: bool = False
    ) -> QImage:
        """Composite a RenderSpec snapshot into the 8-bit sRGB display buffer.

        Args:
            spec: Immutable snapshot of the layer hierarchy (built on the GUI thread).
            target: Optional preallocated QImage buffer for zero-allocation rendering.
            include_background: Whether to paint the checkerboard/solid bg directly into buffer.
        """
        state = cls._composite(spec, target, include_background, apply_output_crop)
        if isinstance(state, QImage):
            return state
        return cls._float_to_display(state)

    @classmethod
    def render_final(
        cls,
        spec: RenderSpec,
        include_background: bool = True,
        apply_output_crop: bool = True,
    ) -> QImage:
        """Composite and convert to the output's declared storage format (export path)."""
        state = cls._composite(spec, None, include_background, apply_output_crop)
        return cls._finalize(state, spec.format)

    # -------------------------------------------------------------------------
    # Composite core: works on either the 8-bit premult surface or the float stage
    # -------------------------------------------------------------------------

    @classmethod
    def _composite(
        cls,
        spec: RenderSpec,
        target: QImage | None,
        include_background: bool,
        apply_output_crop: bool,
    ) -> "QImage | np.ndarray":
        """Composite the snapshot. Returns the premult QImage (8-bit path) or a
        float32 straight RGBA array (precision path, when bit depth > 8 and
        adjustments ran without a subsequent raster layer)."""
        width, height = spec.width, spec.height
        if width <= 0 or height <= 0:
            return QImage()

        if target is None or target.width() != width or target.height() != height or target.format() != QImage.Format_ARGB32_Premultiplied:
            target = QImage(width, height, QImage.Format_ARGB32_Premultiplied)

        if include_background:
            p = QPainter(target)
            p.fillRect(0, 0, width, height, cls.get_bg_brush(width, height, spec.bg_color))
            p.end()
        else:
            target.fill(Qt.transparent)

        # Materialize renderable views from snapshots (render thread never
        # touches live layer objects).
        views = [snapshot.materialize() for snapshot in spec.layers]

        high_precision = spec.format.bit_depth > 8
        float_stage: np.ndarray | None = None

        def flush_stage():
            """Write the float stage back into the premult surface."""
            cls._flush_float_into_image(float_stage, target)

        def composite_run(layer_views):
            nonlocal float_stage
            for layer in iter_composite_layers(layer_views):
                # Full-frame adjustment layers run at float precision when the
                # output declares bit depth > 8; raster layers always paint.
                if high_precision and type(layer).render is BaseLayer.render:
                    if float_stage is None:
                        float_stage = cls._image_to_float(target)
                    layer.apply_float(float_stage)
                    continue
                if float_stage is not None:
                    flush_stage()
                    float_stage = None
                cls.render_layer(layer, target)

        # Composite bottom-to-top; always-on-top layers render last (never occluded).
        composite_run(views)

        # Apply output CropLayer if requested (e.g. during export)
        if apply_output_crop:
            crop_views = [
                v for v in views
                if getattr(v, 'LAYER_TYPE', None) == 'Crop'
                and getattr(v, 'visible', True)
                and getattr(v, 'opacity', 1.0) > 0.0
            ]
            if crop_views:
                active_crop = crop_views[0]
                rotated = abs(getattr(active_crop, "rotation", 0.0)) > 1e-4
                if rotated and float_stage is not None:
                    flush_stage()
                    float_stage = None
                if float_stage is not None:
                    float_stage = cls._crop_float(float_stage, active_crop)
                elif hasattr(active_crop, 'apply_crop'):
                    cropped = active_crop.apply_crop(target)
                    target = cropped if cropped is not target else target

            # A visible Horizon guide overrides the output rotation, levelling
            # the final composite just as Crop overrides the output bounds.
            horizons = [
                v for v in views
                if getattr(v, "LAYER_TYPE", None) == "Horizon"
                and getattr(v, "visible", True)
                and getattr(v, "opacity", 1.0) > 0.0
                and getattr(v, "apply_to_output", True)
                and abs(getattr(v, "angle", 0.0)) > 1e-4
            ]
            if horizons:
                if float_stage is not None:
                    flush_stage()
                    float_stage = None
                target = horizons[0].apply_horizon(target)

        if float_stage is not None:
            return float_stage
        return target

    # -------------------------------------------------------------------------
    # Precision stage conversions
    # -------------------------------------------------------------------------

    @staticmethod
    def _image_to_float(img: QImage) -> np.ndarray:
        """Premultiplied 8-bit BGRA QImage -> float32 straight RGBA array in [0,1]."""
        arr = bgra_view(img)
        alpha = arr[:, :, 3].astype(np.float32) / 255.0
        rgb_premul = arr[:, :, 2::-1].astype(np.float32) / 255.0  # BGRA -> RGB
        a3 = alpha[..., None]
        rgb = np.divide(rgb_premul, np.maximum(a3, 1e-6), out=np.zeros_like(rgb_premul), where=a3 > 0)
        rgba = np.concatenate([np.clip(rgb, 0.0, 1.0), a3], axis=-1).astype(np.float32)
        return rgba

    @staticmethod
    def _flush_float_into_image(rgba: np.ndarray, target: QImage):
        """Float32 straight RGBA array -> premultiplied 8-bit BGRA written into target."""
        h, w = rgba.shape[0], rgba.shape[1]
        if target.width() != w or target.height() != h:
            return
        alpha_u8 = np.clip(rgba[:, :, 3:4] * 255.0 + 0.5, 0, 255).astype(np.uint8)
        rgb_premul = np.clip(rgba[:, :, :3] * rgba[:, :, 3:4] * 255.0 + 0.5, 0, 255).astype(np.uint8)
        rgb_premul = np.minimum(rgb_premul, alpha_u8)  # preserve the premultiplied invariant
        arr = bgra_view(target)
        arr[:, :, 0] = rgb_premul[:, :, 2]  # B
        arr[:, :, 1] = rgb_premul[:, :, 1]  # G
        arr[:, :, 2] = rgb_premul[:, :, 0]  # R
        arr[:, :, 3] = alpha_u8[:, :, 0]

    @classmethod
    def _float_to_display(cls, rgba: np.ndarray) -> QImage:
        """Float32 straight RGBA -> fresh 8-bit sRGB premultiplied display buffer."""
        h, w = rgba.shape[0], rgba.shape[1]
        target = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
        cls._flush_float_into_image(rgba, target)
        return target

    @staticmethod
    def _crop_float(rgba: np.ndarray, crop_layer) -> np.ndarray:
        """Axis-aligned float equivalent of CropLayer.apply_crop (no rotation support)."""
        h, w = rgba.shape[0], rgba.shape[1]
        left, top, cw, ch = crop_layer.get_crop_rect(w, h)
        out_w = max(1, int(round(cw)))
        out_h = max(1, int(round(ch)))
        x0 = int(round(left))
        y0 = int(round(top))
        x1, y1 = x0 + out_w, y0 + out_h
        result = np.zeros((out_h, out_w, 4), dtype=np.float32)
        sx0, sy0 = max(0, x0), max(0, y0)
        sx1, sy1 = min(w, x1), min(h, y1)
        if sx1 > sx0 and sy1 > sy0:
            dx0, dy0 = sx0 - x0, sy0 - y0
            result[dy0:dy0 + (sy1 - sy0), dx0:dx0 + (sx1 - sx0)] = rgba[sy0:sy1, sx0:sx1]
        return result

    # -------------------------------------------------------------------------
    # Declared-format finalization (export storage boundary)
    # -------------------------------------------------------------------------

    @classmethod
    def _finalize(cls, state, fmt: TextureFormat) -> QImage:
        """Convert the working composite into the declared storage format."""
        if isinstance(state, QImage):
            if fmt == TextureFormat():
                return state  # default format: byte-identical to the historical export
            rgba = cls._image_to_float(state)
        else:
            rgba = state

        if rgba.size == 0:
            return QImage()

        # 1. Channel layout (layers override: grayscale stacks render R)
        if fmt.channels == "R":
            luma = rec601_luma(rgba[:, :, :3])[..., None]
            rgba = np.concatenate([luma, luma, luma, rgba[:, :, 3:4]], axis=-1)
        elif fmt.channels == "RG":
            zero = np.zeros_like(rgba[:, :, 2:3])
            rgba = np.concatenate([rgba[:, :, 0:2], zero, rgba[:, :, 3:4]], axis=-1)
        elif fmt.channels == "RGB":
            opaque = np.ones_like(rgba[:, :, 3:4])
            rgba = np.concatenate([rgba[:, :, :3], opaque], axis=-1)

        # 2. Color-space encoding at the storage boundary (working space is sRGB)
        if fmt.color_space == "Linear":
            linear_rgb = srgb_to_linear(np.clip(rgba[:, :, :3], 0.0, 1.0))
            rgba = np.concatenate([linear_rgb, rgba[:, :, 3:4]], axis=-1).astype(np.float32)

        # 3. Quantize into the canonical QImage container
        return cls._write_final_image(rgba, fmt)

    @staticmethod
    def _write_final_image(rgba: np.ndarray, fmt: TextureFormat) -> QImage:
        """Quantize straight RGBA floats into the declared format's QImage container."""
        h, w = rgba.shape[0], rgba.shape[1]
        qfmt = final_qimage_format(fmt)
        F = QImage.Format
        is_gray = qfmt in (F.Format_Grayscale8, F.Format_Grayscale16)

        if fmt.bit_depth == 32:
            img = QImage(w, h, qfmt)
            arr = np.frombuffer(img.bits(), dtype=np.float32).reshape((h, w, 4))
            arr[:] = np.clip(rgba, 0.0, 1.0)
            return img

        if fmt.bit_depth == 16:
            scale, dtype = 65535.0, np.uint16
        else:
            scale, dtype = 255.0, np.uint8

        img = QImage(w, h, qfmt)
        quant = np.clip(rgba * scale + 0.5, 0, scale).astype(dtype)

        if is_gray:
            flat = np.frombuffer(img.bits(), dtype=dtype).reshape((h, w))
            flat[:] = quant[:, :, 0]
            return img

        arr = np.frombuffer(img.bits(), dtype=dtype).reshape((h, w, 4))

        if fmt.bit_depth == 16:
            # Verified empirically: RGBA64/RGBX64 store R,G,B,A directly in
            # memory order (no little-endian reversal like the 32-bit ARGB
            # containers). The X slot of RGBX64 is ignored by Qt; write max.
            arr[:, :, 0] = quant[:, :, 0]  # R
            arr[:, :, 1] = quant[:, :, 1]  # G
            arr[:, :, 2] = quant[:, :, 2]  # B
            arr[:, :, 3] = quant[:, :, 3] if qfmt == F.Format_RGBA64 else scale
            return img

        # Verified empirically: little-endian ARGB32/RGB32 containers store BGRA.
        arr[:, :, 0] = quant[:, :, 2]  # B
        arr[:, :, 1] = quant[:, :, 1]  # G
        arr[:, :, 2] = quant[:, :, 0]  # R
        arr[:, :, 3] = quant[:, :, 3]  # A (255 for RGB32)
        return img
