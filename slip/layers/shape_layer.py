"""
SLIP Shape Layer: an ellipse, regular polygon or star.
"""

import numpy as np

from slip.layers.filled_shape_layer import FilledShapeLayer
from slip.layers.properties import Prop

SHAPES = ("Ellipse", "Polygon", "Star")


class ShapeLayer(FilledShapeLayer):
    """An ellipse filling the frame, or a regular polygon or star centered in it
    (outer radius half the frame's short side, first corner pointing up)."""

    LAYER_TYPE = "Shape"
    ICON_NAME = "layer_shape"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round"><polygon points="12 2 15 9 22 9.5 16.5 14 18.5 21 12 17 5.5 21 7.5 14 2 9.5 9 9"/></svg>'
    CLI_FLAG = "--add_shape"
    MENU_PARENT = ("&Layer",)
    MENU_LABEL = "&Shape Layer"
    MENU_SHORTCUT = None
    GENERATOR_SHADER = "shape.frag"
    PROPERTIES = (
        Prop("shape", "choice", "Ellipse", "Ellipse fills the frame; Polygon and Star sit centered in it.",
             choices=SHAPES),
        Prop("sides", "int", 5, "Corners of the polygon, or points of the star.", min=3, max=64, step=1),
        Prop("inner_radius", "float", 0.5, "Star only: radius of the inner corners as a fraction of the outer radius.",
             min=0.0, max=1.0),
    )

    def __init__(self, name: str = "Shape"):
        super().__init__(name=name)
        self.shape = "Ellipse"
        self.sides = 5
        self.inner_radius = 0.5

    def shape_distance(self, local_x, local_y, frame_w, frame_h):
        """Mirrors shape_distance in shaders/shape.frag."""
        half_w, half_h = frame_w / 2.0, frame_h / 2.0
        px, py = local_x - half_w, local_y - half_h
        if self.shape == "Ellipse":
            # Inigo Quilez's ellipse approximation: exact for circles, close near the edge otherwise.
            k0 = np.hypot(px / half_w, py / half_h)
            k1 = np.hypot(px / half_w**2, py / half_h**2)
            return np.where(k1 > 1e-9, k0 * (k0 - 1.0) / np.maximum(k1, 1e-9), -min(half_w, half_h))
        if self.shape not in ("Polygon", "Star"):
            raise ValueError(f"shape must be one of {', '.join(SHAPES)}, got {self.shape!r}")
        outer = min(half_w, half_h)
        half_sector = np.pi / self.sides
        # A polygon is a star whose inner corners sit on its edge midpoints.
        inner = outer * (np.cos(half_sector) if self.shape == "Polygon" else self.inner_radius)
        # Fold into half of one sector: the outer corner on the x axis, the inner one at half_sector.
        angle = np.arctan2(px, -py)  # 0 points up
        folded = np.mod(angle + half_sector, 2.0 * half_sector) - half_sector
        radius = np.hypot(px, py)
        qx, qy = radius * np.cos(folded), radius * np.abs(np.sin(folded))
        edge_x, edge_y = inner * np.cos(half_sector) - outer, inner * np.sin(half_sector)
        to_x, to_y = qx - outer, qy
        along = np.clip((to_x * edge_x + to_y * edge_y) / (edge_x**2 + edge_y**2), 0.0, 1.0)
        distance = np.hypot(to_x - edge_x * along, to_y - edge_y * along)
        inside = edge_x * to_y - edge_y * to_x > 0.0
        return np.where(inside, -distance, distance)
