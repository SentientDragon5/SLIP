"""
SLIP Layer Viewer: Blender-style Thin Layer Stack with Drag-and-Drop Reordering,
Context Menu, and Keyboard Navigation.
"""

from PySide6.QtCore import Qt, Signal, QPoint
from PySide6.QtGui import QKeyEvent, QKeySequence, QCursor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QListWidget, QListWidgetItem,
    QAbstractItemView, QMenu
)
from slip.layers.base_layer import BaseLayer
from slip.ui.icons import get_icon, get_pixmap


class LayerItemWidget(QWidget):
    """Layer row widget with type icon, name, and visibility eye button."""
    visibilityToggled = Signal(object)

    def __init__(self, layer: BaseLayer, parent=None):
        super().__init__(parent)
        self.layer = layer
        self.setFixedHeight(24)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 0, 6, 0)
        layout.setSpacing(6)

        self.type_icon = QLabel()
        self.type_icon.setFixedSize(14, 14)
        self.type_icon.setScaledContents(True)
        layout.addWidget(self.type_icon)

        self.name_lbl = QLabel(layer.name)
        self.name_lbl.setStyleSheet("color: #EDEFF4; font-size: 11px; font-weight: 500;")
        layout.addWidget(self.name_lbl, 1)

        self.eye_btn = QPushButton()
        self.eye_btn.setFixedSize(20, 20)
        self.eye_btn.setCursor(Qt.PointingHandCursor)
        self.eye_btn.setFocusPolicy(Qt.NoFocus)
        self.eye_btn.setStyleSheet("QPushButton { background: transparent; border: none; border-radius: 3px; padding: 2px; } QPushButton:hover { background-color: #2D303B; }")
        self.eye_btn.clicked.connect(self._toggle)
        layout.addWidget(self.eye_btn)

        self.update_state()

    def update_state(self):
        self.name_lbl.setText(self.layer.name)
        icon_name = getattr(self.layer, "ICON_NAME", "layer_image")
        col = "#00E599" if self.layer.visible else "#555968"
        self.type_icon.setPixmap(get_pixmap(icon_name, col, 14))
        self.eye_btn.setIcon(get_icon("eye_open" if self.layer.visible else "eye_closed", col, 14))
        self.eye_btn.setToolTip("Toggle Visibility" if self.layer.visible else "Layer Hidden")

    def _toggle(self):
        self.layer.visible = not self.layer.visible
        self.update_state()
        self.visibilityToggled.emit(self.layer)


class LayerListWidget(QListWidget):
    """Custom QListWidget with keyboard navigation and layer shortcut support."""

    def __init__(self, viewer: "LayerViewer", parent=None):
        super().__init__(parent)
        self.viewer = viewer

    def keyPressEvent(self, event: QKeyEvent):
        key = event.key()
        mod = event.modifiers()

        # Move Up: Ctrl + Up Arrow
        if key == Qt.Key_Up and mod == Qt.ControlModifier:
            self.viewer.move_layer_up()
            event.accept()
            return

        # Move Down: Ctrl + Down Arrow
        if key == Qt.Key_Down and mod == Qt.ControlModifier:
            self.viewer.move_layer_down()
            event.accept()
            return

        # Delete: X or Del
        if key in (Qt.Key_Delete, Qt.Key_X) and mod in (Qt.NoModifier, Qt.KeypadModifier):
            self.viewer.delete_layer()
            event.accept()
            return

        # Selection Up: Up Arrow (no modifiers)
        if key == Qt.Key_Up and mod in (Qt.NoModifier, Qt.KeypadModifier):
            curr = self.currentRow()
            if curr > 0:
                self.setCurrentRow(curr - 1)
            event.accept()
            return

        # Selection Down: Down Arrow (no modifiers)
        if key == Qt.Key_Down and mod in (Qt.NoModifier, Qt.KeypadModifier):
            curr = self.currentRow()
            if curr < self.count() - 1:
                self.setCurrentRow(curr + 1)
            event.accept()
            return

        super().keyPressEvent(event)


class LayerViewer(QWidget):
    """Blender-style Outliner panel for layer hierarchy, reordering, and actions."""
    layerSelected = Signal(object)
    layerModified = Signal(object)
    orderChanged = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.layers: list[BaseLayer] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        self.list_widget = LayerListWidget(self, self)
        self.list_widget.setDragDropMode(QAbstractItemView.InternalMove)
        self.list_widget.setDefaultDropAction(Qt.MoveAction)
        self.list_widget.setSelectionMode(QAbstractItemView.SingleSelection)
        self.list_widget.setDragEnabled(True)
        self.list_widget.setAcceptDrops(True)
        self.list_widget.setDropIndicatorShown(True)
        self.list_widget.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list_widget.customContextMenuRequested.connect(self._show_context_menu)
        self.list_widget.setStyleSheet(
            "QListWidget { background-color: transparent; border: none; padding: 4px; } "
            "QListWidget::item { background-color: #22242B; border: 1px solid #2B2E37; border-radius: 4px; margin-bottom: 3px; min-height: 24px; } "
            "QListWidget::item:hover { border-color: #3D4250; background-color: #2D303B; } "
            "QListWidget::item:selected { background-color: #262933; border: 1px solid #00E599; }"
        )

        self.list_widget.currentRowChanged.connect(self._on_row_changed)
        self.list_widget.model().rowsMoved.connect(self._on_reordered)
        layout.addWidget(self.list_widget)

    def add_layer(self, layer: BaseLayer):
        self.layers.insert(0, layer)
        item = QListWidgetItem()
        item.layer = layer
        row_widget = LayerItemWidget(layer)
        row_widget.visibilityToggled.connect(self.layerModified.emit)

        self.list_widget.insertItem(0, item)
        self.list_widget.setItemWidget(item, row_widget)
        self.list_widget.setCurrentRow(0)

    def move_layer(self, from_index: int, to_index: int):
        if from_index == to_index or not (0 <= from_index < len(self.layers)) or not (0 <= to_index < len(self.layers)):
            return

        layer = self.layers.pop(from_index)
        self.layers.insert(to_index, layer)

        item = self.list_widget.takeItem(from_index)
        row_widget = LayerItemWidget(layer)
        row_widget.visibilityToggled.connect(self.layerModified.emit)
        self.list_widget.insertItem(to_index, item)
        self.list_widget.setItemWidget(item, row_widget)
        self.list_widget.setCurrentRow(to_index)
        self._on_row_changed(to_index)

        self.orderChanged.emit(self.layers)

    def move_layer_up(self):
        row = self.list_widget.currentRow()
        if row > 0:
            self.move_layer(row, row - 1)

    def move_layer_down(self):
        row = self.list_widget.currentRow()
        if 0 <= row < len(self.layers) - 1:
            self.move_layer(row, row + 1)

    def delete_layer(self, index: int = -1):
        if index < 0:
            index = self.list_widget.currentRow()
        if not (0 <= index < len(self.layers)):
            return

        self.layers.pop(index)
        item = self.list_widget.takeItem(index)
        del item

        self.orderChanged.emit(self.layers)

        new_count = self.list_widget.count()
        if new_count > 0:
            new_row = min(index, new_count - 1)
            self.list_widget.setCurrentRow(new_row)
            self._on_row_changed(new_row)
        else:
            self._on_row_changed(-1)

    def refresh(self):
        for i in range(self.list_widget.count()):
            w = self.list_widget.itemWidget(self.list_widget.item(i))
            if w:
                w.update_state()

    def _show_context_menu(self, pos: QPoint):
        item = self.list_widget.itemAt(pos)
        if not item:
            return

        row = self.list_widget.row(item)
        self.list_widget.setCurrentRow(row)

        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu {
                background-color: #22242B;
                border: 1px solid #2B2E37;
                border-radius: 4px;
                padding: 4px;
            }
            QMenu::item {
                color: #EDEFF4;
                padding: 4px 20px 4px 10px;
                border-radius: 2px;
                font-size: 11px;
            }
            QMenu::item:selected {
                background-color: #00E599;
                color: #121316;
            }
            QMenu::item:disabled {
                color: #555968;
            }
            QMenu::separator {
                height: 1px;
                background-color: #2B2E37;
                margin: 4px 0px;
            }
        """)

        act_up = menu.addAction("Move Up")
        act_up.setShortcut(QKeySequence("Ctrl+Up"))
        act_up.setEnabled(row > 0)
        act_up.triggered.connect(self.move_layer_up)

        act_down = menu.addAction("Move Down")
        act_down.setShortcut(QKeySequence("Ctrl+Down"))
        act_down.setEnabled(row < len(self.layers) - 1)
        act_down.triggered.connect(self.move_layer_down)

        menu.addSeparator()

        act_del = menu.addAction("Delete")
        act_del.setShortcut(QKeySequence("Del"))
        act_del.triggered.connect(lambda: self.delete_layer(row))

        menu.exec(QCursor.pos())

    def _on_row_changed(self, row: int):
        self.layerSelected.emit(self.layers[row] if 0 <= row < len(self.layers) else None)

    def _on_reordered(self):
        new_layers = []
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            layer = getattr(item, "layer", None) or getattr(self.list_widget.itemWidget(item), "layer", None)
            if layer:
                item.layer = layer
                new_layers.append(layer)
                if self.list_widget.itemWidget(item) is None:
                    rw = LayerItemWidget(layer)
                    rw.visibilityToggled.connect(self.layerModified.emit)
                    self.list_widget.setItemWidget(item, rw)

        self.layers = new_layers
        self.orderChanged.emit(self.layers)
        self._on_row_changed(self.list_widget.currentRow())
