"""SLIP chat panel: ask Gemini for edits to the project YAML.

Self-contained (see slip.chat). The host binds three callables with
`bind_document`: one that snapshots the current context, one that validates YAML
without applying it, and one that applies YAML. The panel only applies YAML that
passed validation, and every applied change can be reverted and reapplied.
"""

import difflib
import html
import json
from dataclasses import dataclass, field
from datetime import datetime
from functools import cache
from pathlib import Path
from typing import Callable

import yaml

from PySide6.QtCore import Qt, QSettings, QTimer, QBuffer, QIODevice, Signal
from PySide6.QtGui import QImage
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QToolButton, QLabel, QLineEdit,
    QPlainTextEdit, QPushButton, QComboBox, QScrollArea, QSizePolicy, QApplication,
)

from slip.chat.api_key import load_api_key, save_api_key, delete_api_key, KeyringUnavailableError
from slip.chat.worker import (
    DEFAULT_MODEL, MODEL_OPTIONS, ChatReply, ChatWorker, model_turn, user_turn,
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
SAVES_DIR_NAME = ".saves"

# QThreads must outlive the panel until their network call returns.
_ACTIVE_WORKERS: list[ChatWorker] = []


@dataclass
class ChatContext:
    """What the assistant sees for one request."""

    output_name: str
    yaml_text: str
    image: QImage | None = None
    project_path: str | None = None


@dataclass
class ChatSettings:
    """Locally persisted (never in the project file) chat preferences."""

    model: str = DEFAULT_MODEL
    max_image_size: int = 1024
    rescale_percent: int = 50
    max_saves: int = 16

    @classmethod
    def load(cls) -> "ChatSettings":
        stored = QSettings("SLIP", "SLIP")
        defaults = cls()
        model = str(stored.value("chat/model", defaults.model))
        return cls(
            model=model if model in MODEL_OPTIONS else defaults.model,
            max_image_size=int(stored.value("chat/max_image_size", defaults.max_image_size)),
            rescale_percent=int(stored.value("chat/rescale_percent", defaults.rescale_percent)),
            max_saves=int(stored.value("chat/max_saves", defaults.max_saves)),
        )

    def save(self):
        stored = QSettings("SLIP", "SLIP")
        stored.setValue("chat/model", self.model)
        stored.setValue("chat/max_image_size", self.max_image_size)
        stored.setValue("chat/rescale_percent", self.rescale_percent)
        stored.setValue("chat/max_saves", self.max_saves)


@dataclass
class _PendingRequest:
    message: str
    yaml_before: str
    project_path: str | None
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
    """Every registered layer type with its YAML properties and defaults.

    The project YAML omits values that equal their defaults, so without this the
    model would have to guess property names.
    """
    from slip.layers import discover_layer_types

    lines = ["Every layer also accepts: visible (default true), opacity (default 1.0), blend_mode."]
    for layer_class in discover_layer_types():
        default_layer = layer_class._get_default_instance()
        yaml_type = default_layer.to_dict()["type"]
        properties = ", ".join(
            f"{prop}={json.dumps(default_layer._serialize_prop_value(getattr(default_layer, prop, None)))}"
            for prop in layer_class._get_all_properties()
        )
        lines.append(f"- {yaml_type}: {properties or '(no properties)'}")
    return "\n".join(lines)


def request_prompt(context: ChatContext, message: str) -> str:
    return (
        f"Layer types (type: property=default, ...):\n{layer_catalog()}\n\n"
        f"Current output:{context.output_name or '(none)'}\n\n"
        f"Current project YAML:\n```yaml\n{context.yaml_text.rstrip()}\n```\n\n"
        f"Request: {message}"
    )


class _LiteralBlockDumper(yaml.SafeDumper):
    """Dump multi-line strings (diffs, replies) as readable `|` blocks."""


_LiteralBlockDumper.add_representer(
    str,
    lambda dumper, text: dumper.represent_scalar(
        "tag:yaml.org,2002:str", text, style="|" if "\n" in text else None
    ),
)


def create_change_record(project_path: str | None, record: dict, max_records: int) -> Path | None:
    """Write a new change record to the project's .saves folder, keeping the newest
    `max_records`. Returns None for unsaved projects (the record then lives in memory only)."""
    if not project_path:
        return None
    directory = Path(project_path).parent / SAVES_DIR_NAME
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    duplicate_index = 0  # the clock can repeat within one tick on Windows
    while (path := directory / f"{stamp}-{duplicate_index:02d}.yaml").exists():
        duplicate_index += 1
    save_change_record(path, record)
    for stale in sorted(directory.glob("*.yaml"))[:-max_records]:
        stale.unlink()
    return path


def save_change_record(path: Path, record: dict):
    path.write_text(
        yaml.dump(record, Dumper=_LiteralBlockDumper, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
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


class ChatPanel(QWidget):
    """Dockable chat UI: setup, transcript, and settings views."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Chat")
        self.settings = ChatSettings.load()
        self._get_context: Callable[[], ChatContext] | None = None
        self._validate_yaml: Callable[[str], list[dict]] | None = None
        self._apply_yaml: Callable[[str], bool] | None = None
        self._history: list[dict] = []
        self._pending: _PendingRequest | None = None
        self._worker: ChatWorker | None = None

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
    ):
        """Connect the panel to the host document (called once by the main window)."""
        self._get_context = get_context
        self._validate_yaml = validate_yaml
        self._apply_yaml = apply_yaml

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

        self.max_saves_spin = DraggableSpinBox()
        self.max_saves_spin.setRange(1, 256)
        self.max_saves_spin.setValue(self.settings.max_saves)
        self.max_saves_spin.setToolTip("Change records (diff + applied state) kept in the project's .saves folder.")
        layout.addWidget(self._setting_row(
            "Max changes", self.max_saves_spin, self.max_saves_spin.valueChanged,
            lambda: self.max_saves_spin.value() != defaults.max_saves,
            lambda: self.max_saves_spin.setValue(defaults.max_saves),
        ))

        layout.addStretch(1)
        return view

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
        self.settings.max_saves = self.max_saves_spin.value()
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
        record: tuple[Path | None, dict] | None = None,
    ) -> QWidget:
        """Append a bubble. `change` is (yaml_before, yaml_after) for a proposed edit and
        adds a diff toggle. `record` (file, data) marks it applied and adds a revert toggle."""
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
            if record is not None:
                actions.append(self._revert_toggle(*change, *record))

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

    def _revert_toggle(
        self, yaml_before: str, yaml_after: str, record_path: Path | None, record: dict
    ) -> QToolButton:
        """Button that restores the pre-message YAML, then offers to reapply the edit.
        The change record's `applied` flag follows the toggle."""
        button = _icon_button("reset", "Revert to the YAML from before this edit", lambda: toggle())
        button.setProperty("reverted", False)

        def toggle():
            reverted = bool(button.property("reverted"))
            target = yaml_after if reverted else yaml_before
            if not self._apply_yaml(target):
                self.chat_status.setText("The document rejected that YAML; nothing changed.")
                return
            reverted = not reverted
            record["applied"] = not reverted
            if record_path is not None:
                try:
                    save_change_record(record_path, record)
                except OSError as e:
                    self._add_message("error", f"Could not update the change record: {e}")
            button.setProperty("reverted", reverted)
            button.setIcon(get_icon("refresh" if reverted else "reset", COLOR_TEXT_SECONDARY, 13))
            button.setToolTip(
                "Reapply this edit" if reverted else "Revert to the YAML from before this edit"
            )
            self.chat_status.setText("Edit reverted." if reverted else "Edit reapplied.")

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
            project_path=context.project_path,
            turns=[user_turn(request_prompt(context, message), image_png)],
        )
        self.input_edit.clear()
        self._add_message("user", message)
        self._start_worker(f"Waiting for {self.settings.model}...")

    def _start_worker(self, status: str):
        contents = self._history[-MAX_HISTORY_TURNS:] + self._pending.turns
        worker = ChatWorker(self._key, self.settings.model, contents)
        worker.replyReady.connect(self._on_reply)
        worker.requestFailed.connect(self._on_failure)
        _ACTIVE_WORKERS.append(worker)
        worker.finished.connect(lambda w=worker: (_ACTIVE_WORKERS.remove(w), w.deleteLater()))
        self._worker = worker
        self.chat_status.setText(status)
        worker.start()

    def _on_reply(self, reply: ChatReply):
        self._worker = None
        request = self._pending
        changed = bool(reply.yaml) and reply.yaml != request.yaml_before.strip()

        if changed:
            errors = self._validate_yaml(reply.yaml)
            if errors and request.repairs_left > 0:
                request.repairs_left -= 1
                request.turns += [
                    model_turn(reply.raw),
                    user_turn(
                        "Your YAML failed SLIP validation:\n"
                        f"{format_validation_errors(errors)}\n"
                        "Return the corrected complete YAML in the same JSON format."
                    ),
                ]
                self._start_worker("Fixing validation errors...")
                return
            if errors:
                self._finish(request, reply)
                self._add_message("assistant", reply.text, change=(request.yaml_before, reply.yaml))
                self._add_message(
                    "error",
                    "The proposed YAML failed validation and was not applied:\n"
                    + format_validation_errors(errors),
                )
                return

        self._finish(request, reply)
        if not changed:
            self._add_message("assistant", reply.text)
            return
        change = (request.yaml_before, reply.yaml)
        if not self._apply_yaml(reply.yaml):
            self._add_message("assistant", reply.text, change=change)
            self._add_message("error", "The document rejected the YAML; see the Text Editor for details.")
            return
        record = {
            "time": datetime.now().isoformat(timespec="seconds"),
            "request": request.message,
            "reply": reply.text,
            "applied": True,
            "diff": "\n".join(yaml_diff_lines(*change)) + "\n",
        }
        record_path = None
        try:
            record_path = create_change_record(request.project_path, record, self.settings.max_saves)
        except OSError as e:
            self._add_message("error", f"Could not write the change record: {e}")
        self._add_message("assistant", reply.text, change=change, record=(record_path, record))
        self.chat_status.setText("Edit applied.")

    def _finish(self, request: _PendingRequest, reply: ChatReply):
        """Record the exchange in history (prompt text only, not the bulky YAML/image)."""
        self._history += [user_turn(request.message), model_turn(reply.raw)]
        self._pending = None
        self.chat_status.setText("")

    def _on_failure(self, message: str):
        self._worker = None
        self._pending = None
        self.chat_status.setText("")
        self._add_message("error", message)

    def shutdown(self):
        """Detach from an in-flight request so closing never waits on the network."""
        self._commit_settings()
        if self._worker is not None:
            self._worker.replyReady.disconnect()
            self._worker.requestFailed.disconnect()
            self._worker = None
        self._pending = None
