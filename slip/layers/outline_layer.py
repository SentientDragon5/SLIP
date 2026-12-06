"""
SLIP Outline Layer: strokes the edge of the image below's alpha.

The stroke is a morphological dilation (Outside), erosion (Inside) or both
(Center) of the alpha channel by a footprint of `width` pixels: a circle, a
square or a diamond (the crisp pixel-art shapes). Outside draws the stroke
behind the image, Inside and Center draw it over (shaders/outline.frag).
"""


from PySide6.QtGui import QColor

from slip.layers.base_layer import BaseLayer
from slip.layers.properties import Prop

POSITIONS = ("Outside", "Inside", "Center")
SHAPES = ("Circle", "Square", "Diamond")
MAX_OUTLINE_WIDTH = 32


class OutlineLayer(BaseLayer):
    """Filter layer stroking the outline of the image below."""

    LAYER_TYPE = "Outline"
    SHADER_FILE = "outline.frag"
    ICON_NAME = "layer_outline"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round"><path d="M12 3l8 6-3 11H7L4 9z"/><path d="M12 8l3.5 2.6-1.3 4.9H9.8L8.5 10.6z" stroke-dasharray="2 2"/></svg>'
    CLI_FLAG = "--add_outline"
    MENU_PARENT = ("&Filter",)
    MENU_LABEL = "&Outline"
    MENU_SHORTCUT = None
    PROPERTIES = (
        Prop("color", "color", "#000000", "Color of the stroke; its alpha scales the stroke's opacity.",
             section="Outline"),
        Prop("width", "int", 1, "Stroke width in pixels.", min=1, max=MAX_OUTLINE_WIDTH, step=1, suffix=" px"),
        Prop("position", "choice", "Outside", "Outside strokes behind the image, Inside over its edge, "
             "Center straddles the edge.", choices=POSITIONS),
        Prop("shape", "choice", "Circle", "Footprint of the stroke: round corners (Circle), or the crisp "
             "pixel-art Square and Diamond.", choices=SHAPES),
    )

    def __init__(self, name: str = "Outline"):
        super().__init__(name=name)
        self.color = QColor("#000000")
        self.width = 1
        self.position = "Outside"
        self.shape = "Circle"

    @classmethod
    def create_layer(cls, parent_widget=None):
        return cls()

    def __repr__(self) -> str:
        return f"<OutlineLayer '{self.name}' {self.position} {self.width}px>"
