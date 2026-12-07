"""
SLIP Layer Hierarchy: Hierarchical Outliner panel for Layers and Groups.
Pure UI observer connecting to the backend LayerTree model.
Supports single-selection, multi-selection with visual distinction between Primary and Secondary selections.
"""

from PySide6.QtCore import Qt, Signal, QPoint, QEvent, QItemSelectionModel
from PySide6.QtGui import QKeyEvent, QKeySequence, QCursor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QTreeWidget, QTreeWidgetItem,
    QAbstractItemView, QMenu, QLineEdit
)
from slip.layers.base_layer import BaseLayer, get_unique_layer_name
from slip.layers.group_layer import GroupLayer
from slip.core.layer_tree import LayerTree
from slip.ui.variables_panel import MIME_VARIABLE_ITEM
from slip.ui.icons import get_icon, get_layer_pixmap
from slip.ui.theme import (
    TREE_VIEW_STYLE, COLOR_HIGHLIGHT, COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY, COLOR_TEXT_MUTED, COLOR_BG_HOVER,
    BUTTON_STYLE, COLOR_BG_INPUT, COLOR_BORDER, COLOR_BORDER_FOCUS,
    COLOR_SELECTION, COLOR_TEXT_INVERSE,
)


class LayerItemWidget(QWidget):
    """Layer row widget with fold toggle, type icon, name, and visibility eye button."""
    visibilityToggled = Signal(object)

    def __init__(self, layer: BaseLayer, tree_item: QTreeWidgetItem = None, viewer: "LayerHierarchy" = None, parent=None):
        super().__init__(parent)
        self.setObjectName("LayerItemWidget")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.layer = layer
        self.tree_item = tree_item
        self.viewer = viewer
        self.setFixedHeight(24)
        self.setStyleSheet(
            "#LayerItemWidget { background: transparent; border: 1px solid transparent; border-radius: 4px; }"
            "#LayerItemWidget QLabel { background: transparent; border: none; }"
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 0, 6, 0)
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
        self.type_icon.setStyleSheet("background: transparent; border: none;")
        layout.addWidget(self.type_icon)

        self.name_lbl = QLabel(layer.name)
        self.name_lbl.setStyleSheet(f"color: {COLOR_TEXT_PRIMARY}; font-size: 11px; font-weight: 500; background: transparent; border: none;")
        layout.addWidget(self.name_lbl, 1)

        self.eye_btn = QPushButton()
        self.eye_btn.setFixedSize(20, 20)
        self.eye_btn.setCursor(Qt.PointingHandCursor)
        self.eye_btn.setFocusPolicy(Qt.NoFocus)
        self.eye_btn.setStyleSheet(f"QPushButton {{ background: transparent; border: none; border-radius: 3px; padding: 2px; }} QPushButton:hover {{ background-color: {COLOR_BG_HOVER}; }}")
        self.eye_btn.clicked.connect(self._toggle_visible)
        layout.addWidget(self.eye_btn)

        self.update_state()

    def mouseDoubleClickEvent(self, event):
        """Double-click on the name label enters inline rename (Blender-style)."""
        if self.name_lbl.geometry().contains(event.position().toPoint()):
            self.start_rename()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def start_rename(self):
        """Swap the name label for an inline QLineEdit; Enter/focus-out commits, Esc cancels."""
        if getattr(self, "_rename_editor", None) is not None:
            return
        self._rename_cancelled = False
        editor = QLineEdit(self.layer.name, self)
        editor.setStyleSheet(
            f"QLineEdit {{ background: {COLOR_BG_INPUT}; border: 1px solid {COLOR_HIGHLIGHT}; border-radius: 3px;"
            f" color: {COLOR_TEXT_INVERSE}; font-size: 11px; padding: 0 4px; selection-background-color: {COLOR_HIGHLIGHT}; }}"
        )
        editor.setFixedHeight(20)
        editor.setGeometry(self.name_lbl.geometry())
        editor.selectAll()
        editor.editingFinished.connect(self._commit_rename)
        editor.installEventFilter(self)
        self.name_lbl.hide()
        self._rename_editor = editor
        editor.show()
        editor.setFocus()

    def eventFilter(self, obj, event):
        """Esc cancels the inline rename before editingFinished can commit it."""
        if obj is getattr(self, "_rename_editor", None) and event.type() == QEvent.KeyPress and event.key() == Qt.Key_Escape:
            self._rename_cancelled = True
            self._commit_rename()
            return True
        return super().eventFilter(obj, event)

    def _commit_rename(self):
        editor = getattr(self, "_rename_editor", None)
        if editor is None:
            return
        cancelled = getattr(self, "_rename_cancelled", False)
        new_name = "" if cancelled else editor.text().strip()
        self._rename_editor = None
        editor.deleteLater()
        self.name_lbl.show()
        if cancelled or not new_name or new_name == self.layer.name:
            return

        layer_tree = getattr(self.viewer, "layer_tree", None) if self.viewer else None
        if layer_tree is not None:
            others = [l.name for l in layer_tree.all_layers() if l is not self.layer]
            self.layer.name = get_unique_layer_name(new_name, others)
        else:
            self.layer.name = new_name
        self.update_state()
        if self.viewer:
            self.viewer.stateCommitted.emit(f"Rename Layer ({self.layer.name})")

    def update_state(self):
        self.name_lbl.setText(self.layer.name)
        if self.tree_item is not None:
            self.tree_item.setData(0, Qt.UserRole, self.layer.name)
        col = COLOR_HIGHLIGHT if self.layer.visible else COLOR_TEXT_MUTED
        self.type_icon.setPixmap(get_layer_pixmap(self.layer, col, 14))
        self.eye_btn.setIcon(get_icon("eye_open" if self.layer.visible else "eye_closed", col, 14))
        self.eye_btn.setToolTip("Toggle Visibility" if self.layer.visible else "Layer Hidden")

        if isinstance(self.layer, GroupLayer) and hasattr(self, "fold_btn") and self.tree_item:
            is_exp = self.tree_item.isExpanded()
            fold_icon = "chevron_down" if is_exp else "chevron_right"
            self.fold_btn.setIcon(get_icon(fold_icon, COLOR_TEXT_SECONDARY, 12))
            self.fold_btn.setToolTip("Fold Closed" if is_exp else "Unfold Open")

    def set_selection_state(self, is_selected: bool, is_primary: bool, is_multi: bool = False):
        """Visually style row for Primary Selection vs Multi-Selected Secondary vs Unselected."""
        self.is_selected = bool(is_selected)
        self.is_primary = bool(is_primary)
        self.is_multi = bool(is_multi)
        if is_selected and is_primary:
            self.setStyleSheet(
                f"#LayerItemWidget {{ background-color: {COLOR_SELECTION}; border: 1px solid {COLOR_HIGHLIGHT}; border-radius: 4px; }}"
                "#LayerItemWidget QLabel { background: transparent; border: none; }"
            )
            self.name_lbl.setStyleSheet(f"color: {COLOR_TEXT_INVERSE}; font-size: 11px; font-weight: 700; background: transparent; border: none;")
        elif is_selected:
            self.setStyleSheet(
                "#LayerItemWidget { background-color: rgba(76, 139, 245, 0.14); border: 1px dashed rgba(76, 139, 245, 0.45); border-radius: 4px; }"
                "#LayerItemWidget QLabel { background: transparent; border: none; }"
            )
            self.name_lbl.setStyleSheet("color: #B2B8C6; font-size: 11px; font-weight: 500; background: transparent; border: none;")
        else:
            self.setStyleSheet(
                "#LayerItemWidget { background: transparent; border: 1px solid transparent; border-radius: 4px; }"
                "#LayerItemWidget QLabel { background: transparent; border: none; }"
            )
            col = COLOR_TEXT_PRIMARY if self.layer.visible else COLOR_TEXT_MUTED
            self.name_lbl.setStyleSheet(f"color: {col}; font-size: 11px; font-weight: 500; background: transparent; border: none;")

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
    """Tree widget supporting folder hierarchy, drag & drop, and keyboard shortcuts."""

    def __init__(self, viewer: "LayerHierarchy", parent=None):
        super().__init__(parent)
        self.viewer = viewer

    def dragEnterEvent(self, event):
        """Accept texture/output variable drops from the Variables panel."""
        if event.mimeData().hasFormat(MIME_VARIABLE_ITEM):
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat(MIME_VARIABLE_ITEM):
            event.acceptProposedAction()
            return
        super().dragMoveEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasFormat(MIME_VARIABLE_ITEM):
            payload = bytes(event.mimeData().data(MIME_VARIABLE_ITEM)).decode("utf-8")
            event.acceptProposedAction()
            self.viewer._drop_variable_payload(payload)
            return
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

        if key == Qt.Key_H and mod in (Qt.NoModifier, Qt.KeypadModifier):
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
    """Hierarchical Outliner panel observing backend LayerTree with primary/secondary selection support."""
    layerSelected = Signal(object)
    stateCommitted = Signal(str)
    documentationRequested = Signal(object)  # layer class whose reference page to open

    def __init__(self, parent=None, layer_tree: LayerTree | None = None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.layer_tree = layer_tree
        self._syncing_selection = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        # 1. Top Action Bar: Add Layer & Group Buttons
        top_bar = QWidget()
        tl = QHBoxLayout(top_bar)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(6)

        self.add_layer_btn = QPushButton("Add Layer")
        self.add_layer_btn.setIcon(get_icon("plus", COLOR_HIGHLIGHT, 13))
        self.add_layer_btn.setToolTip("Add a new layer to the project [Ctrl+Shift+A]")
        self.add_layer_btn.setCursor(Qt.PointingHandCursor)
        self.add_layer_btn.setStyleSheet(BUTTON_STYLE)
        self.add_layer_btn.clicked.connect(self._on_add_layer_clicked)
        tl.addWidget(self.add_layer_btn)

        self.add_group_btn = QPushButton("Group")
        self.add_group_btn.setIcon(get_icon("folder_plus", COLOR_TEXT_PRIMARY, 13))
        self.add_group_btn.setToolTip("Group selected layers or create an empty group [Ctrl+G]")
        self.add_group_btn.setCursor(Qt.PointingHandCursor)
        self.add_group_btn.setStyleSheet(BUTTON_STYLE)
        self.add_group_btn.clicked.connect(self._on_group_btn_clicked)
        tl.addWidget(self.add_group_btn)

        layout.addWidget(top_bar)

        # 2. Filter / Search Input Row
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Filter layers...")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._on_search_changed)
        self.search_edit.setStyleSheet(f"""
            QLineEdit {{
                background-color: {COLOR_BG_INPUT};
                border: 1px solid {COLOR_BORDER};
                border-radius: 3px;
                padding: 4px 8px;
                color: {COLOR_TEXT_PRIMARY};
                font-size: 11px;
            }}
            QLineEdit:focus {{
                border-color: {COLOR_BORDER_FOCUS};
            }}
        """)
        layout.addWidget(self.search_edit)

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

        # Hint when no layers exist in project
        self.empty_hint = QLabel(
            "Ctrl Shift A to add a new layer\n\nAdding a layer will create a new project",
            self.tree.viewport()
        )
        self.empty_hint.setAlignment(Qt.AlignCenter)
        self.empty_hint.setWordWrap(True)
        self.empty_hint.setContentsMargins(12, 12, 12, 12)
        self.empty_hint.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 11px; line-height: 1.5; background: transparent;")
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
        layer_tree.selection_changed.connect(self._on_model_selection_changed)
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
        item.setData(0, Qt.UserRole, layer.name)
        is_group = isinstance(layer, GroupLayer)
        if is_group:
            item.setFlags(item.flags() | Qt.ItemIsDropEnabled | Qt.ItemIsDragEnabled)
            item.setExpanded(getattr(layer, "is_expanded", True))
        else:
            item.setFlags((item.flags() & ~Qt.ItemIsDropEnabled) | Qt.ItemIsDragEnabled)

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
        """Reconstruct visual tree items directly from backend LayerTree, selecting the active/new layer."""
        if not self.layer_tree:
            return

        tree_sel_names = [it.layer.name for it in self.tree.selectedItems() if hasattr(it, "layer")]
        if self.layer_tree.selected_layers:
            selected_names = [l.name for l in self.layer_tree.selected_layers]
            primary_name = self.layer_tree.primary_layer.name if self.layer_tree.primary_layer else (selected_names[0] if selected_names else None)
        else:
            selected_names = tree_sel_names
            primary_name = selected_names[0] if selected_names else None

        self._syncing_selection = True
        try:
            self.tree.clear()
            for l in self.layer_tree.root_layers:
                self._create_tree_item(l, parent_item=None)

            all_items = self._get_all_tree_items()
            primary_item = None
            found_sel = []
            for it in all_items:
                if hasattr(it, "layer") and it.layer.name in selected_names:
                    found_sel.append(it)
                    if it.layer.name == primary_name:
                        primary_item = it

            if not primary_item and found_sel:
                primary_item = found_sel[0]

            if primary_item:
                idx = self.tree.indexFromItem(primary_item)
                if idx.isValid():
                    self.tree.selectionModel().setCurrentIndex(idx, QItemSelectionModel.NoUpdate)
            elif self.tree.topLevelItemCount() > 0:
                first = self.tree.topLevelItem(0)
                idx = self.tree.indexFromItem(first)
                if idx.isValid():
                    self.tree.selectionModel().setCurrentIndex(idx, QItemSelectionModel.NoUpdate)
                found_sel = [first]
            else:
                self.layerSelected.emit(None)

            for it in all_items:
                it.setSelected(it in found_sel)
        finally:
            self._syncing_selection = False

        self._update_selection_visuals()

        if hasattr(self, "search_edit") and self.search_edit.text():
            self._filter_tree(self.search_edit.text().strip().lower())

        if hasattr(self, "empty_hint"):
            is_empty = (self.tree.topLevelItemCount() == 0)
            self.empty_hint.setVisible(is_empty)
            if is_empty:
                if self.layer_tree and getattr(self.layer_tree, "has_data", False):
                    self.empty_hint.setText("Ctrl Shift A to add a new layer")
                else:
                    self.empty_hint.setText("Ctrl Shift A to add a new layer\n\nAdding a layer will create a new project")
                self.empty_hint.setGeometry(self.tree.viewport().rect())

    def _update_selection_visuals(self):
        """Update each tree row widget to reflect primary, secondary multi-selected, or unselected state."""
        selected_items = self.tree.selectedItems()
        curr_item = self.tree.currentItem()
        is_multi = len(selected_items) > 1

        primary_item = curr_item if (curr_item and curr_item in selected_items) else (selected_items[0] if selected_items else None)

        for it in self._get_all_tree_items():
            w = self.tree.itemWidget(it, 0)
            if isinstance(w, LayerItemWidget):
                is_sel = it in selected_items
                is_prim = (it is primary_item)
                w.set_selection_state(is_sel, is_prim, is_multi)

    def _on_model_selection_changed(self, layers: list[BaseLayer]):
        """Synchronize tree selection with backend model."""
        if self._syncing_selection:
            return
        self._syncing_selection = True
        try:
            target_names = [l.name for l in layers]
            primary_name = self.layer_tree.primary_layer.name if (self.layer_tree and self.layer_tree.primary_layer) else (target_names[0] if target_names else None)
            all_items = self._get_all_tree_items()
            primary_item = None
            found_sel = []
            for it in all_items:
                if hasattr(it, "layer") and it.layer.name in target_names:
                    found_sel.append(it)
                    if it.layer.name == primary_name:
                        primary_item = it

            if not primary_item and found_sel:
                primary_item = found_sel[0]

            if primary_item:
                idx = self.tree.indexFromItem(primary_item)
                if idx.isValid():
                    self.tree.selectionModel().setCurrentIndex(idx, QItemSelectionModel.NoUpdate)
            elif not target_names:
                self.tree.setCurrentItem(None)

            for it in all_items:
                it.setSelected(it in found_sel)
        finally:
            self._syncing_selection = False

        self._update_selection_visuals()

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

    def duplicate_selection(self):
        if not self.layer_tree:
            return
        self.layer_tree.set_selection(self._get_selected_layers())
        duplicates = self.layer_tree.duplicate_selection()
        if duplicates:
            self.stateCommitted.emit(f"Duplicate {duplicates[0].name}" if len(duplicates) == 1
                                     else f"Duplicate {len(duplicates)} Layers")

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
        curr = self.tree.currentItem()
        if curr and hasattr(curr, "layer"):
            if self.layer_tree.move_layer(curr.layer, -1):
                self.stateCommitted.emit(f"Move Up ({curr.layer.name})")

    def move_layer_down(self):
        if not self.layer_tree:
            return
        curr = self.tree.currentItem()
        if curr and hasattr(curr, "layer"):
            if self.layer_tree.move_layer(curr.layer, 1):
                self.stateCommitted.emit(f"Move Down ({curr.layer.name})")

    def delete_layers(self, items_to_delete=None):
        if not self.layer_tree:
            return
        if items_to_delete is None:
            items_to_delete = self.tree.selectedItems() or ([self.tree.currentItem()] if self.tree.currentItem() else [])
        layers = [it.layer for it in items_to_delete if hasattr(it, "layer")]
        if layers:
            self.layer_tree.remove_layers(layers)
            names = ", ".join(l.name for l in layers)
            self.stateCommitted.emit(f"Delete ({names})")

    def group_selected_layers(self):
        if not self.layer_tree:
            return
        selected = self._get_selected_layers()
        if not selected:
            return
        group = self.layer_tree.group_layers(selected)
        if group:
            self.stateCommitted.emit(f"Group Layers into {group.name}")

    def toggle_selected_visibility(self):
        selected = self._get_selected_layers()
        if not selected:
            return
        any_visible = any(l.visible for l in selected)
        target_state = not any_visible
        for l in selected:
            l.set_visible(target_state)
        self.refresh()
        self.stateCommitted.emit(f"{'Hide' if any_visible else 'Show'} Layers")

    def refresh(self):
        """Update widgets without rebuilding tree."""
        for it in self._get_all_tree_items():
            w = self.tree.itemWidget(it, 0)
            if isinstance(w, LayerItemWidget):
                w.update_state()
        self._update_selection_visuals()

    def _drop_variable_payload(self, payload: str):
        """Add a texture variable or output texture as a layer (Variables panel drop)."""
        win = self.window()
        if not hasattr(win, "add_layer"):
            return
        if payload.startswith("texture:"):
            from slip.layers.import_layer import ImportLayer

            file_path = payload[len("texture:"):]
            layer = ImportLayer.from_file(file_path)
            if layer is not None:
                win.add_layer(layer)
        elif payload.startswith("output:"):
            from slip.layers.output_texture_layer import OutputTextureLayer

            output_name = payload[len("output:"):]
            win.add_layer(OutputTextureLayer(output_name=output_name))

    def _on_tree_dropped(self):
        """Synchronize backend tree model order from visual tree items after drag & drop."""
        if not self.layer_tree:
            return
        layers_by_name = {l.name: l for l in self.layer_tree.all_layers()}

        def collect_children(parent_item) -> list[BaseLayer]:
            result = []
            count = parent_item.childCount() if parent_item is not None else self.tree.topLevelItemCount()
            for i in range(count):
                it = parent_item.child(i) if parent_item is not None else self.tree.topLevelItem(i)
                layer = getattr(it, "layer", None)
                if layer is None:
                    lname = it.data(0, Qt.UserRole)
                    layer = layers_by_name.get(lname)
                if layer is not None and layer not in result:
                    result.append(layer)
                    if isinstance(layer, GroupLayer):
                        layer.layers = collect_children(it)
                    elif it.childCount() > 0:
                        for child_layer in collect_children(it):
                            if child_layer not in result:
                                result.append(child_layer)
            return result

        self.layer_tree.root_layers = collect_children(None)
        if self.layer_tree.active_output is not None:
            self.layer_tree.active_output.preview_image = None
        self.layer_tree.topology_changed.emit()
        self.layer_tree.variables_changed.emit()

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

        act_duplicate = menu.addAction("Duplicate")
        act_duplicate.setShortcut(QKeySequence("Ctrl+D"))
        act_duplicate.triggered.connect(self.duplicate_selection)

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
        act_vis.setShortcut(QKeySequence("H"))
        act_vis.triggered.connect(self.toggle_selected_visibility)

        menu.addSeparator()

        act_docs = menu.addAction("View Documentation")
        act_docs.setShortcut(QKeySequence("F1"))
        act_docs.triggered.connect(lambda: self.documentationRequested.emit(type(item.layer)))

        menu.addSeparator()

        del_label = f"Delete ({len(selected)})" if len(selected) > 1 else "Delete"
        act_del = menu.addAction(del_label)
        act_del.setShortcut(QKeySequence("Del"))
        act_del.triggered.connect(lambda: self.delete_layers(selected))

        menu.exec(QCursor.pos())

    def _on_current_item_changed(self, current: QTreeWidgetItem | None, previous: QTreeWidgetItem | None):
        if self._syncing_selection:
            return
        if self.tree.selectedItems():
            self._on_selection_changed()
        else:
            layer = getattr(current, "layer", None) if current else None
            self.layerSelected.emit(layer)
            if self.layer_tree:
                self.layer_tree.set_selection([layer] if layer else [])
        self._update_selection_visuals()

    def _on_add_layer_clicked(self):
        win = self.window()
        if hasattr(win, "_popup_add_layer_menu"):
            win._popup_add_layer_menu()
        elif hasattr(win, "quick_add_palette"):
            win.quick_add_palette.show_palette()

    def _on_group_btn_clicked(self):
        if not self.layer_tree:
            return
        selected = self._get_selected_layers()
        if selected:
            self.group_selected_layers()
        else:
            # Create a new empty group at the top
            grp = GroupLayer(name="Group")
            self.layer_tree.add_layer(grp, index=0)
            self.stateCommitted.emit("Add Group")

    def _on_search_changed(self, text: str):
        self._filter_tree(text.strip().lower())

    def _filter_tree(self, query: str):
        """Recursively show or hide tree items matching search query."""
        def filter_item(item: QTreeWidgetItem) -> bool:
            lname = ""
            if hasattr(item, "layer") and item.layer:
                lname = item.layer.name.lower()
            elif item.data(0, Qt.UserRole):
                lname = str(item.data(0, Qt.UserRole)).lower()

            matches = bool(query in lname) if query else True
            any_child_matches = False
            for i in range(item.childCount()):
                child = item.child(i)
                if filter_item(child):
                    any_child_matches = True

            should_show = matches or any_child_matches
            item.setHidden(not should_show)
            if any_child_matches and query:
                item.setExpanded(True)
            return should_show

        for i in range(self.tree.topLevelItemCount()):
            filter_item(self.tree.topLevelItem(i))

    def _on_selection_changed(self):
        if self._syncing_selection:
            return
        self._syncing_selection = True
        try:
            selected = self.tree.selectedItems()
            if not selected:
                self.layerSelected.emit(None)
                if self.layer_tree:
                    self.layer_tree.set_selection([])
                self._update_selection_visuals()
                return

            curr = self.tree.currentItem()
            primary_item = curr if (curr and curr in selected) else selected[0]
            primary_layer = getattr(primary_item, "layer", None)

            ordered_layers = [primary_layer] + [
                it.layer for it in selected
                if hasattr(it, "layer") and it.layer is not primary_layer
            ]

            self.layerSelected.emit(primary_layer)
            if self.layer_tree:
                self.layer_tree.set_selection(ordered_layers, primary=primary_layer)
        finally:
            self._syncing_selection = False

        self._update_selection_visuals()
