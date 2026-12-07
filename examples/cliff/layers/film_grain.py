import numpy as np
from slip.layers.custom_layer import CustomLayer
from slip.layers.properties import Prop

class FilmGrainLayer(CustomLayer):
    """Adds procedural monochrome film grain to the image."""

    LAYER_TYPE = "film_grain"
    PROPERTIES = (
        Prop("amount", "float", 0.15, "Strength of the film grain.", min=0.0, max=1.0),
    )

    def process(self, rgba):
        h, w = rgba.shape[:2]
        rgba[..., :3] += np.random.normal(0.0, self.amount, (h, w, 1)).astype(np.float32)
        return rgba
