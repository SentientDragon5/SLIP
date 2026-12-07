"""
SLIP Shape Layer: an ellipse, regular polygon or star.
"""


from slip.layers.filled_shape_layer import FilledShapeLayer
from slip.layers.properties import Preset, Prop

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

    PRESET_SIZE = [256, 256]
    PRESETS = (
        Preset("Circle", {"shape": "Ellipse", "size": PRESET_SIZE}),
        Preset("Star", {"shape": "Star", "sides": 5, "size": PRESET_SIZE}),
        Preset("Triangle", {"shape": "Polygon", "sides": 3, "size": PRESET_SIZE}),
        Preset("Pentagon", {"shape": "Polygon", "sides": 5, "size": PRESET_SIZE}),
        Preset("Hexagon", {"shape": "Polygon", "sides": 6, "size": PRESET_SIZE}),
        Preset("Octagon", {"shape": "Polygon", "sides": 8, "size": PRESET_SIZE}),
    )

    def __init__(self, name: str = "Shape"):
        super().__init__(name=name)
        self.shape = "Ellipse"
        self.sides = 5
        self.inner_radius = 0.5

