"""SLIP chat panel: ask Gemini for edits to the project YAML.

Self-contained (see slip.chat). The host binds callables with `bind_document`:
one that snapshots the current context, one that validates YAML without applying
it, one that applies YAML, one that runs layer actions and one that writes custom
layer scripts. The panel only applies YAML that passed validation, and every
applied change can be reverted and reapplied. The transcript and the change
diffs live in chat_hist.yaml beside the project (see slip.chat.history).
"""

import difflib
import html
import json
from dataclasses import dataclass, field
from datetime import datetime
from functools import cache
from typing import Callable

from PySide6.QtCore import Qt, QSettings, QTimer, QBuffer, QIODevice, QElapsedTimer, Signal
from PySide6.QtGui import QImage
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QToolButton, QLabel, QLineEdit,
    QPlainTextEdit, QPushButton, QComboBox, QScrollArea, QSizePolicy, QApplication,
    QProgressBar,
)

from slip.layers.reference import layer_catalog_text
from slip.chat.history import change_diff, change_sides, history_path, load_history, save_history
from slip.chat.api_key import load_api_key, save_api_key, delete_api_key, KeyringUnavailableError
from slip.chat.worker import (
    DEFAULT_MODEL, MODEL_OPTIONS, ChatReply, ChatWorker, TokenUsage, model_turn, user_turn,
)
from slip.ui.icons import get_icon
from slip.ui.field_editors import Slider, DraggableSpinBox
from slip.ui.inspector_widgets import inspector_row, make_reset_btn
from slip.ui.theme import (
    COLOR_BG_INPUT, COLOR_BORDER, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY,
    COLOR_TEXT_MUTED, COLOR_HIGHLIGHT, COLOR_WARNING, COLOR_WARNING_BG,
    COLOR_BG_PANEL, COLOR_SUCCESS, BUTTON_STYLE,
)

MAX_REPAIR_ATTEMPTS = 1     # times the model may fix YAML that failed validation
MAX_HISTORY_TURNS = 20      # earlier turns resent for conversational context

# Starter prompts shown while the chat is empty: (link text, message sent).
SUGGESTIONS = (
    ("Make the colors pop", "Make the colors pop."),
    ("Fix the horizon", "Fix the horizon."),
    ("Make a texture out of this image",
     "Make a texture out of this image: a base texture cropped to 1024x1024, "
     "then an output texture for each color channel."),
)

# QThreads must outlive the panel until their network call returns.
_ACTIVE_WORKERS: list[ChatWorker] = []


@dataclass
class ChatContext:
    """What the assistant sees for one request."""

    output_name: str
    yaml_text: str
    image: QImage | None = None
    custom_layers: str = ""  # custom layer scripts available to `script:` (one per line)


@dataclass
class ChatSettings:
    """Locally persisted (never in the project file) chat preferences."""

    model: str = DEFAULT_MODEL
    max_image_size: int = 1024
    rescale_percent: int = 50
    max_changes: int = 16  # newest edits whose diff chat_hist.yaml keeps for revert

    @classmethod
    def load(cls) -> "ChatSettings":
        stored = QSettings("SLIP", "SLIP")
        defaults = cls()
        model = str(stored.value("chat/model", defaults.model))
        return cls(
            model=model if model in MODEL_OPTIONS else defaults.model,
            max_image_size=int(stored.value("chat/max_image_size", defaults.max_image_size)),
            rescale_percent=int(stored.value("chat/rescale_percent", defaults.rescale_percent)),
            max_changes=int(stored.value("chat/max_changes", defaults.max_changes)),
        )

    def save(self):
        stored = QSettings("SLIP", "SLIP")
        stored.setValue("chat/model", self.model)
        stored.setValue("chat/max_image_size", self.max_image_size)
        stored.setValue("chat/rescale_percent", self.rescale_percent)
        stored.setValue("chat/max_changes", self.max_changes)


@dataclass
class _PendingRequest:
    message: str
    yaml_before: str
    turns: list[dict] = field(default_factory=list)
    repairs_left: int = MAX_REPAIR_ATTEMPTS


def scaled_png(image: QImage | None, max_image_size: int, rescale_percent: int) -> bytes | None:
    """Rescale the preview by `rescale_percent`, cap its longest side, encode as PNG."""
    if image is None or image.isNull() or max_image_size <= 0:
        return None
    longest = max(image.width(), image.height())
    factor = min(rescale_percent / 100.0, max_image_size / longest, 1.0)
    scaled = image.scaled(
        max(1, round(image.width() * factor)), max(1, round(image.height() * factor)),
        Qt.KeepAspectRatio, Qt.SmoothTransformation,
    )
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    scaled.save(buffer, "PNG")
    return bytes(buffer.data()) or None


def format_validation_errors(errors: list[dict]) -> str:
    lines = []
    for error in errors:
        where = f"line {error['line']}: " if error.get("line") else ""
        context = f" ({error['context']})" if error.get("context") else ""
        lines.append(f"- {where}{error.get('problem') or error.get('message') or 'invalid'}{context}")
    return "\n".join(lines)


@cache
def layer_catalog() -> str:
    """Layer types with property descriptions, ranges and defaults (built once)."""
    return layer_catalog_text()


def request_prompt(context: ChatContext, message: str) -> str:
    return (
        f"Layer types and their properties:\n{layer_catalog()}\n\n"
        f"Custom layer scripts:\n{context.custom_layers or '(none yet)'}\n\n"
        f"Current output:{context.output_name or '(none)'}\n\n"
        f"Current project YAML:\n```yaml\n{context.yaml_text.rstrip()}\n```\n\n"
        f"Request: {message}"
    )


class _ChatInput(QPlainTextEdit):
    """Texting-app style input: Enter sends, Shift+Enter inserts a newline."""

    sendRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(52)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setStyleSheet(
            f"QPlainTextEdit {{ background: {COLOR_BG_INPUT}; color: {COLOR_TEXT_PRIMARY};"
            f" border: 1px solid {COLOR_BORDER}; border-radius: 6px; padding: 6px 8px;"
            f" font-size: 12px; }}"
            f"QPlainTextEdit:focus {{ border: 1px solid {COLOR_HIGHLIGHT}; }}"
        )

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (
            event.modifiers() & Qt.KeyboardModifier.ShiftModifier
        ):
            self.sendRequested.emit()
            event.accept()
            return
        super().keyPressEvent(event)


def yaml_diff_lines(yaml_before: str, yaml_after: str, context_lines: int = 2) -> list[str]:
    """Unified line diff of two YAML documents, without the ---/+++ file headers."""
    diff = difflib.unified_diff(
        yaml_before.strip().splitlines(), yaml_after.strip().splitlines(),
        lineterm="", n=context_lines,
    )
    return [line for line in diff if not line.startswith(("---", "+++"))]


def yaml_diff_html(yaml_before: str, yaml_after: str) -> str:
    """The unified diff as colored HTML: removed lines red, added lines green."""
    rows = []
    for line in yaml_diff_lines(yaml_before, yaml_after):
        color = {"+": COLOR_SUCCESS, "-": COLOR_WARNING, "@": COLOR_TEXT_MUTED}.get(line[:1], COLOR_TEXT_SECONDARY)
        rows.append(f'<span style="color:{color}">{html.escape(line)}</span>')
    if not rows:
        return f'<span style="color:{COLOR_TEXT_MUTED}">No text changes.</span>'
    return '<pre style="margin:0">' + "\n".join(rows) + "</pre>"


def _diff_view(yaml_before: str, yaml_after: str) -> QLabel:
    """Hidden-by-default monospace diff panel shown under a chat bubble."""
    view = QLabel(yaml_diff_html(yaml_before, yaml_after))
    view.setObjectName("diff_view")
    view.setTextFormat(Qt.TextFormat.RichText)
    view.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    view.setStyleSheet(
        f"QLabel {{ background:{COLOR_BG_INPUT}; border:1px solid {COLOR_BORDER}; border-radius:6px;"
        f" padding:6px 8px; font-family: Consolas, 'Courier New', monospace; font-size:11px; }}"
    )
    view.hide()
    return view


def _icon_button(icon_name: str, tooltip: str, slot) -> QToolButton:
    button = QToolButton()
    button.setIcon(get_icon(icon_name, COLOR_TEXT_SECONDARY, 13))
    button.setToolTip(tooltip)
    button.setAutoRaise(True)
    button.clicked.connect(slot)
    return button


class _ThinkingIndicator(QWidget):
    """Live "what is happening" row for an in-flight request: the current phase with
    elapsed seconds, plus the model's thought summaries when it sends them. When the
    request ends it collapses to "Thought for Ns", and expands on click."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._thoughts: list[str] = []
        self._phase = "Thinking"
        self._clock = QElapsedTimer()
        self._clock.start()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        self.header = QToolButton()
        self.header.setObjectName("thinking_header")
        self.header.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.header.setAutoRaise(True)
        self.header.setStyleSheet(
            f"QToolButton {{ color:{COLOR_TEXT_SECONDARY}; font-size:11px; border:none; padding:0; }}"
        )
        self.header.clicked.connect(lambda: self.thoughts_label.setHidden(not self.thoughts_label.isHidden()))
        layout.addWidget(self.header, 0, Qt.AlignLeft)

        self.thoughts_label = QLabel()
        self.thoughts_label.setObjectName("thinking_text")
        self.thoughts_label.setTextFormat(Qt.TextFormat.MarkdownText)
        self.thoughts_label.setWordWrap(True)
        self.thoughts_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.thoughts_label.setStyleSheet(
            f"QLabel {{ color:{COLOR_TEXT_MUTED}; font-size:11px; border-left:2px solid {COLOR_BORDER};"
            " padding:2px 0 2px 8px; }"
        )
        self.thoughts_label.hide()
        layout.addWidget(self.thoughts_label)

        self._ticker = QTimer(self)
        self._ticker.timeout.connect(self._render_header)
        self._ticker.start(1000)
        self._render_header()

    @property
    def has_thoughts(self) -> bool:
        return bool(self._thoughts)

    def _seconds(self) -> int:
        return self._clock.elapsed() // 1000

    def _render_header(self):
        self.header.setIcon(get_icon("refresh", COLOR_TEXT_SECONDARY, 12))
        self.header.setText(f"{self._phase}... {self._seconds()}s")

    def set_phase(self, phase: str):
        self._phase = phase
        self._render_header()

    def add_thought(self, text: str):
        self._thoughts.append(text.strip())
        self.thoughts_label.setText("\n\n".join(self._thoughts))
        self.thoughts_label.show()

    def finish(self):
        """Stop the clock; keep a collapsed, expandable record of the thoughts."""
        self._ticker.stop()
        self.thoughts_label.hide()
        self.header.setIcon(get_icon("chevron_right", COLOR_TEXT_SECONDARY, 12))
        self.header.setText(f"Thought for {self._seconds()}s")
        self.header.setToolTip("Show the model's thought summary")


def _count(value: int | None) -> str:
    return "unknown" if value is None else f"{value:,}"


def usage_lines(last: TokenUsage | None, session_requests: int, session_tokens: int) -> dict[str, str]:
    """Readable usage rows for the settings view."""
    if last is None:
        return {"Context window": "Send a message to see token usage."}
    rows = {
        "Context window": f"{_count(last.input_limit)} in, {_count(last.output_limit)} out",
        "Last request": (
            f"{last.prompt:,} sent ({last.cached:,} cached), "
            f"{last.thoughts:,} thinking, {last.output:,} reply"
        ),
    }
    if last.input_limit:
        rows["Context left"] = (
            f"{last.input_limit - last.prompt:,} tokens "
            f"({100 * last.prompt / last.input_limit:.1f}% used)"
        )
    rows["This session"] = f"{session_requests} requests, {session_tokens:,} tokens"
    return rows


class ChatPanel(QWidget):
    """Dockable chat UI: setup, transcript, and settings views."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Chat")
        self.settings = ChatSettings.load()
        self._get_context: Callable[[], ChatContext] | None = None
        self._validate_yaml: Callable[[str], list[dict]] | None = None
        self._apply_yaml: Callable[[str], bool] | None = None
        self._history: list[dict] = []      # model turns resent for context
        self._messages: list[dict] = []     # transcript as saved in chat_hist.yaml
        self._project_path: str | None = None
        self._pending: _PendingRequest | None = None
        self._worker: ChatWorker | None = None
        self._thinking: _ThinkingIndicator | None = None
        self._last_usage: TokenUsage | None = None
        self._session_requests = 0
        self._session_tokens = 0

        key_error = ""
        try:
            self._key = load_api_key()
        except KeyringUnavailableError as e:
            self._key, key_error = None, str(e)

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 6, 8, 8)
        root.setSpacing(6)
        header = QHBoxLayout()
        header.addStretch(1)
        self.settings_btn = _icon_button("settings", "Chat settings", self._toggle_settings)
        header.addWidget(self.settings_btn)
        root.addLayout(header)

        self._setup_view = self._build_setup_view(key_error)
        self._chat_view = self._build_chat_view()
        self._settings_view = self._build_settings_view()
        for view in (self._setup_view, self._chat_view, self._settings_view):
            root.addWidget(view)
        self._show_main_view()

    def bind_document(
        self,
        get_context: Callable[[], ChatContext],
        validate_yaml: Callable[[str], list[dict]],
        apply_yaml: Callable[[str], bool],
        run_action: Callable[[str, str], str],
        write_script: Callable[[str, str], str],
    ):
        """Connect the panel to the host document (called once by the main window).

        `run_action(layer_name, action_name)` runs a layer's declared action and
        returns its summary, raising ValueError for an unknown layer or action.
        `write_script(file_name, code)` saves a custom layer script into the
        project's layers/ folder and returns the reference YAML uses for it,
        raising ValueError when the code does not define a valid layer."""
        self._get_context = get_context
        self._validate_yaml = validate_yaml
        self._apply_yaml = apply_yaml
        self._run_action = run_action
        self._write_script = write_script

    def set_project(self, project_path: str | None, keep_transcript: bool = False):
        """Follow the open project. Opening or creating a project shows its saved
        chat (if any); `keep_transcript` (Save As of an untitled or moved project)
        keeps the current conversation and writes it beside the new file."""
        self._project_path = project_path
        if keep_transcript:
            self._save_history()
            return
        for index in reversed(range(self._message_layout.count())):
            widget = self._message_layout.itemAt(index).widget()
            if widget is not None and widget is not self.suggestion_box:
                widget.setParent(None)  # leave the transcript now, not at the next event loop pass
                widget.deleteLater()
        self.suggestion_box.show()
        path = history_path(project_path)
        try:
            self._messages = load_history(path) if path else []
        except (OSError, ValueError, yaml.YAMLError) as e:
            self._messages = []
            self._add_message("error", f"Could not read {path}: {e}")
        self._history = []
        for message in self._messages:
            change = change_sides(message["change"]["diff"]) if "change" in message else None
            self._add_message(message["role"], message["text"], change, message if change else None)
            if message["role"] == "user":
                self._history.append(user_turn(message["text"]))
            elif message["role"] == "assistant":
                self._history.append(model_turn(json.dumps(
                    {"reply": message["text"], "yaml": "", "actions": [], "scripts": []}
                )))

    def _log(self, role: str, text: str, **extra) -> dict:
        """Append a message to the saved transcript and return it."""
        message = {"time": datetime.now().isoformat(timespec="seconds"), "role": role, "text": text, **extra}
        self._messages.append(message)
        self._save_history()
        return message

    def _save_history(self):
        path = history_path(self._project_path)
        if path is None:
            return  # unsaved project: the transcript is written on first save
        try:
            save_history(path, self._messages, self.settings.max_changes)
        except OSError as e:
            self.chat_status.setText(f"Could not write {path}: {e}")

    # ------------------------------------------------------------------
    # Views
    # ------------------------------------------------------------------

    def _build_setup_view(self, key_error: str) -> QWidget:
        view = QWidget()
        layout = QVBoxLayout(view)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        intro = QLabel(
            "Paste a Gemini API key to enable the assistant. "
            "It is stored in your OS credential manager."
        )
        intro.setWordWrap(True)
        intro.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 11px;")
        layout.addWidget(intro)
        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_edit.setPlaceholderText("Gemini API key")
        self.key_edit.returnPressed.connect(lambda: self._store_key(self.key_edit))
        layout.addWidget(self.key_edit)
        save_btn = QPushButton("Save API Key")
        save_btn.setStyleSheet(BUTTON_STYLE)
        save_btn.clicked.connect(lambda: self._store_key(self.key_edit))
        layout.addWidget(save_btn)
        self.setup_status = QLabel(key_error)
        self.setup_status.setWordWrap(True)
        self.setup_status.setStyleSheet(f"color: {COLOR_WARNING}; font-size: 11px;")
        layout.addWidget(self.setup_status)
        layout.addStretch(1)
        return view

    def _build_chat_view(self) -> QWidget:
        view = QWidget()
        layout = QVBoxLayout(view)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        host = QWidget()
        host.setStyleSheet("background: transparent;")
        self._message_layout = QVBoxLayout(host)
        self._message_layout.setContentsMargins(2, 2, 2, 2)
        self._message_layout.setSpacing(8)
        self.suggestion_box = self._build_suggestion_box()
        self._message_layout.addWidget(self.suggestion_box)
        self._message_layout.addStretch(1)
        self.scroll.setWidget(host)
        layout.addWidget(self.scroll, 1)

        self.input_edit = _ChatInput()
        self.input_edit.setPlaceholderText("Describe an edit. Enter sends, Shift+Enter adds a line.")
        self.input_edit.sendRequested.connect(self._send)
        layout.addWidget(self.input_edit)

        self.chat_status = QLabel("")
        self.chat_status.setWordWrap(True)
        self.chat_status.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 11px;")
        layout.addWidget(self.chat_status)
        return view

    def _build_suggestion_box(self) -> QLabel:
        """Empty-chat intro; each suggestion is a link that sends its message."""
        links = "".join(
            f'<li><a href="{index}" style="color:{COLOR_HIGHLIGHT}; text-decoration:none;">'
            f"{html.escape(label)}</a></li>"
            for index, (label, _) in enumerate(SUGGESTIONS)
        )
        box = QLabel(
            f'<b style="color:{COLOR_TEXT_PRIMARY};">Chat</b><br>'
            "Use the assistant as an agent to edit the image, or ask it to describe the image. "
            "Every change can be reverted.<br><br>"
            f'Try:<ul style="margin-left:-20px;">{links}</ul>'
        )
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setWordWrap(True)
        box.setTextInteractionFlags(Qt.TextInteractionFlag.LinksAccessibleByMouse)
        box.linkActivated.connect(lambda index: self._send_suggestion(SUGGESTIONS[int(index)][1]))
        box.setStyleSheet(
            f"QLabel {{ background:{COLOR_BG_PANEL}; border:1px solid {COLOR_BORDER};"
            f" border-radius:8px; padding:10px 12px; color:{COLOR_TEXT_SECONDARY}; font-size:12px; }}"
        )
        return box

    def _send_suggestion(self, message: str):
        self.input_edit.setPlainText(message)
        self._send()

    def _build_settings_view(self) -> QWidget:
        view = QWidget()
        layout = QVBoxLayout(view)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        defaults = ChatSettings()

        self.settings_key_edit = QLineEdit()
        self.settings_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.settings_key_edit.setPlaceholderText("Paste a new key to replace it")
        self.settings_key_edit.editingFinished.connect(
            lambda: self.settings_key_edit.text().strip() and self._store_key(self.settings_key_edit)
        )
        self.key_reset_btn = make_reset_btn(self._clear_key, "Clear the stored API key")
        self.key_reset_btn.setVisible(bool(self._key))
        layout.addWidget(inspector_row("API Key", self.settings_key_edit, self.key_reset_btn))

        self.model_combo = QComboBox()
        self.model_combo.addItems(MODEL_OPTIONS)
        self.model_combo.setCurrentText(self.settings.model)
        self.model_combo.setToolTip("Gemini model used for chat requests.")
        layout.addWidget(self._setting_row(
            "Model", self.model_combo, self.model_combo.currentTextChanged,
            lambda: self.model_combo.currentText() != defaults.model,
            lambda: self.model_combo.setCurrentText(defaults.model),
        ))

        self.image_size_spin = DraggableSpinBox()
        self.image_size_spin.setRange(0, 4096)
        self.image_size_spin.setSuffix(" px")
        self.image_size_spin.setValue(self.settings.max_image_size)
        self.image_size_spin.setToolTip("Longest side of the preview sent to the model. 0 sends no image.")
        layout.addWidget(self._setting_row(
            "Max image", self.image_size_spin, self.image_size_spin.valueChanged,
            lambda: self.image_size_spin.value() != defaults.max_image_size,
            lambda: self.image_size_spin.setValue(defaults.max_image_size),
        ))

        self.rescale_slider = Slider(
            min_val=10.0, max_val=100.0, default_val=float(defaults.rescale_percent),
            step=1.0, decimals=0, suffix="%", height=24,
        )
        self.rescale_slider.setValue(float(self.settings.rescale_percent))
        self.rescale_slider.setToolTip("Scale applied to the preview before the max-size cap.")
        layout.addWidget(self._setting_row(
            "Image scale", self.rescale_slider, self.rescale_slider.valueChanged,
            lambda: int(self.rescale_slider.value()) != defaults.rescale_percent,
            lambda: self.rescale_slider.setValue(float(defaults.rescale_percent)),
        ))

        self.max_changes_spin = DraggableSpinBox()
        self.max_changes_spin.setRange(1, 256)
        self.max_changes_spin.setValue(self.settings.max_changes)
        self.max_changes_spin.setToolTip(
            "Edits whose diff chat_hist.yaml keeps so they can be reverted after reopening. "
            "Older messages keep their text."
        )
        layout.addWidget(self._setting_row(
            "Max changes", self.max_changes_spin, self.max_changes_spin.valueChanged,
            lambda: self.max_changes_spin.value() != defaults.max_changes,
            lambda: self.max_changes_spin.setValue(defaults.max_changes),
        ))

        usage_title = QLabel("Usage")
        usage_title.setStyleSheet(f"color:{COLOR_TEXT_PRIMARY}; font-weight:600; padding-top:10px;")
        layout.addWidget(usage_title)
        self.context_bar = QProgressBar()
        self.context_bar.setRange(0, 1000)
        self.context_bar.setTextVisible(False)
        self.context_bar.setFixedHeight(6)
        self.context_bar.setToolTip("Share of the model's context window the last request used.")
        layout.addWidget(self.context_bar)
        self.usage_label = QLabel()
        self.usage_label.setTextFormat(Qt.TextFormat.RichText)
        self.usage_label.setWordWrap(True)
        self.usage_label.setStyleSheet(f"color:{COLOR_TEXT_SECONDARY}; font-size:11px;")
        layout.addWidget(self.usage_label)
        quota_note = QLabel(
            "Gemini does not report remaining quota or rate limits; see them in Google AI Studio."
        )
        quota_note.setWordWrap(True)
        quota_note.setStyleSheet(f"color:{COLOR_TEXT_MUTED}; font-size:11px;")
        layout.addWidget(quota_note)
        self._refresh_usage()

        layout.addStretch(1)
        return view

    def _record_usage(self, usage: TokenUsage):
        self._last_usage = usage
        self._session_requests += 1
        self._session_tokens += usage.total
        self._refresh_usage()

    def _refresh_usage(self):
        rows = usage_lines(self._last_usage, self._session_requests, self._session_tokens)
        self.usage_label.setText("<table cellspacing='0' cellpadding='1'>" + "".join(
            f"<tr><td style='color:{COLOR_TEXT_MUTED}; padding-right:8px;'>{html.escape(name)}</td>"
            f"<td>{html.escape(value)}</td></tr>"
            for name, value in rows.items()
        ) + "</table>")
        usage = self._last_usage
        used = usage.prompt / usage.input_limit if usage and usage.input_limit else 0.0
        self.context_bar.setValue(round(min(used, 1.0) * 1000))

    def _setting_row(self, label, editor, changed_signal, differs_from_default, reset) -> QWidget:
        """Inspector row whose reset arrow shows only while the value is non-default."""
        reset_btn = make_reset_btn(reset)

        def on_change(*_):
            reset_btn.setVisible(differs_from_default())
            self._commit_settings()

        changed_signal.connect(on_change)
        reset_btn.setVisible(differs_from_default())
        return inspector_row(label, editor, reset_btn)

    def _show_main_view(self):
        self._settings_view.hide()
        self._setup_view.setVisible(not self._key)
        self._chat_view.setVisible(bool(self._key))

    def _toggle_settings(self):
        if not self._settings_view.isHidden():
            self._show_main_view()
            return
        self._setup_view.hide()
        self._chat_view.hide()
        self._settings_view.show()

    # ------------------------------------------------------------------
    # Settings and key storage
    # ------------------------------------------------------------------

    def _commit_settings(self):
        self.settings.model = self.model_combo.currentText()
        self.settings.max_image_size = self.image_size_spin.value()
        self.settings.rescale_percent = int(self.rescale_slider.value())
        self.settings.max_changes = self.max_changes_spin.value()
        self.settings.save()

    def _store_key(self, source: QLineEdit):
        status = self.setup_status if source is self.key_edit else self.chat_status
        try:
            save_api_key(source.text())
        except (ValueError, KeyringUnavailableError) as e:
            status.setText(str(e))
            return
        self._key = source.text().strip()
        source.clear()
        self.key_reset_btn.show()
        self.chat_status.setText("API key saved.")
        self._show_main_view()

    def _clear_key(self):
        try:
            delete_api_key()
        except KeyringUnavailableError as e:
            self.setup_status.setText(str(e))
            return
        self._key = None
        self.key_reset_btn.hide()
        self._show_main_view()

    # ------------------------------------------------------------------
    # Transcript
    # ------------------------------------------------------------------

    def _add_message(
        self, role: str, text: str,
        change: tuple[str, str] | None = None,
        message: dict | None = None,
    ) -> QWidget:
        """Append a bubble. `change` is (yaml_before, yaml_after) for a proposed edit and
        adds a diff toggle. `message` (its chat_hist.yaml entry) marks it applied and
        adds a revert toggle that keeps the entry's `applied` flag current."""
        self.suggestion_box.hide()
        wrapper = QWidget()
        column = QVBoxLayout(wrapper)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(4)
        row = QHBoxLayout()
        row.setSpacing(4)
        column.addLayout(row)

        bubble = QLabel(text)
        bubble.setObjectName("message_text")
        bubble.setTextFormat(Qt.TextFormat.PlainText)
        bubble.setWordWrap(True)
        bubble.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        bubble.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        background = {"user": COLOR_BG_INPUT, "error": COLOR_WARNING_BG}.get(role, COLOR_BG_PANEL)
        bubble.setStyleSheet(
            f"QLabel {{ background:{background}; border:1px solid {COLOR_BORDER};"
            f" border-radius:8px; padding:6px 8px; color:{COLOR_TEXT_PRIMARY}; font-size:12px; }}"
        )

        actions = [_icon_button("copy", "Copy message", lambda: QApplication.clipboard().setText(text))]
        if change is not None:
            diff_view = _diff_view(*change)
            column.addWidget(diff_view)
            actions.append(_icon_button(
                "diff", "Show the YAML changes", lambda: diff_view.setHidden(not diff_view.isHidden())
            ))
            if message is not None:
                actions.append(self._revert_toggle(*change, message))

        if role == "user":
            row.addStretch(1)
            row.addWidget(bubble, 4)
            for action in actions:
                row.addWidget(action, 0, Qt.AlignTop)
        else:
            row.addWidget(bubble, 4)
            for action in actions:
                row.addWidget(action, 0, Qt.AlignTop)
            row.addStretch(1)

        self._message_layout.insertWidget(self._message_layout.count() - 1, wrapper)
        QTimer.singleShot(0, lambda: self.scroll.verticalScrollBar().setValue(
            self.scroll.verticalScrollBar().maximum()
        ))
        return wrapper

    def _revert_toggle(self, yaml_before: str, yaml_after: str, message: dict) -> QToolButton:
        """Button that restores the pre-message YAML, then offers to reapply the edit.
        The message's `change.applied` flag follows the toggle and is saved."""
        button = _icon_button("reset", "", lambda: toggle())

        def show_state(reverted: bool):
            button.setProperty("reverted", reverted)
            button.setIcon(get_icon("refresh" if reverted else "reset", COLOR_TEXT_SECONDARY, 13))
            button.setToolTip(
                "Reapply this edit" if reverted else "Revert to the YAML from before this edit"
            )

        def toggle():
            reverted = bool(button.property("reverted"))
            target = yaml_after if reverted else yaml_before
            if not self._apply_yaml(target):
                self.chat_status.setText("The document rejected that YAML; nothing changed.")
                return
            if "change" in message:  # older edits past Max changes are no longer saved
                message["change"]["applied"] = reverted
                self._save_history()
            show_state(not reverted)
            self.chat_status.setText("Edit reapplied." if reverted else "Edit reverted.")

        show_state(not message["change"]["applied"])
        return button

    # ------------------------------------------------------------------
    # Requests
    # ------------------------------------------------------------------

    def _send(self):
        if self._worker is not None:
            return
        message = self.input_edit.toPlainText().strip()
        if not message or not self._key:
            return
        if self._get_context is None:
            raise RuntimeError("ChatPanel.bind_document() must be called before sending.")

        context = self._get_context()
        image_png = scaled_png(context.image, self.settings.max_image_size, self.settings.rescale_percent)
        self._pending = _PendingRequest(
            message=message,
            yaml_before=context.yaml_text,
            turns=[user_turn(request_prompt(context, message), image_png)],
        )
        self.input_edit.clear()
        self._add_message("user", message)
        self._log("user", message)
        self._thinking = _ThinkingIndicator()
        self._message_layout.insertWidget(self._message_layout.count() - 1, self._thinking)
        self._start_worker("Thinking")

    def _start_worker(self, phase: str):
        contents = self._history[-MAX_HISTORY_TURNS:] + self._pending.turns
        worker = ChatWorker(self._key, self.settings.model, contents)
        worker.thoughtReceived.connect(self._thinking.add_thought)
        worker.answerStarted.connect(lambda: self._thinking.set_phase("Writing the reply"))
        worker.replyReady.connect(self._on_reply)
        worker.requestFailed.connect(self._on_failure)
        _ACTIVE_WORKERS.append(worker)
        worker.finished.connect(lambda w=worker: (_ACTIVE_WORKERS.remove(w), w.deleteLater()))
        self._worker = worker
        self._thinking.set_phase(phase)
        worker.start()

    def _end_thinking(self):
        """Collapse the indicator; drop it when there are no thoughts to look back at."""
        if self._thinking is None:
            return
        self._thinking.finish()
        if not self._thinking.has_thoughts:
            self._thinking.deleteLater()
        self._thinking = None

    def _on_reply(self, reply: ChatReply):
        self._worker = None
        self._record_usage(reply.usage)
        request = self._pending
        if reply.scripts and not self._project_path:
            self._finish(request, reply)
            self._add_message("assistant", reply.text)
            self._log("assistant", reply.text)
            self._show_error(
                "The assistant wrote a custom layer, and custom layers are saved in the "
                "project's layers/ folder. Save the project, then ask again."
            )
            return

        written, errors = self._write_scripts(reply.scripts)
        changed = bool(reply.yaml) and reply.yaml != request.yaml_before.strip()
        if changed:
            errors += self._validate_yaml(reply.yaml)
        proposed = (request.yaml_before, reply.yaml) if changed else None
        if errors and request.repairs_left > 0:
            request.repairs_left -= 1
            request.turns += [
                model_turn(reply.raw),
                user_turn(
                    "Your answer failed SLIP validation:\n"
                    f"{format_validation_errors(errors)}\n"
                    "Return the corrected answer (complete YAML and every script) in the same JSON format."
                ),
            ]
            self._start_worker("Fixing validation errors")
            return
        if errors:
            self._finish(request, reply)
            self._add_message("assistant", reply.text, change=proposed)
            self._log("assistant", reply.text)
            self._show_error(
                "The proposed change failed validation and was not applied:\n"
                + format_validation_errors(errors)
            )
            return

        self._finish(request, reply)
        if changed and not self._apply_yaml(reply.yaml):
            self._add_message("assistant", reply.text, change=proposed)
            self._log("assistant", reply.text)
            self._show_error("The document rejected the YAML; see the Text Editor for details.")
            return
        summaries, action_error = self._run_actions(reply.actions)
        notes = [f"Wrote {ref}. Review it, then click Trust and Run in the inspector." for ref in written]
        reply_text = "\n".join([reply.text, *summaries, *notes])
        extra = {"scripts": written} if written else {}
        yaml_after = self._get_context().yaml_text if (changed or reply.actions) else request.yaml_before
        if yaml_after.strip() == request.yaml_before.strip():
            self._add_message("assistant", reply_text)
            self._log("assistant", reply_text, **extra)
        else:
            change = (request.yaml_before, yaml_after)
            message = self._log(
                "assistant", reply_text, **extra, change={"applied": True, "diff": change_diff(*change)}
            )
            self._add_message("assistant", reply_text, change=change, message=message)
            self.chat_status.setText("Edit applied.")
        if action_error:
            self._show_error(action_error)

    def _write_scripts(self, scripts: list[tuple[str, str]]) -> tuple[list[str], list[dict]]:
        """Save each (file name, code) script; returns (references, validation errors)."""
        written, errors = [], []
        for file_name, code in scripts:
            try:
                written.append(self._write_script(file_name, code))
            except ValueError as e:
                errors.append({"problem": f"Script {file_name}: {e}"})
        return written, errors

    def _show_error(self, text: str):
        self._add_message("error", text)
        self._log("error", text)

    def _run_actions(self, actions: list[tuple[str, str]]) -> tuple[list[str], str]:
        """Run the requested layer actions in order; stop at the first failure.
        Returns (summaries, error message or "")."""
        summaries = []
        for layer_name, action_name in actions:
            try:
                summaries.append(self._run_action(layer_name, action_name))
            except ValueError as e:
                return summaries, f"Action '{action_name}' on '{layer_name}' failed: {e}"
        return summaries, ""

    def _finish(self, request: _PendingRequest, reply: ChatReply):
        """Record the exchange in history (prompt text only, not the bulky YAML/image)."""
        self._history += [user_turn(request.message), model_turn(reply.raw)]
        self._pending = None
        self._end_thinking()
        self.chat_status.setText("")

    def _on_failure(self, message: str):
        self._worker = None
        self._pending = None
        self._end_thinking()
        self.chat_status.setText("")
        self._show_error(message)

    def shutdown(self):
        """Detach from an in-flight request so closing never waits on the network."""
        self._commit_settings()
        if self._worker is not None:
            for signal in (self._worker.thoughtReceived, self._worker.answerStarted,
                           self._worker.replyReady, self._worker.requestFailed):
                signal.disconnect()
            self._worker = None
        self._pending = None
