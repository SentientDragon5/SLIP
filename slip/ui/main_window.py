"""
SLIP Main Window: Base Dockable Windows GUI with Canvas.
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

        # File Menu
        file_menu = self.menuBar().addMenu("&File")

        new_act = file_menu.addAction("&New")
        new_act.setShortcut("Ctrl+N")

        open_act = file_menu.addAction("&Open...")
        open_act.setShortcut("Ctrl+O")

        recent_act = file_menu.addAction("Open &Recent")
        recent_act.setShortcut("Ctrl+Shift+O")

        file_menu.addSeparator()

        save_act = file_menu.addAction("&Save")
        save_act.setShortcut("Ctrl+S")

        save_as_act = file_menu.addAction("Save &As...")
        save_as_act.setShortcut("Ctrl+Shift+S")

        file_menu.addAction("Save &Copy...")

        file_menu.addSeparator()

        import_menu = file_menu.addMenu("&Import")
        import_png_act = import_menu.addAction("&PNG")
        import_png_act.triggered.connect(self._import_png)

        export_menu = file_menu.addMenu("&Export")
        export_menu.addAction("&PNG")

        file_menu.addSeparator()

        quit_act = file_menu.addAction("&Quit")
        quit_act.setShortcut("Ctrl+Q")
        quit_act.triggered.connect(self.close)

        # Window Menu & Base Docks
        win_menu = self.menuBar().addMenu("&Window")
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
            lbl.setContextMenuPolicy(Qt.CustomContextMenu)
            lbl.customContextMenuRequested.connect(lambda p, d=dock: self._show_close_menu(d))
            dock.setWidget(lbl)
            self.addDockWidget(area, dock)
            win_menu.addAction(dock.toggleViewAction())

        self._default_state = self.saveState()
        win_menu.addSeparator()
        win_menu.addAction("Reset Layout", lambda: self.restoreState(self._default_state))

    def _import_png(self):
        """Open a file dialog and load a PNG onto the canvas."""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Import PNG", "", "PNG Images (*.png);;All Files (*.*)"
        )
        if file_path:
            self.canvas.load_image(file_path)

    def _show_close_menu(self, dock):
        menu = QMenu(self)
        menu.addAction("Close Tab", dock.close)
        menu.exec(QCursor.pos())

    def createPopupMenu(self):
        """Right-click on dock titles or tab bars shows only 'Close Tab'."""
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
