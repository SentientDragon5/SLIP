"""
Layer blend modes. The order is the GPU blend shader's u_blend_mode index
(`_QUAD_FRAGMENT_SHADER` in slip/core/gpu_engine.py).
"""

BLEND_MODES: tuple[str, ...] = (
    "Normal",
    "Multiply",
    "Screen",
    "Overlay",
    "Darken",
    "Lighten",
    "Difference",
    "Add",  # backdrop + source, clamped (linear dodge)
    "Subtract",  # backdrop - source, clamped at black
    "Clip",  # keep the backdrop only where this layer has alpha
)
