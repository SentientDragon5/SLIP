"""Layer reference generated from Prop declarations.

One source, three readers: the chat assistant (`layer_catalog_text`), the
in-editor Layer Reference dock (`layer_markdown`), and docs/layers.md
(`reference_markdown`, written by `python -m slip.layers.reference`).
"""

import json
from pathlib import Path

from slip.layers import discover_layer_types
from slip.layers.base_layer import COMMON_PROPERTIES, BaseLayer
from slip.layers.properties import Prop

DOCS_PATH = Path(__file__).resolve().parents[2] / "docs" / "layers.md"


def yaml_type(layer_class: type[BaseLayer]) -> str:
    """The `type:` value SLIP writes for this layer class (some classes override it)."""
    return layer_class._get_default_instance().to_dict()["type"]


def layer_description(layer_class: type[BaseLayer]) -> str:
    """First paragraph of the class docstring."""
    doc = (layer_class.__doc__ or "").strip()
    return " ".join(doc.split("\n\n")[0].split())


def _format_value(value) -> str:
    return json.dumps(value) if not isinstance(value, str) else value or '""'


def _prop_line(spec: Prop) -> str:
    """Compact one-line form for the chat prompt."""
    details = [spec.kind, f"default {_format_value(spec.default)}"]
    if spec.range_text:
        details.insert(1, spec.range_text)
    return f"    {spec.name} ({', '.join(details)}): {spec.description}"


def layer_catalog_text() -> str:
    """Every layer type, its properties, ranges and defaults, for the LLM prompt."""
    lines = ["Every layer accepts:"]
    lines += [_prop_line(spec) for spec in COMMON_PROPERTIES]
    for layer_class in discover_layer_types():
        lines.append(f"- {yaml_type(layer_class)}: {layer_description(layer_class)}")
        specs = (*layer_class.property_specs(), *layer_class.yaml_field_specs())
        lines += [_prop_line(spec) for spec in specs] or ["    (no properties)"]
    return "\n".join(lines)


def _table(specs) -> str:
    rows = ["| Property | Type | Default | Range | Description |", "|---|---|---|---|---|"]
    for spec in specs:
        rows.append(
            f"| `{spec.name}` | {spec.kind} | `{_format_value(spec.default)}` "
            f"| {spec.range_text or '-'} | {spec.description} |"
        )
    return "\n".join(rows)


def layer_markdown(layer_class: type[BaseLayer]) -> str:
    """Reference page for one layer type."""
    parts = [f"## {layer_class.LAYER_TYPE}", "", f"YAML type: `{yaml_type(layer_class)}`", "",
             layer_description(layer_class), ""]
    properties = layer_class.property_specs()
    fields = layer_class.yaml_field_specs()
    if properties:
        parts += [_table(properties), ""]
    if fields:
        parts += ["Additional YAML keys:", "", _table(fields), ""]
    if not properties and not fields:
        parts += ["No properties beyond the common ones.", ""]
    return "\n".join(parts)


def reference_markdown() -> str:
    """The complete layer reference (docs/layers.md)."""
    parts = [
        "# SLIP Layer Reference",
        "",
        "Generated from the layer classes by `python -m slip.layers.reference`; do not edit by hand.",
        "",
        "Project YAML omits properties that equal their defaults.",
        "",
        "## Common properties",
        "",
        "Every layer accepts these keys.",
        "",
        _table(COMMON_PROPERTIES),
        "",
    ]
    parts += [layer_markdown(layer_class) for layer_class in discover_layer_types()]
    return "\n".join(parts)


if __name__ == "__main__":
    DOCS_PATH.parent.mkdir(parents=True, exist_ok=True)
    DOCS_PATH.write_text(reference_markdown(), encoding="utf-8")
    print(f"Wrote {DOCS_PATH}")
