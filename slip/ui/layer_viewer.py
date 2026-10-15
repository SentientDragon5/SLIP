"""
SLIP Layer Viewer: Hierarchical Outliner panel for Layers and Groups.
Pure UI observer connecting to the backend LayerTree model.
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
from slip.core.layer_tree import LayerTree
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
        self.setStyleSheet("background: transparent;")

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
        new_vis = not self.layer.visible
        self.layer.visible = new_vis
        self.update_state()

        if self.viewer and self.tree_item:
            selected_items = self.viewer.tree.selectedItems()
            if self.tree_item in selected_items and len(selected_items) > 1:
                for it in selected_items:
                    l = getattr(it, "layer", None)
                    if l and l is not self.layer:
                        l.visible = new_vis
                self.viewer.refresh()

        self.visibilityToggled.emit(self.layer)


class LayerTreeWidget(QTreeWidget):
    """Tree widget supporting folder hierarchy, drag & drop into/out of folders, and keyboard shortcuts."""

    def __init__(self, viewer: "LayerViewer", parent=None):
        super().__init__(parent)
        self.viewer = viewer

    def dropEvent(self, event):
        super().dropEvent(event)
        self.viewer._on_tree_dropped()
        self.viewer.stateCommitted.emit("Reorder Layers")

    def keyPressEvent(self, event: QKeyEvent):
        key = event.key()
        mod = event.modifiers()

        if key == Qt.Key_C and mod == Qt.ControlModifier:
            self.viewer.copy_selection()
            event.accept()
            return

        if key == Qt.Key_X and mod == Qt.ControlModifier:
            self.viewer.cut_selection()
            event.accept()
            return

        if key == Qt.Key_V and mod == Qt.ControlModifier:
            self.viewer.paste()
            event.accept()
            return

        if key == Qt.Key_Up and mod == Qt.ControlModifier:
            self.viewer.move_layer_up()
            event.accept()
            return

        if key == Qt.Key_Down and mod == Qt.ControlModifier:
            self.viewer.move_layer_down()
            event.accept()
            return

        if key in (Qt.Key_Delete, Qt.Key_X) and mod in (Qt.NoModifier, Qt.KeypadModifier):
            self.viewer.delete_layers()
            event.accept()
            return

        if key == Qt.Key_G and mod == Qt.ControlModifier:
            self.viewer.group_selected_layers()
            event.accept()
            return

        if key == Qt.Key_V and mod in (Qt.NoModifier, Qt.KeypadModifier):
            self.viewer.toggle_selected_visibility()
            event.accept()
            return

        super().keyPressEvent(event)


class LayerViewer(QWidget):
    """Hierarchical Outliner panel observing the backend LayerTree."""
    layerSelected = Signal(object)
    stateCommitted = Signal(str)

    def __init__(self, parent=None, layer_tree: LayerTree | None = None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.layer_tree = layer_tree

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        self.tree = LayerTreeWidget(self, self)
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(False)
        self.tree.setIndentation(20)
        self.tree.setDragDropMode(QAbstractItemView.InternalMove)
        self.tree.setDefaultDropAction(Qt.MoveAction)
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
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
        self.tree.itemSelectionChanged.connect(self._on_selection_changed)
        layout.addWidget(self.tree)

        if layer_tree:
            self.bind_layer_tree(layer_tree)

    def bind_layer_tree(self, layer_tree: LayerTree):
        """Bind to backend LayerTree model."""
        self.layer_tree = layer_tree
        layer_tree.topology_changed.connect(self._rebuild_tree)
        layer_tree.node_modified.connect(self.refresh)
        self._rebuild_tree()



    def _create_tree_item(self, layer: BaseLayer, parent_item: QTreeWidgetItem | None = None) -> QTreeWidgetItem:
        item = QTreeWidgetItem()
        item.layer = layer
        is_group = isinstance(layer, GroupLayer)
        if is_group:
            item.setFlags(item.flags() | Qt.ItemIsDropEnabled | Qt.ItemIsDragEnabled)
            item.setExpanded(getattr(layer, "is_expanded", True))
        else:
            item.setFlags((item.flags() & ~Qt.ItemIsDropEnabled) | Qt.ItemIsDragEnabled)

        # In Qt, item must be added to tree/parent BEFORE setItemWidget!
        if parent_item is None:
            self.tree.addTopLevelItem(item)
        else:
            parent_item.addChild(item)

        rw = LayerItemWidget(layer, item, self)
        self.tree.setItemWidget(item, 0, rw)

        if is_group and hasattr(layer, "layers") and layer.layers:
            for child in layer.layers:
                self._create_tree_item(child, parent_item=item)

        return item

    def _rebuild_tree(self):
        """Reconstruct visual tree items directly from backend LayerTree."""
        if not self.layer_tree:
            return

        # Preserve selection names
        selected_names = [it.layer.name for it in self.tree.selectedItems() if hasattr(it, "layer")]

        self.tree.clear()
        for l in self.layer_tree.root_layers:
            self._create_tree_item(l, parent_item=None)

        # Restore selection
        all_items = self._get_all_tree_items()
        first_sel = None
        for it in all_items:
            if hasattr(it, "layer") and it.layer.name in selected_names:
                it.setSelected(True)
                if not first_sel:
                    first_sel = it

        if first_sel:
            self.tree.setCurrentItem(first_sel)
        elif self.tree.topLevelItemCount() > 0:
            first = self.tree.topLevelItem(0)
            self.tree.setCurrentItem(first)
            first.setSelected(True)
        else:
            self.layerSelected.emit(None)

    def _get_selected_layers(self) -> list[BaseLayer]:
        selected = [it.layer for it in self.tree.selectedItems() if hasattr(it, "layer")]
        if not selected and self.tree.currentItem() and hasattr(self.tree.currentItem(), "layer"):
            selected = [self.tree.currentItem().layer]
        return selected

    def has_clipboard(self) -> bool:
        return bool(self.layer_tree and self.layer_tree.clipboard)

    def copy_selection(self):
        if not self.layer_tree:
            return
        self.layer_tree.set_selection(self._get_selected_layers())
        self.layer_tree.copy_selection()

    def cut_selection(self):
        if not self.layer_tree:
            return
        self.copy_selection()
        self.layer_tree.remove_layers(self._get_selected_layers())
        self.stateCommitted.emit("Cut Layer")

    def paste(self):
        if not self.layer_tree or not self.layer_tree.clipboard:
            return
        curr_item = self.tree.currentItem()
        curr_layer = getattr(curr_item, "layer", None) if curr_item else None
        self.layer_tree.paste(target_layer=curr_layer)
        self.stateCommitted.emit("Paste Layer")

    def move_layer_up(self):
        if not self.layer_tree:
            return
        for l in self._get_selected_layers():
            self.layer_tree.move_layer(l, -1)
        self.stateCommitted.emit("Move Layer Up")

    def move_layer_down(self):
        if not self.layer_tree:
            return
        for l in reversed(self._get_selected_layers()):
            self.layer_tree.move_layer(l, 1)
        self.stateCommitted.emit("Move Layer Down")

    def delete_layers(self, target_items=None):
        if not self.layer_tree:
            return
        if target_items is None:
            layers = self._get_selected_layers()
        elif isinstance(target_items, (list, tuple, set)):
            layers = [it.layer if hasattr(it, "layer") else it for it in target_items]
        elif hasattr(target_items, "layer"):
            layers = [target_items.layer]
        else:
            layers = [target_items]

        self.layer_tree.remove_layers(layers)
        self.stateCommitted.emit("Delete Layer")

    def group_selected_layers(self):
        if not self.layer_tree:
            return
        selected = self._get_selected_layers()
        if selected:
            self.layer_tree.group_layers(selected)
            self.stateCommitted.emit("Group Layers")

    def toggle_selected_visibility(self):
        items = self.tree.selectedItems()
        if not items and self.tree.currentItem():
            items = [self.tree.currentItem()]
        if not items:
            return

        any_visible = any(getattr(it.layer, "visible", True) for it in items if hasattr(it, "layer"))
        target_vis = not any_visible
        for it in items:
            l = getattr(it, "layer", None)
            if l:
                l.visible = target_vis
                l.changed.emit()

        self.refresh()
        self.stateCommitted.emit("Toggle Visibility")

    def refresh(self, node=None):
        """Update widget rows without destroying tree items."""
        all_items = self._get_all_tree_items()
        for item in all_items:
            w = self.tree.itemWidget(item, 0)
            if w and hasattr(w, "update_state"):
                w.update_state()

    def _on_tree_dropped(self):
        """Extract drop arrangement from QTreeWidget and update backend LayerTree."""
        if not self.layer_tree:
            return

        def extract_layers(item: QTreeWidgetItem) -> BaseLayer | None:
            layer = getattr(item, "layer", None)
            if not layer:
                return None
            if isinstance(layer, GroupLayer):
                children = []
                for j in range(item.childCount()):
                    c = extract_layers(item.child(j))
                    if c:
                        children.append(c)
                layer.layers = children
            return layer

        new_roots = []
        for i in range(self.tree.topLevelItemCount()):
            r = extract_layers(self.tree.topLevelItem(i))
            if r:
                new_roots.append(r)

        self.layer_tree.root_layers = new_roots
        self.layer_tree.topology_changed.emit()

    def _get_all_tree_items(self) -> list[QTreeWidgetItem]:
        items = []
        def walk(it):
            items.append(it)
            for i in range(it.childCount()):
                walk(it.child(i))
        for i in range(self.tree.topLevelItemCount()):
            walk(self.tree.topLevelItem(i))
        return items

    def _show_context_menu(self, pos: QPoint):
        item = self.tree.itemAt(pos)
        if not item:
            if self.has_clipboard():
                menu = QMenu(self)
                menu.setStyleSheet("""
                    QMenu { background-color: #22242B; border: 1px solid #2B2E37; border-radius: 4px; padding: 4px; }
                    QMenu::item { color: #EDEFF4; padding: 4px 20px 4px 10px; border-radius: 2px; font-size: 11px; }
                    QMenu::item:selected { background-color: #00E599; color: #121316; }
                """)
                act_paste = menu.addAction("Paste")
                act_paste.setShortcut(QKeySequence("Ctrl+V"))
                act_paste.triggered.connect(self.paste)
                menu.exec(QCursor.pos())
            return

        if item not in self.tree.selectedItems():
            self.tree.clearSelection()
            self.tree.setCurrentItem(item)
            item.setSelected(True)

        selected = self.tree.selectedItems() or [item]
        any_visible = any(getattr(it.layer, "visible", True) for it in selected if hasattr(it, "layer"))

        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu { background-color: #22242B; border: 1px solid #2B2E37; border-radius: 4px; padding: 4px; }
            QMenu::item { color: #EDEFF4; padding: 4px 20px 4px 10px; border-radius: 2px; font-size: 11px; }
            QMenu::item:selected { background-color: #00E599; color: #121316; }
            QMenu::item:disabled { color: #555968; }
            QMenu::separator { height: 1px; background-color: #2B2E37; margin: 4px 0px; }
        """)

        act_cut = menu.addAction("Cut")
        act_cut.setShortcut(QKeySequence("Ctrl+X"))
        act_cut.triggered.connect(self.cut_selection)

        act_copy = menu.addAction("Copy")
        act_copy.setShortcut(QKeySequence("Ctrl+C"))
        act_copy.triggered.connect(self.copy_selection)

        act_paste = menu.addAction("Paste")
        act_paste.setShortcut(QKeySequence("Ctrl+V"))
        act_paste.setEnabled(self.has_clipboard())
        act_paste.triggered.connect(self.paste)

        menu.addSeparator()

        act_up = menu.addAction("Move Up")
        act_up.setShortcut(QKeySequence("Ctrl+Up"))
        act_up.triggered.connect(self.move_layer_up)

        act_down = menu.addAction("Move Down")
        act_down.setShortcut(QKeySequence("Ctrl+Down"))
        act_down.triggered.connect(self.move_layer_down)

        menu.addSeparator()

        group_label = "Group Selected" if len(selected) > 1 else "Group Layer"
        act_group = menu.addAction(group_label)
        act_group.setShortcut(QKeySequence("Ctrl+G"))
        act_group.triggered.connect(self.group_selected_layers)

        vis_label = "Hide Selected" if any_visible else "Show Selected"
        act_vis = menu.addAction(vis_label)
        act_vis.setShortcut(QKeySequence("V"))
        act_vis.triggered.connect(self.toggle_selected_visibility)

        menu.addSeparator()

        del_label = f"Delete ({len(selected)})" if len(selected) > 1 else "Delete"
        act_del = menu.addAction(del_label)
        act_del.setShortcut(QKeySequence("Del"))
        act_del.triggered.connect(lambda: self.delete_layers(selected))

        menu.exec(QCursor.pos())

    def _on_current_item_changed(self, current: QTreeWidgetItem | None, previous: QTreeWidgetItem | None):
        if self.tree.selectedItems():
            self._on_selection_changed()
        else:
            layer = getattr(current, "layer", None) if current else None
            self.layerSelected.emit(layer)

    def _on_selection_changed(self):
        selected = self.tree.selectedItems()
        if not selected:
            self.layerSelected.emit(None)
            if self.layer_tree:
                self.layer_tree.set_selection([])
            return
        curr = self.tree.currentItem()
        active = getattr(curr, "layer", None) if curr in selected else getattr(selected[0], "layer", None)
        self.layerSelected.emit(active)
        if self.layer_tree:
            self.layer_tree.set_selection([it.layer for it in selected if hasattr(it, "layer")])
