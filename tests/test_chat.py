"""Tests for the isolated Gemini chat package: schema parsing, validation, revert."""

import json

import pytest
import yaml
from PySide6.QtCore import QObject, QSettings, Signal
from PySide6.QtGui import QImage

from slip.chat import api_key
from slip.chat.panel import (
    ChatContext, ChatPanel, ChatSettings, create_change_record, scaled_png, yaml_diff_html,
)
from slip.chat.worker import DEFAULT_MODEL, TokenUsage, describe_api_error, parse_reply, token_usage

BEFORE = "Textures:\n  - name: Main\n    contrast: 1.0\n"
AFTER = "Textures:\n  - name: Main\n    contrast: 1.4\n"


def _raw(reply: str, yaml_text: str = "", actions: list | None = None) -> str:
    return json.dumps({"reply": reply, "yaml": yaml_text, "actions": actions or []})


class FakeKeyring:
    def __init__(self):
        self.store = {}

    def get_password(self, service, key):
        return self.store.get((service, key))

    def set_password(self, service, key, value):
        self.store[(service, key)] = value

    def delete_password(self, service, key):
        self.store.pop((service, key), None)


class FakeWorker(QObject):
    """Stands in for ChatWorker: answers synchronously from a scripted queue."""

    thoughtReceived = Signal(str)
    answerStarted = Signal()
    replyReady = Signal(object)
    requestFailed = Signal(str)
    finished = Signal()
    script: list = []  # (reply, yaml[, thoughts, usage]) tuples, raw reply dicts, or an error string
    requests: list = []

    def __init__(self, api_key, model, contents, parent=None):
        super().__init__(parent)
        FakeWorker.requests.append(contents)

    def start(self):
        outcome = FakeWorker.script.pop(0)
        if isinstance(outcome, str):
            self.requestFailed.emit(outcome)
        elif isinstance(outcome, dict):
            self.answerStarted.emit()
            self.replyReady.emit(parse_reply(json.dumps(outcome)))
        else:
            reply_text, yaml_text, *extra = outcome
            thoughts = extra[0] if len(extra) > 0 else []
            usage = extra[1] if len(extra) > 1 else None
            for thought in thoughts:
                self.thoughtReceived.emit(thought)
            self.answerStarted.emit()
            reply = parse_reply(_raw(reply_text, yaml_text))
            if usage is not None:
                reply.usage = usage
            self.replyReady.emit(reply)
        self.finished.emit()


@pytest.fixture
def isolated_settings(tmp_path, monkeypatch):
    path = str(tmp_path / "settings.ini")
    monkeypatch.setattr(
        "slip.chat.panel.QSettings",
        lambda *args, **kwargs: QSettings(path, QSettings.Format.IniFormat),
    )


@pytest.fixture
def panel(qapp, tmp_path, monkeypatch, isolated_settings):
    monkeypatch.setattr("slip.chat.panel.load_api_key", lambda: "key")
    monkeypatch.setattr("slip.chat.panel.ChatWorker", FakeWorker)
    FakeWorker.script, FakeWorker.requests = [], []
    project = tmp_path / "project.slip"
    document = {"yaml": BEFORE, "validation_results": [], "applied": [], "actions_run": []}

    def apply_yaml(text):
        document["applied"].append(text)
        document["yaml"] = text
        return True

    def run_action(layer_name, action_name):
        """Stands in for the main window: only 'Main' has a 'detect' action."""
        document["actions_run"].append((layer_name, action_name))
        if (layer_name, action_name) != ("Main", "detect"):
            raise ValueError(f"No layer named '{layer_name}' in the active output.")
        document["yaml"] = document["yaml"].rstrip("\n") + "\n    angle: 1.04\n"
        return "Rotation set to 1.04 deg."

    chat = ChatPanel()
    chat.bind_document(
        lambda: ChatContext("Main", document["yaml"], None, str(project)),
        lambda text: document["validation_results"].pop(0) if document["validation_results"] else [],
        apply_yaml,
        run_action,
    )
    chat.document = document
    return chat


def _send(chat, text):
    chat.input_edit.setPlainText(text)
    chat._send()


def _bubbles(chat):
    from PySide6.QtWidgets import QLabel

    return [label.text() for label in chat.findChildren(QLabel, "message_text")]


# --- worker --------------------------------------------------------------


def test_parse_reply_reads_schema_fields():
    reply = parse_reply(_raw(" Raised contrast. ", AFTER + "\n"))
    assert reply.text == "Raised contrast."
    assert reply.yaml == AFTER.strip()


def test_parse_reply_reads_actions():
    reply = parse_reply(_raw("Leveling.", "", [{"layer": "Horizon", "action": "detect"}]))
    assert reply.actions == [("Horizon", "detect")]
    assert parse_reply(json.dumps({"reply": "Hi.", "yaml": ""})).actions == []


@pytest.mark.parametrize("raw", [
    "not json", "[]", json.dumps({"yaml": ""}),
    json.dumps({"reply": "x", "yaml": "", "actions": "detect"}),
    json.dumps({"reply": "x", "yaml": "", "actions": [{"layer": "Horizon"}]}),
])
def test_parse_reply_rejects_schema_violations(raw):
    with pytest.raises(ValueError):
        parse_reply(raw)


def test_describe_api_error_maps_overload_and_missing_model():
    class FakeApiError(Exception):
        def __init__(self, code):
            super().__init__(f"{code} error")
            self.code = code

    assert "overloaded" in describe_api_error(FakeApiError(503), "m")
    assert "not available" in describe_api_error(FakeApiError(404), "m")


# --- panel flow ----------------------------------------------------------


def test_valid_edit_is_applied_recorded_and_revertible(panel, tmp_path):
    import yaml

    FakeWorker.script = [("Contrast raised to 1.4.", AFTER)]
    _send(panel, "increase contrast")

    assert panel.document["applied"] == [AFTER.strip()]
    assert _bubbles(panel) == ["increase contrast", "Contrast raised to 1.4."]
    (record_file,) = (tmp_path / ".saves").glob("*.yaml")

    def record():
        return yaml.safe_load(record_file.read_text(encoding="utf-8"))

    assert record()["applied"] is True
    assert record()["request"] == "increase contrast"
    assert "-    contrast: 1.0\n+    contrast: 1.4" in record()["diff"]
    assert "diff: |" in record_file.read_text(encoding="utf-8")  # human-readable block

    from PySide6.QtWidgets import QToolButton

    revert = [b for b in panel.findChildren(QToolButton) if b.property("reverted") is not None][0]
    revert.click()
    assert panel.document["yaml"] == BEFORE
    assert record()["applied"] is False
    revert.click()
    assert panel.document["yaml"] == AFTER.strip()
    assert record()["applied"] is True


def test_request_includes_yaml_and_history_is_compact(panel):
    FakeWorker.script = [("Done.", AFTER), ("It is 1.4 now.", "")]
    _send(panel, "increase contrast")
    _send(panel, "what is the contrast?")

    first_prompt = FakeWorker.requests[0][-1]["parts"][0]["text"]
    assert BEFORE.strip() in first_prompt and "increase contrast" in first_prompt
    second = FakeWorker.requests[1]
    assert second[0] == {"role": "user", "parts": [{"text": "increase contrast"}]}
    assert AFTER.strip() in second[-1]["parts"][0]["text"]  # latest turn sees current YAML


def test_suggestion_link_sends_its_message_and_hides_the_box(panel):
    from slip.chat.panel import SUGGESTIONS

    assert not panel.suggestion_box.isHidden()
    FakeWorker.script = [("Colors boosted.", "")]
    panel.suggestion_box.linkActivated.emit("0")
    assert FakeWorker.requests[0][-1]["parts"][0]["text"].count(SUGGESTIONS[0][1]) == 1
    assert panel.suggestion_box.isHidden()


def _thinking_headers(chat):
    from PySide6.QtWidgets import QToolButton

    return [b.text() for b in chat.findChildren(QToolButton, "thinking_header") if not b.isHidden()]


def test_thinking_indicator_keeps_thoughts_collapsed_after_reply(panel):
    from PySide6.QtWidgets import QLabel

    FakeWorker.script = [("Done.", "", ["**Planning**\n\nRaise contrast."])]
    _send(panel, "increase contrast")
    assert _thinking_headers(panel) == ["Thought for 0s"]
    thoughts = panel.findChild(QLabel, "thinking_text")
    assert thoughts.isHidden() and "Raise contrast." in thoughts.text()


def test_thinking_indicator_without_thoughts_is_removed(panel, qapp):
    from PySide6.QtCore import QCoreApplication, QEvent

    FakeWorker.script = [("Done.", "")]
    _send(panel, "increase contrast")
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    assert _thinking_headers(panel) == []


def test_usage_rows_report_context_and_session_totals(panel):
    usage = TokenUsage(prompt=2_000, cached=500, thoughts=40, output=60, total=2_100,
                       input_limit=10_000, output_limit=1_000)
    FakeWorker.script = [("Done.", "", [], usage), ("Again.", "", [], usage)]
    _send(panel, "one")
    _send(panel, "two")
    text = panel.usage_label.text()
    assert "2,000 sent (500 cached), 40 thinking, 60 reply" in text
    assert "8,000 tokens (20.0% used)" in text
    assert "2 requests, 4,200 tokens" in text
    assert panel.context_bar.value() == 200


def test_token_usage_treats_missing_counts_as_zero():
    class Metadata:
        prompt_token_count, candidates_token_count, total_token_count = 13, 55, 68
        thoughts_token_count = cached_content_token_count = None

    assert token_usage(Metadata(), (100, 10)) == TokenUsage(13, 0, 0, 55, 68, 100, 10)


def test_requested_action_runs_after_the_yaml_and_is_in_the_diff(panel, tmp_path):
    FakeWorker.script = [
        {"reply": "Added a horizon.", "yaml": AFTER, "actions": [{"layer": "Main", "action": "detect"}]}
    ]
    _send(panel, "fix the horizon")
    assert panel.document["applied"] == [AFTER.strip()]  # YAML first, then the action
    assert panel.document["actions_run"] == [("Main", "detect")]
    assert _bubbles(panel)[-1] == "Added a horizon.\nRotation set to 1.04 deg."
    (record_file,) = (tmp_path / ".saves").glob("*.yaml")
    diff = yaml.safe_load(record_file.read_text(encoding="utf-8"))["diff"]
    assert "+    contrast: 1.4" in diff and "+    angle: 1.04" in diff


def test_action_alone_changes_the_document(panel):
    FakeWorker.script = [{"reply": "Measuring.", "yaml": "", "actions": [{"layer": "Main", "action": "detect"}]}]
    _send(panel, "level it")
    assert panel.document["applied"] == []
    assert "angle: 1.04" in panel.document["yaml"]


def test_unknown_action_layer_shows_an_error(panel):
    FakeWorker.script = [{"reply": "Leveling.", "yaml": "", "actions": [{"layer": "Sky", "action": "detect"}]}]
    _send(panel, "level it")
    assert _bubbles(panel)[-2:] == [
        "Leveling.",
        "Action 'detect' on 'Sky' failed: No layer named 'Sky' in the active output.",
    ]


def test_question_without_yaml_changes_nothing(panel):
    FakeWorker.script = [("Contrast is 1.0.", "")]
    _send(panel, "what is the contrast?")
    assert panel.document["applied"] == []
    assert _bubbles(panel)[-1] == "Contrast is 1.0."


def test_invalid_yaml_gets_one_repair_attempt(panel):
    error = [{"line": 3, "problem": "Unknown property"}]
    panel.document["validation_results"] = [error, error]
    FakeWorker.script = [("First try.", AFTER), ("Second try.", AFTER)]
    _send(panel, "increase contrast")

    repair_prompt = FakeWorker.requests[1][-1]["parts"][0]["text"]
    assert "line 3: Unknown property" in repair_prompt
    assert panel.document["applied"] == []
    assert "failed validation" in _bubbles(panel)[-1]
    assert panel._worker is None


def test_repaired_yaml_is_applied(panel):
    panel.document["validation_results"] = [[{"line": 1, "problem": "bad"}], []]
    FakeWorker.script = [("First try.", "broken: yaml"), ("Fixed.", AFTER)]
    _send(panel, "increase contrast")
    assert len(FakeWorker.requests) == 2
    assert panel.document["applied"] == [AFTER.strip()]
    assert _bubbles(panel)[-1] == "Fixed."


def test_api_failure_shows_error_and_unblocks(panel):
    FakeWorker.script = ["gemini is overloaded right now (503)."]
    _send(panel, "increase contrast")
    assert "overloaded" in _bubbles(panel)[-1]
    assert panel._worker is None and panel._pending is None


# --- settings, storage, images ------------------------------------------


def test_settings_roundtrip(isolated_settings):
    settings = ChatSettings(model=DEFAULT_MODEL, max_image_size=800, rescale_percent=40, max_saves=8)
    settings.save()
    assert ChatSettings.load() == settings


def test_unknown_stored_model_falls_back_to_default(isolated_settings):
    ChatSettings(model="retired-model").save()
    assert ChatSettings.load().model == DEFAULT_MODEL


def test_change_records_prune_to_max(tmp_path):
    project = str(tmp_path / "p.slip")
    for index in range(3):
        create_change_record(project, {"request": f"edit {index}"}, max_records=2)
    kept = sorted((tmp_path / ".saves").glob("*.yaml"))
    assert ["edit 1" in p.read_text(encoding="utf-8") for p in kept] == [True, False]
    assert "edit 2" in kept[1].read_text(encoding="utf-8")
    assert create_change_record(None, {"request": "x"}, 2) is None


def test_scaled_png_applies_rescale_then_cap(qapp):
    image = QImage(2000, 1000, QImage.Format.Format_ARGB32)
    image.fill(0)

    def size(data):
        decoded = QImage.fromData(data)
        return decoded.width(), decoded.height()

    assert size(scaled_png(image, 4096, 50)) == (1000, 500)
    assert size(scaled_png(image, 600, 50)) == (600, 300)
    assert scaled_png(image, 0, 50) is None


def test_panel_starts_in_setup_mode_without_key(qapp, monkeypatch, isolated_settings):
    monkeypatch.setattr("slip.chat.panel.load_api_key", lambda: None)
    chat = ChatPanel()
    assert not chat._setup_view.isHidden()
    assert chat._chat_view.isHidden()


def test_settings_view_toggles(panel):
    panel._toggle_settings()
    assert not panel._settings_view.isHidden() and panel._chat_view.isHidden()
    panel._toggle_settings()
    assert panel._settings_view.isHidden() and not panel._chat_view.isHidden()


def test_api_key_roundtrip(monkeypatch):
    fake = FakeKeyring()
    monkeypatch.setattr(api_key, "_keyring", lambda: fake)
    assert api_key.load_api_key() is None
    api_key.save_api_key("  secret  ")
    assert api_key.load_api_key() == "secret"
    api_key.delete_api_key()
    assert api_key.load_api_key() is None


def test_save_api_key_rejects_empty():
    with pytest.raises(ValueError):
        api_key.save_api_key("   ")


# --- diff preview --------------------------------------------------------


def _diff_views(chat):
    from PySide6.QtWidgets import QLabel

    return chat.findChildren(QLabel, "diff_view")


def _button(chat, tooltip_start):
    from PySide6.QtWidgets import QToolButton

    return [b for b in chat.findChildren(QToolButton) if b.toolTip().startswith(tooltip_start)]


def test_yaml_diff_html_marks_changed_lines_and_keeps_indentation():
    rendered = yaml_diff_html(BEFORE, AFTER)
    assert "-    contrast: 1.0" in rendered and "+    contrast: 1.4" in rendered
    assert "<pre" in rendered and "---" not in rendered
    assert "No text changes" in yaml_diff_html(BEFORE, BEFORE)


def test_applied_edit_has_hidden_diff_that_toggles(panel):
    FakeWorker.script = [("Contrast raised.", AFTER)]
    _send(panel, "increase contrast")

    (view,) = _diff_views(panel)
    assert view.isHidden()
    (diff_button,) = _button(panel, "Show the YAML changes")
    diff_button.click()
    assert not view.isHidden() and "+    contrast: 1.4" in view.text()
    diff_button.click()
    assert view.isHidden()


def test_rejected_edit_offers_diff_but_no_revert(panel):
    error = [{"line": 3, "problem": "Unknown property"}]
    panel.document["validation_results"] = [error, error]
    FakeWorker.script = [("First try.", AFTER), ("Second try.", AFTER)]
    _send(panel, "increase contrast")

    assert len(_diff_views(panel)) == 1
    assert _button(panel, "Revert") == []
