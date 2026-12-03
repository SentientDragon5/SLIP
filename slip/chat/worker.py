"""Gemini request worker: one structured-output generate_content call per turn.

The model must answer with JSON matching RESPONSE_SCHEMA: a short prose reply and
either the complete new project YAML or an empty string. The schema is enforced
by the API, so the reply never needs to be scraped out of free text.
"""

import json
from dataclasses import dataclass

from PySide6.QtCore import QThread, Signal

# Gemini models that accept this API key (checked with client.models.list()).
# Flash-Lite is the default: low latency and reliable for whole-document YAML
# edits, which SLIP validates before applying anyway.
DEFAULT_MODEL = "gemini-3.5-flash-lite"
MODEL_OPTIONS = (
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-3.7-flash",
    "gemini-3.8-flash",
)
REQUEST_TIMEOUT_MS = 90_000

SYSTEM_INSTRUCTION = """You are the assistant built into SLIP (Scriptable Layered Image Processor).
The user edits an image project described by SLIP project YAML. Every request
includes the complete current YAML and, when available, a preview of the
current output image.

Answer with JSON containing:
- "reply": one to three short plain-text sentences. Say what you changed and the
  exact new values, or answer the question. No markdown, no YAML, no emojis.
- "yaml": the COMPLETE new project YAML when the request needs a change, or an
  empty string when nothing should change (questions, clarifications).

YAML rules:
- Start from the current YAML and change only what the request needs. Keep every
  other key, value, name, order, and the 2-space indentation exactly as given.
- The YAML omits properties that equal their defaults. Use only the layer types
  and property names from the provided layer type list, whose defaults tell you
  each property's scale. To add a layer, write its name, type, and only the
  properties that differ from the defaults.
- Never invent layer types or properties. If the request cannot be done with
  them, explain that in "reply" and return an empty "yaml".
- If the request is ambiguous, ask a short clarifying question with an empty "yaml".
"""

RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "reply": {"type": "string"},
        "yaml": {"type": "string"},
    },
    "required": ["reply", "yaml"],
}


@dataclass
class ChatReply:
    text: str
    yaml: str  # "" when the model proposes no document change
    raw: str   # exact model JSON, kept so the conversation history is faithful


def parse_reply(raw: str) -> ChatReply:
    """Parse the model's JSON answer; raises ValueError when it breaks the schema."""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise ValueError(f"The model did not return valid JSON: {e}") from e
    if not isinstance(data, dict):
        raise ValueError("The model's JSON answer is not an object.")
    text, yaml_text = data.get("reply"), data.get("yaml", "")
    if not isinstance(text, str) or not isinstance(yaml_text, str):
        raise ValueError("The model's JSON answer is missing 'reply' or 'yaml' strings.")
    return ChatReply(text.strip(), yaml_text.strip(), raw)


def user_turn(text: str, image_png: bytes | None = None) -> dict:
    """A user Content dict (the SDK accepts plain dicts, so google is imported lazily)."""
    parts: list[dict] = [{"text": text}]
    if image_png:
        parts.append({"inline_data": {"mime_type": "image/png", "data": image_png}})
    return {"role": "user", "parts": parts}


def model_turn(raw: str) -> dict:
    return {"role": "model", "parts": [{"text": raw}]}


def describe_api_error(error: Exception, model: str) -> str:
    """Turn SDK/network failures into one actionable line."""
    code = getattr(error, "code", None)
    if code == 503:
        return f"{model} is overloaded right now (503). Retry, or pick another model in chat settings."
    if code == 429:
        return f"Rate limit or quota reached for {model} (429). Wait a moment or pick another model."
    if code == 404:
        return f"{model} is not available for this API key (404). Pick another model in chat settings."
    if code in (400, 401, 403) and "key" in str(error).lower():
        return "The API key was rejected. Replace it in chat settings."
    if "timed out" in str(error).lower():
        return f"{model} did not answer within {REQUEST_TIMEOUT_MS // 1000}s. Retry or pick another model."
    first_line = str(error).splitlines()[0] if str(error) else ""
    return f"{type(error).__name__}: {first_line}"


class ChatWorker(QThread):
    """Run one generate_content request off the GUI thread."""

    replyReady = Signal(object)  # ChatReply
    requestFailed = Signal(str)

    def __init__(self, api_key: str, model: str, contents: list[dict], parent=None):
        super().__init__(parent)
        self._api_key = api_key
        self._model = model
        self._contents = contents

    def run(self):
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(
                api_key=self._api_key,
                http_options=types.HttpOptions(timeout=REQUEST_TIMEOUT_MS),
            )
            response = client.models.generate_content(
                model=self._model,
                contents=self._contents,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    response_mime_type="application/json",
                    response_json_schema=RESPONSE_SCHEMA,
                ),
            )
            reply = parse_reply(response.text or "")
        except ValueError as e:
            self.requestFailed.emit(str(e))
            return
        except Exception as e:
            self.requestFailed.emit(describe_api_error(e, self._model))
            return
        self.replyReady.emit(reply)
