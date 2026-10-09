"""
SLIP Dock System: Blender-style Tab Headers, Pop Out Windows, Continuous Dragging, Placing Drop Box, and Docking.
"""

from PySide6.QtCore import Qt, QObject, QEvent, QPoint, QRect, QTimer
from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QLabel, QPushButton, QMenu,
    QDockWidget, QTabBar, QMainWindow, QApplication
)
from PySide6.QtGui import QCursor
from slip.ui.icons import get_icon
from slip.ui.theme import COLOR_HIGHLIGHT, COLOR_BORDER, COLOR_BG_PANEL, COLOR_BG_ELEVATED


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


class DockDropOverlay(QWidget):
    """Translucent placing preview box showing docking target zones."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setStyleSheet(f"background-color: rgba(0, 229, 153, 0.22); border: 2px solid {COLOR_HIGHLIGHT}; border-radius: 4px;")
        self.hide()


class DockDragSession(QObject):
    """Continuous mouse tracker with visual drop indicator overlay for tab tearing and dock dragging."""

    def __init__(self, main_window: QMainWindow):
        super().__init__(main_window)
        self.win = main_window
        self.dock: QDockWidget | None = None
        self.grab_offset = QPoint(40, 13)
        self.target_action = None
        self.overlay = DockDropOverlay(self.win)
        self.timer = QTimer(self, interval=8, timeout=self._tick)

    def start_drag(self, dock: QDockWidget, grab_offset: QPoint):
        self.dock = dock
        self.grab_offset = grab_offset
        if not dock.isFloating():
            pop_out_dock(dock)
        dock.raise_()
        dock.activateWindow()
        dock.move(QCursor.pos() - self.grab_offset)
        self.timer.start()
        app = QApplication.instance()
        if app:
            app.installEventFilter(self)

    def _tick(self):
        if not (QApplication.mouseButtons() & Qt.LeftButton):
            self.end_drag()
        elif self.dock and self.dock.isFloating():
            self.dock.move(QCursor.pos() - self.grab_offset)
            self._update_preview()

    def _update_preview(self):
        pos = QCursor.pos()
        target, rect = self._compute_target(pos)
        self.target_action = target
        if rect:
            self.overlay.setGeometry(rect)
            self.overlay.show()
            self.overlay.raise_()
        else:
            self.overlay.hide()

    def _compute_target(self, pos: QPoint):
        if not self.win.frameGeometry().contains(pos):
            return None, None
        rel_pos = self.win.mapFromGlobal(pos)
        if not self.win.rect().contains(rel_pos):
            return None, None

        # 1. Check tab bars for tabify
        for tb in self.win.findChildren(QTabBar):
            if tb.isVisible():
                tb_geom = QRect(tb.mapTo(self.win, QPoint(0, 0)), tb.size())
                if tb_geom.contains(rel_pos):
                    idx = tb.tabAt(tb.mapFromGlobal(pos))
                    if idx >= 0:
                        target = next((d for d in self.win.findChildren(QDockWidget) if d != self.dock and d.windowTitle() == tb.tabText(idx) and not d.isFloating()), None)
                        if target:
                            return ('TABIFY', target), QRect(target.mapTo(self.win, QPoint(0, 0)), target.size())

        # 2. Check docked panels for split and tabify
        for d in self.win.findChildren(QDockWidget):
            if d != self.dock and not d.isFloating() and not d.isHidden():
                d_geom = QRect(d.mapTo(self.win, QPoint(0, 0)), d.size())
                if d_geom.contains(rel_pos):
                    rx = (rel_pos.x() - d_geom.x()) / max(1, d_geom.width())
                    ry = (rel_pos.y() - d_geom.y()) / max(1, d_geom.height())
                    if ry < 0.2:
                        return ('SPLIT', d, Qt.Vertical), QRect(d_geom.x(), d_geom.y(), d_geom.width(), d_geom.height() // 2)
                    if ry > 0.8:
                        return ('SPLIT', d, Qt.Vertical), QRect(d_geom.x(), d_geom.y() + d_geom.height() // 2, d_geom.width(), d_geom.height() // 2)
                    if rx < 0.2:
                        return ('SPLIT', d, Qt.Horizontal), QRect(d_geom.x(), d_geom.y(), d_geom.width() // 2, d_geom.height())
                    if rx > 0.8:
                        return ('SPLIT', d, Qt.Horizontal), QRect(d_geom.x() + d_geom.width() // 2, d_geom.y(), d_geom.width() // 2, d_geom.height())
                    return ('TABIFY', d), d_geom

        # 3. Check window outer dock margins
        w, h = self.win.width(), self.win.height()
        if rel_pos.x() < 30:
            return ('AREA', Qt.LeftDockWidgetArea), QRect(0, 0, 240, h)
        if rel_pos.x() > w - 30:
            return ('AREA', Qt.RightDockWidgetArea), QRect(w - 260, 0, 260, h)
        if rel_pos.y() > h - 30:
            return ('AREA', Qt.BottomDockWidgetArea), QRect(0, h - 180, w, 180)

        return None, None

    def eventFilter(self, watched, event):
        if self.dock and self.dock.isFloating():
            if event.type() == QEvent.MouseMove:
                self.dock.move(QCursor.pos() - self.grab_offset)
                self._update_preview()
                return True
            if event.type() == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton:
                self.end_drag()
                return True
        return super().eventFilter(watched, event)

    def end_drag(self):
        self.timer.stop()
        self.overlay.hide()
        app = QApplication.instance()
        if app:
            try:
                app.removeEventFilter(self)
            except RuntimeError:
                pass

        dock, target = self.dock, self.target_action
        self.dock, self.target_action = None, None
        if not dock:
            return

        if target:
            dock.setFloating(False)
            kind = target[0]
            if kind == 'TABIFY':
                area = self.win.dockWidgetArea(target[1])
                self.win.addDockWidget(area, dock)
                self.win.tabifyDockWidget(target[1], dock)
            elif kind == 'SPLIT':
                area = self.win.dockWidgetArea(target[1])
                self.win.addDockWidget(area, dock)
                self.win.splitDockWidget(target[1], dock, target[2])
            elif kind == 'AREA':
                self.win.addDockWidget(target[1], dock)
            dock.show()
            dock.raise_()
            self.win._update_dock_titlebars()
        else:
            dock.raise_()
            self.win._update_dock_titlebars()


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
        self.tab_label.setStyleSheet(f"background-color: {COLOR_BG_PANEL}; color: {COLOR_HIGHLIGHT}; border: 1px solid {COLOR_BORDER}; border-bottom: 1px solid {COLOR_BG_PANEL}; border-top-left-radius: 4px; border-top-right-radius: 4px; padding: 3px 12px; font-weight: 600; font-size: 11px;")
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
        if event.button() == Qt.LeftButton and not self.pop_btn.geometry().contains(event.pos()) and not self.close_btn.geometry().contains(event.pos()):
            self._drag_start = event.pos()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (event.buttons() & Qt.LeftButton) and self._drag_start is not None:
            if (event.pos() - self._drag_start).manhattanLength() > 5:
                grab = self.mapTo(self.dock, event.pos())
                self._drag_start = None
                session = getattr(self.win, "_dock_drag_session", None) or DockDragSession(self.win)
                self.win._dock_drag_session = session
                session.start_drag(self.dock, grab)
                return
        super().mouseMoveEvent(event)

    def contextMenuEvent(self, event):
        create_dock_context_menu(self.dock, self.win).exec(event.globalPos())


class SlipTabBarFilter(QObject):
    """TabBar filter for tab tearing with continuous drag tracking and drop preview."""

    def __init__(self, win: QMainWindow):
        super().__init__(win)
        self.win = win

    def eventFilter(self, watched, event):
        if isinstance(watched, QTabBar):
            if event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
                watched._drag_pos = event.pos()
                watched._drag_idx = watched.tabAt(event.pos())
            elif event.type() == QEvent.MouseMove and (event.buttons() & Qt.LeftButton):
                drag_idx = getattr(watched, "_drag_idx", -1)
                if drag_idx >= 0:
                    if (event.pos() - watched._drag_pos).manhattanLength() > 12 or not watched.rect().adjusted(-8, -8, 8, 8).contains(event.pos()):
                        title = watched.tabText(drag_idx)
                        watched._drag_idx = -1
                        dock = next((d for d in self.win.findChildren(QDockWidget) if d.windowTitle() == title), None)
                        if dock:
                            rect = watched.tabRect(drag_idx)
                            grab = QPoint(max(10, min(event.pos().x() - rect.x(), 80)), max(4, min(event.pos().y() - rect.y(), 20)))
                            session = getattr(self.win, "_dock_drag_session", None) or DockDragSession(self.win)
                            self.win._dock_drag_session = session
                            session.start_drag(dock, grab)
                            return True
            elif event.type() == QEvent.MouseButtonRelease:
                watched._drag_idx = -1
            elif event.type() == QEvent.ContextMenu:
                idx = watched.tabAt(event.pos())
                if idx >= 0:
                    dock = next((d for d in self.win.findChildren(QDockWidget) if d.windowTitle() == watched.tabText(idx)), None)
                    if dock:
                        create_dock_context_menu(dock, self.win).exec(watched.mapToGlobal(event.pos()))
                        return True
        return super().eventFilter(watched, event)
