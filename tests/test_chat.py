"""Tests for the isolated Gemini chat package: schema parsing, validation, revert."""

import json

import pytest
from PySide6.QtCore import QObject, QSettings, Signal
from PySide6.QtGui import QImage

from slip.chat import api_key
from slip.chat.panel import (
    ChatContext, ChatPanel, ChatSettings, create_change_record, scaled_png, yaml_diff_html,
)
from slip.chat.worker import DEFAULT_MODEL, describe_api_error, parse_reply

BEFORE = "Textures:\n  - name: Main\n    contrast: 1.0\n"
AFTER = "Textures:\n  - name: Main\n    contrast: 1.4\n"


def _raw(reply: str, yaml_text: str = "") -> str:
    return json.dumps({"reply": reply, "yaml": yaml_text})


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

    replyReady = Signal(object)
    requestFailed = Signal(str)
    finished = Signal()
    script: list = []
    requests: list = []

    def __init__(self, api_key, model, contents, parent=None):
        super().__init__(parent)
        FakeWorker.requests.append(contents)

    def start(self):
        outcome = FakeWorker.script.pop(0)
        if isinstance(outcome, str):
            self.requestFailed.emit(outcome)
        else:
            self.replyReady.emit(parse_reply(_raw(*outcome)))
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
    document = {"yaml": BEFORE, "validation_results": [], "applied": []}

    def apply_yaml(text):
        document["applied"].append(text)
        document["yaml"] = text
        return True

    chat = ChatPanel()
    chat.bind_document(
        lambda: ChatContext("Main", document["yaml"], None, str(project)),
        lambda text: document["validation_results"].pop(0) if document["validation_results"] else [],
        apply_yaml,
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


@pytest.mark.parametrize("raw", ["not json", "[]", json.dumps({"yaml": ""})])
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
