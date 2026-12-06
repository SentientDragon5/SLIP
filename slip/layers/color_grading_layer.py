"""
SLIP Color Grading Layer: Professional Lift/Gamma/Gain and 3-Way Color Balance.
"""

from PySide6.QtGui import QColor
from slip.layers.base_layer import BaseLayer
from slip.layers.properties import Prop


class ColorGradingLayer(BaseLayer):
    """3-Way Color Grading adjustment layer with lift, gamma, gain, temperature, and tonal tints."""

    LAYER_TYPE = "Color Grading"
    SHADER_FILE = "color_grading.frag"
    ICON_NAME = "layer_color_grading"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="7.5" r="4.5"/><circle cx="7.5" cy="15.5" r="4.5"/><circle cx="16.5" cy="15.5" r="4.5"/></svg>'
    CLI_FLAG = "--add_color_grading"
    MENU_PARENT = ("&Color",)
    MENU_LABEL = "&Color Grading"
    MENU_SHORTCUT = None
    PROPERTIES = (
        Prop("lift", "float", 0.0, "Raises or lowers the shadows.", min=-0.5, max=0.5, step=0.02,
             label="Lift (Shadows)", section="Lift / Gamma / Gain"),
        Prop("gamma", "float", 1.0, "Midtone curve; above 1 brightens midtones.", min=0.2, max=3.0,
             label="Gamma (Mid)"),
        Prop("gain", "float", 1.0, "Multiplies the highlights.", min=0.0, max=3.0, label="Gain (High)"),
        Prop("temperature", "float", 0.0, "Cool/blue (negative) to warm/amber (positive) white balance shift.",
             min=-1.0, max=1.0, section="Tonal Balance & Temperature"),
        Prop("shadows_tint", "color", "#000000", "Color pushed into the shadows (black is neutral).",
             label="Shadow Tint"),
        Prop("highlights_tint", "color", "#FFFFFF", "Color pushed into the highlights (white is neutral).",
             label="Highlight Tint"),
    )

    def __init__(
        self,
        name: str = "Color Grading",
        lift: float = 0.0,
        gamma: float = 1.0,
        gain: float = 1.0,
        temperature: float = 0.0,
        shadows_tint: str | QColor = "#000000",
        highlights_tint: str | QColor = "#FFFFFF"
    ):
        super().__init__(name=name)
        self.lift = float(lift)              # Shadows bias: -0.5 to 0.5
        self.gamma = max(0.1, float(gamma))  # Midtones curve: 0.2 to 3.0
        self.gain = max(0.0, float(gain))    # Highlights multiplier: 0.0 to 3.0
        self.temperature = float(temperature)  # -1.0 (cool/blue) to 1.0 (warm/amber)
        self.shadows_tint = QColor(shadows_tint) if isinstance(shadows_tint, str) else shadows_tint
        self.highlights_tint = QColor(highlights_tint) if isinstance(highlights_tint, str) else highlights_tint

    @classmethod
    def create_layer(cls, parent_widget=None):
        return cls()

    def __repr__(self) -> str:
        return f"<ColorGradingLayer '{self.name}' lift={self.lift:.2f} gamma={self.gamma:.2f} gain={self.gain:.2f}>"
