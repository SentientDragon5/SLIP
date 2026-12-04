"""
SLIP Polygon Layer: a freeform filled polygon edited by dragging its vertices.
"""

import numpy as np

from slip.layers.filled_shape_layer import FilledShapeLayer
from slip.layers.properties import Prop

MAX_POINTS = 64  # size of the shader's point array (shaders/polygon.frag)
MIN_POINTS = 3
DEFAULT_POINTS = [[0.5, 0.1], [0.9, 0.9], [0.1, 0.9]]


def validated_points(points) -> list[list[float]]:
    """`points` as a list of [x, y] floats; raises ValueError when it is not a polygon."""
    if not isinstance(points, list) or not all(
        isinstance(p, (list, tuple)) and len(p) == 2 and all(isinstance(v, (int, float)) for v in p) for p in points
    ):
        raise ValueError(f"points must be a list of [x, y] pairs, got {points!r}")
    if not MIN_POINTS <= len(points) <= MAX_POINTS:
        raise ValueError(f"points needs {MIN_POINTS} to {MAX_POINTS} vertices, got {len(points)}")
    return [[float(x), float(y)] for x, y in points]


class PolygonLayer(FilledShapeLayer):
    """A filled polygon through `points`, each a fraction of the frame ([0, 0] top left,
    [1, 1] bottom right), so resizing the frame scales the outline. Edges may cross:
    the even-odd rule decides what is inside. Edit the vertices on the canvas."""

    LAYER_TYPE = "Polygon"
    ICON_NAME = "layer_polygon"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round"><path d="M4 18L7 5l8 3 5-2-2 13z"/><circle cx="4" cy="18" r="1.5" fill="{color}"/><circle cx="7" cy="5" r="1.5" fill="{color}"/><circle cx="15" cy="8" r="1.5" fill="{color}"/><circle cx="20" cy="6" r="1.5" fill="{color}"/><circle cx="18" cy="19" r="1.5" fill="{color}"/></svg>'
    CLI_FLAG = "--add_polygon"
    MENU_PARENT = ("&Layer",)
    MENU_LABEL = "&Polygon Layer"
    MENU_SHORTCUT = None
    GENERATOR_SHADER = "polygon.frag"
    VERTEX_PROPERTY = "points"  # the transform gizmo shows and edits these vertices
    PROPERTIES = (
        Prop("points", "list", DEFAULT_POINTS,
             f"Vertices as [x, y] fractions of the frame, in order ({MIN_POINTS} to {MAX_POINTS}). "
             "On the canvas: drag a vertex, Shift+click an edge to add one, Ctrl+click a vertex to remove it."),
    )

    def __init__(self, name: str = "Polygon"):
        super().__init__(name=name)
        self.points = [list(point) for point in DEFAULT_POINTS]

    def update_from_dict(self, d: dict) -> bool:
        if "points" in d:
            d = {**d, "points": validated_points(d["points"])}
        return super().update_from_dict(d)

    def clone(self) -> "PolygonLayer":
        new_l = super().clone()
        new_l.points = [list(point) for point in self.points]
        return new_l

    def shape_distance(self, local_x, local_y, frame_w, frame_h):
        """Signed distance to the polygon, even-odd inside (Inigo Quilez's sdPolygon).
        Mirrors shape_distance in shaders/polygon.frag."""
        vertices = [(x * frame_w, y * frame_h) for x, y in self.points]
        first_x, first_y = vertices[0]
        squared = (local_x - first_x) ** 2 + (local_y - first_y) ** 2
        sign = np.ones_like(local_x)
        previous_x, previous_y = vertices[-1]
        for vertex_x, vertex_y in vertices:
            edge_x, edge_y = previous_x - vertex_x, previous_y - vertex_y
            to_x, to_y = local_x - vertex_x, local_y - vertex_y
            along = np.clip((to_x * edge_x + to_y * edge_y) / max(edge_x * edge_x + edge_y * edge_y, 1e-12), 0.0, 1.0)
            squared = np.minimum(squared, (to_x - edge_x * along) ** 2 + (to_y - edge_y * along) ** 2)
            above, below, left = local_y >= vertex_y, local_y < previous_y, edge_x * to_y > edge_y * to_x
            crosses = (above & below & left) | (~above & ~below & ~left)
            sign = np.where(crosses, -sign, sign)
            previous_x, previous_y = vertex_x, vertex_y
        return sign * np.sqrt(squared)
