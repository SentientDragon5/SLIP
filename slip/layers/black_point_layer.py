"""
SLIP Black Point Adjustment Layer: Independent Black Point and Shadow Threshold Calibration.
Provides high-performance vectorized 256-level LUT color remapping for calibration of deep shadows
and black clipping/lifting, independent of global exposure.
"""

from slip.layers.base_layer import BaseLayer
from slip.layers.properties import Prop


class BlackPointLayer(BaseLayer):
    """Adjustment layer controlling Black Point, Lift, and Shadow Roll-off."""

    LAYER_TYPE = "BlackPoint"
    SHADER_FILE = "black_point.frag"
    ICON_NAME = "layer_exposure"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"><path d="M12 2v20"/><path d="M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/></svg>'
    CLI_FLAG = "--add_black_point"
    MENU_PARENT = ("&Color",)
    MENU_LABEL = "&Black Point"
    MENU_SHORTCUT = None
    PROPERTIES = (
        Prop("black_point", "float", 0.0, "Shadow threshold: raises (crushes) or lowers the point that maps to black.",
             min=-0.5, max=0.5, step=0.01, decimals=3, section="Black Point Calibration"),
        Prop("lift", "float", 0.0, "Minimum output level (pedestal) applied to the darkest tones.",
             min=-0.5, max=0.5, step=0.01, decimals=3, label="Shadow Lift"),
    )

    def __init__(self, name: str = "Black Point", black_point: float = 0.0, lift: float = 0.0):
        super().__init__(name=name)
        self.black_point = float(black_point)  # -0.5 to 0.5 (Shadow threshold / crush)
        self.lift = float(lift)                # -0.5 to 0.5 (Minimum pedestal level / floor)

    @classmethod
    def create_layer(cls, parent_widget=None):
        """Create a new default Black Point adjustment layer."""
        return cls(name="Black Point")

    def __repr__(self) -> str:
        return f"<BlackPointLayer '{self.name}' bp={self.black_point:+.3f} lift={self.lift:+.3f}>"

