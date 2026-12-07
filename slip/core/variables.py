"""
SLIP project variables: named values (Float, Int, Bool, Color, Text Style) layer fields bind to.

A variable is an item of a variable group in the project YAML:

    Variables:
    - name: glow
      type: float
      value: 0.75

and any layer field holding one value references it as `$glow` (a pair
component too: `position: [$glow, 0]`; see BaseLayer.field_target). On load the
reference resolves to the variable's value and the layer remembers the binding
(`layer.bindings`, field path -> variable name); saving writes `$glow` back.
Changing a variable pushes its value into every bound field, converted to the
field (numbers are clamped to its range, an Int picks a dropdown's choice by
index), so rendering only ever sees values.

A Text Style variable's value is a mapping of text style fields (font, size,
color, outline, shadow; see slip.layers.text_layer). A text layer's `style:
$title` binds to it, and the style's fields become the layer's defaults.
"""

import re
from dataclasses import dataclass

from PySide6.QtGui import QColor

from slip.layers.base_layer import BINDINGS_KEY
from slip.layers.properties import Prop

# YAML type -> label shown in the UI
VARIABLE_KINDS = {"float": "Float", "int": "Int", "bool": "Bool", "color": "Color", "text_style": "Text Style"}
VARIABLE_DEFAULTS = {"float": 0.0, "int": 0, "bool": False, "color": "#FFFFFF", "text_style": {}}
# Field (Prop) kind -> the variable kinds that can drive it
_BINDS_TO = {"float": ("float", "int"), "int": ("int", "float"), "bool": ("bool",), "color": ("color",),
             "choice": ("int",), "text_style": ("text_style",)}
VARIABLE_GROUP = "Variables"
_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


@dataclass
class ProjectVariable:
    name: str
    kind: str
    value: object
    group: str = VARIABLE_GROUP

    def to_dict(self) -> dict:
        return {"name": self.name, "type": self.kind, "value": self.value}


def value_problem(kind: str, value) -> str | None:
    """Why `value` is not a valid `kind` variable value, or None."""
    return Prop("value", kind).validate(value)


def name_problem(name) -> str | None:
    if not isinstance(name, str) or not _NAME.match(name):
        return f"variable names are letters, digits and _ (not starting with a digit), got {name!r}"
    return None


def normalized_value(kind: str, value):
    """A valid value in its stored form: floats as float, colors as '#RRGGBB[AA]', a text style
    as the fields that differ from their defaults (a new mapping)."""
    if kind == "text_style":
        from slip.layers.text_layer import normalized_style

        return normalized_style(value)
    if kind == "float":
        return float(value)
    if kind == "int":
        return int(value)
    if kind == "bool":
        return bool(value)
    color = QColor(value) if isinstance(value, (str, QColor)) else QColor(*[int(channel) for channel in value])
    return color.name().upper() if color.alpha() == 255 else f"#{color.red():02X}{color.green():02X}{color.blue():02X}{color.alpha():02X}"


def unique_variable_name(base: str, existing: list[str]) -> str:
    """`base`, else `base_2`, `base_3`, ... (names stay valid references)."""
    name, counter = base, 1
    while name in existing:
        counter += 1
        name = f"{base}_{counter}"
    return name


def reference_name(value) -> str | None:
    """'glow' for the field value '$glow', else None."""
    if isinstance(value, str) and value.startswith("$"):
        return value[1:].strip()
    return None


def binding_problem(layer_class, path: str, variable: ProjectVariable | None, name: str) -> str | None:
    """Why the field `path` of `layer_class` cannot reference the variable `name`, or None."""
    if variable is None:
        return f"references the unknown variable ${name}"
    target = layer_class.field_target(path)
    if target is None:
        return "cannot reference a variable"
    kind = target[2].kind
    if variable.kind not in _BINDS_TO[kind]:
        return f"is {'an enum (set it with an Int)' if kind == 'choice' else kind}; ${name} is {variable.kind}"
    return None


def field_references(key: str, value) -> list[tuple[str, str]]:
    """(field path, variable name) for every `$name` in a YAML value: the value itself or pair items."""
    if isinstance(value, list):
        return [(f"{key}.{index}", reference_name(item)) for index, item in enumerate(value)
                if reference_name(item) is not None]
    name = reference_name(value)
    return [(key, name)] if name is not None else []


def variable_for_field(spec: Prop, value) -> tuple[str, object]:
    """(variable kind, value) for a new variable made from a field holding `value`: the kind that
    field binds to first (a dropdown gives an Int: its choice's index)."""
    if spec.kind not in _BINDS_TO:
        raise ValueError(f"A {spec.kind} field cannot reference a variable")
    kind = _BINDS_TO[spec.kind][0]
    if spec.kind == "choice":
        value = tuple(spec.choices).index(value)
    return kind, normalized_value(kind, value)


def field_value(spec: Prop, value):
    """A variable's value as the field `spec` stores it in YAML: numbers clamped to the field's
    range (one variable can drive fields with different ranges), an Int index picking a choice."""
    if spec.kind in ("float", "int"):
        value = float(value)
        if spec.min is not None:
            value = max(spec.min, value)
        if spec.max is not None:
            value = min(spec.max, value)
        return int(round(value)) if spec.kind == "int" else value
    if spec.kind == "choice":
        choices = tuple(spec.choices)
        return choices[max(0, min(len(choices) - 1, int(value)))]
    if spec.kind == "bool":
        return bool(value)
    if spec.kind == "text_style":
        return dict(value)
    return value  # color: '#RRGGBB[AA]'


def variables_from_groups(data: dict) -> dict[str, ProjectVariable]:
    """The valid variables of a hierarchical project dict, by name (first one wins)."""
    variables = {}
    for group_name, group_value in data.items():
        items = group_value if isinstance(group_value, list) else (
            group_value.get("variables", []) if isinstance(group_value, dict) else [])
        for item in items if isinstance(items, list) else []:
            if not isinstance(item, dict):
                continue
            kind = str(item.get("type", "")).lower()
            name = item.get("name")
            if kind not in VARIABLE_KINDS or name_problem(name) or name in variables:
                continue
            value = item.get("value", VARIABLE_DEFAULTS[kind])
            if value_problem(kind, value):
                continue
            variables[name] = ProjectVariable(name, kind, normalized_value(kind, value), str(group_name))
    return variables


def resolve_references(layer_dicts: list, variables: dict[str, ProjectVariable]) -> list:
    """Copies of the layer dicts with every resolvable `$name` replaced by the variable's value
    as the field stores it, and the bindings recorded under BINDINGS_KEY (group children too).
    A reference that does not resolve stays as written: validation reports it, and a layer
    that reads it fails loudly (a script placeholder keeps it verbatim)."""
    from slip.layers import layer_class_for_dict

    resolved = []
    for layer_dict in layer_dicts:
        if not isinstance(layer_dict, dict):
            resolved.append(layer_dict)
            continue
        layer_class = layer_class_for_dict(layer_dict)
        copy, bindings = {}, {}
        for key, value in layer_dict.items():
            if key == "layers" and isinstance(value, list):
                copy[key] = resolve_references(value, variables)
                continue
            copy[key] = list(value) if isinstance(value, list) else value
            for path, name in field_references(key, value):
                if layer_class is None or binding_problem(layer_class, path, variables.get(name), name):
                    continue
                converted = field_value(layer_class.field_target(path)[2], variables[name].value)
                if "." in path:
                    copy[key][int(path.rpartition(".")[2])] = converted
                else:
                    copy[key] = converted
                bindings[path] = name
        copy[BINDINGS_KEY] = bindings
        resolved.append(copy)
    return resolved


def set_bound_value(layer, path: str, value):
    """Write a variable's value into the layer field at `path`, typed like the field."""
    attribute, index, spec = type(layer).field_target(path)
    value = field_value(spec, value)
    current = getattr(layer, attribute)
    if index is not None:
        pair = list(current)
        pair[index] = type(pair[index])(value)
        value = pair
    elif isinstance(current, QColor):
        value = QColor(value)
    elif hasattr(current, "to_qcolor"):
        from slip.ui.field_editors import Color
        value = Color.from_any(value)
    elif isinstance(current, bool):
        value = bool(value)
    elif isinstance(current, int):
        value = int(round(value))
    elif isinstance(current, float):
        value = float(value)
    setattr(layer, attribute, value)
