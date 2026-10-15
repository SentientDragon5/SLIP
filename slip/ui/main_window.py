"""
SLIP Main Window: Dynamic Layer Registry, Layer Viewer, Layer Inspector, and YAML Text Editor.
"""

import copy
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCursor, QUndoStack, QUndoCommand, QKeySequence
from PySide6.QtWidgets import QMainWindow, QDockWidget, QLabel, QMenu, QApplication, QTabWidget, QWidget
from slip.layers import discover_layer_types, get_unique_layer_name
from slip.core.layer_tree import LayerTree
from slip.ui.theme import COLOR_HIGHLIGHT
from slip.ui.canvas import CanvasView
from slip.ui.layer_viewer import LayerViewer
from slip.ui.layer_inspector import LayerInspector
from slip.ui.text_editor import LayerTextEditor
from slip.ui.canvas_settings import CanvasSettings
from slip.ui.status_bar import SlipStatusBar
from slip.ui.texture_picker import TexturePicker
from slip.ui.dock_title_bar import SlipDockTitleBar, create_dock_context_menu


class DocumentSnapshotCommand(QUndoCommand):
    """Undoable document command restoring full layer hierarchy snapshots."""

    def __init__(self, description: str, old_state: dict, new_state: dict, restore_fn):
        super().__init__(description)
        self.old_state = old_state
        self.new_state = new_state
        self.restore_fn = restore_fn
        self._initial = True

    def undo(self):
        self.restore_fn(self.old_state)

    def redo(self):
        if self._initial:
            self._initial = False
            return
        self.restore_fn(self.new_state)


class SlipMainWindow(QMainWindow):
    """Main application window connecting LayerTree backend with Canvas, Outliner, Inspector, and Text Editor."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("SLIP — Layered Image Processor")
        self.resize(1280, 800)
        self.setDockOptions(QMainWindow.AllowNestedDocks | QMainWindow.AllowTabbedDocks)
        self.setDockNestingEnabled(True)
        self.setTabPosition(Qt.DockWidgetArea.AllDockWidgetAreas, QTabWidget.TabPosition.North)

        # Backend Model
        self.layer_tree = LayerTree()

        # Global Undo/Redo Stack
        self.undo_stack = QUndoStack(self)
        self._last_undo_state: dict = self.layer_tree.to_dict()
        self._is_restoring_undo: bool = False
        self._undo_debounce_timer = QTimer(self)
        self._undo_debounce_timer.setSingleShot(True)
        self._undo_debounce_timer.timeout.connect(lambda: self.commit_undo("Modify Layer"))

        # Workspace Viewport
        self.canvas = CanvasView(self, layer_tree=self.layer_tree)
        self.setCentralWidget(self.canvas)

        self._init_menus()
        self._init_docks()

        # Wiring
        self.layer_tree.selection_changed.connect(self._on_tree_selection_changed)
        self.layer_viewer.stateCommitted.connect(self.commit_undo)
        self.text_editor.stateCommitted.connect(self.commit_undo)
        self.layer_inspector.layerModified.connect(self._on_inspector_layer_modified)

        self.layer_tree.document_resized.connect(self.canvas_settings.set_canvas_size)
        self.layer_tree.document_bg_changed.connect(self.canvas_settings.set_canvas_bg)
        self.canvas_settings.sizeChanged.connect(self.layer_tree.set_canvas_size)
        self.canvas_settings.bgChanged.connect(self.layer_tree.set_canvas_bg)

        # VS Code-Style Bottom Status Bar
        self.status_bar = SlipStatusBar(self)
        self.setStatusBar(self.status_bar)

        self.undo_stack.indexChanged.connect(self._update_status_bar_last_action)
        self.status_bar.undoRequested.connect(self.undo_stack.undo)

        self.text_editor.parseStatusChanged.connect(self.status_bar.set_parse_status)
        self.status_bar.autoSyncToggled.connect(self.text_editor.set_auto_sync)
        self.text_editor.autoSyncChanged.connect(self.status_bar.set_auto_sync)
        self.status_bar.parseStatusClicked.connect(self.text_editor.reveal_problems_or_jump)

        self._default_state = self.saveState()

    def _update_status_bar_last_action(self, index=0):
        if self.undo_stack.canUndo():
            self.status_bar.set_last_action(self.undo_stack.undoText(), can_undo=True)
        else:
            self.status_bar.set_last_action(None, can_undo=False)

    def _on_tree_selection_changed(self, selected: list):
        layer = selected[0] if selected else None
        self.layer_inspector.set_layer(layer)

    def _on_inspector_layer_modified(self, layer):
        self.layer_viewer.refresh()
        if not self._is_restoring_undo:
            self._undo_debounce_timer.start(400)

    def commit_undo(self, description: str):
        if getattr(self, "_is_restoring_undo", False):
            return
        new_state = copy.deepcopy(self.layer_tree.to_dict())
        cmd = DocumentSnapshotCommand(description, self._last_undo_state, new_state, self._restore_document_state)
        self.undo_stack.push(cmd)
        self._last_undo_state = copy.deepcopy(new_state)

    def _restore_document_state(self, state: dict):
        self._is_restoring_undo = True
        try:
            self.layer_tree.from_dict(state)
            self._last_undo_state = copy.deepcopy(state)
        finally:
            self._is_restoring_undo = False

    def _init_menus(self):
        mb = self.menuBar()

        # File
        self.file_menu = mb.addMenu("&File")
        for text, key in [("&New", "Ctrl+N"), ("&Open...", "Ctrl+O"), ("Open &Recent", "Ctrl+Shift+O")]:
            act = self.file_menu.addAction(text)
            if key: act.setShortcut(key)

        self.file_menu.addSeparator()
        for text, key in [("&Save", "Ctrl+S"), ("Save &As...", "Ctrl+Shift+S"), ("Save &Copy...", None)]:
            act = self.file_menu.addAction(text)
            if key: act.setShortcut(key)

        self.file_menu.addSeparator()
        self.import_menu = self.file_menu.addMenu("&Import")
        self.export_menu = self.file_menu.addMenu("&Export")
        self.export_menu.addAction("&PNG")

        # Edit (Global Undo, Redo, Cut, Copy, Paste)
        self.edit_menu = mb.addMenu("&Edit")
        self.act_undo = self.edit_menu.addAction("&Undo")
        self.act_undo.setShortcut(QKeySequence("Ctrl+Z"))
        self.act_undo.triggered.connect(self.undo_stack.undo)

        self.act_redo = self.edit_menu.addAction("&Redo")
        self.act_redo.setShortcuts([QKeySequence("Ctrl+Shift+Z"), QKeySequence("Ctrl+Y")])
        self.act_redo.triggered.connect(self.undo_stack.redo)

        self.undo_stack.canUndoChanged.connect(self.act_undo.setEnabled)
        self.undo_stack.canRedoChanged.connect(self.act_redo.setEnabled)
        self.act_undo.setEnabled(False)
        self.act_redo.setEnabled(False)

        self.edit_menu.addSeparator()
        self.act_cut = self.edit_menu.addAction("Cu&t", lambda: self.layer_viewer.cut_selection(), "Ctrl+X")
        self.act_copy = self.edit_menu.addAction("&Copy", lambda: self.layer_viewer.copy_selection(), "Ctrl+C")
        self.act_paste = self.edit_menu.addAction("&Paste", lambda: self.layer_viewer.paste(), "Ctrl+V")

        # Dynamic layers
        for cls in discover_layer_types():
            p_menu = self.import_menu if cls.MENU_PARENT == ("&File", "&Import") else self._resolve_menu(cls.MENU_PARENT)
            if p_menu:
                act = p_menu.addAction(cls.MENU_LABEL, lambda checked=False, c=cls: self.add_layer(c.create_layer(self)))
                if getattr(cls, "MENU_SHORTCUT", None):
                    act.setShortcut(cls.MENU_SHORTCUT)

        self.file_menu.addSeparator()
        self.file_menu.addAction("&Quit", self.close, "Ctrl+Q")

        # View & Window
        mb.addMenu("&View").addAction("&Recenter", self.canvas.recenter, ".")
        self.win_menu = mb.addMenu("&Window")

    def _resolve_menu(self, path_tuple) -> QMenu:
        curr = self.menuBar()
        for item in path_tuple:
            match = next((a.menu() for a in curr.actions() if a.menu() and a.menu().title() == item), None)
            curr = match or curr.addMenu(item)
        return curr

    def add_layer(self, layer):
        if layer and getattr(layer, "is_valid", True):
            added = self.layer_tree.add_layer(layer)
            self.commit_undo(f"Add {added.name}")
            return added
        return None

    def _init_docks(self):
        # 0. Texture Picker (Left Tab Dock)
        self.texture_picker = TexturePicker(self.layer_tree, self)
        dock_textures = self._add_dock("Texture Picker", "Dock_TexturePicker", self.texture_picker, Qt.LeftDockWidgetArea, min_w=240)

        # 1. Layer Viewer (Outliner)
        self.layer_viewer = LayerViewer(self, layer_tree=self.layer_tree)
        dock_viewer = self._add_dock("Layer Viewer", "Dock_LayerViewer", self.layer_viewer, Qt.RightDockWidgetArea, min_w=240)

        # 2. Layer Inspector
        self.layer_inspector = LayerInspector(self)
        dock_inspector = self._add_dock("Layer Inspector", "Dock_LayerInspector", self.layer_inspector, Qt.RightDockWidgetArea, min_w=260)

        # 3. YAML Text Editor
        self.text_editor = LayerTextEditor(self.layer_tree, self)
        dock_text_editor = self._add_dock("Text Editor", "Dock_TextEditor", self.text_editor, Qt.RightDockWidgetArea, min_w=260)

        # 4. Canvas Settings
        self.canvas_settings = CanvasSettings(self)
        dock_canvas = self._add_dock("Canvas Settings", "Dock_CanvasSettings", self.canvas_settings, Qt.RightDockWidgetArea, min_w=260)

        # Tabify Inspector, Text Editor, and Canvas Settings together
        self.tabifyDockWidget(dock_inspector, dock_text_editor)
        self.tabifyDockWidget(dock_text_editor, dock_canvas)
        dock_inspector.raise_()

        self.resizeDocks([dock_textures, dock_viewer, dock_inspector], [260, 260, 260], Qt.Horizontal)

        self.win_menu.addSeparator()
        self.win_menu.addAction("Reset Layout", lambda: self.restoreState(self._default_state))
        self._update_dock_titlebars()

    def showEvent(self, event):
        super().showEvent(event)
        self._update_dock_titlebars()

    def _update_dock_titlebars(self):
        if getattr(self, "_updating_docks", False):
            return
        self._updating_docks = True
        try:
            for dock in self.findChildren(QDockWidget):
                tab_title = getattr(dock, "_tab_titlebar", None)
                empty_title = getattr(dock, "_empty_titlebar", None)
                if not tab_title or not empty_title:
                    continue
                if dock.isFloating() or not [d for d in self.tabifiedDockWidgets(dock) if not d.isFloating() and not d.isHidden()]:
                    if dock.titleBarWidget() != tab_title:
                        dock.setTitleBarWidget(tab_title)
                elif dock.titleBarWidget() != empty_title:
                    dock.setTitleBarWidget(empty_title)
        finally:
            self._updating_docks = False

    def _add_dock(self, title: str, obj_name: str, widget, area: Qt.DockWidgetArea, min_w=0) -> QDockWidget:
        dock = QDockWidget(title, self)
        dock.setObjectName(obj_name)
        dock.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetClosable | QDockWidget.DockWidgetFloatable)
        if min_w:
            dock.setMinimumWidth(min_w)
        if isinstance(widget, QLabel):
            widget.setStyleSheet(f"color: {COLOR_HIGHLIGHT}; font-size: 12px; padding: 12px;")
        widget.setAttribute(Qt.WA_StyledBackground, True)
        dock.setWidget(widget)
        dock._tab_titlebar = SlipDockTitleBar(dock, self)
        dock._empty_titlebar = QWidget()
        dock.setTitleBarWidget(dock._tab_titlebar)
        dock.topLevelChanged.connect(lambda _: self._update_dock_titlebars())
        self.addDockWidget(area, dock)
        self.win_menu.addAction(dock.toggleViewAction())
        return dock

    def createPopupMenu(self):
        w = QApplication.widgetAt(QCursor.pos())
        while w and not isinstance(w, QDockWidget):
            w = w.parentWidget()
        return create_dock_context_menu(w, self) if w else super().createPopupMenu()
