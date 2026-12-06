"""
SLIP Heightmap Layer: Converts input imagery to grayscale heightmap.
"""

from slip.layers.base_layer import BaseLayer
from slip.layers.properties import Prop


class HeightmapLayer(BaseLayer):
    """Adjustment layer converting input imagery to grayscale heightmap."""

    LAYER_TYPE = "Heightmap"
    SHADER_FILE = "heightmap.frag"
    ICON_NAME = "layer_heightmap"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20h16"/><path d="M4 16l4-8 4 4 4-8 4 12"/></svg>'
    CLI_FLAG = "--add_heightmap"
    MENU_PARENT = ("&Filter",)
    MENU_LABEL = "&Heightmap (Luminance)"
    MENU_SHORTCUT = None
    PROPERTIES = (
        Prop("strength", "float", 1.0, "Scale applied to the grayscale height values.",
             min=0.0, max=5.0, step=0.1, slider=True, section="Heightmap (Luminance)"),
        Prop("invert", "bool", False, "Treat dark areas as high instead of low.", check_text="Invert Height"),
    )

    def __init__(
        self,
        name: str = "Heightmap",
        strength: float = 1.0,
        invert: bool = False
    ):
        super().__init__(name=name)
        self.strength = float(strength)
        self.invert = bool(invert)

    @classmethod
    def create_layer(cls, parent_widget=None):
        return cls(name="Heightmap")

    def __repr__(self) -> str:
        return f"<HeightmapLayer '{self.name}' strength={self.strength:.2f} invert={self.invert}>"

