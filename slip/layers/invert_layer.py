"""
SLIP Invert Layer: Photographic negative and channel inversion adjustment layer.
"""

from slip.layers.base_layer import BaseLayer
from slip.layers.properties import Prop


class InvertLayer(BaseLayer):
    """Adjustment layer for inverting color channels (negative effect)."""

    LAYER_TYPE = "Invert"
    SHADER_FILE = "invert.frag"
    ICON_NAME = "layer_invert"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"><rect x="3" y="3" width="18" height="18" rx="2"/><polygon points="3,3 21,3 21,21" fill="{color}"/></svg>'
    CLI_FLAG = "--add_invert"
    MENU_PARENT = ("&Color",)
    MENU_LABEL = "&Invert"
    MENU_SHORTCUT = None
    PROPERTIES = (
        Prop("strength", "float", 1.0, "Mix between the original (0) and fully inverted (1) image.",
             min=0.0, max=1.0, section="Inversion Settings"),
        Prop("invert_r", "bool", True, "Invert the red channel.", label="Red Channel", check_text="Invert Red"),
        Prop("invert_g", "bool", True, "Invert the green channel.", label="Green Channel", check_text="Invert Green"),
        Prop("invert_b", "bool", True, "Invert the blue channel.", label="Blue Channel", check_text="Invert Blue"),
    )

    def __init__(
        self,
        name: str = "Invert",
        strength: float = 1.0,
        invert_r: bool = True,
        invert_g: bool = True,
        invert_b: bool = True
    ):
        super().__init__(name=name)
        self.strength = float(strength)
        self.invert_r = bool(invert_r)
        self.invert_g = bool(invert_g)
        self.invert_b = bool(invert_b)

    @classmethod
    def create_layer(cls, parent_widget=None):
        return cls()

    def __repr__(self) -> str:
        return f"<InvertLayer '{self.name}' strength={self.strength:.2f}>"
