"""
SLIP Rect Layer: a filled rectangle with beveled corners (flat cuts to rounded).
"""


from slip.layers.filled_shape_layer import FilledShapeLayer
from slip.layers.properties import Preset, Prop

CORNERS = ("top_left", "top_right", "bottom_left", "bottom_right")  # reading order: the inspector grid
MAX_BEVEL_SEGMENTS = 64  # loop bound in shaders/rect.frag


class RectLayer(FilledShapeLayer):
    """A filled rectangle; its size defaults to the parent frame (the canvas)."""

    LAYER_TYPE = "Rect"
    ICON_NAME = "layer_rect"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round"><path d="M7 4h10l3 3v10l-3 3H7l-3-3V7z"/></svg>'
    CLI_FLAG = "--add_rect"
    MENU_PARENT = ("&Layer",)
    MENU_LABEL = "&Rect Layer"
    MENU_SHORTCUT = None
    GENERATOR_SHADER = "rect.frag"
    PROPERTIES = (
        *(Prop(f"bevel_{corner}", "float", 0.0,
               f"Size of the {corner.replace('_', '-')} corner bevel in pixels (clamped to half the short side).",
               min=0.0, max=10000.0, step=1.0, suffix=" px", label=corner.replace("_", " ").title(), group="Bevel")
          for corner in CORNERS),
        Prop("bevel_segments", "int", 1,
             "Straight segments across each beveled corner: 1 cuts it flat, more round it off.",
             min=1, max=MAX_BEVEL_SEGMENTS, step=1),
    )
    YAML_FIELDS = (
        Prop("bevel", "float", 0.0, "Shorthand for all four corner bevels at once (written when they are equal).",
             min=0.0, max=10000.0, step=1.0, suffix=" px"),
    )

    PRESETS = (
        Preset("Square", {"size": [256, 256]}),
        Preset("Rounded Rect", {"size": [320, 200], "bevel": 32, "bevel_segments": 8}),
        Preset("Pill", {"size": [320, 120], "bevel": 60, "bevel_segments": 12}),
    )

    def __init__(self, name: str = "Rect"):
        super().__init__(name=name)
        for corner in CORNERS:
            setattr(self, f"bevel_{corner}", 0.0)
        self.bevel_segments = 1

    def to_dict(self) -> dict:
        d = super().to_dict()
        bevels = {getattr(self, f"bevel_{corner}") for corner in CORNERS}
        all_edited = all(f"bevel_{corner}" in self.overridden_fields for corner in CORNERS)
        if len(bevels) == 1 and (bevels != {0.0} or all_edited):
            for corner in CORNERS:
                d.pop(f"bevel_{corner}", None)
            bevel = bevels.pop()
            d["bevel"] = int(bevel) if float(bevel).is_integer() else bevel
        return d

    def field_written(self, key: str, data: dict) -> bool:
        """The `bevel` shorthand writes every corner."""
        return key in data or (key.startswith("bevel_") and "bevel" in data)

    def update_from_dict(self, d: dict) -> bool:
        if "bevel" in d:  # shorthand: a corner's own key still wins
            d = {**{f"bevel_{corner}": d["bevel"] for corner in CORNERS}, **d}
        return super().update_from_dict(d)
