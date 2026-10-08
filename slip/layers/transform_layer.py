"""
SLIP Transform Layer: Abstract Base Class for Layers with Dimensions and Transform.
"""

from slip.layers.base_layer import BaseLayer


class TransformLayer(BaseLayer):
    """Abstract base layer with inherent dimensions, position, scale, and rotation."""

    def __init__(self, name: str = "Transform Layer"):
        super().__init__(name=name)
        self.width = 0
        self.height = 0
        self.x = 0.0
        self.y = 0.0
        self.scale_x = 1.0
        self.scale_y = 1.0
        self.rotation = 0.0  # Degrees

    def set_position(self, x: float, y: float):
        self.x = float(x)
        self.y = float(y)
        self.changed.emit()

    def set_scale(self, sx: float, sy: float):
        self.scale_x = float(sx)
        self.scale_y = float(sy)
        self.changed.emit()

    def set_rotation(self, deg: float):
        self.rotation = float(deg)
        self.changed.emit()
