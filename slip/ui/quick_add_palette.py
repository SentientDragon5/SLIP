"""Quick-add palette (Ctrl+Shift+A): search the layer types, their presets (Circle, Star...) and custom
layer templates, Enter adds."""

from dataclasses import dataclass

from PySide6.QtCore import Qt, QSize, QEvent
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLineEdit,
    QListWidget, QListWidgetItem, QLabel, QWidget
)
from slip.layers import discover_layer_types, is_menu_creatable
from slip.layers.custom_layer import CustomLayer
from slip.ui.icons import get_layer_pixmap
from slip.ui.theme import (
    COLOR_BG_PANEL, COLOR_BG_INPUT, COLOR_BG_ELEVATED, COLOR_BG_HOVER, COLOR_BORDER_FOCUS,
    COLOR_HIGHLIGHT, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY, COLOR_BORDER_LIGHT,
    COLOR_TEXT_INVERSE
)


PALETTE_STYLE = f"""
QDialog {{
    background-color: {COLOR_BG_PANEL};
    border: 1px solid {COLOR_BORDER_LIGHT};
    border-radius: 8px;
}}
QLineEdit {{
    background-color: {COLOR_BG_INPUT};
    color: {COLOR_TEXT_PRIMARY};
    border: 1px solid {COLOR_BORDER_FOCUS};
    border-radius: 6px;
    padding: 10px 14px;
    font-size: 15px;
    selection-background-color: {COLOR_HIGHLIGHT};
}}
QLineEdit:focus {{
    border: 1px solid {COLOR_HIGHLIGHT};
}}
QListWidget {{
    background-color: transparent;
    border: none;
    outline: none;
    padding: 4px;
}}
QListWidget::item {{
    padding: 8px 12px;
    border-radius: 4px;
    color: {COLOR_TEXT_PRIMARY};
    font-size: 13px;
}}
QListWidget::item:hover {{
    background-color: {COLOR_BG_HOVER};
}}
QListWidget::item:selected {{
    background-color: {COLOR_BG_ELEVATED};
    color: {COLOR_TEXT_INVERSE};
}}
"""


@dataclass(frozen=True)
class PaletteEntry:
    """One row: what it adds, how it is found, and what Enter does."""

    label: str
    category: str
    icon_class: type  # the layer class whose icon the row shows
    search_text: str  # lower case: class name and layer type
    add: object  # callable(main_window)


def layer_entry(layer_cls) -> PaletteEntry:
    def add(main_window):
        layer = layer_cls.create_layer(main_window)
        if layer:
            main_window.add_layer(layer)

    return PaletteEntry(
        layer_cls.MENU_LABEL.replace("&", "").strip(),
        " > ".join(part.replace("&", "").strip() for part in getattr(layer_cls, "MENU_PARENT", ())),
        layer_cls,
        " ".join((layer_cls.__name__, getattr(layer_cls, "LAYER_TYPE", ""), *layer_cls.SEARCH_TERMS)).lower(),
        add,
    )


def preset_entries(layer_cls) -> list[PaletteEntry]:
    """One row per preset of the class: Enter adds the layer named and set up as the preset."""
    category = layer_cls.MENU_LABEL.replace("&", "").strip()

    def adder(preset):
        return lambda main_window: main_window.add_layer(layer_cls.from_preset(preset))

    return [PaletteEntry(preset.name, category, layer_cls,
                         f"{preset.name} {layer_cls.__name__} {getattr(layer_cls, 'LAYER_TYPE', '')}".lower(),
                         adder(preset))
            for preset in layer_cls.PRESETS]


def typed_preset_entries(layer_cls, query: str) -> list[PaletteEntry]:
    """The preset the layer class makes from the typed text itself ("12 gon"), as a row that outranks the rest."""
    preset = layer_cls.parse_preset(query)
    if preset is None:
        return []
    return [PaletteEntry(preset.name, layer_cls.MENU_LABEL.replace("&", "").strip(), layer_cls, query,
                         lambda main_window: main_window.add_layer(layer_cls.from_preset(preset)))]


# New custom layers from slip/templates/, Python first: Enter on "custom" picks it.
CUSTOM_ENTRIES = (
    PaletteEntry("Custom (Python)", "Layer > Custom", CustomLayer, "custom python script",
                 lambda main_window: main_window.add_custom_layer(".py")),
    PaletteEntry("Custom (GLSL)", "Layer > Custom", CustomLayer, "custom glsl shader",
                 lambda main_window: main_window.add_custom_layer(".frag")),
)


def entry_score(query: str, entry: PaletteEntry) -> int:
    """How well `query` (lower case) matches an entry; 0 is no match."""
    label = entry.label.lower()
    if query == label:
        return 100
    if label.startswith(query):
        return 80
    if query in label:
        return 60
    if query in entry.search_text:
        return 40
    if query in entry.category.lower():
        return 20
    return 0


class LayerPaletteItemWidget(QWidget):
    """Row widget displaying the entry's icon, name, and breadcrumb category."""

    def __init__(self, entry: PaletteEntry, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 2, 8, 2)
        layout.setSpacing(10)

        self.icon_lbl = QLabel()
        self.icon_lbl.setFixedSize(16, 16)
        self.icon_lbl.setPixmap(get_layer_pixmap(entry.icon_class, COLOR_HIGHLIGHT, 16))
        layout.addWidget(self.icon_lbl)

        self.name_lbl = QLabel(entry.label)
        self.name_lbl.setStyleSheet(f"color: {COLOR_TEXT_PRIMARY}; font-size: 13px; font-weight: 500;")
        layout.addWidget(self.name_lbl, 1)

        if entry.category:
            cat_lbl = QLabel(entry.category)
            cat_lbl.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 11px;")
            layout.addWidget(cat_lbl)


class QuickAddCommandPalette(QDialog):
    """VS Code-style big search command palette for adding layers."""

    def __init__(self, main_window):
        super().__init__(main_window)
        self.main_window = main_window
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_DeleteOnClose, False)
        self.setStyleSheet(PALETTE_STYLE)
        self.setFixedWidth(620)

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(12, 12, 12, 12)
        self._layout.setSpacing(8)

        # Big Search Bar
        self.search_edit = QLineEdit(self)
        self.search_edit.setPlaceholderText("Type a layer name to add... (e.g. Exposure, Guides, Tint, Import)")
        self.search_edit.textChanged.connect(self._on_text_changed)
        self._layout.addWidget(self.search_edit)

        # Results List
        self.list_widget = QListWidget(self)
        self.list_widget.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list_widget.itemActivated.connect(self._on_item_activated)
        self._layout.addWidget(self.list_widget)

        # Initially hidden until user begins typing
        self.list_widget.hide()

    def show_palette(self):
        """Open palette centered near top of the main window."""
        self.search_edit.clear()
        self.list_widget.clear()
        self.list_widget.hide()
        self.adjustSize()

        # Position centered horizontally, ~70px down from window top
        parent_geo = self.main_window.geometry()
        x = parent_geo.x() + (parent_geo.width() - self.width()) // 2
        y = parent_geo.y() + 75
        self.move(x, y)

        self.show()
        self.raise_()
        self.activateWindow()
        self.search_edit.setFocus()

    def _on_text_changed(self, text: str):
        query = text.strip().lower()
        if not query:
            self.list_widget.clear()
            self.list_widget.hide()
            self.adjustSize()
            return

        layer_classes = [cls for cls in discover_layer_types() if is_menu_creatable(cls)]
        entries = [*CUSTOM_ENTRIES, *(layer_entry(cls) for cls in layer_classes),
                   *(entry for cls in layer_classes for entry in preset_entries(cls))]
        matches = [(score, entry) for entry in entries if (score := entry_score(query, entry)) > 0]
        matches += [(101, entry) for cls in layer_classes for entry in typed_preset_entries(cls, query)]
        matches.sort(key=lambda match: match[0], reverse=True)  # stable: ties keep the order above

        self.list_widget.clear()
        if not matches:
            item = QListWidgetItem("No matching layer types")
            item.setFlags(Qt.NoItemFlags)
            self.list_widget.addItem(item)
        else:
            for _, entry in matches:
                item = QListWidgetItem()
                item.setData(Qt.UserRole, entry)
                item.setSizeHint(QSize(0, 36))
                self.list_widget.addItem(item)
                row_widget = LayerPaletteItemWidget(entry, self.list_widget)
                self.list_widget.setItemWidget(item, row_widget)

            self.list_widget.setCurrentRow(0)

        self.list_widget.show()
        count = max(1, len(matches))
        self.list_widget.setFixedHeight(min(320, count * 38 + 12))
        self.adjustSize()

    def _on_item_activated(self, item: QListWidgetItem):
        entry = item.data(Qt.UserRole)
        if entry:
            self._add(entry)

    def _add(self, entry: PaletteEntry):
        self.close()
        entry.add(self.main_window)

    def keyPressEvent(self, event: QKeyEvent):
        key = event.key()
        if key == Qt.Key_Escape:
            self.close()
            event.accept()
            return

        if key in (Qt.Key_Return, Qt.Key_Enter):
            curr_item = self.list_widget.currentItem()
            if not curr_item and self.list_widget.count() > 0:
                curr_item = self.list_widget.item(0)
            if curr_item:
                entry = curr_item.data(Qt.UserRole)
                if entry:
                    self._add(entry)
                    event.accept()
                    return

        if key == Qt.Key_Down:
            curr = self.list_widget.currentRow()
            if curr < self.list_widget.count() - 1:
                self.list_widget.setCurrentRow(curr + 1)
            event.accept()
            return

        if key == Qt.Key_Up:
            curr = self.list_widget.currentRow()
            if curr > 0:
                self.list_widget.setCurrentRow(curr - 1)
            event.accept()
            return

        super().keyPressEvent(event)

    def changeEvent(self, event: QEvent):
        if event.type() == QEvent.ActivationChange:
            if not self.isActiveWindow():
                self.close()
        super().changeEvent(event)
