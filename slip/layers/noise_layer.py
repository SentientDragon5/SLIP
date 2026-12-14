"""
SLIP Noise Layer: gradients, value, Perlin, simplex and Voronoi noise, with
fractal octaves, domain warp and seamless tiling, mapped between two colors.

The formulas live in shaders/noise.frag. Lattice randomness comes from a PCG
integer hash of the cell and seed, so a seed gives the same noise on every GPU.
"""

from PySide6.QtGui import QColor

from slip.layers.procedural_layer import ProceduralLayer
from slip.layers.properties import Prop

GRADIENT_TYPES = ("Linear Gradient", "Radial Gradient", "Angular Gradient", "Diamond Gradient")
NOISE_TYPES = (*GRADIENT_TYPES, "Value", "Perlin", "Simplex", "Voronoi", "Voronoi Edges")
FRACTAL_TYPES = ("None", "fBM", "Ridged", "Ping-Pong")
DISTANCE_METRICS = ("Euclidean", "Manhattan", "Chebyshev", "Minkowski")
MAX_OCTAVES = 8

class NoiseLayer(ProceduralLayer):
    """Procedural noise or gradient mapped from `color_low` (0) to `color_high` (1).

    Noise is laid out in cells: `frequency` cells span the frame's short side.
    Gradients span the frame and ignore frequency, fractal and distortion.
    Move, rotate and scale the noise with the layer's transform; `wrap` decides what
    shows outside the frame, and `infinite` generates it everywhere.
    """

    LAYER_TYPE = "Noise"
    ICON_NAME = "layer_noise"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8" cy="8" r="1.2" fill="{color}"/><circle cx="15" cy="7" r="1.2" fill="{color}"/><circle cx="11" cy="12" r="1.2" fill="{color}"/><circle cx="17" cy="15" r="1.2" fill="{color}"/><circle cx="7" cy="16" r="1.2" fill="{color}"/></svg>'
    CLI_FLAG = "--add_noise"
    MENU_PARENT = ("&Layer",)
    MENU_LABEL = "&Noise Layer"
    MENU_SHORTCUT = None
    GENERATOR_SHADER = "noise.frag"
    PROPERTIES = (
        Prop("noise_type", "choice", "Perlin", "Gradient or noise algorithm.", choices=NOISE_TYPES, label="Type"),
        Prop("seed", "int", 0, "Different seeds give different noise with the same settings.", min=0, max=1_000_000, step=1),
        Prop("frequency", "float", 4.0, "Noise cells across the frame's short side.", min=0.01, max=1000.0, step=0.1),
        Prop("fractal", "choice", "fBM", "How octaves combine: fBM sums them, Ridged folds each into sharp ridges, "
             "Ping-Pong bounces each into bands. None uses one octave.", choices=FRACTAL_TYPES),
        Prop("octaves", "int", 4, "Layers of finer noise added on top.", min=1, max=MAX_OCTAVES, step=1),
        Prop("lacunarity", "float", 2.0, "Frequency multiplier from one octave to the next.", min=1.0, max=8.0, step=0.1),
        Prop("gain", "float", 0.5, "Strength multiplier from one octave to the next (roughness).", min=0.0, max=1.0),
        Prop("distortion", "float", 0.0, "Domain warp: displaces the lookup by noise, in cells.", min=0.0, max=10.0, step=0.1),
        Prop("jitter", "float", 1.0, "Voronoi: how far feature points stray from their cell centers.", min=0.0, max=1.0),
        Prop("distance_metric", "choice", "Euclidean", "Voronoi: how distance to feature points is measured.",
             choices=DISTANCE_METRICS),
        Prop("minkowski_exponent", "float", 0.5, "Voronoi with Minkowski distance: the exponent (1 is Manhattan, 2 is "
             "Euclidean; below 1 gives star-shaped cells).", min=0.1, max=32.0, step=0.1),
        Prop("normalize", "bool", False, "Stretch each octave of Perlin and Simplex noise to fill 0 to 1 "
             "(they cluster around the middle otherwise; the other types already fill it).", check_text="Normalize"),
        Prop("seamless", "bool", False, "Tile across the frame (frequency is rounded to whole cells; exact when "
             "lacunarity is a whole number). Simplex tiles by cross-fading shifted copies, which softens its contrast "
             "toward the middle of each tile.", check_text="Tile"),
        Prop("invert", "bool", False, "Swap the low and high ends.", check_text="Invert"),
        Prop("infinite", "bool", False, "Generate everywhere instead of inside the frame: no size and no wrap; "
             "position, rotation and scale still move the noise, and frequency counts cells across the "
             "canvas's short side.", check_text="Infinite"),
        Prop("color_low", "color", "#000000", "Color at 0."),
        Prop("color_high", "color", "#FFFFFF", "Color at 1."),
    )

    def __init__(self, name: str = "Noise"):
        super().__init__(name=name)
        self.noise_type = "Perlin"
        self.seed = 0
        self.frequency = 4.0
        self.fractal = "fBM"
        self.octaves = 4
        self.lacunarity = 2.0
        self.gain = 0.5
        self.distortion = 0.0
        self.jitter = 1.0
        self.distance_metric = "Euclidean"
        self.minkowski_exponent = 0.5
        self.normalize = False
        self.seamless = False
        self.invert = False
        self.infinite = False
        self.color_low = QColor("#000000")
        self.color_high = QColor("#FFFFFF")

    def has_frame(self) -> bool:
        return not self.infinite

