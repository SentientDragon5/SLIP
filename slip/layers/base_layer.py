import os
import time
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QImage, QPainter


BLEND_MODES = {
    "Normal": QPainter.CompositionMode_SourceOver,
    "Multiply": QPainter.CompositionMode_Multiply,
    "Screen": QPainter.CompositionMode_Screen,
    "Overlay": QPainter.CompositionMode_Overlay,
    "Darken": QPainter.CompositionMode_Darken,
    "Lighten": QPainter.CompositionMode_Lighten,
}


def get_composition_mode(name: str) -> QPainter.CompositionMode:
    """Map blend mode string to QPainter composition mode enum."""
    return BLEND_MODES.get(name, QPainter.CompositionMode_SourceOver)


def get_unique_layer_name(candidate_name: str, existing_names: list[str], max_attempts: int = 10000) -> str:
    """Generate a unique layer name with safe upper-bound escape condition.
    1st: 'Exposure'
    2nd: 'Exposure 1'
    3rd: 'Exposure 2'
    """
    if candidate_name not in existing_names:
        return candidate_name

    base, ext = os.path.splitext(candidate_name)
    if not ext or len(ext) > 5:
        base = candidate_name
        ext = ""

    for counter in range(1, max_attempts + 1):
        new_name = f"{base} {counter}{ext}"
        if new_name not in existing_names:
            return new_name

    return f"{base}_{int(time.time())}{ext}"


class BaseLayer(QObject):
    """Base class for all SLIP layer types (raster, adjustment, vector, etc.)."""
    changed = Signal()

    # Modular Layer Registration Metadata
    LAYER_TYPE = "Layer"
    ICON_NAME = "layer_image"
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

    def create_inspector_widget(self, parent=None):
        """Create and return a QWidget containing layer-specific inspector controls."""
        return None

    def apply(self, img):
        """Apply adjustment layer transformation to composite image (no-op for non-adjustment layers)."""
        return img

    def render(self, target: QImage, render_child_fn=None):
        """Render layer into target QImage.
        Default implementation dispatches to self.apply(target) for adjustment layers.
        Subclasses override to perform custom drawing or recursive compositing.
        """
        if hasattr(self, "apply"):
            self.apply(target)

    def set_opacity(self, op: float):
        self.opacity = max(0.0, min(1.0, float(op)))
        self.changed.emit()

    def set_visible(self, vis: bool):
        self.visible = bool(vis)
        self.changed.emit()
