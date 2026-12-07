"""Layer property metadata: one declaration per property, read by everything else.

Each layer class lists its properties in `PROPERTIES` (attributes serialized by
the generic YAML path) and, when it reads extra YAML keys itself, `YAML_FIELDS`.
Operations that compute values from the image are `Action`s in `ACTIONS`.
The inspector, YAML validation, the chat assistant's catalog, the Layer
Reference dock and docs/layers/ are all generated from these declarations.
"""

import re
from dataclasses import dataclass

PROPERTY_KINDS = ("float", "int", "bool", "color", "choice", "text", "font", "vector2", "list", "mapping",
                  "text_style")

_HEX_COLOR = re.compile(r"^#(?:[0-9A-Fa-f]{6}|[0-9A-Fa-f]{8})$")
_HDR_COLOR = re.compile(r"^Color\s*\(.*\)$", re.IGNORECASE)


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


@dataclass(frozen=True)
class Preset:
    """A named starting point for a new layer, declared in the class's PRESETS: typing its name
    in the quick-add palette adds the layer with that name and these YAML values."""

    name: str
    values: dict


@dataclass(frozen=True)
class Action:
    """An algorithmic operation a layer offers, declared once in the class's ACTIONS.

    It becomes an inspector button, an entry in the docs, and a step the chat
    assistant can request instead of guessing the values it computes. The layer
    method of the same name receives the image composited below the layer and
    returns a one-line summary of what it changed.
    """

    name: str
    label: str
    description: str


@dataclass(frozen=True)
class Prop:
    """Metadata for one layer property or YAML field."""

    name: str
    kind: str
    default: object = None
    description: str = ""
    min: float | None = None
    max: float | None = None
    step: float = 0.05
    decimals: int = 2
    suffix: str = ""
    choices: tuple = ()
    label: str = ""        # inspector label; defaults to the title-cased name
    check_text: str = ""   # caption beside a bool checkbox
    slider: bool = False   # float row with a synchronized slider
    section: str = ""      # inspector header shown before this property
    group: str = ""        # consecutive properties sharing a group share one linkable inspector row

    def __post_init__(self):
        if self.kind not in PROPERTY_KINDS:
            raise ValueError(f"Prop {self.name!r}: unknown kind {self.kind!r}")
        if self.kind == "choice" and not self.choices:
            raise ValueError(f"Prop {self.name!r}: a choice property needs choices")

    @property
    def display_label(self) -> str:
        return self.label or self.name.replace("_", " ").title()

    @property
    def range_text(self) -> str:
        """Human-readable accepted values, e.g. '-1 to 1' or 'Solid, Dashed'."""
        if self.kind == "choice":
            return ", ".join(str(choice) for choice in self.choices)
        if self.min is not None and self.max is not None:
            return f"{self.min:g} to {self.max:g}{self.suffix}"
        if self.min is not None:
            return f">= {self.min:g}{self.suffix}"
        if self.max is not None:
            return f"<= {self.max:g}{self.suffix}"
        return ""

    def validate(self, value) -> str | None:
        """Return a problem description when `value` is not acceptable, else None."""
        if self.kind in ("float", "int"):
            if not _is_number(value):
                return f"must be a number, got {value!r}"
            if self.kind == "int" and not float(value).is_integer():
                return f"must be a whole number, got {value!r}"
            if (self.min is not None and value < self.min) or (self.max is not None and value > self.max):
                return f"must be {self.range_text}, got {value!r}"
        elif self.kind == "bool":
            if not isinstance(value, bool):
                return f"must be true or false, got {value!r}"
        elif self.kind == "color":
            is_text = isinstance(value, str) and (_HEX_COLOR.match(value.strip()) or _HDR_COLOR.match(value.strip()))
            is_list = isinstance(value, list) and len(value) in (3, 4) and all(_is_number(v) for v in value)
            if not (is_text or is_list):
                return f"must be a color like '#RRGGBB', got {value!r}"
        elif self.kind == "choice":
            if value not in self.choices:
                return f"must be one of {self.range_text}, got {value!r}"
        elif self.kind in ("text", "font"):
            if not isinstance(value, str):
                return f"must be text, got {value!r}"
        elif self.kind == "vector2":
            is_pair = isinstance(value, list) and len(value) == 2 and all(_is_number(v) for v in value)
            if not (is_pair or _is_number(value)):
                return f"must be [x, y] numbers, got {value!r}"
        elif self.kind == "list":
            if not isinstance(value, list):
                return f"must be a list, got {value!r}"
        elif self.kind == "mapping":
            if not isinstance(value, dict):
                return f"must be a mapping, got {value!r}"
        elif self.kind == "text_style":
            from slip.layers.text_layer import style_problem  # local: text_layer imports this module

            return style_problem(value)
        return None

