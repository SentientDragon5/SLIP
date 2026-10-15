"""
SLIP Main Window: Dynamic Layer Registry, Layer Viewer, and Layer Inspector.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QMainWindow, QDockWidget, QLabel, QMenu, QApplication, QTabWidget, QWidget, QTabBar
from slip.layers import discover_layer_types, get_unique_layer_name
from slip.ui.theme import COLOR_HIGHLIGHT
from slip.ui.canvas import CanvasView
from slip.ui.layer_viewer import LayerViewer
from slip.ui.layer_inspector import LayerInspector
from slip.ui.canvas_settings import CanvasSettings
from slip.ui.dock_title_bar import SlipDockTitleBar, SlipTabBarFilter, create_dock_context_menu


class SlipMainWindow(QMainWindow):
    """Main application window with dynamic layer discovery, viewer, inspector, canvas settings, and canvas."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("SLIP — Layered Image Processor")
        self.resize(1280, 800)
        self.setDockOptions(QMainWindow.AllowNestedDocks | QMainWindow.AllowTabbedDocks)
        self.setDockNestingEnabled(True)
        self.setTabPosition(Qt.DockWidgetArea.AllDockWidgetAreas, QTabWidget.TabPosition.North)

        # Workspace
        self.canvas = CanvasView(self)
        self.setCentralWidget(self.canvas)

        self._init_menus()
        self._init_docks()

        # Wiring
        self.layer_viewer.layerSelected.connect(self.layer_inspector.set_layer)
        self.layer_viewer.layerModified.connect(self.canvas.update_layer)
        self.layer_viewer.orderChanged.connect(self.canvas.set_layers)
        self.layer_inspector.layerModified.connect(self.canvas.update_layer)
        self.layer_inspector.layerModified.connect(lambda _: self.layer_viewer.refresh())

        self.canvas.canvasSizeChanged.connect(self.canvas_settings.set_canvas_size)
        self.canvas.canvasBgChanged.connect(self.canvas_settings.set_canvas_bg)
        self.canvas_settings.sizeChanged.connect(lambda w, h: self.canvas.set_canvas_size(w, h, recenter=False))
        self.canvas_settings.bgChanged.connect(self.canvas.set_canvas_bg)

        self._default_state = self.saveState()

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
            layer.name = get_unique_layer_name(layer.name, [l.name for l in self.layer_viewer.all_layers()])
            self.canvas.add_layer(layer)
            self.layer_viewer.add_layer(layer)
            return layer
        return None

    def _init_docks(self):
        self._add_dock("Left Panel", "Dock_LeftPanel", QLabel("<b>Left Panel</b>", alignment=Qt.AlignTop), Qt.LeftDockWidgetArea)

        self.layer_viewer = LayerViewer(self)
        dock_viewer = self._add_dock("Layer Viewer", "Dock_LayerViewer", self.layer_viewer, Qt.RightDockWidgetArea, min_w=240)

        self.layer_inspector = LayerInspector(self)
        dock_inspector = self._add_dock("Layer Inspector", "Dock_LayerInspector", self.layer_inspector, Qt.RightDockWidgetArea, min_w=260)

        self.canvas_settings = CanvasSettings(self)
        dock_canvas = self._add_dock("Canvas Settings", "Dock_CanvasSettings", self.canvas_settings, Qt.RightDockWidgetArea, min_w=260)
        self.tabifyDockWidget(dock_inspector, dock_canvas)
        dock_inspector.raise_()

        self._add_dock("Bottom Panel", "Dock_BottomPanel", QLabel("<b>Bottom Panel</b>", alignment=Qt.AlignTop), Qt.BottomDockWidgetArea)
        self.resizeDocks([dock_viewer, dock_inspector], [280, 280], Qt.Horizontal)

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

            if not hasattr(self, "_tab_bar_filter"):
                self._tab_bar_filter = SlipTabBarFilter(self)
            for tb in self.findChildren(QTabBar):
                if not tb.property("_hooked"):
                    tb.setProperty("_hooked", True)
                    tb.installEventFilter(self._tab_bar_filter)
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
