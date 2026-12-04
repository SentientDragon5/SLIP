"""
SLIP Quick-Add Layer Command Palette: VS Code-Style Searchable Dialog (Ctrl+Shift+A).
Features:
- Large, prominent search input matching VS Code Ctrl+Shift+P aesthetic
- Dynamic filtering across all discovered BaseLayer subclasses
- Results hidden until user begins typing to keep UI clean
- Keyboard-first interaction (Up/Down navigation, Enter to add first/selected match, Esc to cancel)
"""

import os
from PySide6.QtCore import Qt, QPoint, QSize, QEvent
from PySide6.QtGui import QKeyEvent, QColor, QFont
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLineEdit,
    QListWidget, QListWidgetItem, QLabel, QWidget
)
from slip.layers import discover_layer_types, is_menu_creatable
from slip.ui.icons import get_layer_pixmap
from slip.ui.theme import (
    COLOR_BG_PANEL, COLOR_BG_INPUT, COLOR_BG_ELEVATED, COLOR_BG_HOVER,
    COLOR_BORDER, COLOR_BORDER_FOCUS, COLOR_HIGHLIGHT,
    COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY, COLOR_TEXT_MUTED,
    COLOR_BORDER_LIGHT, COLOR_TEXT_INVERSE,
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


class LayerPaletteItemWidget(QWidget):
    """Custom row widget displaying layer icon, clean name, and breadcrumb category."""

    def __init__(self, layer_cls, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 2, 8, 2)
        layout.setSpacing(10)

        # Icon
        self.icon_lbl = QLabel()
        self.icon_lbl.setFixedSize(16, 16)
        pix = get_layer_pixmap(layer_cls, COLOR_HIGHLIGHT, 16)
        self.icon_lbl.setPixmap(pix)
        layout.addWidget(self.icon_lbl)

        # Layer Name
        clean_name = layer_cls.MENU_LABEL.replace("&", "").strip()
        self.name_lbl = QLabel(clean_name)
        self.name_lbl.setStyleSheet(f"color: {COLOR_TEXT_PRIMARY}; font-size: 13px; font-weight: 500;")
        layout.addWidget(self.name_lbl, 1)

        # Breadcrumb Category
        parents = getattr(layer_cls, "MENU_PARENT", ())
        if parents:
            cat_str = " > ".join(p.replace("&", "").strip() for p in parents)
            cat_lbl = QLabel(cat_str)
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

        all_types = discover_layer_types()
        matches = []
        for cls in all_types:
            if not is_menu_creatable(cls):
                continue
            clean_name = cls.MENU_LABEL.replace("&", "").strip().lower()
            cls_name = cls.__name__.lower()
            layer_type = getattr(cls, "LAYER_TYPE", "").lower()
            parents = " ".join(p.replace("&", "").strip().lower() for p in cls.MENU_PARENT)

            score = 0
            if query == clean_name:
                score = 100
            elif clean_name.startswith(query):
                score = 80
            elif query in clean_name:
                score = 60
            elif query in cls_name or query in layer_type:
                score = 40
            elif query in parents:
                score = 20

            if score > 0:
                matches.append((score, cls))

        # Sort matches by score descending
        matches.sort(key=lambda m: m[0], reverse=True)

        self.list_widget.clear()
        if not matches:
            item = QListWidgetItem("No matching layer types")
            item.setFlags(Qt.NoItemFlags)
            self.list_widget.addItem(item)
        else:
            for _, cls in matches:
                item = QListWidgetItem()
                item.setData(Qt.UserRole, cls)
                item.setSizeHint(QSize(0, 36))
                self.list_widget.addItem(item)
                row_widget = LayerPaletteItemWidget(cls, self.list_widget)
                self.list_widget.setItemWidget(item, row_widget)

            self.list_widget.setCurrentRow(0)

        self.list_widget.show()
        count = max(1, len(matches))
        self.list_widget.setFixedHeight(min(320, count * 38 + 12))
        self.adjustSize()

    def _on_item_activated(self, item: QListWidgetItem):
        cls = item.data(Qt.UserRole)
        if cls:
            self._instantiate_and_add(cls)

    def _instantiate_and_add(self, cls):
        self.close()
        layer = cls.create_layer(self.main_window)
        if layer:
            self.main_window.add_layer(layer)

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
                cls = curr_item.data(Qt.UserRole)
                if cls:
                    self._instantiate_and_add(cls)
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
