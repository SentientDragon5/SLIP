"""
SLIP Shape Layer: an ellipse, regular polygon or star.
"""

import re

from slip.layers.filled_shape_layer import FilledShapeLayer
from slip.layers.properties import Preset, Prop

SHAPES = ("Ellipse", "Polygon", "Star", "Hypocycloid", "Ring", "Squircle", "Cross")
_GREEK_UNITS = {1: "hena", 2: "di", 3: "tri", 4: "tetra", 5: "penta", 6: "hexa", 7: "hepta", 8: "octa", 9: "ennea"}
_GREEK_TENS = {10: "deca", 20: "icosa", 30: "triaconta", 40: "tetraconta", 50: "pentaconta", 60: "hexaconta"}
_SPECIAL_NAMES = {3: "Triangle", 4: "Diamond", 9: "Nonagon", 11: "Hendecagon", 12: "Dodecagon"}


def polygon_name(sides: int) -> str:
    """The English name of a regular polygon: Pentagon, Tetradecagon, Icosikaihenagon..."""
    if sides in _SPECIAL_NAMES:
        return _SPECIAL_NAMES[sides]
    if sides < 10:
        return f"{_GREEK_UNITS[sides]}gon".capitalize()
    tens, units = sides // 10 * 10, sides % 10
    if units == 0:
        return f"{_GREEK_TENS[tens]}gon".capitalize()
    stem = _GREEK_TENS[tens]
    if tens == 10:  # 13 to 19: triskaidecagon, tetrakaidecagon
        return f"{_GREEK_UNITS[units]}{'s' if units == 3 else ''}kai{stem}gon".capitalize()
    return f"{stem[:-1] + 'i' if tens == 20 else stem}kai{_GREEK_UNITS[units]}gon".capitalize()


MIN_SIDES, MAX_SIDES = 3, 64  # the `sides` Prop's range
_POLYGON_SIDES_BY_NAME = {polygon_name(sides).lower(): sides for sides in range(MIN_SIDES, MAX_SIDES + 1)}
_POLYGON_SIDES_BY_NAME["tetragon"] = 4
_POLYGON_SIDES_BY_NAME["trigon"] = 3
_POLYGON_SIDES_BY_NAME["enneagon"] = 9
PRESET_SIZE = [256, 256]  # frame of the layers the palette adds
_COUNT_PATTERN = re.compile(r"(\d+)\s*-?\s*(gon|sides?|sided|(?:point(?:ed)?\s+)?star)")


class ShapeLayer(FilledShapeLayer):
    """An ellipse or squircle filling the frame, or a regular polygon, star, hypocycloid, ring or
    cross centered in it (outer radius half the frame's short side, first corner pointing up).
    """

    LAYER_TYPE = "Shape"
    ICON_NAME = "layer_shape"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round"><polygon points="12 2 15 9 22 9.5 16.5 14 18.5 21 12 17 5.5 21 7.5 14 2 9.5 9 9"/></svg>'
    CLI_FLAG = "--add_shape"
    MENU_PARENT = ("&Layer",)
    MENU_LABEL = "&Shape Layer"
    MENU_SHORTCUT = None
    GENERATOR_SHADER = "shape.frag"
    PROPERTIES = (
        Prop("shape", "choice", "Ellipse", "Ellipse and Squircle fill the frame; the others sit centered in it.",
             choices=SHAPES),
        Prop("sides", "int", 5, "Corners of the polygon, points of the star, or cusps of the hypocycloid.",
             min=MIN_SIDES, max=MAX_SIDES, step=1),
        Prop("inner_radius", "float", 0.5, "Star: radius of the inner corners as a fraction of the outer radius. "
             "Ring: radius of the hole.", min=0.0, max=1.0),
        Prop("arc", "float", 360.0, "Ring: angle swept, centered on the top (360 is a full ring).",
             min=1.0, max=360.0, step=1.0, suffix=" deg"),
        Prop("corner_exponent", "float", 4.0, "Squircle: exponent of the curve (2 is an ellipse, higher is boxier).",
             min=1.0, max=32.0, step=0.1),
        Prop("arm_width", "float", 0.33, "Cross: width of the arms as a fraction of the cross's size.",
             min=0.0, max=1.0),
    )

    PRESETS = (
        Preset("Circle", {"shape": "Ellipse", "size": PRESET_SIZE}),
        Preset("Star", {"shape": "Star", "sides": 5, "size": PRESET_SIZE}),
        *(Preset(polygon_name(sides), {"shape": "Polygon", "sides": sides, "size": PRESET_SIZE}) for sides in (3, 4, 5, 6, 8)),
        Preset("Astroid", {"shape": "Hypocycloid", "sides": 4, "size": PRESET_SIZE}),
        Preset("Ring", {"shape": "Ring", "inner_radius": 0.7, "size": PRESET_SIZE}),
        Preset("Squircle", {"shape": "Squircle", "size": PRESET_SIZE}),
        Preset("Cross", {"shape": "Cross", "size": PRESET_SIZE}),
    )

    @classmethod
    def parse_preset(cls, query: str) -> Preset | None:
        """A polygon or star made from what was typed in the palette, for any corner count: "12 gon",
        "7-sided", "6 point star", or a polygon's name ("tetradecagon")."""
        typed = query.strip().lower()
        if typed in _POLYGON_SIDES_BY_NAME:
            sides = _POLYGON_SIDES_BY_NAME[typed]
            return Preset(polygon_name(sides), {"shape": "Polygon", "sides": sides, "size": PRESET_SIZE})
        match = _COUNT_PATTERN.fullmatch(typed)
        if match is None:
            return None
        sides = int(match.group(1))
        if not MIN_SIDES <= sides <= MAX_SIDES:
            return None
        if match.group(2).endswith("star"):
            return Preset(f"{sides}-point Star", {"shape": "Star", "sides": sides, "size": PRESET_SIZE})
        return Preset(f"{sides}-gon", {"shape": "Polygon", "sides": sides, "size": PRESET_SIZE})

    def __init__(self, name: str = "Shape"):
        super().__init__(name=name)
        self.shape = "Ellipse"
        self.sides = 5
        self.inner_radius = 0.5
        self.arc = 360.0
        self.corner_exponent = 4.0
        self.arm_width = 0.33

