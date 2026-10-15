"""
SLIP Layer Viewer: Hierarchical Outliner with Folder / Group Support,
Folding (Expand/Collapse), Drag-and-Drop Parenting, Context Menu, and Keyboard Navigation.
"""

from PySide6.QtCore import Qt, Signal, QPoint
from PySide6.QtGui import QKeyEvent, QKeySequence, QCursor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QTreeWidget, QTreeWidgetItem,
    QAbstractItemView, QMenu
)
from slip.layers.base_layer import BaseLayer
from slip.layers.group_layer import GroupLayer
from slip.ui.icons import get_icon, get_pixmap


class LayerItemWidget(QWidget):
    """Layer row widget with fold toggle (for groups), type icon, name, and visibility eye button."""
    visibilityToggled = Signal(object)

    def __init__(self, layer: BaseLayer, tree_item: QTreeWidgetItem = None, viewer: "LayerViewer" = None, parent=None):
        super().__init__(parent)
        self.layer = layer
        self.tree_item = tree_item
        self.viewer = viewer
        self.setFixedHeight(24)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 0, 6, 0)
        layout.setSpacing(6)

        is_group = isinstance(layer, GroupLayer)
        if is_group:
            self.fold_btn = QPushButton()
            self.fold_btn.setFixedSize(16, 16)
            self.fold_btn.setCursor(Qt.PointingHandCursor)
            self.fold_btn.setFocusPolicy(Qt.NoFocus)
            self.fold_btn.setStyleSheet("QPushButton { background: transparent; border: none; border-radius: 2px; padding: 1px; } QPushButton:hover { background-color: #2D303B; }")
            self.fold_btn.clicked.connect(self._toggle_fold)
            layout.addWidget(self.fold_btn)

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
        self.eye_btn.clicked.connect(self._toggle_visible)
        layout.addWidget(self.eye_btn)

        self.update_state()

    def update_state(self):
        self.name_lbl.setText(self.layer.name)
        icon_name = getattr(self.layer, "ICON_NAME", "layer_image")
        col = "#00E599" if self.layer.visible else "#555968"
        self.type_icon.setPixmap(get_pixmap(icon_name, col, 14))
        self.eye_btn.setIcon(get_icon("eye_open" if self.layer.visible else "eye_closed", col, 14))
        self.eye_btn.setToolTip("Toggle Visibility" if self.layer.visible else "Layer Hidden")

        if isinstance(self.layer, GroupLayer) and hasattr(self, "fold_btn") and self.tree_item:
            is_exp = self.tree_item.isExpanded()
            fold_icon = "chevron_down" if is_exp else "chevron_right"
            self.fold_btn.setIcon(get_icon(fold_icon, "#8E95A5", 12))
            self.fold_btn.setToolTip("Fold Closed" if is_exp else "Unfold Open")

    def _toggle_fold(self):
        if self.tree_item and isinstance(self.layer, GroupLayer):
            new_state = not self.tree_item.isExpanded()
            self.tree_item.setExpanded(new_state)
            self.layer.is_expanded = new_state
            self.update_state()

    def _toggle_visible(self):
        self.layer.visible = not self.layer.visible
        self.update_state()
        self.visibilityToggled.emit(self.layer)


class LayerTreeWidget(QTreeWidget):
    """Tree widget supporting folder hierarchy, drag & drop into/out of folders, and keyboard shortcuts."""

    def __init__(self, viewer: "LayerViewer", parent=None):
        super().__init__(parent)
        self.viewer = viewer

    def dropEvent(self, event):
        super().dropEvent(event)
        self.viewer._on_tree_reordered()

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
            curr = self.currentItem()
            prev_item = self.itemAbove(curr) if curr else None
            if prev_item:
                self.setCurrentItem(prev_item)
            event.accept()
            return

        # Selection Down: Down Arrow (no modifiers)
        if key == Qt.Key_Down and mod in (Qt.NoModifier, Qt.KeypadModifier):
            curr = self.currentItem()
            next_item = self.itemBelow(curr) if curr else (self.topLevelItem(0) if self.topLevelItemCount() > 0 else None)
            if next_item:
                self.setCurrentItem(next_item)
            event.accept()
            return

        super().keyPressEvent(event)


class LayerViewer(QWidget):
    """Hierarchical Outliner panel for layers and folders (GroupLayers)."""
    layerSelected = Signal(object)
    layerModified = Signal(object)
    orderChanged = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.layers: list[BaseLayer] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        self.tree = LayerTreeWidget(self, self)
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(False)
        self.tree.setIndentation(20)
        self.tree.setDragDropMode(QAbstractItemView.InternalMove)
        self.tree.setDefaultDropAction(Qt.MoveAction)
        self.tree.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tree.setDragEnabled(True)
        self.tree.setAcceptDrops(True)
        self.tree.setDropIndicatorShown(True)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._show_context_menu)
        self.tree.setStyleSheet(
            "QTreeWidget { background-color: transparent; border: none; padding: 4px; outline: none; } "
            "QTreeWidget::item { background-color: #22242B; border: 1px solid #2B2E37; border-radius: 4px; margin-bottom: 3px; min-height: 24px; } "
            "QTreeWidget::item:hover { border-color: #3D4250; background-color: #2D303B; } "
            "QTreeWidget::item:selected { background-color: #262933; border: 1px solid #00E599; } "
            "QTreeWidget::branch { background: transparent; }"
        )

        self.tree.currentItemChanged.connect(self._on_current_item_changed)
        layout.addWidget(self.tree)

    def add_layer(self, layer: BaseLayer):
        curr_item = self.tree.currentItem()
        curr_layer = getattr(curr_item, "layer", None) if curr_item else None

        item = QTreeWidgetItem()
        item.layer = layer
        is_group = isinstance(layer, GroupLayer)
        if is_group:
            item.setFlags(item.flags() | Qt.ItemIsDropEnabled | Qt.ItemIsDragEnabled)
            item.setExpanded(getattr(layer, "is_expanded", True))
        else:
            item.setFlags((item.flags() & ~Qt.ItemIsDropEnabled) | Qt.ItemIsDragEnabled)

        # If a group is currently selected, add inside that group
        if isinstance(curr_layer, GroupLayer) and curr_item:
            curr_layer.add_layer(layer, 0)
            curr_item.insertChild(0, item)
            curr_item.setExpanded(True)
        else:
            self.layers.insert(0, layer)
            self.tree.insertTopLevelItem(0, item)

        row_widget = LayerItemWidget(layer, item, self)
        row_widget.visibilityToggled.connect(self.layerModified.emit)
        self.tree.setItemWidget(item, 0, row_widget)
        self.tree.setCurrentItem(item)

        self.orderChanged.emit(self.layers)

    def all_layers(self) -> list[BaseLayer]:
        """Return a flat list of all layers in the document hierarchy."""
        result = []
        def walk(layers):
            for l in layers:
                result.append(l)
                if hasattr(l, "layers") and isinstance(l.layers, list):
                    walk(l.layers)
        walk(self.layers)
        return result

    def move_layer_up(self):
        item = self.tree.currentItem()
        if not item:
            return

        parent = item.parent()
        if parent is None:
            idx = self.tree.indexOfTopLevelItem(item)
            if idx > 0:
                taken = self.tree.takeTopLevelItem(idx)
                self.tree.insertTopLevelItem(idx - 1, taken)
                self.tree.setCurrentItem(taken)
                self._on_tree_reordered()
        else:
            idx = parent.indexOfChild(item)
            if idx > 0:
                taken = parent.takeChild(idx)
                parent.insertChild(idx - 1, taken)
                self.tree.setCurrentItem(taken)
                self._on_tree_reordered()

    def move_layer_down(self):
        item = self.tree.currentItem()
        if not item:
            return

        parent = item.parent()
        if parent is None:
            idx = self.tree.indexOfTopLevelItem(item)
            if idx < self.tree.topLevelItemCount() - 1:
                taken = self.tree.takeTopLevelItem(idx)
                self.tree.insertTopLevelItem(idx + 1, taken)
                self.tree.setCurrentItem(taken)
                self._on_tree_reordered()
        else:
            idx = parent.indexOfChild(item)
            if idx < parent.childCount() - 1:
                taken = parent.takeChild(idx)
                parent.insertChild(idx + 1, taken)
                self.tree.setCurrentItem(taken)
                self._on_tree_reordered()

    def delete_layer(self, target_item: QTreeWidgetItem = None):
        item = target_item or self.tree.currentItem()
        if not item:
            return

        next_sel = self.tree.itemBelow(item) or self.tree.itemAbove(item)

        parent = item.parent()
        if parent is None:
            self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(item))
        else:
            parent.removeChild(item)

        if next_sel:
            self.tree.setCurrentItem(next_sel)
        else:
            self.tree.setCurrentItem(None)

        self._on_tree_reordered()

    def refresh(self):
        def walk(item):
            w = self.tree.itemWidget(item, 0)
            if w and hasattr(w, "update_state"):
                w.update_state()
            for i in range(item.childCount()):
                walk(item.child(i))

        for i in range(self.tree.topLevelItemCount()):
            walk(self.tree.topLevelItem(i))

    def _show_context_menu(self, pos: QPoint):
        item = self.tree.itemAt(pos)
        if not item:
            return

        self.tree.setCurrentItem(item)

        parent = item.parent()
        if parent is None:
            idx = self.tree.indexOfTopLevelItem(item)
            can_up = idx > 0
            can_down = idx < self.tree.topLevelItemCount() - 1
        else:
            idx = parent.indexOfChild(item)
            can_up = idx > 0
            can_down = idx < parent.childCount() - 1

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
        act_up.setEnabled(can_up)
        act_up.triggered.connect(self.move_layer_up)

        act_down = menu.addAction("Move Down")
        act_down.setShortcut(QKeySequence("Ctrl+Down"))
        act_down.setEnabled(can_down)
        act_down.triggered.connect(self.move_layer_down)

        menu.addSeparator()

        act_del = menu.addAction("Delete")
        act_del.setShortcut(QKeySequence("Del"))
        act_del.triggered.connect(lambda: self.delete_layer(item))

        menu.exec(QCursor.pos())

    def _on_current_item_changed(self, current: QTreeWidgetItem | None, previous: QTreeWidgetItem | None):
        layer = getattr(current, "layer", None) if current else None
        self.layerSelected.emit(layer)

    def _ensure_all_item_widgets(self):
        def walk(item):
            layer = getattr(item, "layer", None)
            if layer and self.tree.itemWidget(item, 0) is None:
                rw = LayerItemWidget(layer, item, self)
                rw.visibilityToggled.connect(self.layerModified.emit)
                self.tree.setItemWidget(item, 0, rw)
            for j in range(item.childCount()):
                walk(item.child(j))

        for i in range(self.tree.topLevelItemCount()):
            walk(self.tree.topLevelItem(i))

    def _on_tree_reordered(self):
        new_top_layers = []
        for i in range(self.tree.topLevelItemCount()):
            top_item = self.tree.topLevelItem(i)
            layer = getattr(top_item, "layer", None)
            if not layer:
                continue
            new_top_layers.append(layer)
            if hasattr(layer, "layers") and isinstance(layer.layers, list):
                child_layers = []
                for j in range(top_item.childCount()):
                    child_item = top_item.child(j)
                    c_layer = getattr(child_item, "layer", None)
                    if c_layer:
                        child_layers.append(c_layer)
                layer.layers = child_layers

        self.layers = new_top_layers
        self._ensure_all_item_widgets()
        self.orderChanged.emit(self.layers)

        curr = self.tree.currentItem()
        curr_layer = getattr(curr, "layer", None) if curr else None
        self.layerSelected.emit(curr_layer)
