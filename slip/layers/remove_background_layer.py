"""
SLIP Remove Background Layer: Color keying and background transparency filter.
"""

from PySide6.QtGui import QColor
from slip.layers.base_layer import BaseLayer
from slip.layers.properties import Prop


class RemoveBackgroundLayer(BaseLayer):
    """Filter layer keying out a specified background color with feathering."""

    LAYER_TYPE = "Remove Background"
    SHADER_FILE = "remove_background.frag"
    ICON_NAME = "layer_remove_bg"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"><path d="M18 6L6 18M6 6l12 12"/><rect x="2" y="2" width="20" height="20" rx="3" stroke-dasharray="3 3"/></svg>'
    CLI_FLAG = "--add_remove_bg"
    MENU_PARENT = ("&Color",)
    MENU_LABEL = "&Remove Background"
    MENU_SHORTCUT = None
    PROPERTIES = (
        Prop("key_color", "color", "#FFFFFF", "Background color made transparent.",
             section="Remove Background"),
        Prop("tolerance", "float", 0.15, "How far a color may be from the key color and still be removed.",
             min=0.0, max=1.0, step=0.01, decimals=3),
        Prop("feather", "float", 0.05, "Width of the soft edge between removed and kept areas.",
             min=0.0, max=0.5, step=0.01, decimals=3),
    )

    def __init__(self, name: str = "Remove Background", key_color: str | QColor = "#FFFFFF", tolerance: float = 0.15, feather: float = 0.05):
        super().__init__(name=name)
        self.key_color = QColor(key_color) if isinstance(key_color, str) else key_color
        self.tolerance = float(tolerance)  # 0.0 to 1.0 (color distance threshold)
        self.feather = float(feather)      # 0.0 to 0.5 (edge smoothing)

    @classmethod
    def create_layer(cls, parent_widget=None):
        return cls(name="Remove Background")

    def __repr__(self) -> str:
        return f"<RemoveBackgroundLayer '{self.name}' key={self.key_color.name()} tol={self.tolerance:.2f}>"

