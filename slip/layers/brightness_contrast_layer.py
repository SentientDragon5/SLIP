"""
SLIP Brightness & Contrast Layer: Real-time tonal adjustment with 256-level LUT.
"""

from slip.layers.base_layer import BaseLayer
from slip.layers.properties import Prop


class BrightnessContrastLayer(BaseLayer):
    """Adjustment layer for Brightness and Contrast with 256-entry lookup table."""

    LAYER_TYPE = "Brightness Contrast"
    SHADER_FILE = "brightness_contrast.frag"
    ICON_NAME = "layer_brightness"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M12 3a9 9 0 0 1 0 18z" fill="{color}"/></svg>'
    CLI_FLAG = "--add_brightness_contrast"
    MENU_PARENT = ("&Color",)
    MENU_LABEL = "&Brightness & Contrast"
    MENU_SHORTCUT = None
    PROPERTIES = (
        Prop("brightness", "float", 0.0, "Shifts all tones lighter (positive) or darker (negative).",
             min=-1.0, max=1.0, section="Brightness & Contrast"),
        Prop("contrast", "float", 0.0, "Spreads tones away from (positive) or toward (negative) mid-gray. 0 leaves the image unchanged.",
             min=-1.0, max=1.0),
    )

    def __init__(self, name: str = "Brightness Contrast", brightness: float = 0.0, contrast: float = 0.0):
        super().__init__(name=name)
        self.brightness = float(brightness)  # -1.0 to 1.0
        self.contrast = float(contrast)      # -1.0 to 1.0

    @classmethod
    def create_layer(cls, parent_widget=None):
        return cls()

    def __repr__(self) -> str:
        return f"<BrightnessContrastLayer '{self.name}' brightness={self.brightness:.2f} contrast={self.contrast:.2f}>"
