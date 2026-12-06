"""
SLIP Dither Layer: ordered (Bayer) dithering to a few levels per channel.

Each channel is quantized to `levels` evenly spaced values; the threshold
between two levels varies per pixel with a 2x2, 4x4 or 8x8 Bayer matrix, so
in-between tones become a regular pattern. Ordered dithering needs no
neighbors (unlike error diffusion), so it runs per pixel on the GPU
(shaders/dither.frag).
"""


from slip.layers.base_layer import BaseLayer
from slip.layers.properties import Prop

MATRICES = ("2x2", "4x4", "8x8")


class DitherLayer(BaseLayer):
    """Filter layer reducing the image below to a few dithered levels per channel."""

    LAYER_TYPE = "Dither"
    SHADER_FILE = "dither.frag"
    ICON_NAME = "layer_dither"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="{color}" stroke="{color}" stroke-width="1"><rect x="3" y="3" width="18" height="18" rx="2" fill="none" stroke-width="2"/><rect x="7" y="7" width="2" height="2"/><rect x="11" y="7" width="2" height="2"/><rect x="15" y="7" width="2" height="2"/><rect x="9" y="11" width="2" height="2"/><rect x="13" y="11" width="2" height="2"/><rect x="7" y="15" width="2" height="2"/><rect x="11" y="15" width="2" height="2"/><rect x="15" y="15" width="2" height="2"/></svg>'
    CLI_FLAG = "--add_dither"
    MENU_PARENT = ("&Filter",)
    MENU_LABEL = "&Dither"
    MENU_SHORTCUT = None
    PROPERTIES = (
        Prop("levels", "int", 2, "Values per channel after dithering (2 is one bit: on or off).",
             min=2, max=256, step=1, section="Dither"),
        Prop("matrix", "choice", "4x4", "Bayer matrix size: larger matrices give more in-between tones.",
             choices=MATRICES),
    )

    def __init__(self, name: str = "Dither"):
        super().__init__(name=name)
        self.levels = 2
        self.matrix = "4x4"

    @classmethod
    def create_layer(cls, parent_widget=None):
        return cls()

    def __repr__(self) -> str:
        return f"<DitherLayer '{self.name}' {self.levels} levels {self.matrix}>"
