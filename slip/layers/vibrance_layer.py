"""
SLIP Vibrance Layer: a saturation change weighted toward muted colors, after Lightroom's Vibrance.

Muted colors change the most and strongly saturated colors barely change, so a boost
livens a picture without clipping colors that were already vivid. A boost also
holds back on skin tones (orange hues) so faces do not turn orange. Negative values
mute the dull colors first and keep the vivid ones.
"""


from slip.layers.base_layer import BaseLayer
from slip.layers.properties import Prop



class VibranceLayer(BaseLayer):
    """Adjustment layer: saturation weighted toward muted colors, sparing skin when boosting."""

    LAYER_TYPE = "Vibrance"
    SHADER_FILE = "vibrance.frag"
    ICON_NAME = "layer_vibrance"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10 4.5l-4.66 4.66a6.6 6.6 0 1 0 9.32 0z"/><path d="M19 2v5M16.5 4.5h5"/></svg>'
    CLI_FLAG = "--add_vibrance"
    MENU_PARENT = ("&Color",)
    MENU_LABEL = "&Vibrance"
    MENU_SHORTCUT = None
    PROPERTIES = (
        Prop("vibrance", "float", 0.0, "Saturation change weighted toward muted colors: -100 mutes dull colors "
             "first, +100 boosts them most and spares vivid colors and skin tones.",
             min=-100.0, max=100.0, step=1.0, decimals=0, section="Vibrance"),
    )

    def __init__(self, name: str = "Vibrance", vibrance: float = 0.0):
        super().__init__(name=name)
        self.vibrance = float(vibrance)

    @classmethod
    def create_layer(cls, parent_widget=None):
        return cls()

    def _is_noop(self) -> bool:
        return not self.visible or self.opacity <= 0.0 or abs(self.vibrance) < 1e-4

    def __repr__(self) -> str:
        return f"<VibranceLayer '{self.name}' vibrance={self.vibrance:.0f}>"
