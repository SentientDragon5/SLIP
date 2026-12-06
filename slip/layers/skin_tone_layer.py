"""
SLIP Skin Tone Layer: targeted hue/saturation band adjustment for warm skin tones.

Selects pixels whose hue falls in a warm band (reds through yellows) with enough
saturation, then boosts saturation and adds a subtle warm push (shaders/skin_tone.frag).
"""


from slip.layers.base_layer import BaseLayer
from slip.layers.properties import Prop


class SkinToneLayer(BaseLayer):
    """Warm skin-tone warmth/saturation adjustment in a targeted hue band."""

    LAYER_TYPE = "Skin Tone"
    SHADER_FILE = "skin_tone.frag"
    ICON_NAME = "layer_skin_tone"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M8 14c1.5 2 6.5 2 8 0"/><circle cx="9" cy="10" r="1" fill="{color}"/><circle cx="15" cy="10" r="1" fill="{color}"/></svg>'
    CLI_FLAG = "--add_skin_tone"
    MENU_PARENT = ("&Color",)
    MENU_LABEL = "&Skin Tone / Warmth"
    MENU_SHORTCUT = None
    PROPERTIES = (
        Prop("hue_center", "float", 25.0, "Center of the targeted hue band, in degrees on the color wheel.",
             min=0.0, max=360.0, step=1.0, decimals=1, section="Skin Tone / Warmth"),
        Prop("hue_range", "float", 40.0, "Width of the targeted hue band, in degrees.",
             min=1.0, max=180.0, step=1.0, decimals=1),
        Prop("min_saturation", "float", 0.15, "Pixels less saturated than this are left alone.",
             min=0.0, max=1.0),
        Prop("saturation", "float", 0.3, "Saturation change inside the band (negative reduces).",
             min=-1.0, max=2.0, label="Saturation Boost"),
        Prop("warmth", "float", 0.25, "Shift toward warm (positive) or cool (negative) inside the band.",
             min=-1.0, max=1.0),
        Prop("strength", "float", 1.0, "Overall amount of the adjustment.", min=0.0, max=2.0),
    )

    def __init__(
        self,
        name: str = "Skin Tone",
        hue_center: float = 25.0,
        hue_range: float = 40.0,
        saturation: float = 0.3,
        warmth: float = 0.25,
        strength: float = 1.0,
        min_saturation: float = 0.15,
    ):
        super().__init__(name=name)
        self.hue_center = float(hue_center)
        self.hue_range = max(1.0, float(hue_range))
        self.saturation = float(saturation)
        self.warmth = float(warmth)
        self.strength = float(strength)
        self.min_saturation = max(0.0, float(min_saturation))

    @classmethod
    def create_layer(cls, parent=None) -> "SkinToneLayer":
        return cls()

    def _is_noop(self) -> bool:
        return (
            not self.visible or self.opacity <= 0.0 or self.strength <= 0.0
            or (abs(self.saturation) < 1e-4 and abs(self.warmth) < 1e-4)
        )

    def __repr__(self) -> str:
        return f"<SkinToneLayer '{self.name}' hue={self.hue_center:.0f} warmth={self.warmth:.2f}>"
