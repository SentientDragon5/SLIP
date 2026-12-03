"""Layer Reference dock: searchable, Godot-style help generated from layer metadata."""

import re

from PySide6.QtWidgets import QWidget, QVBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QSplitter, QTextBrowser
from PySide6.QtCore import Qt

from slip.layers import discover_layer_types
from slip.layers.reference import layer_description, layer_markdown, reference_markdown, yaml_type
from slip.ui.theme import COLOR_BG_INPUT, COLOR_BORDER, COLOR_TEXT_PRIMARY

OVERVIEW_ITEM = "Common Properties"

_TYPE_LINE = re.compile(r"^(\s*)(?:-\s+)?type:\s*['\"]?([\w-]+)")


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


class LayerReferencePanel(QWidget):
    """Search box, layer list, and the selected layer's reference page."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._layer_classes = {cls.LAYER_TYPE: cls for cls in discover_layer_types()}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search layers and properties")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._filter)
        layout.addWidget(self.search_edit)

        splitter = QSplitter(Qt.Vertical)
        self.layer_list = QListWidget()
        self.layer_list.addItem(OVERVIEW_ITEM)
        for layer_type, layer_class in self._layer_classes.items():
            item = QListWidgetItem(layer_type)
            item.setToolTip(layer_description(layer_class))
            self.layer_list.addItem(item)
        self.layer_list.currentTextChanged.connect(self._show_page)
        splitter.addWidget(self.layer_list)

        self.page = QTextBrowser()
        self.page.setOpenExternalLinks(False)
        self.page.setStyleSheet(
            f"QTextBrowser {{ background: {COLOR_BG_INPUT}; color: {COLOR_TEXT_PRIMARY};"
            f" border: 1px solid {COLOR_BORDER}; border-radius: 4px; padding: 6px; }}"
        )
        splitter.addWidget(self.page)
        splitter.setSizes([140, 400])
        layout.addWidget(splitter, 1)

        self.layer_list.setCurrentRow(0)

    def show_overview(self) -> None:
        self._select(OVERVIEW_ITEM)

    def show_layer(self, layer_class) -> None:
        """Display `layer_class`'s page, or the overview for classes without one."""
        title = getattr(layer_class, "LAYER_TYPE", "")
        self._select(title if title in self._layer_classes else OVERVIEW_ITEM)

    def show_layer_type(self, yaml_type_name: str) -> None:
        """Display the page whose YAML `type:` is `yaml_type_name`, else the overview."""
        match = next(
            (cls for cls in self._layer_classes.values() if yaml_type(cls) == yaml_type_name), None
        )
        self.show_layer(match) if match else self.show_overview()

    def _select(self, title: str):
        self.search_edit.clear()
        self.layer_list.setCurrentItem(self.layer_list.findItems(title, Qt.MatchExactly)[0])

    def _show_page(self, title: str):
        if not title:
            return
        layer_class = self._layer_classes.get(title)
        if layer_class is None:
            markdown = reference_markdown().split("\n## ", 2)
            self.page.setMarkdown(markdown[0] + "\n## " + markdown[1])  # intro + common properties
        else:
            self.page.setMarkdown(layer_markdown(layer_class))

    def _filter(self, text: str):
        needle = text.strip().lower()
        for row in range(self.layer_list.count()):
            item = self.layer_list.item(row)
            layer_class = self._layer_classes.get(item.text())
            haystack = item.text().lower()
            if layer_class is not None:
                haystack += " " + layer_markdown(layer_class).lower()
            item.setHidden(bool(needle) and needle not in haystack)
