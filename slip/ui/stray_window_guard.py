"""
Stray window guard: no plain widget may ever open as its own window.

Showing a widget that has no parent makes Qt open it as a top-level window: a box
that flashes on screen (often mid-update, which looks like a loading popup). Real
windows are main windows, dialogs, menus, popups and tooltips; anything else that
shows as a top-level window is a bug. The guard reports it (Fail Fast): the app
logs an error naming the widget, and the test suite fails the test.
"""

import traceback

from PySide6.QtCore import QObject, QEvent, Qt
from PySide6.QtWidgets import QWidget, QMainWindow, QDialog


STANDALONE_PROPERTY = "slip_standalone_window"  # set on a widget deliberately shown on its own


def show_standalone(widget: QWidget):
    """Show a widget as its own window on purpose (tests that measure a panel alone)."""
    widget.setProperty(STANDALONE_PROPERTY, True)
    widget.show()


def is_stray_window(widget: QWidget) -> bool:
    return (
        not widget.property(STANDALONE_PROPERTY)
        and widget.isWindow()
        and widget.parentWidget() is None
        and widget.windowType() in (Qt.Widget, Qt.Window)
        and not isinstance(widget, (QMainWindow, QDialog))
    )


class StrayWindowGuard(QObject):
    """Application event filter that records every stray top-level widget shown."""

    def __init__(self, on_stray):
        super().__init__()
        self._on_stray = on_stray

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Show and isinstance(watched, QWidget) and is_stray_window(watched):
            stack = "".join(traceback.format_stack(limit=12)[:-1])
            self._on_stray(f"{type(watched).__name__} was shown as its own window (it has no parent).\n{stack}")
        return False


def install(app, on_stray) -> StrayWindowGuard:
    guard = StrayWindowGuard(on_stray)
    app.installEventFilter(guard)
    return guard
