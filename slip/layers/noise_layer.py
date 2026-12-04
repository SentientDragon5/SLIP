"""
SLIP Noise Layer: gradients, value, Perlin, simplex and Voronoi noise, with
fractal octaves, domain warp and seamless tiling, mapped between two colors.

Every formula exists twice, here in NumPy and in shaders/noise.frag, kept line
for line alike. Lattice randomness comes from a PCG integer hash of the cell and
seed, so a seed gives the same noise on the CPU and the GPU.
"""

import numpy as np
from PySide6.QtGui import QColor

from slip.layers.procedural_layer import ProceduralLayer, premultiplied_rgba
from slip.layers.properties import Prop

GRADIENT_TYPES = ("Linear Gradient", "Radial Gradient", "Angular Gradient", "Diamond Gradient")
NOISE_TYPES = (*GRADIENT_TYPES, "Value", "Perlin", "Simplex", "Voronoi", "Voronoi Edges")
FRACTAL_TYPES = ("None", "fBM", "Ridged", "Ping-Pong")
DISTANCE_METRICS = ("Euclidean", "Manhattan", "Chebyshev")
MAX_OCTAVES = 8

_UINT = np.uint32


def _pcg(value: np.ndarray) -> np.ndarray:
    """PCG hash of uint32 values (mirrors pcg() in noise.frag)."""
    state = value * _UINT(747796405) + _UINT(2891336453)
    word = ((state >> ((state >> _UINT(28)) + _UINT(4))) ^ state) * _UINT(277803737)
    return (word >> _UINT(22)) ^ word


def _as_uint(integers: np.ndarray) -> np.ndarray:
    """Two's-complement wrap of whole-number floats, like GLSL uint(int(x))."""
    return (integers.astype(np.int64) & 0xFFFFFFFF).astype(_UINT)


def _cell_hash(cell_x, cell_y, seed: int) -> np.ndarray:
    seed_hash = _pcg(np.array([seed & 0xFFFFFFFF], dtype=_UINT))[0]
    return _pcg(_as_uint(cell_x) ^ _pcg(_as_uint(cell_y) ^ seed_hash))


def _unit(hashed: np.ndarray) -> np.ndarray:
    return hashed.astype(np.float64) / 4294967296.0


def _wrap(cell, period):
    """Cell index modulo the period (no wrap when the period is 0)."""
    return cell - period * np.floor(cell / period) if period > 0 else cell


def _fade(t):
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def _value(x, y, seed, period_x, period_y):
    cell_x, cell_y = np.floor(x), np.floor(y)
    fx, fy = x - cell_x, y - cell_y

    def corner(dx, dy):
        return _unit(_cell_hash(_wrap(cell_x + dx, period_x), _wrap(cell_y + dy, period_y), seed))

    u, v = _fade(fx), _fade(fy)
    top = corner(0, 0) + (corner(1, 0) - corner(0, 0)) * u
    bottom = corner(0, 1) + (corner(1, 1) - corner(0, 1)) * u
    return top + (bottom - top) * v


def _perlin(x, y, seed, period_x, period_y):
    cell_x, cell_y = np.floor(x), np.floor(y)
    fx, fy = x - cell_x, y - cell_y

    def corner(dx, dy):
        angle = _unit(_cell_hash(_wrap(cell_x + dx, period_x), _wrap(cell_y + dy, period_y), seed)) * 2.0 * np.pi
        return np.cos(angle) * (fx - dx) + np.sin(angle) * (fy - dy)

    u, v = _fade(fx), _fade(fy)
    top = corner(0, 0) + (corner(1, 0) - corner(0, 0)) * u
    bottom = corner(0, 1) + (corner(1, 1) - corner(0, 1)) * u
    return np.clip((top + (bottom - top) * v) * 0.70710678 + 0.5, 0.0, 1.0)


_SKEW = 0.36602540378443865  # (sqrt(3) - 1) / 2
_UNSKEW = 0.21132486540518713  # (3 - sqrt(3)) / 6


def _simplex(x, y, seed, _period_x, _period_y):
    """2D simplex noise (Gustavson's layout); does not tile."""
    skew = (x + y) * _SKEW
    cell_x, cell_y = np.floor(x + skew), np.floor(y + skew)
    unskew = (cell_x + cell_y) * _UNSKEW
    x0, y0 = x - (cell_x - unskew), y - (cell_y - unskew)
    step_x = np.where(x0 > y0, 1.0, 0.0)
    step_y = 1.0 - step_x
    total = np.zeros_like(x)
    for dx, dy, ox, oy in (
        (0.0, 0.0, x0, y0),
        (step_x, step_y, x0 - step_x + _UNSKEW, y0 - step_y + _UNSKEW),
        (1.0, 1.0, x0 - 1.0 + 2.0 * _UNSKEW, y0 - 1.0 + 2.0 * _UNSKEW),
    ):
        angle = _unit(_cell_hash(cell_x + dx, cell_y + dy, seed)) * 2.0 * np.pi
        falloff = np.maximum(0.5 - ox * ox - oy * oy, 0.0)
        total += falloff**4 * (np.cos(angle) * ox + np.sin(angle) * oy)
    return np.clip(total * 35.0 + 0.5, 0.0, 1.0)


def _voronoi_distances(x, y, seed, period_x, period_y, jitter, metric):
    """(nearest, second nearest) feature point distances."""
    cell_x, cell_y = np.floor(x), np.floor(y)
    fx, fy = x - cell_x, y - cell_y
    nearest = np.full_like(x, 8.0)
    second = np.full_like(x, 8.0)
    for dy in (-1.0, 0.0, 1.0):
        for dx in (-1.0, 0.0, 1.0):
            hashed = _cell_hash(_wrap(cell_x + dx, period_x), _wrap(cell_y + dy, period_y), seed)
            point_x = dx + 0.5 + jitter * (_unit(hashed) - 0.5)
            point_y = dy + 0.5 + jitter * (_unit(_pcg(hashed)) - 0.5)
            off_x, off_y = np.abs(point_x - fx), np.abs(point_y - fy)
            if metric == "Manhattan":
                distance = off_x + off_y
            elif metric == "Chebyshev":
                distance = np.maximum(off_x, off_y)
            else:
                distance = np.hypot(off_x, off_y)
            second = np.where(distance < nearest, nearest, np.minimum(second, distance))
            nearest = np.minimum(nearest, distance)
    return nearest, second


def _round_half_up(value: float) -> float:
    """Like GLSL floor(x + 0.5) (np.round rounds halves to even)."""
    return float(np.floor(value + 0.5))


def _ping_pong(value):
    return 1.0 - np.abs(np.mod(value, 2.0) - 1.0)


class NoiseLayer(ProceduralLayer):
    """Procedural noise or gradient mapped from `color_low` (0) to `color_high` (1).

    Noise is laid out in cells: `frequency` cells span the frame's short side.
    Gradients span the frame and ignore frequency, fractal and distortion.
    Move, rotate and scale the noise with the layer's transform; `wrap` decides what
    shows outside the frame, and `infinite` generates it everywhere."""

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
        Prop("seamless", "bool", False, "Tile across the frame (Value, Perlin and Voronoi; frequency is rounded to "
             "whole cells; exact when lacunarity is a whole number). Simplex does not tile.", check_text="Tile"),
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
        self.seamless = False
        self.invert = False
        self.infinite = False
        self.color_low = QColor("#000000")
        self.color_high = QColor("#FFFFFF")

    def has_frame(self) -> bool:
        return not self.infinite

    # ------------------------------------------------------------------
    # The field (mirrors noise.frag)
    # ------------------------------------------------------------------

    def _gradient(self, local_x, local_y, frame_w, frame_h):
        half_w, half_h = frame_w / 2.0, frame_h / 2.0
        radius = min(half_w, half_h)
        cx, cy = (local_x - half_w) / radius, (local_y - half_h) / radius
        if self.noise_type == "Linear Gradient":
            return np.clip(local_x / frame_w, 0.0, 1.0)
        if self.noise_type == "Radial Gradient":
            return np.clip(np.hypot(cx, cy), 0.0, 1.0)
        if self.noise_type == "Angular Gradient":
            return np.mod(np.arctan2(cx, -cy) / (2.0 * np.pi), 1.0)  # 0 up, clockwise
        return np.clip(np.abs(cx) + np.abs(cy), 0.0, 1.0)  # Diamond

    def _base(self, x, y, seed, period_x, period_y):
        """One octave in 0..1."""
        if self.noise_type == "Value":
            return _value(x, y, seed, period_x, period_y)
        if self.noise_type == "Perlin":
            return _perlin(x, y, seed, period_x, period_y)
        if self.noise_type == "Simplex":
            return _simplex(x, y, seed, period_x, period_y)
        nearest, second = _voronoi_distances(x, y, seed, period_x, period_y, self.jitter, self.distance_metric)
        if self.noise_type == "Voronoi":
            return np.clip(nearest, 0.0, 1.0)
        if self.noise_type == "Voronoi Edges":
            return np.clip(second - nearest, 0.0, 1.0)
        raise ValueError(f"noise_type must be one of {', '.join(NOISE_TYPES)}, got {self.noise_type!r}")

    def field(self, local_x, local_y, frame_w, frame_h) -> np.ndarray:
        """The noise or gradient value (0..1) at layer-local points."""
        if self.noise_type in GRADIENT_TYPES:
            value = self._gradient(local_x, local_y, frame_w, frame_h)
            return 1.0 - value if self.invert else value
        if self.seamless:
            short_side = min(frame_w, frame_h)
            period_x = max(1.0, _round_half_up(frame_w / short_side * self.frequency))
            period_y = max(1.0, _round_half_up(frame_h / short_side * self.frequency))
            x = local_x / frame_w * period_x
            y = local_y / frame_h * period_y
        else:
            period_x = period_y = 0.0
            scale = self.frequency / min(frame_w, frame_h)
            x = local_x * scale
            y = local_y * scale
        if self.distortion > 0.0:
            warp_x = _value(x + 17.13, y + 3.71, self.seed + 101, period_x, period_y)
            warp_y = _value(x + 5.29, y + 41.37, self.seed + 211, period_x, period_y)
            x = x + self.distortion * (warp_x - 0.5)
            y = y + self.distortion * (warp_y - 0.5)

        octaves = 1 if self.fractal == "None" else self.octaves
        total, amplitude, weight, multiplier = np.zeros_like(x), 1.0, 0.0, 1.0
        for octave in range(octaves):
            octave_period_x = _round_half_up(period_x * multiplier)
            octave_period_y = _round_half_up(period_y * multiplier)
            ratio_x = octave_period_x / period_x if period_x > 0 else multiplier
            ratio_y = octave_period_y / period_y if period_y > 0 else multiplier
            value = self._base(x * ratio_x, y * ratio_y, self.seed + octave, octave_period_x, octave_period_y)
            if self.fractal == "Ridged":
                value = 1.0 - np.abs(2.0 * value - 1.0)
            elif self.fractal == "Ping-Pong":
                value = _ping_pong(value * 2.0)
            total += value * amplitude
            weight += amplitude
            amplitude *= self.gain
            multiplier *= self.lacunarity
        value = total / weight
        return 1.0 - value if self.invert else value

    def generate(self, local_x, local_y, frame_w, frame_h, pixels_per_unit):
        value = self.field(local_x, local_y, frame_w, frame_h)[..., None]
        low, high = premultiplied_rgba(self.color_low), premultiplied_rgba(self.color_high)
        return low + (high - low) * value
