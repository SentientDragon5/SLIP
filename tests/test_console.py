"""
Console panel tests: stream capture, line buffering, timestamping, and restore.

Lines are written through the redirector directly rather than via print():
pytest's own stdout capture swaps sys.stdout during the test lifecycle, which
would bypass the installed redirector and make the tests environment-dependent.
The real print() path is verified by the offscreen smoke boot instead.
"""

import sys

import pytest
from PySide6.QtWidgets import QApplication

from slip.ui.console_panel import ConsolePanel


@pytest.fixture()
def console(qapp):
    panel = ConsolePanel()
    original_stdout = sys.stdout
    panel.capture_streams()
    yield panel
    panel.restore_streams()
    # Restore always returns the pre-capture stream
    assert sys.stdout is original_stdout


def _drain():
    """Pump queued signal deliveries from the redirectors."""
    for _ in range(4):
        QApplication.instance().processEvents()


def _write(panel, text, stderr=False):
    redirector = panel._stderr_redirector if stderr else panel._stdout_redirector
    redirector.write(text)
    redirector.flush()


def test_stdout_lines_appear_with_timestamp(console):
    _write(console, "renderer active\n")
    _drain()
    text = console.log_view.toPlainText()
    assert "renderer active" in text
    assert "[2" in text  # timestamp prefix [HH:MM:SS]


def test_stderr_lines_reach_console(console):
    _write(console, "boom\n", stderr=True)
    _drain()
    assert "boom" in console.log_view.toPlainText()


def test_partial_writes_buffer_until_newline(console):
    _write(console, "par")
    _write(console, "tial")
    _drain()
    assert "partial" not in console.log_view.toPlainText()

    _write(console, "!\n")
    _drain()
    assert "partial!" in console.log_view.toPlainText()


def test_multiline_write_emits_each_line(console):
    _write(console, "line one\nline two\n")
    _drain()
    text = console.log_view.toPlainText()
    assert "line one" in text and "line two" in text


def test_clear_empties_log(console):
    _write(console, "something to clear\n")
    _drain()
    assert console.log_view.toPlainText()
    console.clear()
    assert console.log_view.toPlainText() == ""


def test_restore_resets_redirector_state(console):
    console.restore_streams()
    assert console._stdout_redirector is None
    assert console._stderr_redirector is None
