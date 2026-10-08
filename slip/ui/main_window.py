"""
SLIP Main Window: Dynamic Layer Registry, Layer Viewer, and Layer Inspector.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QMainWindow, QDockWidget, QLabel, QMenu,
    QApplication, QTabWidget
)
from slip.layers import discover_layer_types
from slip.ui.theme import COLOR_HIGHLIGHT
from slip.ui.canvas import CanvasView
from slip.ui.layer_viewer import LayerViewer
from slip.ui.layer_inspector import LayerInspector
from slip.ui.canvas_settings import CanvasSettings


class SlipMainWindow(QMainWindow):
    """Main application window with dynamic layer discovery, viewer, inspector, canvas settings, and canvas."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("SLIP — Layered Image Processor")
        self.resize(1280, 800)
        self.setDockOptions(
            QMainWindow.AnimatedDocks |
            QMainWindow.AllowNestedDocks |
            QMainWindow.AllowTabbedDocks |
            QMainWindow.GroupedDragging
        )
        self.setTabPosition(Qt.DockWidgetArea.AllDockWidgetAreas, QTabWidget.TabPosition.North)

        # Central Canvas Workspace
        self.canvas = CanvasView(self)
        self.setCentralWidget(self.canvas)

        # Build Menus (including dynamic layer loading)
        self._init_menus()

        # Build Docks (Layer Viewer, Layer Inspector, Canvas Settings)
        self._init_docks()

        # Connect Layer Viewer <-> Layer Inspector <-> Canvas
        self.layer_viewer.layerSelected.connect(self.layer_inspector.set_layer)
        self.layer_inspector.layerModified.connect(self.canvas.update_layer)
        self.layer_inspector.layerModified.connect(lambda _: self.layer_viewer.refresh())

        # Connect Canvas <-> Canvas Settings
        self.canvas.canvasSizeChanged.connect(self.canvas_settings.set_canvas_size)
        self.canvas.canvasBgChanged.connect(self.canvas_settings.set_canvas_bg)
        self.canvas_settings.sizeChanged.connect(lambda w, h: self.canvas.set_canvas_size(w, h, recenter=False))
        self.canvas_settings.bgChanged.connect(self.canvas.set_canvas_bg)

        self._default_state = self.saveState()

    def _init_menus(self):
        mb = self.menuBar()

        # File Menu
        self.file_menu = mb.addMenu("&File")
        for text, shortcut in [("&New", "Ctrl+N"), ("&Open...", "Ctrl+O"), ("Open &Recent", "Ctrl+Shift+O")]:
            act = self.file_menu.addAction(text)
            if shortcut:
                act.setShortcut(shortcut)

        self.file_menu.addSeparator()
        for text, shortcut in [("&Save", "Ctrl+S"), ("Save &As...", "Ctrl+Shift+S"), ("Save &Copy...", None)]:
            act = self.file_menu.addAction(text)
            if shortcut:
                act.setShortcut(shortcut)

        self.file_menu.addSeparator()
        self.import_menu = self.file_menu.addMenu("&Import")
        self.export_menu = self.file_menu.addMenu("&Export")
        self.export_menu.addAction("&PNG")

        # Dynamically discover and register all layer types into menus
        self._register_layer_types()

        self.file_menu.addSeparator()
        self.file_menu.addAction("&Quit", self.close, "Ctrl+Q")

        # View Menu
        view_menu = mb.addMenu("&View")
        view_menu.addAction("&Recenter", self.canvas.recenter, ".")

        # Window Menu
        self.win_menu = mb.addMenu("&Window")

    def _register_layer_types(self):
        """Scan the slip.layers directory and wire actions into the menu bar dynamically."""
        layer_classes = discover_layer_types()
        for cls in layer_classes:
            parent_menu = self._resolve_menu(cls.MENU_PARENT)
            if parent_menu:
                act = parent_menu.addAction(cls.MENU_LABEL)
                if getattr(cls, "MENU_SHORTCUT", None):
                    act.setShortcut(cls.MENU_SHORTCUT)
                act.triggered.connect(lambda checked=False, c=cls: self._import_layer_type(c))

    def _resolve_menu(self, path_tuple) -> QMenu:
        """Resolve or create nested menu path (e.g. ('&File', '&Import'))."""
        if path_tuple == ("&File", "&Import"):
            return self.import_menu
        current = self.menuBar()
        for item in path_tuple:
            found = False
            for act in current.actions():
                if act.menu() and act.menu().title() == item:
                    current = act.menu()
                    found = True
                    break
            if not found:
                current = current.addMenu(item)
        return current

    def add_layer(self, layer):
        """Add any valid BaseLayer instance to canvas and viewer."""
        if layer and getattr(layer, "is_valid", True):
            self.canvas.add_layer(layer)
            self.layer_viewer.add_layer(layer)
            return layer
        return None

    def _import_layer_type(self, layer_cls):
        """Invoke interactive creation dialog for a layer class and add to window."""
        layer = layer_cls.create_layer(self)
        if layer:
            self.add_layer(layer)

    def _init_docks(self):
        # 1. Left Panel
        self._add_placeholder_dock("Left Panel", Qt.LeftDockWidgetArea)

        # 2. Layer Viewer (Right Top)
        self.layer_viewer = LayerViewer(self)
        dock_viewer = self._create_dock("Layer Viewer", "Dock_LayerViewer", self.layer_viewer)
        self.addDockWidget(Qt.RightDockWidgetArea, dock_viewer)
        self.win_menu.addAction(dock_viewer.toggleViewAction())

        # 3. Layer Inspector (Right Bottom)
        self.layer_inspector = LayerInspector(self)
        dock_inspector = self._create_dock("Layer Inspector", "Dock_LayerInspector", self.layer_inspector)
        self.addDockWidget(Qt.RightDockWidgetArea, dock_inspector)
        self.win_menu.addAction(dock_inspector.toggleViewAction())

        # 4. Canvas Settings (Tabbed with Layer Inspector)
        self.canvas_settings = CanvasSettings(self)
        dock_canvas = self._create_dock("Canvas Settings", "Dock_CanvasSettings", self.canvas_settings)
        self.addDockWidget(Qt.RightDockWidgetArea, dock_canvas)
        self.tabifyDockWidget(dock_inspector, dock_canvas)
        dock_inspector.raise_()
        self.win_menu.addAction(dock_canvas.toggleViewAction())

        # 5. Bottom Panel
        self._add_placeholder_dock("Bottom Panel", Qt.BottomDockWidgetArea)

        self.win_menu.addSeparator()
        self.win_menu.addAction("Reset Layout", lambda: self.restoreState(self._default_state))

    def _create_dock(self, title: str, obj_name: str, widget) -> QDockWidget:
        dock = QDockWidget(title, self)
        dock.setObjectName(obj_name)
        dock.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetClosable)
        dock.setWidget(widget)
        return dock

    def _add_placeholder_dock(self, title: str, area: Qt.DockWidgetArea):
        lbl = QLabel(f"<b>{title}</b>", alignment=Qt.AlignTop)
        lbl.setStyleSheet(f"color: {COLOR_HIGHLIGHT}; font-size: 12px; padding: 12px;")
        dock = self._create_dock(title, f"Dock_{title.replace(' ', '')}", lbl)
        self.addDockWidget(area, dock)
        self.win_menu.addAction(dock.toggleViewAction())

    def createPopupMenu(self):
        """Right-click on any dock pane, title, or tab bar shows only 'Close Tab'."""
        w = QApplication.widgetAt(QCursor.pos())
        dock = None
        while w:
            if isinstance(w, QDockWidget):
                dock = w
                break
            if hasattr(w, "tabAt"):
                idx = w.tabAt(w.mapFromGlobal(QCursor.pos()))
                title = w.tabText(idx) if idx >= 0 else ""
                dock = next((d for d in self.findChildren(QDockWidget) if d.windowTitle() == title), None)
                if dock:
                    break
            w = w.parentWidget()

        menu = QMenu(self)
        if dock:
            menu.addAction("Close Tab", dock.close)
        return menu
