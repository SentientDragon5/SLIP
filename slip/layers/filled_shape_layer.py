"""
SLIP Filled Shape Layer: a procedural layer drawn from a signed distance.

A subclass gives the shape as a signed distance in layer pixels (negative
inside) as `shape_distance(local, frame_size)` in its GENERATOR_SHADER. This
base (shaders/filled_shape.glsl) turns the
distance into coverage (one canvas pixel of antialiasing plus the feather,
centered on the edge), fills it with `color` and paints `border_width` pixels
inside the edge with `border_color`.
"""

from PySide6.QtGui import QColor

from slip.layers.procedural_layer import UNBOUNDED, ProceduralLayer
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

    def apply_global_colors(self, color_1: QColor, color_2: QColor):
        self.color = QColor(color_1)
        self.border_color = QColor(color_2)

    def frame_wrap(self) -> str:
        """Clip draws the shape unclipped: the shape is its own edge, and a feathered
        edge reaches half its width past the frame."""
        wrap = super().frame_wrap()
        return UNBOUNDED if wrap == "Clip" else wrap

