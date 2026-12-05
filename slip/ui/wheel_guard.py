"""
Wheel guard: the mouse wheel never changes a field's value.

Qt's value editors (spin boxes, combo boxes, sliders) take wheel events, so
scrolling a panel over a field silently edits it. Qt has no switch for this
(QStyle::SH_ComboBox_AllowWheelScrolling covers combo boxes only, and not every
style honors it), so one application event filter covers every such widget,
ours and Qt's, including ones added later. It keeps the event from the editor
and marks it ignored; QApplication then propagates a real wheel event to the
parent widgets as it does for any widget that ignores the wheel, so the panel
holding the field scrolls (either direction, nested areas included).
"""

from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QAbstractSlider, QAbstractSpinBox, QApplication, QComboBox, QScrollBar

VALUE_EDITOR_PROPERTY = "slip_value_editor"  # set on custom widgets that edit a value (e.g. the Slider fill bar)


def is_value_editor(obj: QObject) -> bool:
    if isinstance(obj, QScrollBar):
        return False  # scroll bars scroll
    return isinstance(obj, (QAbstractSpinBox, QComboBox, QAbstractSlider)) or bool(obj.property(VALUE_EDITOR_PROPERTY))


class WheelGuard(QObject):
    """Application event filter keeping wheel events from value editors, ignored so they propagate."""

    def eventFilter(self, obj, event):
        if event.type() != QEvent.Wheel or not obj.isWidgetType() or not is_value_editor(obj):
            return False
        event.ignore()  # not delivered here; Qt passes it on to the parent
        return True


def install(app: QApplication) -> WheelGuard:
    guard = WheelGuard(app)
    app.installEventFilter(guard)
    return guard
