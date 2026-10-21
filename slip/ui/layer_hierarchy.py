"""
SLIP Layer Hierarchy: Hierarchical Outliner panel for Layers and Groups.
Pure UI observer connecting to the backend LayerTree model.
"""

from PySide6.QtCore import Qt, Signal, QPoint, QEvent
from PySide6.QtGui import QKeyEvent, QKeySequence, QCursor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QTreeWidget, QTreeWidgetItem,
    QAbstractItemView, QMenu
)
from slip.layers.base_layer import BaseLayer
from slip.layers.group_layer import GroupLayer
from slip.core.layer_tree import LayerTree
from slip.ui.icons import get_icon, get_pixmap, get_layer_pixmap
from slip.ui.theme import (
    TREE_VIEW_STYLE, COLOR_HIGHLIGHT, COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY, COLOR_TEXT_MUTED, COLOR_BG_HOVER
)


class LayerItemWidget(QWidget):
    """Layer row widget with fold toggle (for groups), type icon, name, and visibility eye button."""
    visibilityToggled = Signal(object)

    def __init__(self, layer: BaseLayer, tree_item: QTreeWidgetItem = None, viewer: "LayerHierarchy" = None, parent=None):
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
            self.fold_btn.setStyleSheet(f"QPushButton {{ background: transparent; border: none; border-radius: 2px; padding: 1px; }} QPushButton:hover {{ background-color: {COLOR_BG_HOVER}; }}")
            self.fold_btn.clicked.connect(self._toggle_fold)
            layout.addWidget(self.fold_btn)

        self.type_icon = QLabel()
        self.type_icon.setFixedSize(14, 14)
        self.type_icon.setScaledContents(True)
        layout.addWidget(self.type_icon)

        self.name_lbl = QLabel(layer.name)
        self.name_lbl.setStyleSheet(f"color: {COLOR_TEXT_PRIMARY}; font-size: 11px; font-weight: 500;")
        layout.addWidget(self.name_lbl, 1)

        self.eye_btn = QPushButton()
        self.eye_btn.setFixedSize(20, 20)
        self.eye_btn.setCursor(Qt.PointingHandCursor)
        self.eye_btn.setFocusPolicy(Qt.NoFocus)
        self.eye_btn.setStyleSheet(f"QPushButton {{ background: transparent; border: none; border-radius: 3px; padding: 2px; }} QPushButton:hover {{ background-color: {COLOR_BG_HOVER}; }}")
        self.eye_btn.clicked.connect(self._toggle_visible)
        layout.addWidget(self.eye_btn)

        self.update_state()

    def update_state(self):
        self.name_lbl.setText(self.layer.name)
        col = COLOR_HIGHLIGHT if self.layer.visible else COLOR_TEXT_MUTED
        self.type_icon.setPixmap(get_layer_pixmap(self.layer, col, 14))
        self.eye_btn.setIcon(get_icon("eye_open" if self.layer.visible else "eye_closed", col, 14))
        self.eye_btn.setToolTip("Toggle Visibility" if self.layer.visible else "Layer Hidden")

        if isinstance(self.layer, GroupLayer) and hasattr(self, "fold_btn") and self.tree_item:
            is_exp = self.tree_item.isExpanded()
            fold_icon = "chevron_down" if is_exp else "chevron_right"
            self.fold_btn.setIcon(get_icon(fold_icon, COLOR_TEXT_SECONDARY, 12))
            self.fold_btn.setToolTip("Fold Closed" if is_exp else "Unfold Open")

    def _toggle_fold(self):
        if self.tree_item and isinstance(self.layer, GroupLayer):
            new_state = not self.tree_item.isExpanded()
            self.tree_item.setExpanded(new_state)
            self.layer.is_expanded = new_state
            self.update_state()

    def _toggle_visible(self):
        new_vis = not self.layer.visible
        self.layer.set_visible(new_vis)
        self.update_state()

        if self.viewer and self.tree_item:
            selected_items = self.viewer.tree.selectedItems()
            if self.tree_item in selected_items and len(selected_items) > 1:
                for it in selected_items:
                    l = getattr(it, "layer", None)
                    if l and l is not self.layer:
                        l.set_visible(new_vis)
                self.viewer.refresh()

        self.visibilityToggled.emit(self.layer)
        if self.viewer:
            self.viewer.stateCommitted.emit(f"Toggle Visibility ({self.layer.name})")


class LayerTreeWidget(QTreeWidget):
    """Tree widget supporting folder hierarchy, drag & drop into/out of folders, and keyboard shortcuts."""

    def __init__(self, viewer: "LayerHierarchy", parent=None):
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

        if key == Qt.Key_A and (mod & Qt.ControlModifier) and (mod & Qt.ShiftModifier):
            win = self.viewer.window()
            if hasattr(win, "_popup_add_layer_menu"):
                win._popup_add_layer_menu()
            event.accept()
            return

        super().keyPressEvent(event)


class LayerHierarchy(QWidget):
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
        self.tree.setStyleSheet(TREE_VIEW_STYLE)

        self.tree.currentItemChanged.connect(self._on_current_item_changed)
        self.tree.itemSelectionChanged.connect(self._on_selection_changed)
        layout.addWidget(self.tree)

        # Subtle hint when no layers exist in project
        self.empty_hint = QLabel(
            "Ctrl Shift A to add a new layer\n\nAdding a layer will create a new project",
            self.tree.viewport()
        )
        self.empty_hint.setAlignment(Qt.AlignCenter)
        self.empty_hint.setWordWrap(True)
        self.empty_hint.setContentsMargins(12, 12, 12, 12)
        self.empty_hint.setStyleSheet("color: #717686; font-size: 11px; line-height: 1.5; background: transparent;")
        self.empty_hint.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.tree.viewport().installEventFilter(self)

        if layer_tree:
            self.bind_layer_tree(layer_tree)

    def bind_layer_tree(self, layer_tree: LayerTree):
        """Bind to backend LayerTree model."""
        self.layer_tree = layer_tree
        layer_tree.topology_changed.connect(self._rebuild_tree)
        layer_tree.node_modified.connect(self._on_node_modified)
        layer_tree.fake_user_changed.connect(lambda *_: self._rebuild_tree())
        self._rebuild_tree()

    def _on_node_modified(self, node=None):
        """In-place update of layer widget without destroying the tree or losing focus."""
        if node is None:
            return
        for it in self._get_all_tree_items():
            if getattr(it, "layer", None) is node:
                w = self.tree.itemWidget(it, 0)
                if isinstance(w, LayerItemWidget):
                    w.update_state()
                break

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

        if hasattr(self, "empty_hint"):
            is_empty = (self.tree.topLevelItemCount() == 0)
            self.empty_hint.setVisible(is_empty)
            if is_empty:
                if self.layer_tree and getattr(self.layer_tree, "has_data", False):
                    self.empty_hint.setText("Ctrl Shift A to add a new layer")
                else:
                    self.empty_hint.setText("Ctrl Shift A to add a new layer\n\nAdding a layer will create a new project")
                self.empty_hint.setGeometry(self.tree.viewport().rect())

    def eventFilter(self, watched, event):
        if watched == self.tree.viewport() and event.type() in (QEvent.Resize, QEvent.Show):
            if hasattr(self, "empty_hint") and self.tree.topLevelItemCount() == 0:
                self.empty_hint.setGeometry(self.tree.viewport().rect())
        return super().eventFilter(watched, event)

    def showEvent(self, event):
        super().showEvent(event)
        if hasattr(self, "empty_hint") and self.tree.topLevelItemCount() == 0:
            self.empty_hint.setGeometry(self.tree.viewport().rect())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "empty_hint") and self.tree.topLevelItemCount() == 0:
            self.empty_hint.setGeometry(self.tree.viewport().rect())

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
                l.set_visible(target_vis)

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


# Backwards compatibility alias
LayerViewer = LayerHierarchy
