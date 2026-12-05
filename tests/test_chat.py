"""Tests for the isolated Gemini chat package: schema parsing, validation, revert."""

import json

import pytest
import yaml
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QImage

from slip.chat import api_key
from slip.chat.history import CHAT_HISTORY_FILE, change_diff, change_sides, load_history, save_history
from slip.chat.panel import ChatContext, ChatPanel, scaled_png, yaml_diff_html
from slip.chat.worker import TokenUsage, describe_api_error, parse_reply, token_usage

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
def panel(qapp, tmp_path, monkeypatch):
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

    def write_script(file_name, code):
        if "class" not in code:
            raise ValueError("must define exactly one CustomLayer subclass, found 0")
        document["scripts"][file_name] = code
        return f"layers/{file_name}"

    document["scripts"] = {}
    chat = ChatPanel()
    chat.bind_document(
        lambda: ChatContext("Main", document["yaml"], None),
        lambda text: document["validation_results"].pop(0) if document["validation_results"] else [],
        apply_yaml,
        run_action,
        write_script,
    )
    chat.set_project(str(project))
    chat.document = document
    return chat


def _history(tmp_path):
    return load_history(tmp_path / CHAT_HISTORY_FILE)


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


def _revert_buttons(chat):
    from PySide6.QtWidgets import QToolButton

    return [b for b in chat.findChildren(QToolButton) if b.property("reverted") is not None]


def test_valid_edit_is_applied_recorded_and_revertible(panel, tmp_path):
    FakeWorker.script = [("Contrast raised to 1.4.", AFTER)]
    _send(panel, "increase contrast")

    assert panel.document["applied"] == [AFTER.strip()]
    assert _bubbles(panel) == ["increase contrast", "Contrast raised to 1.4."]
    user, assistant = _history(tmp_path)
    assert (user["role"], user["text"]) == ("user", "increase contrast")
    assert assistant["change"]["applied"] is True
    assert "-     contrast: 1.0\n+     contrast: 1.4" in assistant["change"]["diff"]
    assert "diff: |" in (tmp_path / CHAT_HISTORY_FILE).read_text(encoding="utf-8")  # readable block

    (revert,) = _revert_buttons(panel)
    revert.click()
    assert panel.document["yaml"] == BEFORE
    assert _history(tmp_path)[1]["change"]["applied"] is False
    revert.click()
    assert panel.document["yaml"] == AFTER.strip()
    assert _history(tmp_path)[1]["change"]["applied"] is True


def test_reopened_project_restores_transcript_and_revert(panel, tmp_path):
    FakeWorker.script = [("Contrast raised to 1.4.", AFTER), ("It is 1.4.", "")]
    _send(panel, "increase contrast")
    _send(panel, "what is it now?")

    reopened = ChatPanel()
    reopened.bind_document(lambda: None, lambda text: [], panel._apply_yaml, panel._run_action, panel._write_script)
    reopened.set_project(str(tmp_path / "project.slip"))
    assert _bubbles(reopened) == ["increase contrast", "Contrast raised to 1.4.", "what is it now?", "It is 1.4."]
    assert [turn["role"] for turn in reopened._history] == ["user", "model", "user", "model"]
    assert reopened.suggestion_box.isHidden()

    (revert,) = _revert_buttons(reopened)
    revert.click()
    assert panel.document["yaml"].strip() == BEFORE.strip()

    reopened.set_project(None)  # a new, unsaved project starts empty
    assert _bubbles(reopened) == [] and not reopened.suggestion_box.isHidden()


def test_unsaved_chat_is_written_on_first_save(panel, tmp_path):
    panel.set_project(None)
    FakeWorker.script = [("Hi.", "")]
    _send(panel, "hello")
    saved = tmp_path / "saved" / "project.slip"
    panel.set_project(str(saved), keep_transcript=True)
    assert [m["text"] for m in load_history(saved.parent / CHAT_HISTORY_FILE)] == ["hello", "Hi."]
    assert _bubbles(panel) == ["hello", "Hi."]


def test_written_script_is_reported_and_recorded(panel, tmp_path):
    FakeWorker.script = [{
        "reply": "Added a warm glow layer.", "yaml": AFTER, "actions": [],
        "scripts": [{"file": "warm_glow.py", "code": "class WarmGlowLayer(CustomLayer): ..."}],
    }]
    _send(panel, "make it glow")
    assert "warm_glow.py" in panel.document["scripts"]
    assert "Wrote layers/warm_glow.py." in _bubbles(panel)[-1]
    assert _history(tmp_path)[-1]["scripts"] == ["layers/warm_glow.py"]


def test_invalid_script_gets_a_repair_attempt(panel):
    bad = {"reply": "Try.", "yaml": "", "actions": [], "scripts": [{"file": "x.py", "code": "pass"}]}
    FakeWorker.script = [bad, bad]
    _send(panel, "make it glow")
    repair_prompt = FakeWorker.requests[1][-1]["parts"][0]["text"]
    assert "Script x.py: must define exactly one CustomLayer subclass" in repair_prompt
    assert "failed validation" in _bubbles(panel)[-1]


def test_script_in_unsaved_project_asks_to_save_first(panel):
    panel.set_project(None)
    FakeWorker.script = [{"reply": "Added.", "yaml": "", "actions": [],
                          "scripts": [{"file": "a.py", "code": "class A(CustomLayer): ..."}]}]
    _send(panel, "make it glow")
    assert panel.document["scripts"] == {}
    assert "Save the project" in _bubbles(panel)[-1]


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
    diff = _history(tmp_path)[-1]["change"]["diff"]
    assert "+     contrast: 1.4" in diff and "+     angle: 1.04" in diff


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


def test_history_keeps_diffs_of_the_newest_changes_only(tmp_path):
    path = tmp_path / CHAT_HISTORY_FILE
    messages = [{"role": "assistant", "text": f"edit {i}", "change": {"applied": True, "diff": "x\n"}}
                for i in range(3)]
    save_history(path, messages, max_changes=2)
    assert ["change" in m for m in load_history(path)] == [False, True, True]
    assert [m["text"] for m in load_history(path)] == ["edit 0", "edit 1", "edit 2"]


def test_change_diff_restores_both_documents():
    assert change_sides(change_diff(BEFORE, AFTER)) == (BEFORE, AFTER)


def test_scaled_png_applies_rescale_then_cap(qapp):
    image = QImage(2000, 1000, QImage.Format.Format_ARGB32)
    image.fill(0)

    def size(data):
        decoded = QImage.fromData(data)
        return decoded.width(), decoded.height()

    assert size(scaled_png(image, 4096, 50)) == (1000, 500)
    assert size(scaled_png(image, 600, 50)) == (600, 300)
    assert scaled_png(image, 0, 50) is None


def test_panel_starts_in_setup_mode_without_key(qapp, monkeypatch):
    monkeypatch.setattr("slip.chat.panel.load_api_key", lambda: None)
    chat = ChatPanel()
    assert not chat._setup_view.isHidden()
    assert chat._chat_view.isHidden()
    from PySide6.QtWidgets import QLabel
    from slip.chat.panel import API_KEY_PAGE

    steps = chat.findChild(QLabel, "api_key_steps")
    assert API_KEY_PAGE in steps.text() and steps.openExternalLinks()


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


def test_api_key_never_reaches_the_history_file_or_the_prompt(panel, tmp_path):
    secret = "AIzaSECRET-test-key-0123"
    panel._key = secret
    FakeWorker.script = [("Contrast raised to 1.4.", AFTER)]
    _send(panel, "increase contrast")
    assert secret not in (tmp_path / CHAT_HISTORY_FILE).read_text(encoding="utf-8")
    assert secret not in repr(FakeWorker.requests)  # the key goes to the client, not into the contents

    from slip.core.preferences import PREFERENCES
    assert not [pref.key for pref in PREFERENCES if "api" in pref.key.lower()]  # the key lives in keyring only
