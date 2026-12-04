"""Color dialog eyedropper: picks a screen pixel, cancels back, keeps the popup open, and cleans up."""

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QMouseEvent
from PySide6.QtWidgets import QApplication

from slip.ui.field_editors import Color, ColorPickerDialog


def send_mouse(widget, event_type, global_position, button=Qt.NoButton):
    point = QPointF(global_position.x(), global_position.y())
    buttons = button if event_type == QEvent.Type.MouseButtonPress else Qt.NoButton
    QApplication.sendEvent(widget, QMouseEvent(event_type, widget.mapFromGlobal(point), point, button, buttons, Qt.NoModifier))


def open_dialog_over_red_screen():
    dialog = ColorPickerDialog(Color(0.0, 0.0, 1.0, 0.5))
    dialog.show()
    dialog._start_eyedropper()
    screen = QGuiApplication.primaryScreen()
    red_screen = QImage(screen.geometry().size(), QImage.Format_RGB32)
    red_screen.fill(QColor(255, 0, 0))
    dialog._screen_snapshots[screen] = red_screen
    return dialog, screen.geometry().center()


def assert_finished(dialog):
    assert dialog.isVisible()
    assert not dialog._is_eyedropping()
    assert QGuiApplication.overrideCursor() is None
    assert not dialog._swallow_next_release


def test_left_click_picks_screen_color_and_keeps_alpha(qapp):
    dialog, center = open_dialog_over_red_screen()
    picked = []
    dialog.colorChanged.connect(picked.append)

    send_mouse(dialog, QEvent.Type.MouseMove, center)
    assert dialog.current_color.r == 1.0  # live preview
    assert picked == []  # preview does not commit

    send_mouse(dialog, QEvent.Type.MouseButtonPress, center, Qt.LeftButton)
    send_mouse(dialog, QEvent.Type.MouseButtonRelease, center, Qt.LeftButton)
    assert len(picked) == 1
    assert (picked[0].r, picked[0].g, picked[0].b, picked[0].a) == (1.0, 0.0, 0.0, 0.5)
    assert_finished(dialog)


def test_pick_over_a_control_does_not_click_it(qapp):
    dialog, center = open_dialog_over_red_screen()
    button_center = dialog.btn_eyedropper.mapToGlobal(dialog.btn_eyedropper.rect().center())
    send_mouse(dialog.btn_eyedropper, QEvent.Type.MouseButtonPress, button_center, Qt.LeftButton)
    send_mouse(dialog.btn_eyedropper, QEvent.Type.MouseButtonRelease, button_center, Qt.LeftButton)
    assert_finished(dialog)  # the release did not restart the eyedropper


def test_right_click_cancels_to_previous_color(qapp):
    dialog, center = open_dialog_over_red_screen()
    picked = []
    dialog.colorChanged.connect(picked.append)

    send_mouse(dialog, QEvent.Type.MouseMove, center)
    send_mouse(dialog, QEvent.Type.MouseButtonPress, center, Qt.RightButton)
    send_mouse(dialog, QEvent.Type.MouseButtonRelease, center, Qt.RightButton)
    assert picked == []
    assert (dialog.current_color.r, dialog.current_color.b) == (0.0, 1.0)
    assert_finished(dialog)


def test_closing_mid_pick_restores_cursor(qapp):
    dialog, _center = open_dialog_over_red_screen()
    dialog.close()
    assert not dialog._is_eyedropping()
    assert QGuiApplication.overrideCursor() is None
