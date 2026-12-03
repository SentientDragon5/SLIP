"""Layer Reference: Godot-style class pages generated from layer metadata.

Lives in one dock. The class tree sits beside the page when the dock is wide
(e.g. tabbed with the Canvas, like Godot's help) and above it when narrow.
"""

import html
import json
import re

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QLineEdit, QSplitter, QTextBrowser, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from slip.layers.base_layer import BaseLayer
from slip.layers.reference import (
    child_classes, class_title, documented_classes, inheritance_chain, is_registered,
    layer_description, layer_markdown, own_actions, own_property_specs, own_yaml_field_specs,
    yaml_type, TYPE_NAMES,
)
from slip.ui.theme import (
    COLOR_BG_ELEVATED, COLOR_BG_INPUT, COLOR_BG_PANEL, COLOR_BORDER, COLOR_HIGHLIGHT,
    COLOR_INFO, COLOR_SUCCESS, COLOR_TEXT_MUTED, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY,
)

_TYPE_LINE = re.compile(r"^(\s*)(?:-\s+)?type:\s*['\"]?([\w-]+)")


# ----------------------------------------------------------------------
# F1 in the YAML editor
# ----------------------------------------------------------------------

def _indent(line: str) -> int:
    """Indent of a YAML line, treating a list dash as indentation."""
    match = re.match(r"^(\s*)(?:-\s+)?", line)
    return len(match.group(0))


def layer_type_at_line(lines: list[str], line_index: int) -> str | None:
    """YAML `type:` of the list entry (layer or output) containing `line_index`, or None.

    Climbs to the entry's `- ` start line at the cursor's depth (moving out a level
    whenever a shallower parent key appears), then reads that entry's `type:` key,
    which may come before or after the cursor.
    """
    if not 0 <= line_index < len(lines) or not lines[line_index].strip():
        return None
    depth = _indent(lines[line_index])
    for index in range(line_index, -1, -1):
        line = lines[index]
        if not line.strip() or _indent(line) > depth:
            continue
        depth = _indent(line)
        if line.lstrip().startswith("- "):
            return _entry_type(lines, index, depth)
    return None


def _entry_type(lines: list[str], start: int, depth: int) -> str | None:
    """The `type:` value among the keys of the list entry starting at `start`."""
    for index in range(start, len(lines)):
        line = lines[index]
        if not line.strip():
            continue
        if index > start and (_indent(line) < depth or (_indent(line) == depth and line.lstrip().startswith("- "))):
            return None  # left the entry
        match = _TYPE_LINE.match(line)
        if match and _indent(line) == depth:
            return match.group(2)
    return None


# ----------------------------------------------------------------------
# Page HTML
# ----------------------------------------------------------------------

def _class_link(layer_class) -> str:
    return (f'<a href="class:{layer_class.__name__}" style="color:{COLOR_HIGHLIGHT};'
            f' text-decoration:none;">{html.escape(class_title(layer_class))}</a>')


def _default_text(spec) -> str:
    value = spec.default
    return html.escape(value if isinstance(value, str) and value else json.dumps(value))


def _rule() -> str:
    """A subtle 1px divider in the border color."""
    return f'<hr style="background-color:{COLOR_BORDER}; color:{COLOR_BORDER}; height:1px; border:none;">'


def _section(title: str) -> str:
    return (f'<p style="margin-top:20px; margin-bottom:0px; font-size:15px; font-weight:600;'
            f' color:{COLOR_TEXT_PRIMARY};">{title}</p>{_rule()}')


def _properties_summary(specs) -> str:
    """Godot-style member table: type (right-aligned), name (links to its description), default."""
    header = (f'<tr><td align="right" width="80" style="color:{COLOR_TEXT_MUTED};">Type</td>'
              f'<td style="color:{COLOR_TEXT_MUTED};">Name</td>'
              f'<td style="color:{COLOR_TEXT_MUTED};">Default</td></tr>')
    rows = [header]
    for index, spec in enumerate(specs):
        background = COLOR_BG_ELEVATED if index % 2 else COLOR_BG_INPUT
        rows.append(
            f'<tr bgcolor="{background}">'
            f'<td align="right" width="80" style="color:{COLOR_SUCCESS};">{TYPE_NAMES[spec.kind]}</td>'
            f'<td><a href="#prop-{spec.name}" style="color:{COLOR_TEXT_PRIMARY}; text-decoration:none;">'
            f'{spec.name}</a></td>'
            f'<td style="color:{COLOR_INFO};">{_default_text(spec)}</td></tr>'
        )
    return f'<table width="100%" cellspacing="0" cellpadding="5">{"".join(rows)}</table>'


def _property_descriptions(specs) -> str:
    blocks = []
    for spec in specs:
        details = ""
        if spec.range_text:
            label = "Options" if spec.kind == "choice" else "Range"
            details = (f'<p style="margin:0 0 0 16px; color:{COLOR_TEXT_MUTED};">'
                       f'{label}: {html.escape(spec.range_text)}</p>')
        blocks.append(
            f'<a name="prop-{spec.name}"></a>'
            f'<p style="margin-top:14px; margin-bottom:2px;">'
            f'<span style="color:{COLOR_SUCCESS};">{TYPE_NAMES[spec.kind]}</span> '
            f'<b>{spec.name}</b> = <span style="color:{COLOR_INFO};">{_default_text(spec)}</span></p>'
            + details
            + f'<p style="margin:2px 0 6px 16px; color:{COLOR_TEXT_SECONDARY};">{html.escape(spec.description)}</p>'
        )
    return "".join(blocks)


def class_page_html(layer_class) -> str:
    """Godot-style reference page for one layer class (its own properties only)."""
    parts = [f'<p style="font-size:22px; font-weight:700; margin-bottom:6px;">'
             f'{html.escape(class_title(layer_class))}</p>']
    chain = inheritance_chain(layer_class)
    if chain:
        parts.append(f'<p style="margin:0;"><b style="color:{COLOR_TEXT_MUTED};">Inherits:</b> '
                     + " &lt; ".join(_class_link(cls) for cls in chain) + "</p>")
    children = child_classes(layer_class)
    if children:
        parts.append(f'<p style="margin:0;"><b style="color:{COLOR_TEXT_MUTED};">Inherited By:</b> '
                     + ", ".join(_class_link(cls) for cls in sorted(children, key=class_title)) + "</p>")
    if is_registered(layer_class):
        parts.append(f'<p style="margin:0;"><b style="color:{COLOR_TEXT_MUTED};">YAML type:</b> '
                     f'<code>{html.escape(yaml_type(layer_class))}</code></p>')

    parts += [_section("Description"),
              f'<p style="color:{COLOR_TEXT_SECONDARY};">{html.escape(layer_description(layer_class))}</p>']

    properties = own_property_specs(layer_class)
    fields = own_yaml_field_specs(layer_class)
    if properties:
        parts += [_section("Properties"), _properties_summary(properties)]
    if fields:
        parts += [_section("YAML Keys"), _properties_summary(fields)]
    if chain:
        parts.append(f'<p style="color:{COLOR_TEXT_MUTED}; margin-top:8px;">Also accepts the properties of '
                     + ", ".join(_class_link(cls) for cls in chain) + ".</p>")
    actions = own_actions(layer_class)
    if actions:
        rows = "".join(
            f'<tr><td width="90" style="color:{COLOR_SUCCESS};"><code>{html.escape(action.name)}</code></td>'
            f'<td style="color:{COLOR_TEXT_SECONDARY};"><b style="color:{COLOR_TEXT_PRIMARY};">'
            f'{html.escape(action.label)}</b>: {html.escape(action.description)}</td></tr>'
            for action in actions
        )
        parts += [_section("Actions"), f'<table width="100%" cellspacing="0" cellpadding="5">{rows}</table>']
    if properties or fields:
        parts += [_section("Property Descriptions"), _property_descriptions((*properties, *fields))]
    return f'<div style="color:{COLOR_TEXT_PRIMARY};">{"".join(parts)}</div>'


# ----------------------------------------------------------------------
# Widget
# ----------------------------------------------------------------------

class LayerReferencePanel(QWidget):
    """Class tree (inheritance) with search, beside the selected class's page."""

    WIDE_LAYOUT_MIN_WIDTH = 640  # below this the tree stacks above the page

    def __init__(self, parent=None):
        super().__init__(parent)
        self._classes = {cls.__name__: cls for cls in documented_classes()}
        self.current_class = BaseLayer

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search layers and properties")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._filter)
        layout.addWidget(self.search_edit)

        self.class_tree = QTreeWidget()
        self.class_tree.setHeaderHidden(True)
        self.class_tree.setIndentation(14)
        self._items: dict[type, QTreeWidgetItem] = {}
        self._add_tree_item(BaseLayer, self.class_tree.invisibleRootItem())
        self.class_tree.expandAll()
        self.class_tree.currentItemChanged.connect(self._on_tree_item)

        self.page = QTextBrowser()
        self.page.setOpenLinks(False)
        self.page.anchorClicked.connect(self._on_link)
        self.page.setStyleSheet(
            f"QTextBrowser {{ background: {COLOR_BG_PANEL}; color: {COLOR_TEXT_PRIMARY};"
            f" border: 1px solid {COLOR_BORDER}; border-radius: 4px; padding: 10px 14px; }}"
        )

        self.splitter = QSplitter(Qt.Vertical)
        self.splitter.addWidget(self.class_tree)
        self.splitter.addWidget(self.page)
        self.splitter.setSizes([160, 480])
        layout.addWidget(self.splitter, 1)

        self.show_layer(BaseLayer)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        orientation = Qt.Horizontal if self.width() >= self.WIDE_LAYOUT_MIN_WIDTH else Qt.Vertical
        if self.splitter.orientation() != orientation:
            self.splitter.setOrientation(orientation)
            self.splitter.setSizes([220, 800] if orientation == Qt.Horizontal else [160, 480])

    def _add_tree_item(self, layer_class, parent_item):
        item = QTreeWidgetItem(parent_item, [class_title(layer_class)])
        item.setData(0, Qt.UserRole, layer_class)
        item.setToolTip(0, layer_description(layer_class))
        self._items[layer_class] = item
        for child in sorted(child_classes(layer_class), key=class_title):
            self._add_tree_item(child, item)

    # Navigation -------------------------------------------------------

    def show_overview(self) -> None:
        self.show_layer(BaseLayer)

    def show_layer(self, layer_class) -> None:
        """Display `layer_class`'s page; classes without one show the base Layer page."""
        self.search_edit.clear()
        item = self._items.get(layer_class, self._items[BaseLayer])
        if self.class_tree.currentItem() is item:
            self._render(layer_class if layer_class in self._items else BaseLayer)
        else:
            self.class_tree.setCurrentItem(item)

    def show_layer_type(self, yaml_type_name: str) -> None:
        """Display the page whose YAML `type:` is `yaml_type_name`, else the base Layer page."""
        match = next(
            (cls for cls in self._items if is_registered(cls) and yaml_type(cls) == yaml_type_name), None
        )
        self.show_layer(match or BaseLayer)

    def _on_tree_item(self, item, _previous):
        if item is not None:
            self._render(item.data(0, Qt.UserRole))

    def _render(self, layer_class):
        self.current_class = layer_class
        self.page.setHtml(class_page_html(layer_class))

    def _on_link(self, url):
        target = url.toString()
        if target.startswith("class:"):
            self.show_layer(self._classes[target.split(":", 1)[1]])
        elif target.startswith("#"):
            self.page.scrollToAnchor(target[1:])

    def _filter(self, text: str):
        """Hide classes whose title, description and properties don't contain `text`."""
        needle = text.strip().lower()
        for layer_class, item in self._items.items():
            haystack = (class_title(layer_class) + " " + layer_markdown(layer_class)).lower()
            item.setHidden(bool(needle) and needle not in haystack)
        if needle:  # keep ancestors of matches visible so the tree stays navigable
            for item in self._items.values():
                if not item.isHidden():
                    parent = item.parent()
                    while parent is not None:
                        parent.setHidden(False)
                        parent = parent.parent()
