import os
from dataclasses import replace
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QColor

from slip.layers.blend import BLEND_MODES
from slip.layers.properties import Action, Preset, Prop


# Properties every layer has, handled by BaseLayer itself.
COMMON_PROPERTIES = (
    Prop("name", "text", "", "Unique layer name within its output; edits match layers by name."),
    Prop("type", "text", "", "Layer type identifier (see the layer list)."),
    Prop("visible", "bool", True, "Whether the layer contributes to the composite."),
    Prop("opacity", "float", 1.0, "Blend strength of the layer over the layers below.",
         min=0.0, max=1.0),
    Prop("blend_mode", "choice", "Normal", "How the layer combines with the layers below.",
         choices=BLEND_MODES),
)


def get_unique_layer_name(candidate_name: str, existing_names: list[str]) -> str:
    """`candidate_name`, or the next free number after it when taken: 'Exposure' -> 'Exposure 1',
    'Arm 1' -> 'Arm 2' (a trailing number counts up instead of gaining another), 'photo.png' -> 'photo 1.png'."""
    if candidate_name not in existing_names:
        return candidate_name

    base, ext = os.path.splitext(candidate_name)
    if not ext or len(ext) > 5:
        base, ext = candidate_name, ""
    stem, _, number = base.rpartition(" ")
    if stem and number.isdigit():
        base, counter = stem, int(number) + 1
    else:
        counter = 1
    taken = set(existing_names)
    while f"{base} {counter}{ext}" in taken:
        counter += 1
    return f"{base} {counter}{ext}"


BINDINGS_KEY = "$bindings"  # resolved layer dicts carry their variable bindings here (slip.core.variables)


BINDABLE_KINDS = ("float", "int", "bool", "color", "choice", "text_style")


def _component_spec(spec: Prop, index: int) -> Prop:
    """The Prop of one number of a pair field (vector2)."""
    default = spec.default[index] if isinstance(spec.default, (list, tuple)) else spec.default
    return Prop(spec.name, "float", default, spec.description, min=spec.min, max=spec.max,
                step=spec.step, decimals=spec.decimals, suffix=spec.suffix)


def layer_dict(layer: "BaseLayer") -> dict:
    """The layer's YAML dict, with `$variable` for every field bound to a project variable
    (a pair component writes `[$variable, 3]`)."""
    data = layer.to_dict()
    for key in sorted(layer.overridden_fields):  # edited fields keep their value even at the default
        if not layer.field_written(key, data):
            data[key] = layer.field_yaml_value(key)
    for path, variable_name in layer.bindings.items():
        key, _, component = path.partition(".")
        if not component:
            data[key] = f"${variable_name}"
            continue
        pair = data.get(key)
        if not isinstance(pair, list):
            attributes = type(layer).PAIR_FIELDS.get(key)
            pair = [getattr(layer, name) for name in attributes] if attributes else list(getattr(layer, key))
        pair = list(pair)
        pair[int(component)] = f"${variable_name}"
        data[key] = pair
    return data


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
        self.bindings: dict[str, str] = {}  # property -> project variable name (see slip.core.variables)
        # YAML keys the user edited: overrides even at their default value, until reset.
        # Replaced, never mutated: render snapshots share it.
        self.overridden_fields: frozenset[str] = frozenset()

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
        """Inspector controls generated from PROPERTIES and ACTIONS; override for custom layouts."""
        specs = self.property_specs()
        if not specs and not self.ACTIONS:
            return None
        from PySide6.QtWidgets import QVBoxLayout, QWidget
        from slip.ui.inspector_widgets import inspector_action_buttons, inspector_property_rows

        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        if specs:
            layout.addWidget(inspector_property_rows(self, specs, widget))
        if self.ACTIONS:
            layout.addWidget(inspector_action_buttons(self, widget))
        return widget

    # Attributes serialized by the generic YAML path (see slip.layers.properties).
    PROPERTIES: tuple[Prop, ...] = ()
    # Inherited PROPERTIES this class does not support: its YAML rejects them.
    REMOVED_PROPERTIES: tuple[str, ...] = ()
    # YAML pair keys and the two attributes they hold (TransformLayer: position -> x, y). Their
    # components bind to variables as '<key>.0' / '<key>.1' (see field_target).
    PAIR_FIELDS: dict[str, tuple[str, str]] = {}
    # YAML keys a subclass reads with its own code (e.g. 'position'), not attributes.
    YAML_FIELDS: tuple[Prop, ...] = ()
    # Canvas tools this layer offers when selected (slip.ui.canvas_tools.CanvasTool),
    # merged along the bases, parents first; each lives in the module of its layer.
    CANVAS_TOOLS: tuple = ()
    # Operations computed from the image below (see slip.layers.properties.Action).
    # Unlike PROPERTIES, a subclass's ACTIONS replace its parent's.
    ACTIONS: tuple[Action, ...] = ()
    # Extra names the quick-add palette finds this layer by (the Draw layer is also "paint layer").
    SEARCH_TERMS: tuple[str, ...] = ()
    # Named starting points offered by the quick-add palette (slip.layers.properties.Preset); not inherited.
    PRESETS: tuple[Preset, ...] = ()

    @classmethod
    def parse_preset(cls, query: str) -> Preset | None:
        """A preset made from what was typed in the quick-add palette ("12 gon"), or None; most layers have none."""
        return None

    @classmethod
    def from_preset(cls, preset: Preset) -> "BaseLayer":
        """A new layer named after `preset`, with its values."""
        return cls.from_dict({"name": preset.name, **preset.values})

    def apply_global_colors(self, color_1, color_2):
        """A layer just added takes the global Color 1 (fills) and Color 2 (outlines), QColors; most layers have neither."""

    def set_opacity(self, op: float):
        self.opacity = max(0.0, min(1.0, float(op)))
        self.changed.emit()

    def set_visible(self, vis: bool):
        self.visible = bool(vis)
        self.changed.emit()

    # ------------------------------------------------------------------
    # Overrides. A field is overridden once the user edits it (typing its default value
    # included) or while its value differs from its default; its reset arrow shows exactly
    # then, and YAML writes exactly those fields. Keys are YAML keys: a pair such as
    # 'position' is one key.
    # ------------------------------------------------------------------

    @classmethod
    def override_key(cls, key: str) -> str | None:
        """The YAML key an edit of `key` overrides (an attribute saved in a pair names the
        pair), or None when `key` is no editable field (name, type, children, paths)."""
        for pair_key, attributes in cls.PAIR_FIELDS.items():
            if key in attributes:
                return pair_key
        if key in cls.PAIR_FIELDS or key in ("visible", "opacity", "blend_mode") or key in cls._get_all_properties():
            return key
        return None

    def is_overridden(self, key: str) -> bool:
        return key in self.overridden_fields or self.field_written(key, self.to_dict())

    def field_written(self, key: str, data: dict) -> bool:
        """Whether the YAML dict `data` holds field `key` (a subclass may write it in a shorthand)."""
        return key in data

    def mark_override(self, key: str):
        """The user edited `key`: it stays an override, whatever its value, until reset."""
        override = self.override_key(key)
        if override is None:
            raise ValueError(f"{type(self).__name__} has no field {key!r} to override")
        if override not in self.overridden_fields:
            self.overridden_fields = self.overridden_fields | {override}
            self.changed.emit()

    def clear_override(self, key: str):
        """Reset arrow: `key` is no longer an override (the caller restores its default value)."""
        override = self.override_key(key)
        if override in self.overridden_fields:
            self.overridden_fields = self.overridden_fields - {override}
            self.changed.emit()

    def written_keys(self, d: dict):
        """The keys of `d` the YAML itself wrote (a subclass may fill others in before update_from_dict)."""
        return d.keys()

    def field_yaml_value(self, key: str):
        """The current value of a field as YAML writes it."""
        if key in self.PAIR_FIELDS:
            return [self._serialize_prop_value(getattr(self, attribute)) for attribute in self.PAIR_FIELDS[key]]
        return self._serialize_prop_value(getattr(self, key))

    @classmethod
    def _collect_specs(cls, attribute: str) -> tuple[Prop, ...]:
        """Merge Prop declarations along the MRO; a subclass redeclaring a name wins
        and REMOVED_PROPERTIES drops inherited ones."""
        specs: dict[str, Prop] = {}
        for base in reversed(cls.__mro__):
            for spec in base.__dict__.get(attribute, ()):
                specs[spec.name] = spec
            if attribute == "PROPERTIES":
                for name in base.__dict__.get("REMOVED_PROPERTIES", ()):
                    specs.pop(name)
        return tuple(specs.values())

    @classmethod
    def field_target(cls, path: str) -> tuple[str, int | None, Prop] | None:
        """What a field path names, for variable bindings: (attribute, list index or None, the Prop
        describing one value), or None when the path is no single bindable value.

        A path is a YAML key ('amount', 'opacity') or a key and a component of a pair
        ('position.0', 'pivot.1'). Attributes saved inside a pair bind only through it."""
        key, _, component = path.partition(".")
        index = int(component) if component in ("0", "1") else None
        if component and index is None:
            return None
        if key in cls.PAIR_FIELDS:
            if index is None:
                return None
            attribute = cls.PAIR_FIELDS[key][index]
            spec = cls.field_spec(attribute) or _component_spec(cls.field_spec(key), index)
            return attribute, None, replace(spec, name=path)
        if any(key in attributes for attributes in cls.PAIR_FIELDS.values()):
            return None
        spec = cls.field_spec(key)
        if spec is None or not hasattr(cls._get_default_instance(), key):
            return None
        if spec.kind == "vector2":
            return None if index is None else (key, index, replace(_component_spec(spec, index), name=path))
        if index is not None or spec.kind not in BINDABLE_KINDS:
            return None
        return key, None, spec

    def field_default(self, name: str):
        """The value a field resets to, as YAML writes it: the Prop default, unless the layer takes
        its defaults from elsewhere (a text layer's style)."""
        return self.field_spec(name).default

    @classmethod
    def canvas_tool_groups(cls) -> tuple[tuple, ...]:
        """Tool classes offered while this layer is selected, one group per class that declares
        CANVAS_TOOLS, base classes first (Transform's Move / Rotate / Scale, then the layer's own)."""
        groups, seen = [], set()
        for base in reversed(cls.__mro__):
            group = tuple(tool for tool in base.__dict__.get("CANVAS_TOOLS", ()) if tool not in seen)
            seen.update(group)
            if group:
                groups.append(group)
        return tuple(groups)

    @classmethod
    def canvas_tools(cls) -> tuple:
        """Every tool class of canvas_tool_groups(), in order."""
        return tuple(tool for group in cls.canvas_tool_groups() for tool in group)

    @classmethod
    def property_specs(cls) -> tuple[Prop, ...]:
        """Metadata for every serialized attribute of this layer class."""
        return cls._collect_specs("PROPERTIES")

    @classmethod
    def yaml_field_specs(cls) -> tuple[Prop, ...]:
        """Metadata for every YAML key this class reads with its own code."""
        return cls._collect_specs("YAML_FIELDS")

    @classmethod
    def _get_all_properties(cls) -> tuple:
        """Names of every serialized attribute of this layer class."""
        return tuple(spec.name for spec in cls.property_specs())

    @classmethod
    def field_spec(cls, key: str) -> Prop | None:
        """Metadata for any key a YAML entry of this class may contain, or None."""
        for spec in (*COMMON_PROPERTIES, *cls.property_specs(), *cls.yaml_field_specs()):
            if spec.name == key:
                return spec
        return None

    @classmethod
    def yaml_keys(cls) -> frozenset:
        """Every key a YAML entry for this layer class may contain. Attributes saved
        inside a pair (x and y in 'position') are written only through the pair."""
        paired = {attribute for attributes in cls.PAIR_FIELDS.values() for attribute in attributes}
        return frozenset(
            spec.name for spec in (*COMMON_PROPERTIES, *cls.property_specs(), *cls.yaml_field_specs())
            if spec.name not in paired
        )

    def clone(self) -> "BaseLayer":
        """Create a deep copy of this layer without copying Qt signal bindings."""
        new_l = self.__class__(name=self.name)
        new_l.visible = self.visible
        new_l.opacity = self.opacity
        new_l.blend_mode = self.blend_mode
        new_l.bindings = dict(self.bindings)
        new_l.overridden_fields = self.overridden_fields
        for prop in self._get_all_properties():
            val = getattr(self, prop, None)
            if hasattr(val, "copy") and callable(val.copy):
                setattr(new_l, prop, val.copy())
            elif isinstance(val, QColor):
                setattr(new_l, prop, QColor(val))
            else:
                setattr(new_l, prop, val)
        return new_l

    @classmethod
    def _get_default_instance(cls) -> "BaseLayer":
        """Return a cached default instance of this layer class for Godot-style override comparison."""
        cache = getattr(BaseLayer, "_DEFAULT_INSTANCES", None)
        if cache is None:
            cache = {}
            BaseLayer._DEFAULT_INSTANCES = cache
        if cls not in cache:
            cache[cls] = cls()
        return cache[cls]

    @staticmethod
    def _serialize_prop_value(val):
        """Serialize a property value to its clean YAML-friendly representation."""
        if isinstance(val, QColor):
            if val.alpha() < 255:
                return f"#{val.red():02X}{val.green():02X}{val.blue():02X}{val.alpha():02X}"
            return val.name().upper()
        elif hasattr(val, "copy_string"):
            return val.copy_string()
        elif isinstance(val, float):
            return round(val, 4)
        elif isinstance(val, (int, bool, str)):
            return val
        return val

    def to_dict(self) -> dict:
        """Serialize layer attributes to a clean dictionary, storing only overridden parameters."""
        default_inst = self._get_default_instance()
        d = {
            "name": self.name,
            "type": getattr(self, "LAYER_TYPE", "layer").lower().replace(" ", "_"),
        }
        if bool(self.visible) != bool(default_inst.visible):
            d["visible"] = bool(self.visible)
        if abs(float(self.opacity) - float(default_inst.opacity)) > 1e-4:
            d["opacity"] = round(float(self.opacity), 3)
        if str(self.blend_mode) != str(default_inst.blend_mode):
            d["blend_mode"] = str(self.blend_mode)

        for prop in self._get_all_properties():
            val = getattr(self, prop, None)
            def_val = getattr(default_inst, prop, None)
            ser_val = self._serialize_prop_value(val)
            ser_def = self._serialize_prop_value(def_val)
            if isinstance(ser_val, float) and isinstance(ser_def, (int, float)):
                if abs(ser_val - float(ser_def)) <= 1e-4:
                    continue
            elif isinstance(ser_val, str) and isinstance(ser_def, str) and ser_val.startswith("#") and ser_def.startswith("#"):
                if ser_val.upper() == ser_def.upper():
                    continue
            elif ser_val == ser_def:
                continue
            d[prop] = ser_val
        return d

    def update_from_dict(self, d: dict) -> bool:
        """Update existing layer attributes in-place from dictionary. Missing keys reset to class defaults."""
        default_inst = self._get_default_instance()
        changed = False
        if "name" in d and d["name"] != self.name:
            self.name = str(d["name"])
            changed = True

        new_vis = bool(d.get("visible", default_inst.visible))
        if new_vis != self.visible:
            self.visible = new_vis
            changed = True

        new_op = max(0.0, min(1.0, float(d.get("opacity", default_inst.opacity))))
        if abs(new_op - self.opacity) > 1e-4:
            self.opacity = new_op
            changed = True

        new_blend = str(d.get("blend_mode", default_inst.blend_mode))
        if new_blend != self.blend_mode:
            self.blend_mode = new_blend
            changed = True

        for prop in self._get_all_properties():
            cur_val = getattr(self, prop, None)
            if prop in d:
                new_val = d[prop]
            else:
                def_val = getattr(default_inst, prop, None)
                new_val = QColor(def_val) if isinstance(def_val, QColor) else (def_val.copy() if hasattr(def_val, "copy") and callable(def_val.copy) else def_val)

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

        bindings = dict(d.get(BINDINGS_KEY, {}))
        if bindings != self.bindings:
            self.bindings = bindings
            changed = True

        # Every field the YAML writes is an override: YAML holds overrides only.
        overridden = frozenset(filter(None, (self.override_key(key) for key in self.written_keys(d))))
        if overridden != self.overridden_fields:
            self.overridden_fields = overridden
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

