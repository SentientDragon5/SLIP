"""
SLIP Normal Map Layer: Heightmap to Tangent-Space Normal Map Filter.
Converts an input grayscale heightmap/bumpmap into a tangent-space RGB normal map
using high-performance vectorized Sobel spatial gradient filters.
"""

import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QWidget, QVBoxLayout
from slip.layers.base_layer import BaseLayer
from slip.ui.inspector_widgets import (
    inspector_header, inspector_spin_row, inspector_checkbox_row
)


class NormalMapLayer(BaseLayer):
    """Filter layer converting heightmap luminance into a tangent-space normal map."""

    LAYER_TYPE = "Normal Map"
    SHADER_FILE = "normal_map.frag"
    ICON_NAME = "layer_normal_map"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 3v9l6 3"/><circle cx="12" cy="12" r="2" fill="{color}"/></svg>'
    CLI_FLAG = "--add_normal_map"
    MENU_PARENT = ("&Filter",)
    MENU_LABEL = "&Normal Map from Height"
    MENU_SHORTCUT = None
    LAYER_PROPERTIES = ("strength", "invert_x", "invert_y")

    def __init__(
        self,
        name: str = "Normal Map",
        strength: float = 2.0,
        invert_x: bool = False,
        invert_y: bool = False
    ):
        super().__init__(name=name)
        self.strength = float(strength)     # 0.0 to 10.0 (bump/height intensity)
        self.invert_x = bool(invert_x)      # Flip X (Red channel)
        self.invert_y = bool(invert_y)      # Flip Y (Green channel, DirectX vs OpenGL standard)

    @classmethod
    def create_layer(cls, parent_widget=None):
        return cls(name="Normal Map")

    def create_inspector_widget(self, parent=None) -> QWidget:
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(inspector_header("Height to Normal Map"))

        def set_strength(v):
            self.strength = max(0.0, v)
            self.changed.emit()

        layout.addWidget(
            inspector_spin_row(
                "Strength", 0.0, 10.0, 0.1, 2.0, "",
                lambda: self.strength, set_strength, 2, with_slider=True
            )
        )

        def set_inv_x(v):
            self.invert_x = bool(v)
            self.changed.emit()

        layout.addWidget(
            inspector_checkbox_row(
                "Invert X", "Flip Red (X-)", lambda: self.invert_x, set_inv_x, False
            )
        )

        def set_inv_y(v):
            self.invert_y = bool(v)
            self.changed.emit()

        layout.addWidget(
            inspector_checkbox_row(
                "Invert Y", "Flip Green (DirectX)", lambda: self.invert_y, set_inv_y, False
            )
        )

        return widget

    def apply(self, img: QImage) -> QImage:
        """Convert input buffer heightmap into a tangent-space normal map."""
        if not self.visible or self.opacity <= 0.0:
            return img

        w, h = img.width(), img.height()
        if w <= 1 or h <= 1:
            return img

        ptr = img.bits()
        # In Format_ARGB32_Premultiplied (little endian), channel order is BGRA
        arr = np.frombuffer(ptr, dtype=np.uint8).reshape((h, w, 4))

        # Extract luminance as normalized float heightmap [0.0, 1.0]
        # Using standard perceptual luminance weights: B=0.114, G=0.587, R=0.299
        b = arr[:, :, 0].astype(np.float32)
        g = arr[:, :, 1].astype(np.float32)
        r = arr[:, :, 2].astype(np.float32)
        height = (0.114 * b + 0.587 * g + 0.299 * r) * (1.0 / 255.0)

        # Pad heightmap by 1 pixel at edges with border clamping
        hp = np.pad(height, 1, mode="edge")

        # Vectorized 3x3 Sobel spatial gradient filters
        # dx kernel: [[-1, 0, 1], [-2, 0, 2], [-1, 0, 1]] / 8.0
        # dy kernel: [[-1, -2, -1], [0, 0, 0], [1, 2, 1]] / 8.0
        # In image coordinates, row index increases downward (positive Y).
        gx = (
            (hp[:-2, 2:] + 2.0 * hp[1:-1, 2:] + hp[2:, 2:])
            - (hp[:-2, :-2] + 2.0 * hp[1:-1, :-2] + hp[2:, :-2])
        ) * (1.0 / 8.0)

        gy = (
            (hp[2:, :-2] + 2.0 * hp[2:, 1:-1] + hp[2:, 2:])
            - (hp[:-2, :-2] + 2.0 * hp[:-2, 1:-1] + hp[:-2, 2:])
        ) * (1.0 / 8.0)

        # Scale spatial gradients by user strength
        factor = float(self.strength)
        nx = -gx * factor
        # Default OpenGL convention: Y+ points upward, so invert downward image gradient
        ny = gy * factor if not self.invert_y else -gy * factor
        if self.invert_x:
            nx = -nx

        nz = np.ones_like(gx, dtype=np.float32)

        # Vector normalization: N = [nx, ny, nz] / length
        inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
        nx *= inv_len
        ny *= inv_len
        nz *= inv_len

        # Map tangent-space normal vector [-1.0, 1.0] to uint8 RGB [0, 255]
        # nx -> Red, ny -> Green, nz -> Blue
        norm_r = np.clip((nx * 0.5 + 0.5) * 255.0 + 0.5, 0, 255).astype(np.uint8)
        norm_g = np.clip((ny * 0.5 + 0.5) * 255.0 + 0.5, 0, 255).astype(np.uint8)
        norm_b = np.clip((nz * 0.5 + 0.5) * 255.0 + 0.5, 0, 255).astype(np.uint8)

        op = float(self.opacity)
        if op >= 0.999:
            arr[:, :, 0] = norm_b  # BGRA -> Blue
            arr[:, :, 1] = norm_g  # BGRA -> Green
            arr[:, :, 2] = norm_r  # BGRA -> Red
        else:
            arr[:, :, 0] = np.clip(b * (1.0 - op) + norm_b * op + 0.5, 0, 255).astype(np.uint8)
            arr[:, :, 1] = np.clip(g * (1.0 - op) + norm_g * op + 0.5, 0, 255).astype(np.uint8)
            arr[:, :, 2] = np.clip(r * (1.0 - op) + norm_r * op + 0.5, 0, 255).astype(np.uint8)

        return img

    def apply_float(self, arr):
        """Float mirror of apply(): Sobel gradient on Rec.601 luma, normalized, mapped to [0,1]."""
        h, w = arr.shape[0], arr.shape[1]
        if w <= 1 or h <= 1:
            return

        rgb = arr[:, :, :3]
        height = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]

        # Pad heightmap by 1 pixel at edges with border clamping
        hp = np.pad(height, 1, mode="edge")

        # Vectorized 3x3 Sobel spatial gradient filters (same kernels as apply())
        gx = (
            (hp[:-2, 2:] + 2.0 * hp[1:-1, 2:] + hp[2:, 2:])
            - (hp[:-2, :-2] + 2.0 * hp[1:-1, :-2] + hp[2:, :-2])
        ) * (1.0 / 8.0)

        gy = (
            (hp[2:, :-2] + 2.0 * hp[2:, 1:-1] + hp[2:, 2:])
            - (hp[:-2, :-2] + 2.0 * hp[:-2, 1:-1] + hp[:-2, 2:])
        ) * (1.0 / 8.0)

        factor = float(self.strength)
        nx = -gx * factor
        ny = gy * factor if not self.invert_y else -gy * factor
        if self.invert_x:
            nx = -nx

        nz = np.ones_like(gx, dtype=np.float32)
        inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
        nx *= inv_len
        ny *= inv_len
        nz *= inv_len

        # Map tangent-space normal vector [-1, 1] to [0, 1]: nx -> R, ny -> G, nz -> B
        norm_r = np.clip(nx * 0.5 + 0.5, 0.0, 1.0)
        norm_g = np.clip(ny * 0.5 + 0.5, 0.0, 1.0)
        norm_b = np.clip(nz * 0.5 + 0.5, 0.0, 1.0)

        op = float(self.opacity)
        if op >= 0.999:
            arr[:, :, 0] = norm_r
            arr[:, :, 1] = norm_g
            arr[:, :, 2] = norm_b
        else:
            arr[:, :, 0] = rgb[:, :, 0] * (1.0 - op) + norm_r * op
            arr[:, :, 1] = rgb[:, :, 1] * (1.0 - op) + norm_g * op
            arr[:, :, 2] = rgb[:, :, 2] * (1.0 - op) + norm_b * op

    def __repr__(self) -> str:
        return f"<NormalMapLayer '{self.name}' strength={self.strength:.2f} inv_x={self.invert_x} inv_y={self.invert_y}>"

