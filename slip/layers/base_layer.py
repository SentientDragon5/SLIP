"""
SLIP Layer System: Base Layer Definition (No Inherent Transform).
"""

from PySide6.QtCore import QObject, Signal


class BaseLayer(QObject):
    """Base class for all SLIP layer types (raster, adjustment, vector, etc.)."""
    changed = Signal()

    # Modular Layer Registration Metadata
    LAYER_TYPE = "Layer"
    FILE_EXTENSIONS = ()
    CLI_FLAG = None
    MENU_PARENT = None
    MENU_LABEL = None
    MENU_SHORTCUT = None

    def __init__(self, name: str = "Layer"):
        super().__init__()
        self.name = name
        self.visible = True
        self.opacity = 1.0
        self.blend_mode = "Normal"

    @property
    def is_valid(self) -> bool:
        """Whether this layer contains valid, renderable data."""
        return True

    @classmethod
    def from_file(cls, file_path: str):
        """Instantiate layer from file if supported, or return None."""
        return None

    @classmethod
    def create_layer(cls, parent_widget=None):
        """Interactive or default layer creation."""
        return cls()

    def apply(self, img):
        """Apply adjustment layer transformation to composite image (no-op for non-adjustment layers)."""
        return img

    def set_opacity(self, op: float):
        self.opacity = max(0.0, min(1.0, float(op)))
        self.changed.emit()

    def set_visible(self, vis: bool):
        self.visible = bool(vis)
        self.changed.emit()
