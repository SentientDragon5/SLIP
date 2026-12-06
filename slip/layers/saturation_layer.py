"""
SLIP Saturation Layer: Adjustment layer for saturation (vibrance is VibranceLayer).
"""

from slip.layers.base_layer import BaseLayer
from slip.layers.properties import Prop


class SaturationLayer(BaseLayer):
    """Adjustment layer controlling color saturation (0% grayscale to 300% boost)."""

    LAYER_TYPE = "Saturation"
    SHADER_FILE = "saturation.frag"
    ICON_NAME = "layer_saturation"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"><path d="M12 2.69l5.66 5.66a8 8 0 1 1-11.31 0z"/><path d="M12 22.5A7.5 7.5 0 0 0 19.5 15c0-2-1-4-3-6L12 4.5v18z" fill="{color}"/></svg>'
    CLI_FLAG = "--add_saturation"
    MENU_PARENT = ("&Color",)
    MENU_LABEL = "&Saturation"
    MENU_SHORTCUT = None
    PROPERTIES = (
        Prop("saturation", "float", 1.0, "Color intensity multiplier: 0 is grayscale, 1 unchanged, above 1 boosted.",
             min=0.0, max=5.0, suffix="x", section="Saturation Adjustment"),
    )

    def __init__(self, name: str = "Saturation", saturation: float = 1.0):
        super().__init__(name=name)
        self.saturation = float(saturation)  # 0.0 = Grayscale, 1.0 = Normal, 2.0+ = Boosted

    @classmethod
    def create_layer(cls, parent_widget=None):
        return cls(name="Saturation")

    def __repr__(self) -> str:
        return f"<SaturationLayer '{self.name}' sat={self.saturation:.2f}>"

