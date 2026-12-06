"""
SLIP Console: live Python output panel (Blender-style Info console).

Captures sys.stdout / sys.stderr in-process and mirrors every line into a
read-only, timestamped, color-coded log dock so users can see renderer,
loader, and traceback output without an external terminal.
"""

import io
import re
import sys
import time

from PySide6.QtCore import Qt, QObject, Signal
from PySide6.QtGui import QColor, QFont, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QPlainTextEdit

from slip.ui.icons import get_icon
from slip.ui.theme import (
    COLOR_BG_INPUT, COLOR_BORDER, COLOR_BORDER_LIGHT, COLOR_BG_HOVER,
    COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY, COLOR_TEXT_MUTED,
    COLOR_WARNING, COLOR_INFO
)

# Keep memory bounded: oldest blocks are dropped automatically past this
MAX_LOG_BLOCKS = 5000

_ICON_BUTTON_STYLE = f"""
QPushButton {{
    background: transparent; border: 1px solid transparent;
    border-radius: 3px; padding: 2px;
}}
QPushButton:hover {{ background-color: {COLOR_BG_HOVER}; border-color: {COLOR_BORDER_LIGHT}; }}
"""


# Stream origin is NOT severity: engine banners commonly print to stderr.
# Severity is decided by line content; unmatched stderr stays informational.
# Substring matching on purpose: camelCase compounds like "ValueError" carry
# no word boundary at the "Error" seam.
_ERROR_PATTERN = re.compile(r"error|exception|traceback|fail", re.IGNORECASE)
_WARNING_PATTERN = re.compile(r"warn|deprecat", re.IGNORECASE)


def classify_line(line: str, is_stderr: bool) -> str:
    """Classify a captured line as 'info' | 'warning' | 'error'."""
    if not is_stderr:
        return "info"
    if _ERROR_PATTERN.search(line):
        return "error"
    if _WARNING_PATTERN.search(line):
        return "warning"
    return "info"


class _StreamRedirector(QObject):
    """File-like wrapper that emits complete lines from a captured stream.

    print() and tracebacks write in fragments; write() accumulates until a
    newline and emits one signal per finished line. The original stream still
    receives every write so terminal debugging keeps working; a windowed exe
    has none (None).
    """

    textWritten = Signal(str, bool)  # line, is_stderr

    def __init__(self, original_stream, is_stderr: bool):
        super().__init__()
        self._original_stream = original_stream
        self._is_stderr = is_stderr
        self._partial_line = ""

    def write(self, text: str) -> int:
        if self._original_stream is not None:
            self._original_stream.write(text)
        self._partial_line += text
        while "\n" in self._partial_line:
            line, self._partial_line = self._partial_line.split("\n", 1)
            line = line.rstrip("\r")
            if line:
                self.textWritten.emit(line, self._is_stderr)
        return len(text)

    def flush(self):
        if self._original_stream is not None:
            self._original_stream.flush()

    def isatty(self) -> bool:
        return False

    def fileno(self):
        if self._original_stream is None:
            raise io.UnsupportedOperation("no underlying stream")
        return self._original_stream.fileno()

    @property
    def encoding(self):
        return getattr(self._original_stream, "encoding", "utf-8")


class ConsolePanel(QWidget):
    """Read-only live log of the application's Python output."""

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(4)

        header = QHBoxLayout()
        header.setSpacing(6)
        title = QLabel("Console")
        title.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 11px; font-weight: 700;")
        header.addWidget(title)
        header.addStretch(1)

        clear_btn = QPushButton()
        clear_btn.setFixedSize(20, 20)
        clear_btn.setCursor(Qt.PointingHandCursor)
        clear_btn.setIcon(get_icon("trash", COLOR_TEXT_SECONDARY, 12))
        clear_btn.setToolTip("Clear Console")
        clear_btn.setStyleSheet(_ICON_BUTTON_STYLE)
        clear_btn.clicked.connect(self.clear)
        header.addWidget(clear_btn)
        layout.addLayout(header)

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(MAX_LOG_BLOCKS)
        self.log_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.log_view.setStyleSheet(
            f"QPlainTextEdit {{ background-color: {COLOR_BG_INPUT};"
            f" border: 1px solid {COLOR_BORDER}; border-radius: 4px; padding: 4px;"
            f" color: {COLOR_TEXT_PRIMARY}; }}"
        )
        font = QFont("Consolas")
        font.setStyleHint(QFont.StyleHint.Monospace)
        font.setPointSize(9)
        self.log_view.setFont(font)
        layout.addWidget(self.log_view)

        self._stdout_redirector = None
        self._stderr_redirector = None
        self._last_timestamp = ""

    # ------------------------------------------------------------------
    # Capture
    # ------------------------------------------------------------------
    def capture_streams(self):
        """Install stdout/stderr redirectors and route lines into the log.

        QueuedConnection: renderer/loader worker threads may print, so lines
        are marshaled onto the GUI thread instead of touching widgets directly.
        """
        if self._stdout_redirector is not None:
            return  # already installed

        self._stdout_redirector = _StreamRedirector(sys.stdout, is_stderr=False)
        self._stdout_redirector.textWritten.connect(
            self._on_stream_line, Qt.QueuedConnection
        )
        sys.stdout = self._stdout_redirector

        self._stderr_redirector = _StreamRedirector(sys.stderr, is_stderr=True)
        self._stderr_redirector.textWritten.connect(
            self._on_stream_line, Qt.QueuedConnection
        )
        sys.stderr = self._stderr_redirector

    def _on_stream_line(self, line: str, is_stderr: bool):
        """Route a captured stream line into the log at its classified severity."""
        self.append_output(line, classify_line(line, is_stderr))

    def restore_streams(self):
        """Restore the original streams (used by tests and cleanup)."""
        if self._stdout_redirector is not None:
            sys.stdout = self._stdout_redirector._original_stream
            self._stdout_redirector = None
        if self._stderr_redirector is not None:
            sys.stderr = self._stderr_redirector._original_stream
            self._stderr_redirector = None

    # ------------------------------------------------------------------
    # Logging
    # ------------------------------------------------------------------
    _SEVERITY_COLORS = {
        "info": COLOR_TEXT_SECONDARY,    # gray: plain statements
        "warning": COLOR_INFO,           # amber: warnings
        "error": COLOR_WARNING,          # red: errors
    }

    def append_output(self, line: str, severity: str = "info"):
        """Append one line with a Blender-style timestamp and severity color."""
        timestamp = time.strftime("%H:%M:%S")
        cursor = self.log_view.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)

        # Timestamp in muted slate, body in the severity color
        stamp_format = QTextCharFormat()
        stamp_format.setForeground(QColor(COLOR_TEXT_MUTED))
        cursor.insertText(f"[{timestamp}] ", stamp_format)

        body_format = QTextCharFormat()
        body_format.setForeground(QColor(self._SEVERITY_COLORS[severity]))
        cursor.insertText(line + "\n", body_format)

        self.log_view.setTextCursor(cursor)
        self.log_view.ensureCursorVisible()

    def clear(self):
        self.log_view.clear()
