import os
import time
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QImage, QPainter, QColor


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
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"><rect x="3" y="3" width="18" height="18" rx="2" ry="2"/><circle cx="8.5" cy="8.5" r="1.5" fill="{color}"/><polyline points="21 15 16 10 5 21"/></svg>'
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

    LAYER_PROPERTIES = ()

    def apply(self, img):
        """Apply adjustment layer transformation to composite image (no-op for non-adjustment layers)."""
        return img

    def render(self, target: QImage, render_child_fn=None):
        """Render layer into target QImage."""
        self.apply(target)

    def set_opacity(self, op: float):
        self.opacity = max(0.0, min(1.0, float(op)))
        self.changed.emit()

    def set_visible(self, vis: bool):
        self.visible = bool(vis)
        self.changed.emit()

    @classmethod
    def _get_all_properties(cls) -> tuple:
        """Collect LAYER_PROPERTIES from all base classes in MRO."""
        props = []
        for base in reversed(cls.__mro__):
            for p in getattr(base, "LAYER_PROPERTIES", ()):
                if p not in props:
                    props.append(p)
        return tuple(props)

    def clone(self) -> "BaseLayer":
        """Create a deep copy of this layer without copying Qt signal bindings."""
        new_l = self.__class__(name=self.name)
        new_l.visible = self.visible
        new_l.opacity = self.opacity
        new_l.blend_mode = self.blend_mode
        for prop in self._get_all_properties():
            val = getattr(self, prop, None)
            if hasattr(val, "copy") and callable(val.copy):
                setattr(new_l, prop, val.copy())
            elif isinstance(val, QColor):
                setattr(new_l, prop, QColor(val))
            else:
                setattr(new_l, prop, val)
        return new_l

    def to_dict(self) -> dict:
        """Serialize layer attributes to a clean dictionary for YAML and undo snapshots."""
        d = {
            "name": self.name,
            "type": getattr(self, "LAYER_TYPE", "layer").lower().replace(" ", "_"),
            "visible": bool(self.visible),
            "opacity": round(float(self.opacity), 3),
            "blend_mode": str(self.blend_mode),
        }
        for prop in self._get_all_properties():
            val = getattr(self, prop, None)
            if isinstance(val, QColor):
                if val.alpha() < 255:
                    d[prop] = f"#{val.red():02X}{val.green():02X}{val.blue():02X}{val.alpha():02X}"
                else:
                    d[prop] = val.name().upper()
            elif hasattr(val, "copy_string"):
                d[prop] = val.copy_string()
            elif isinstance(val, float):
                d[prop] = round(val, 4)
            elif isinstance(val, (int, bool, str)):
                d[prop] = val
        return d

    def update_from_dict(self, d: dict) -> bool:
        """Update existing layer attributes in-place from dictionary. Returns True if modified."""
        changed = False
        if "name" in d and d["name"] != self.name:
            self.name = str(d["name"])
            changed = True
        if "visible" in d and bool(d["visible"]) != self.visible:
            self.visible = bool(d["visible"])
            changed = True
        if "opacity" in d and abs(float(d["opacity"]) - self.opacity) > 1e-4:
            self.opacity = max(0.0, min(1.0, float(d["opacity"])))
            changed = True
        if "blend_mode" in d and d["blend_mode"] != self.blend_mode:
            self.blend_mode = str(d["blend_mode"])
            changed = True

        for prop in self._get_all_properties():
            if prop in d:
                cur_val = getattr(self, prop, None)
                new_val = d[prop]
                if isinstance(cur_val, QColor) or hasattr(cur_val, "to_qcolor"):
                    from slip.ui.field_editors import Color
                    parsed_col = Color.from_any(new_val)
                    c = parsed_col.to_qcolor() if isinstance(cur_val, QColor) else parsed_col
                    if c != cur_val:
                        setattr(self, prop, c)
                        changed = True
                elif isinstance(cur_val, float):
                    f = float(new_val)
                    if abs(f - cur_val) > 1e-4:
                        setattr(self, prop, f)
                        changed = True
                elif isinstance(cur_val, int) and not isinstance(cur_val, bool):
                    i = int(new_val)
                    if i != cur_val:
                        setattr(self, prop, i)
                        changed = True
                elif isinstance(cur_val, bool):
                    b = bool(new_val)
                    if b != cur_val:
                        setattr(self, prop, b)
                        changed = True
                elif cur_val != new_val:
                    setattr(self, prop, new_val)
                    changed = True

        if changed:
            self.changed.emit()
        return changed

    @classmethod
    def from_dict(cls, d: dict) -> "BaseLayer":
        """Instantiate layer from dictionary."""
        name = d.get("name", getattr(cls, "LAYER_TYPE", "Layer"))
        layer = cls(name=name)
        layer.update_from_dict(d)
        return layer

