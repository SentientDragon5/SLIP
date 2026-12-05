"""Layer reference generated from Prop declarations.

One source, three readers: the chat assistant (`layer_catalog_text`), the
in-editor Layer Reference dock, and the Godot-style class pages in docs/layers/
(`reference_pages`, written by `python -m slip.layers.reference`).
"""

import json
import re
from pathlib import Path

from slip.layers import discover_layer_types
from slip.layers.base_layer import COMMON_PROPERTIES, BaseLayer
from slip.layers.properties import Action, Prop

DOCS_DIR = Path(__file__).resolve().parents[2] / "docs" / "layers"
INDEX_PAGE = "README.md"  # GitHub shows it when the folder is opened

# Godot-style type names for property kinds.
TYPE_NAMES = {
    "float": "float", "int": "int", "bool": "bool", "color": "Color", "choice": "String",
    "text": "String", "font": "String", "text_style": "TextStyle", "vector2": "Vector2", "list": "Array", "mapping": "Dictionary",
}


def documented_classes() -> list[type[BaseLayer]]:
    """Every layer class with a reference page: registered types plus their base classes."""
    classes: list[type[BaseLayer]] = []
    for layer_class in discover_layer_types():
        for base in reversed(layer_class.__mro__):
            if isinstance(base, type) and issubclass(base, BaseLayer) and base not in classes:
                classes.append(base)
    return classes


def class_title(layer_class: type[BaseLayer]) -> str:
    """Display name: the class's own LAYER_TYPE (else its class name), split into
    capitalized words, e.g. 'BlackPoint' -> 'Black Point', 'guides' -> 'Guides'."""
    name = layer_class.__dict__.get("LAYER_TYPE") or layer_class.__name__
    words = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name).split()
    return " ".join(word[:1].upper() + word[1:] for word in words)


def parent_class(layer_class: type[BaseLayer]) -> type[BaseLayer] | None:
    return next((base for base in layer_class.__bases__ if issubclass(base, BaseLayer)), None)


def inheritance_chain(layer_class: type[BaseLayer]) -> list[type[BaseLayer]]:
    """Ancestors from the direct parent up to BaseLayer."""
    chain, current = [], parent_class(layer_class)
    while current is not None:
        chain.append(current)
        current = parent_class(current)
    return chain


def child_classes(layer_class: type[BaseLayer]) -> list[type[BaseLayer]]:
    return [cls for cls in documented_classes() if parent_class(cls) is layer_class]


def own_property_specs(layer_class: type[BaseLayer]) -> tuple[Prop, ...]:
    """Properties this class declares itself (BaseLayer's are the common ones)."""
    own = tuple(layer_class.__dict__.get("PROPERTIES", ()))
    return (*COMMON_PROPERTIES, *own) if layer_class is BaseLayer else own


def own_yaml_field_specs(layer_class: type[BaseLayer]) -> tuple[Prop, ...]:
    return tuple(layer_class.__dict__.get("YAML_FIELDS", ()))


def own_actions(layer_class: type[BaseLayer]) -> tuple[Action, ...]:
    """Actions this class declares itself (a subclass's ACTIONS replace its parent's)."""
    return tuple(layer_class.__dict__.get("ACTIONS", ()))


def is_registered(layer_class: type[BaseLayer]) -> bool:
    """True for layer types that can appear in YAML (have a `type:` value)."""
    return layer_class in discover_layer_types()


def yaml_type(layer_class: type[BaseLayer]) -> str:
    """The `type:` value SLIP writes for this layer class (some classes override it)."""
    return layer_class._get_default_instance().to_dict()["type"]


def _docstring_paragraphs(layer_class: type[BaseLayer]) -> list[str]:
    doc = (layer_class.__doc__ or "").strip()
    return [" ".join(paragraph.split()) for paragraph in doc.split("\n\n") if paragraph.strip()]


def layer_description(layer_class: type[BaseLayer]) -> str:
    """First paragraph of the class docstring (the brief description)."""
    paragraphs = _docstring_paragraphs(layer_class)
    return paragraphs[0] if paragraphs else ""


def _format_value(value) -> str:
    return json.dumps(value) if not isinstance(value, str) else value or '""'


def _prop_line(spec: Prop) -> str:
    """Compact one-line form for the chat prompt."""
    details = [spec.kind, f"default {_format_value(spec.default)}"]
    if spec.range_text:
        details.insert(1, spec.range_text)
    return f"    {spec.name} ({', '.join(details)}): {spec.description}"


def layer_catalog_text() -> str:
    """Every layer type, its properties, ranges, defaults and actions, for the LLM prompt."""
    lines = ["Every layer accepts:"]
    lines += [_prop_line(spec) for spec in COMMON_PROPERTIES]
    for layer_class in discover_layer_types():
        lines.append(f"- {yaml_type(layer_class)}: {layer_description(layer_class)}")
        specs = (*layer_class.property_specs(), *layer_class.yaml_field_specs())
        lines += [_prop_line(spec) for spec in specs] or ["    (no properties)"]
        lines += [f"    action {action.name}: {action.description}" for action in layer_class.ACTIONS]
    return "\n".join(lines)


# ----------------------------------------------------------------------
# Class pages (docs/layers/), modeled on Godot's class reference
# ----------------------------------------------------------------------

def page_name(layer_class: type[BaseLayer]) -> str:
    """File name of a class page, e.g. 'class_brightness_contrast.md'."""
    return "class_" + "_".join(class_title(layer_class).lower().split()) + ".md"


def _page_link(layer_class: type[BaseLayer]) -> str:
    return f"[{class_title(layer_class)}]({page_name(layer_class)})"


def _default_code(spec: Prop) -> str:
    return f"`{_format_value(spec.default)}`"


def _anchor(spec: Prop) -> str:
    return f"property-{spec.name.replace('_', '-')}"


def _summary_table(specs) -> list[str]:
    rows = ["| Type | Name | Default |", "|---:|---|---|"]
    rows += [
        f"| {TYPE_NAMES[spec.kind]} | [{spec.name}](#{_anchor(spec)}) | {_default_code(spec)} |"
        for spec in specs
    ]
    return rows


def _description_blocks(specs) -> list[str]:
    lines: list[str] = []
    for index, spec in enumerate(specs):
        if index:
            lines += ["---", ""]
        lines += [
            f'<a id="{_anchor(spec)}"></a>',
            "",
            f"{TYPE_NAMES[spec.kind]} **{spec.name}** = {_default_code(spec)}",
            "",
        ]
        if spec.range_text:
            label = "Options" if spec.kind == "choice" else "Range"
            lines += [f"- {label}: {spec.range_text}", ""]
        lines += [spec.description, ""]
    return lines


def layer_markdown(layer_class: type[BaseLayer]) -> str:
    """Godot-style class page: only the properties the class declares itself."""
    lines = [f"# {class_title(layer_class)}", ""]
    chain = inheritance_chain(layer_class)
    if chain:
        lines += ["**Inherits:** " + " **<** ".join(_page_link(cls) for cls in chain), ""]
    children = child_classes(layer_class)
    if children:
        lines += ["**Inherited By:** " + ", ".join(_page_link(cls) for cls in children), ""]
    if is_registered(layer_class):
        lines += [f"**YAML type:** `{yaml_type(layer_class)}`", ""]
    paragraphs = _docstring_paragraphs(layer_class)
    lines += [paragraphs[0] if paragraphs else "", ""]
    if len(paragraphs) > 1:
        lines += ["## Description", ""]
        for paragraph in paragraphs[1:]:
            lines += [paragraph, ""]

    properties = own_property_specs(layer_class)
    fields = own_yaml_field_specs(layer_class)
    lines += ["## Properties", ""]
    if properties:
        lines += [*_summary_table(properties), ""]
    else:
        lines += ["No properties of its own.", ""]
    if chain:
        lines += ["Also accepts the properties of " + ", ".join(_page_link(cls) for cls in chain) + ".", ""]
    removed = layer_class.__dict__.get("REMOVED_PROPERTIES", ())
    if removed:
        lines += ["Does not accept " + ", ".join(f"`{name}`" for name in removed) + ".", ""]
    if fields:
        lines += ["## YAML Keys", "", "Written in project YAML but edited elsewhere in the editor.", ""]
        lines += [*_summary_table(fields), ""]
    actions = own_actions(layer_class)
    if actions:
        lines += [
            "## Actions", "",
            "Computed from the image below the layer. Run one from the inspector button, or ask",
            "the chat assistant, which requests actions instead of guessing their results.", "",
            "| Action | Button | Description |", "|---|---|---|",
            *[f"| `{action.name}` | {action.label} | {action.description} |" for action in actions], "",
        ]
    if properties or fields:
        lines += ["## Property Descriptions", "", *_description_blocks((*properties, *fields))]
    return "\n".join(lines).rstrip() + "\n"


def _index_markdown() -> str:
    lines = [
        "# SLIP Layer Reference",
        "",
        "Generated from the layer classes by `python -m slip.layers.reference`; do not edit by hand.",
        "",
        "Every layer in a project's YAML has a `type:` and accepts the properties of its class",
        "and of the classes it inherits from. Project YAML omits properties that equal their",
        "defaults. The same pages open inside SLIP with F1.",
        "",
        "## Classes",
        "",
    ]

    def add_tree(layer_class: type[BaseLayer], depth: int):
        type_note = f" (`{yaml_type(layer_class)}`)" if is_registered(layer_class) else ""
        lines.append(f"{'  ' * depth}- {_page_link(layer_class)}{type_note}: {layer_description(layer_class)}")
        for child in sorted(child_classes(layer_class), key=class_title):
            add_tree(child, depth + 1)

    add_tree(BaseLayer, 0)
    return "\n".join(lines) + "\n"


def reference_pages() -> dict[str, str]:
    """Every docs/layers/ file name and its content."""
    pages = {INDEX_PAGE: _index_markdown()}
    pages.update({page_name(cls): layer_markdown(cls) for cls in documented_classes()})
    return pages


def write_reference_pages(directory: Path = DOCS_DIR):
    """Write the pages and delete class pages of layers that no longer exist."""
    directory.mkdir(parents=True, exist_ok=True)
    pages = reference_pages()
    for stale in directory.glob("class_*.md"):
        if stale.name not in pages:
            stale.unlink()
    for name, content in pages.items():
        (directory / name).write_text(content, encoding="utf-8")


if __name__ == "__main__":
    write_reference_pages()
    print(f"Wrote {DOCS_DIR}")
