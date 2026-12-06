"""
SLIP Normal Map Layer: Heightmap to Tangent-Space Normal Map Filter.
Converts an input grayscale heightmap/bumpmap into a tangent-space RGB normal map
using high-performance vectorized Sobel spatial gradient filters.
"""

from slip.layers.base_layer import BaseLayer
from slip.layers.properties import Prop


class NormalMapLayer(BaseLayer):
    """Filter layer converting heightmap luminance into a tangent-space normal map."""

    LAYER_TYPE = "Normal Map"
    SHADER_FILE = "normal_map.frag"
    ICON_NAME = "layer_normal_map"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 3v9l6 3"/><circle cx="12" cy="12" r="2" fill="{color}"/></svg>'
    CLI_FLAG = "--add_normal_map"
    MENU_PARENT = ("&Filter",)
    MENU_LABEL = "&Normal Map from Height"
    MENU_SHORTCUT = None
    PROPERTIES = (
        Prop("strength", "float", 2.0, "Bump intensity: how steep the surface slopes from the height values are.",
             min=0.0, max=10.0, step=0.1, slider=True, section="Height to Normal Map"),
        Prop("invert_x", "bool", False, "Flip the X (red) direction.", label="Invert X", check_text="Flip Red (X-)"),
        Prop("invert_y", "bool", False, "Flip the Y (green) direction; enable for DirectX-style normal maps.",
             label="Invert Y", check_text="Flip Green (DirectX)"),
    )

    def __init__(
        self,
        name: str = "Normal Map",
        strength: float = 2.0,
        invert_x: bool = False,
        invert_y: bool = False
    ):
        super().__init__(name=name)
        self.strength = float(strength)     # 0.0 to 10.0 (bump/height intensity)
        self.invert_x = bool(invert_x)      # Flip X (Red channel)
        self.invert_y = bool(invert_y)      # Flip Y (Green channel, DirectX vs OpenGL standard)

    @classmethod
    def create_layer(cls, parent_widget=None):
        return cls(name="Normal Map")

    def __repr__(self) -> str:
        return f"<NormalMapLayer '{self.name}' strength={self.strength:.2f} inv_x={self.invert_x} inv_y={self.invert_y}>"

