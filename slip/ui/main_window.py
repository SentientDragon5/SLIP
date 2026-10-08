"""
SLIP Main Window: Base Dockable Windows GUI.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QMainWindow, QDockWidget, QLabel, QMenu,
    QApplication, QTabWidget
)
from slip.ui.theme import COLOR_HIGHLIGHT


class SlipMainWindow(QMainWindow):
    """Main application window with dockable panes."""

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

        # Central Workspace
        central = QLabel("Central Workspace", self, alignment=Qt.AlignCenter)
        central.setObjectName("CentralWorkspace")
        self.setCentralWidget(central)

        # Initialize Base Docks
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
            dock.setFeatures(QDockWidget.DockWidgetMovable)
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
