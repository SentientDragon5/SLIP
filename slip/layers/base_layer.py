"""
SLIP Layer System: Base Layer Definition with Transform and Metadata.
"""

from PySide6.QtCore import QObject, Signal


class BaseLayer(QObject):
    """Base class for all SLIP layer types, supporting inherent transform and metadata."""
    changed = Signal()

    # Modular Layer Metadata (Subclasses override)
    LAYER_TYPE = "Layer"
    FILE_EXTENSIONS = ()  # e.g. (".png",)
    CLI_FLAG = None       # e.g. "--import_png" (inferred if None)
    MENU_PARENT = None    # e.g. ("&File", "&Import")
    MENU_LABEL = None     # e.g. "&PNG"
    MENU_SHORTCUT = None

    def __init__(self, name: str = "Layer"):
        super().__init__()
        self.name = name
        self.visible = True
        self.opacity = 1.0
        self.blend_mode = "Normal"

        # Inherent Transform
        self.x = 0.0
        self.y = 0.0
        self.scale_x = 1.0
        self.scale_y = 1.0
        self.rotation = 0.0  # Degrees
        self.width = 0
        self.height = 0

    @property
    def is_valid(self) -> bool:
        """Whether this layer contains valid, renderable data."""
        return True

    @classmethod
    def from_file(cls, file_path: str):
        """Instantiate a layer from a file path. Return instance or None if invalid."""
        return cls(file_path=file_path)

    @classmethod
    def create_layer(cls, parent_widget=None):
        """Prompt user with interactive UI dialog to create a new layer."""
        return None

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

    def set_opacity(self, op: float):
        self.opacity = max(0.0, min(1.0, float(op)))
        self.changed.emit()

    def set_visible(self, vis: bool):
        self.visible = bool(vis)
        self.changed.emit()
