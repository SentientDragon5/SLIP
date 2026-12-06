"""
SLIP Rect Layer: a filled rectangle with beveled corners (flat cuts to rounded).
"""

import numpy as np

from slip.layers.filled_shape_layer import FilledShapeLayer
from slip.layers.properties import Prop

CORNERS = ("top_left", "top_right", "bottom_left", "bottom_right")  # reading order: the inspector grid
MAX_BEVEL_SEGMENTS = 64  # loop bound in shaders/rect.frag


class RectLayer(FilledShapeLayer):
    """A filled rectangle; its size defaults to the parent frame (the canvas)."""

    LAYER_TYPE = "Rect"
    ICON_NAME = "layer_rect"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round"><path d="M7 4h10l3 3v10l-3 3H7l-3-3V7z"/></svg>'
    CLI_FLAG = "--add_rect"
    MENU_PARENT = ("&Layer",)
    MENU_LABEL = "&Rect Layer"
    MENU_SHORTCUT = None
    GENERATOR_SHADER = "rect.frag"
    PROPERTIES = (
        *(Prop(f"bevel_{corner}", "float", 0.0,
               f"Size of the {corner.replace('_', '-')} corner bevel in pixels (clamped to half the short side).",
               min=0.0, max=10000.0, step=1.0, suffix=" px", label=corner.replace("_", " ").title(), group="Bevel")
          for corner in CORNERS),
        Prop("bevel_segments", "int", 1,
             "Straight segments across each beveled corner: 1 cuts it flat, more round it off.",
             min=1, max=MAX_BEVEL_SEGMENTS, step=1),
    )
    YAML_FIELDS = (
        Prop("bevel", "float", 0.0, "Shorthand for all four corner bevels at once (written when they are equal).",
             min=0.0, max=10000.0, step=1.0, suffix=" px"),
    )

    def __init__(self, name: str = "Rect"):
        super().__init__(name=name)
        for corner in CORNERS:
            setattr(self, f"bevel_{corner}", 0.0)
        self.bevel_segments = 1

    def shape_distance(self, local_x, local_y, frame_w, frame_h):
        """Box filling the frame; each corner is cut by `bevel_segments` straight segments
        on the quarter circle of its bevel radius. Mirrors shape_distance in shaders/rect.frag."""
        half_w, half_h = frame_w / 2.0, frame_h / 2.0
        right, below = local_x > half_w, local_y > half_h
        bevel = np.where(
            right,
            np.where(below, self.bevel_bottom_right, self.bevel_top_right),
            np.where(below, self.bevel_bottom_left, self.bevel_top_left),
        )
        bevel = np.clip(bevel, 0.0, min(half_w, half_h))
        # q: offset from the corner arc's center; the corner is a polyline on that arc.
        qx = np.abs(local_x - half_w) - (half_w - bevel)
        qy = np.abs(local_y - half_h) - (half_h - bevel)
        step_angle = (np.pi / 2.0) / self.bevel_segments
        face_offset = bevel * np.cos(step_angle / 2.0)
        plane_distance = np.maximum(qx, qy) - bevel  # convex: inside, the nearest face wins
        corner_distance = np.full_like(qx, np.inf)
        for k in range(self.bevel_segments):
            middle = (k + 0.5) * step_angle
            plane_distance = np.maximum(plane_distance, qx * np.cos(middle) + qy * np.sin(middle) - face_offset)
            start_x, start_y = bevel * np.cos(k * step_angle), bevel * np.sin(k * step_angle)
            edge_x = bevel * np.cos((k + 1) * step_angle) - start_x
            edge_y = bevel * np.sin((k + 1) * step_angle) - start_y
            to_x, to_y = qx - start_x, qy - start_y
            along = np.clip((to_x * edge_x + to_y * edge_y) / np.maximum(edge_x * edge_x + edge_y * edge_y, 1e-12), 0.0, 1.0)
            corner_distance = np.minimum(corner_distance, np.hypot(to_x - edge_x * along, to_y - edge_y * along))
        outside_distance = np.where((qx > 0.0) & (qy > 0.0), corner_distance, np.maximum(qx, qy) - bevel)
        return np.where(plane_distance <= 0.0, plane_distance, outside_distance)

    def to_dict(self) -> dict:
        d = super().to_dict()
        bevels = {getattr(self, f"bevel_{corner}") for corner in CORNERS}
        all_edited = all(f"bevel_{corner}" in self.overridden_fields for corner in CORNERS)
        if len(bevels) == 1 and (bevels != {0.0} or all_edited):
            for corner in CORNERS:
                d.pop(f"bevel_{corner}", None)
            bevel = bevels.pop()
            d["bevel"] = int(bevel) if float(bevel).is_integer() else bevel
        return d

    def field_written(self, key: str, data: dict) -> bool:
        """The `bevel` shorthand writes every corner."""
        return key in data or (key.startswith("bevel_") and "bevel" in data)

    def update_from_dict(self, d: dict) -> bool:
        if "bevel" in d:  # shorthand: a corner's own key still wins
            d = {**{f"bevel_{corner}": d["bevel"] for corner in CORNERS}, **d}
        return super().update_from_dict(d)
