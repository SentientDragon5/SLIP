"""
SLIP Vignette Layer: Artistic edge falloff darkening/lightening with radial falloff.
"""

from PySide6.QtGui import QColor
from slip.layers.base_layer import BaseLayer
from slip.layers.properties import Prop


class VignetteLayer(BaseLayer):
    """Filter layer applying optical vignette shading towards image corners."""

    LAYER_TYPE = "Vignette"
    SHADER_FILE = "vignette.frag"
    ICON_NAME = "layer_vignette"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"><rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="12" cy="12" r="6" stroke-dasharray="2 2"/></svg>'
    CLI_FLAG = "--add_vignette"
    MENU_PARENT = ("&Filter",)
    MENU_LABEL = "&Vignette"
    MENU_SHORTCUT = None
    PROPERTIES = (
        Prop("amount", "float", 0.6, "Edge shading strength: positive darkens toward the color, negative lightens.",
             min=-1.0, max=1.0, section="Vignette Settings"),
        Prop("radius", "float", 0.8, "Size of the unshaded center area, relative to the image.", min=0.05, max=2.5),
        Prop("softness", "float", 0.5, "How gradual the transition from center to edge is.", min=0.01, max=1.0),
        Prop("roundness", "float", 0.0, "-1 follows the image rectangle, +1 is a perfect circle.", min=-1.0, max=1.0),
        Prop("feather", "float", 0.5, "Steepness of the falloff curve.", min=0.01, max=1.0),
        Prop("color", "color", "#000000", "Color the edges fade toward."),
    )

    def __init__(
        self,
        name: str = "Vignette",
        amount: float = 0.6,
        radius: float = 0.8,
        softness: float = 0.5,
        roundness: float = 0.0,
        feather: float = 0.5,
        color: str | QColor = "#000000"
    ):
        super().__init__(name=name)
        self.amount = float(amount)      # -1.0 (lightening) to 1.0 (darkening)
        self.radius = max(0.05, float(radius))    # 0.05 to 2.5
        self.softness = max(0.01, float(softness))  # 0.01 to 1.0
        self.roundness = float(roundness)  # -1.0 (stretched/rectangular) to +1.0 (perfectly circular)
        self.feather = max(0.01, float(feather))  # 0.01 to 1.0 (falloff steepness)
        self.color = QColor(color) if isinstance(color, str) else color

    @classmethod
    def create_layer(cls, parent_widget=None):
        return cls()

    def __repr__(self) -> str:
        return f"<VignetteLayer '{self.name}' amount={self.amount:.2f} radius={self.radius:.2f}>"
