"""
SLIP Dock System: Custom Tab Headers, Pop Out Windows, Tab Dragging and Docking.
"""

from PySide6.QtCore import Qt, QPoint, QObject, QEvent
from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QLabel, QPushButton, QMenu,
    QDockWidget, QMainWindow, QTabBar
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
        menu.addAction("Pop Out Window", lambda: (pop_out_dock(dock), win._update_dock_titlebars()))
    menu.addSeparator()
    menu.addAction("Close Window", dock.close)
    return menu


class DockTabBarFilter(QObject):
    """Event filter on QMainWindow's internal QTabBar to allow dragging tabs out to float them."""

    def __init__(self, win: QMainWindow):
        super().__init__(win)
        self.win = win
        self._press_pos = None
        self._tab_idx = -1

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if not isinstance(watched, QTabBar):
            return super().eventFilter(watched, event)

        if event.type() == QEvent.MouseButtonPress:
            if event.button() == Qt.LeftButton:
                self._press_pos = event.position().toPoint()
                self._tab_idx = watched.tabAt(event.position().toPoint())
            elif event.button() == Qt.RightButton:
                idx = watched.tabAt(event.position().toPoint())
                if idx >= 0:
                    dock = self._find_dock_by_title(watched.tabText(idx))
                    if dock:
                        create_dock_context_menu(dock, self.win).exec(event.globalPosition().toPoint())
                        return True

        elif event.type() == QEvent.MouseButtonDblClick:
            if event.button() == Qt.LeftButton:
                idx = watched.tabAt(event.position().toPoint())
                if idx >= 0:
                    dock = self._find_dock_by_title(watched.tabText(idx))
                    if dock:
                        pop_out_dock(dock)
                        self.win._update_dock_titlebars()
                        return True

        elif event.type() == QEvent.MouseMove:
            if (event.buttons() & Qt.LeftButton) and self._press_pos is not None and self._tab_idx >= 0:
                dist = (event.position().toPoint() - self._press_pos).manhattanLength()
                # If dragged vertically out of tab bar or moved significantly
                tab_rect = watched.rect()
                is_outside = not tab_rect.adjusted(-5, -15, 5, 15).contains(event.position().toPoint())
                if dist > 20 or is_outside:
                    dock = self._find_dock_by_title(watched.tabText(self._tab_idx))
                    if dock:
                        self._tab_idx = -1
                        self._press_pos = None
                        pop_out_dock(dock)
                        dock.move(event.globalPosition().toPoint() - QPoint(dock.width() // 2, 12))
                        self.win._update_dock_titlebars()
                        return True

        elif event.type() == QEvent.MouseButtonRelease:
            self._press_pos = None
            self._tab_idx = -1

        return super().eventFilter(watched, event)

    def _find_dock_by_title(self, title: str) -> QDockWidget | None:
        title = title.strip()
        for dock in self.win.findChildren(QDockWidget):
            if dock.windowTitle().strip() == title:
                return dock
        return None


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
            else:
                cur = event.globalPosition().toPoint()
                if (cur - (self._drag_start + self.dock.pos())).manhattanLength() > 10:
                    pop_out_dock(self.dock)
                    self.dock.move(cur - QPoint(self.dock.width() // 2, 12))
                    self._update_pop_icon()
                    self.win._update_dock_titlebars()
        super().mouseMoveEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._toggle_float()
        super().mouseDoubleClickEvent(event)

    def contextMenuEvent(self, event):
        create_dock_context_menu(self.dock, self.win).exec(event.globalPos())
