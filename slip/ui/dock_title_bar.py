"""
SLIP Dock System: Custom Tab Headers, Pop Out Windows, and Docking.
"""

from PySide6.QtCore import Qt, QPoint
from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QLabel, QPushButton, QMenu,
    QDockWidget, QMainWindow
)
from slip.ui.icons import get_icon
from slip.ui.theme import COLOR_HIGHLIGHT, COLOR_BORDER, COLOR_BG_PANEL, COLOR_BG_ELEVATED, COLOR_TEXT_PRIMARY


def pop_out_dock(dock: QDockWidget):
    """Detach dock into a floating window."""
    dock.setFloating(True)
    dock.raise_()
    dock.activateWindow()


def create_dock_context_menu(dock: QDockWidget, win: QMainWindow) -> QMenu:
    """Create context menu for dock headers and tabs."""
    menu = QMenu(win)
    if dock.isFloating():
        menu.addAction("Dock Window", lambda: (dock.setFloating(False), win.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock), win._update_dock_titlebars()))
    else:
        menu.addAction("Pop Out", lambda: pop_out_dock(dock))
    menu.addSeparator()
    menu.addAction("Close Window", dock.close)
    return menu


class SlipDockTitleBar(QWidget):
    """Flush tab header for standalone and floating QDockWidgets."""

    def __init__(self, dock: QDockWidget, win: QMainWindow):
        super().__init__(dock)
        self.dock, self.win = dock, win
        self.setFixedHeight(26)
        self._drag_start = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 4, 0)
        layout.setSpacing(0)

        self.tab_label = QLabel(f" {dock.windowTitle()} ")
        self.tab_label.setFixedHeight(26)
        self.tab_label.setStyleSheet(f"background-color: {COLOR_BG_PANEL}; color: {COLOR_TEXT_PRIMARY}; border: 1px solid {COLOR_BORDER}; border-bottom: 1px solid {COLOR_BG_PANEL}; border-top: 2px solid {COLOR_HIGHLIGHT}; border-top-left-radius: 4px; border-top-right-radius: 4px; padding: 3px 12px; font-weight: 600; font-size: 11px;")
        layout.addWidget(self.tab_label)

        filler = QWidget()
        filler.setStyleSheet(f"border-bottom: 1px solid {COLOR_BORDER}; background: transparent;")
        layout.addWidget(filler, 1)

        btn_style = f"QPushButton {{ background: transparent; border: none; border-radius: 3px; padding: 2px; }} QPushButton:hover {{ background: {COLOR_BG_ELEVATED}; }}"

        self.pop_btn = QPushButton()
        self.pop_btn.setFixedSize(20, 20)
        self.pop_btn.setStyleSheet(btn_style)
        self._update_pop_icon()
        self.pop_btn.clicked.connect(self._toggle_float)
        layout.addWidget(self.pop_btn)

        self.close_btn = QPushButton()
        self.close_btn.setIcon(get_icon("close", size=12))
        self.close_btn.setToolTip("Close Window")
        self.close_btn.setFixedSize(20, 20)
        self.close_btn.setStyleSheet(btn_style)
        self.close_btn.clicked.connect(dock.close)
        layout.addWidget(self.close_btn)

    def _update_pop_icon(self):
        is_f = self.dock.isFloating()
        self.pop_btn.setIcon(get_icon("dock_in" if is_f else "pop_out", size=12))
        self.pop_btn.setToolTip("Dock Back" if is_f else "Pop Out Window")

    def _toggle_float(self):
        if self.dock.isFloating():
            self.dock.setFloating(False)
            self.win.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.dock)
        else:
            pop_out_dock(self.dock)
        self._update_pop_icon()
        self.win._update_dock_titlebars()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_start = event.globalPosition().toPoint() - self.dock.pos()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (event.buttons() & Qt.LeftButton) and self._drag_start is not None:
            if self.dock.isFloating():
                self.dock.move(event.globalPosition().toPoint() - self._drag_start)
        super().mouseMoveEvent(event)

    def contextMenuEvent(self, event):
        create_dock_context_menu(self.dock, self.win).exec(event.globalPos())
