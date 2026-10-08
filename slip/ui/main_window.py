"""
SLIP Main Window: Base Dockable Workspace with Canvas.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QMainWindow, QDockWidget, QLabel, QMenu,
    QApplication, QTabWidget, QFileDialog
)
from slip.ui.theme import COLOR_HIGHLIGHT
from slip.ui.canvas import CanvasView


class SlipMainWindow(QMainWindow):
    """Main application window with dockable panes and central canvas."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("SLIP — Dockable Workspace")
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

        # Build Menus
        self._init_menus()

        # Build Docks
        self._init_docks()

        self._default_state = self.saveState()

    def _init_menus(self):
        mb = self.menuBar()

        # File Menu
        file_menu = mb.addMenu("&File")
        for text, shortcut in [("&New", "Ctrl+N"), ("&Open...", "Ctrl+O"), ("Open &Recent", "Ctrl+Shift+O")]:
            act = file_menu.addAction(text)
            if shortcut:
                act.setShortcut(shortcut)

        file_menu.addSeparator()
        for text, shortcut in [("&Save", "Ctrl+S"), ("Save &As...", "Ctrl+Shift+S"), ("Save &Copy...", None)]:
            act = file_menu.addAction(text)
            if shortcut:
                act.setShortcut(shortcut)

        file_menu.addSeparator()
        import_menu = file_menu.addMenu("&Import")
        import_menu.addAction("&PNG", self._import_png)

        export_menu = file_menu.addMenu("&Export")
        export_menu.addAction("&PNG")

        file_menu.addSeparator()
        file_menu.addAction("&Quit", self.close, "Ctrl+Q")

        # View Menu
        view_menu = mb.addMenu("&View")
        view_menu.addAction("&Recenter", self.canvas.recenter, ".")

        # Window Menu placeholder (populated in _init_docks)
        self.win_menu = mb.addMenu("&Window")

    def _init_docks(self):
        docks = [
            ("Left Panel", Qt.LeftDockWidgetArea),
            ("Right Top Panel", Qt.RightDockWidgetArea),
            ("Right Bottom Panel", Qt.RightDockWidgetArea),
            ("Bottom Panel", Qt.BottomDockWidgetArea),
        ]

        for title, area in docks:
            dock = QDockWidget(title, self)
            dock.setObjectName(f"Dock_{title.replace(' ', '')}")
            dock.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetClosable)
            
            lbl = QLabel(f"<b>{title}</b>", alignment=Qt.AlignTop)
            lbl.setStyleSheet(f"color: {COLOR_HIGHLIGHT}; font-size: 12px; padding: 12px;")
            dock.setWidget(lbl)
            
            self.addDockWidget(area, dock)
            self.win_menu.addAction(dock.toggleViewAction())

        self.win_menu.addSeparator()
        self.win_menu.addAction("Reset Layout", lambda: self.restoreState(self._default_state))

    def _import_png(self):
        """Open a file dialog and load a PNG onto the canvas."""
        path, _ = QFileDialog.getOpenFileName(self, "Import PNG", "", "PNG Images (*.png);;All Files (*.*)")
        if path:
            self.canvas.load_image(path)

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
