"""
SLIP Tint Layer: Photographic and artistic color tinting with luminosity preservation.
"""

from PySide6.QtGui import QColor
from slip.layers.base_layer import BaseLayer
from slip.layers.properties import Prop


class TintLayer(BaseLayer):
    """Adjustment layer for tinting image tones with optional luminance preservation."""

    LAYER_TYPE = "Tint"
    SHADER_FILE = "tint.frag"
    ICON_NAME = "layer_tint"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"><path d="M12 2.69l5.66 5.66a8 8 0 1 1-11.31 0z"/><circle cx="12" cy="14" r="2" fill="{color}"/></svg>'
    CLI_FLAG = "--add_tint"
    MENU_PARENT = ("&Color",)
    MENU_LABEL = "&Tint"
    MENU_SHORTCUT = None
    PROPERTIES = (
        Prop("color", "color", "#4C8BF5", "Color blended into the image.", label="Tint Color", section="Tint Settings"),
        Prop("strength", "float", 0.5, "How strongly the tint color is mixed in.", min=0.0, max=1.0),
        Prop("preserve_luminosity", "bool", True, "Keep each pixel's original brightness while tinting.",
             label="Luminosity", check_text="Preserve Original Luma"),
    )

    def __init__(
        self,
        name: str = "Tint",
        color: str | QColor = "#4C8BF5",
        strength: float = 0.5,
        preserve_luminosity: bool = True
    ):
        super().__init__(name=name)
        self.color = QColor(color) if isinstance(color, str) else color
        self.strength = float(strength)  # 0.0 to 1.0
        self.preserve_luminosity = bool(preserve_luminosity)

    @classmethod
    def create_layer(cls, parent_widget=None):
        return cls()

    def __repr__(self) -> str:
        return f"<TintLayer '{self.name}' color={self.color.name()} strength={self.strength:.2f}>"
