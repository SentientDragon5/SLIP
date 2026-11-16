"""
SLIP Renderer: Headless Compositing Pipeline.
Decoupled from GUI viewports, capable of running headlessly in tests, CLI, and real-time canvas viewports.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter, QColor, QPixmap, QBrush
from slip.core.render_spec import RenderSpec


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
        """Composite a RenderSpec snapshot from bottom to top.

        Args:
            spec: Immutable snapshot of the layer hierarchy (built on the GUI thread).
            target: Optional preallocated QImage buffer for zero-allocation rendering.
            include_background: Whether to paint the checkerboard/solid bg directly into buffer.
        """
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

        # Composite bottom-to-top (index 0 in layers is visually on top)
        # Always-on-top layers (such as GuidesLayer) render after normal layers so they are never occluded
        normal_layers = [v for v in views if not getattr(v, "always_on_top", False)]
        top_layers = [v for v in views if getattr(v, "always_on_top", False)]

        for layer in reversed(normal_layers):
            cls.render_layer(layer, target)

        for layer in reversed(top_layers):
            cls.render_layer(layer, target)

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
                if hasattr(active_crop, 'apply_crop'):
                    target = active_crop.apply_crop(target)

        return target
