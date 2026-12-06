"""
A SLIP custom layer in Python. SLIP shows it in the inspector and saves it in the
project YAML like a built-in layer.

process() gets the image below as a NumPy float32 array of shape (height, width, 4):
R, G, B, A in [0, 1] with straight alpha, top row first. Return an array of the
same shape. SLIP clips the result to [0, 1] and mixes it with the image below by
the layer's opacity, so process() does not handle opacity.

Each Prop in PROPERTIES is a field in the inspector and a YAML key, read in
process() as self.<name>. Kinds: float, int, bool, color (a QColor), choice (with
choices=(...)) and text.

After editing, press Reload in the layer's inspector. SLIP asks you to trust the
file again because its code changed: Python layers run with your permissions.
"""

import numpy as np

from slip.layers.custom_layer import CustomLayer
from slip.layers.properties import Prop


class MyLayer(CustomLayer):
    """Warms the image: pushes red up and blue down."""

    LAYER_TYPE = "My Layer"  # the YAML type is lower case with underscores: my_layer
    PROPERTIES = (
        Prop("warmth", "float", 0.2, "How far red goes up and blue goes down.", min=0.0, max=1.0),
    )

    def process(self, rgba: np.ndarray) -> np.ndarray:
        rgba[..., 0] += self.warmth * 0.2  # red
        rgba[..., 2] -= self.warmth * 0.2  # blue
        return rgba
