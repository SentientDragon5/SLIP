"""
SLIP Filled Shape Layer: a procedural layer drawn from a signed distance.

A subclass gives the shape as a signed distance in layer pixels (negative
inside), twice with the same formula: `shape_distance` in NumPy and in its
GENERATOR_SHADER. This base (shaders/filled_shape.glsl on the GPU) turns the
distance into coverage (one canvas pixel of antialiasing plus the feather,
centered on the edge), fills it with `color` and paints `border_width` pixels
inside the edge with `border_color`.
"""

import numpy as np
from PySide6.QtGui import QColor

from slip.layers.procedural_layer import UNBOUNDED, ProceduralLayer, premultiplied_rgba
from slip.layers.properties import Prop


class FilledShapeLayer(ProceduralLayer):
    """A filled shape with an optional border and feathered edge."""

    GENERATOR_LIBRARY = "filled_shape.glsl"  # the subclass's GENERATOR_SHADER defines shape_distance(local, frame_size)

    PROPERTIES = (
        Prop("color", "color", "#FFFFFF", "Fill color."),
        Prop("border_width", "float", 0.0, "Width of the border painted inside the edge, in layer pixels (0: no border).",
             min=0.0, max=10000.0, step=1.0, suffix=" px"),
        Prop("border_color", "color", "#000000", "Border color."),
        Prop("feather", "float", 0.0, "Softens the edge over this many layer pixels, centered on the edge.",
             min=0.0, max=10000.0, step=1.0, suffix=" px"),
    )

    def __init__(self, name: str = "Shape"):
        super().__init__(name=name)
        self.color = QColor("#FFFFFF")
        self.border_width = 0.0
        self.border_color = QColor("#000000")
        self.feather = 0.0

    def frame_wrap(self) -> str:
        """Clip draws the shape unclipped: the shape is its own edge, and a feathered
        edge reaches half its width past the frame."""
        wrap = super().frame_wrap()
        return UNBOUNDED if wrap == "Clip" else wrap

    def shape_distance(self, local_x: np.ndarray, local_y: np.ndarray, frame_w: float, frame_h: float) -> np.ndarray:
        """Signed distance to the shape's edge in layer pixels, negative inside."""
        raise NotImplementedError(f"{type(self).__name__} must define shape_distance")

    def coverages(self, local_x, local_y, frame_w, frame_h, pixels_per_unit) -> tuple[np.ndarray, np.ndarray]:
        """(shape coverage, border share of it), both 0..1. Mirrors generate() in filled_shape.glsl."""
        edge_width = self.feather + 1.0 / pixels_per_unit
        distance = self.shape_distance(local_x, local_y, frame_w, frame_h)
        coverage = np.clip(0.5 - distance / edge_width, 0.0, 1.0)
        if self.border_width <= 0.0:
            return coverage, np.zeros_like(coverage)
        return coverage, np.clip(0.5 + (distance + self.border_width) / edge_width, 0.0, 1.0)

    def coverage(self, parent_w: int, parent_h: int) -> np.ndarray:
        """Shape coverage (0..1) at every parent pixel center, shape (parent_h, parent_w)."""
        return self.coverages(*self.local_coordinates(parent_w, parent_h), *self.frame_size(parent_w, parent_h),
                              self.pixels_per_unit(parent_w, parent_h))[0]

    def generate(self, local_x, local_y, frame_w, frame_h, pixels_per_unit):
        coverage, border = (c[..., None] for c in self.coverages(local_x, local_y, frame_w, frame_h, pixels_per_unit))
        fill = premultiplied_rgba(self.color) * (1.0 - border) + premultiplied_rgba(self.border_color) * border
        return fill * coverage
