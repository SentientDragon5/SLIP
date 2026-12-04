"""Gemini request worker: one streamed, structured-output request per turn.

The model must answer with JSON matching RESPONSE_SCHEMA: a short prose reply and
either the complete new project YAML or an empty string. The schema is enforced
by the API, so the reply never needs to be scraped out of free text.

The response is streamed so the panel can show progress: thought summaries (only
thinking models send them; Flash-Lite does not) and the first answer text.
"""

import json
from dataclasses import dataclass, field

from PySide6.QtCore import QThread, Signal

from slip.core import preferences
from slip.core.preferences import Pref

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

preferences.register(
    Pref("model", "choice", DEFAULT_MODEL, "Gemini model used for chat requests.",
         choices=MODEL_OPTIONS, category="chat"),
    Pref("max_image_size", "int", 1024, "Longest side of the preview sent to the model. 0 sends no image.",
         min=0, max=4096, step=64, suffix=" px", category="chat", label="Max Image"),
    Pref("rescale_percent", "int", 50, "Scale applied to the preview before the max-size cap.",
         min=10, max=100, step=1, suffix="%", category="chat", label="Image Scale"),
    Pref("max_changes", "int", 16, "Edits whose diff chat_hist.yaml keeps so they can be reverted after "
         "reopening. Older messages keep their text.", min=1, max=256, step=1, category="chat"),
)

SYSTEM_INSTRUCTION = """You are the assistant built into SLIP (Scriptable Layered Image Processor).
The user edits an image project described by SLIP project YAML. Every request
includes the complete current YAML and, when available, a preview of the
current output image.

Answer with JSON containing:
- "reply": one to three short plain-text sentences. Say what you changed and the
  exact new values, or answer the question. No markdown, no YAML, no emojis.
- "yaml": the COMPLETE new project YAML when the request needs a change, or an
  empty string when nothing should change (questions, clarifications).
- "actions": layer actions for SLIP to run after applying "yaml", in order, as
  {"layer": <layer name>, "action": <action name>}; [] when none are needed.
- "scripts": custom layer scripts to save, as {"file": <snake_case_name.py>,
  "code": <complete Python source>}; [] when none are needed.

Actions: some layer types list actions that compute values from the image, such
as measuring a horizon's tilt or framing a crop. When a request needs a value an
action computes, never guess it: add the layer in "yaml" (or use an existing one)
and request the action. SLIP runs it and reports the result to the user.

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

Custom layers: when no built-in layer type can do what the request needs, write
one. Prefer an existing custom layer script when one fits. A script is saved in
the project's layers/ folder and used in YAML by its type, its script path and
its properties, for example:
  - name: Warm Glow
    type: warm_glow
    script: layers/warm_glow.py
    strength: 0.4
The user reviews new code before it runs, so say in "reply" that the layer runs
once they trust it. A script defines exactly one class:

    import numpy as np
    from slip.layers.custom_layer import CustomLayer
    from slip.layers.image_math import bgra_view, blend_opacity
    from slip.layers.properties import Prop

    class WarmGlowLayer(CustomLayer):
        \"\"\"One sentence saying what the layer does.\"\"\"

        LAYER_TYPE = "Warm Glow"   # YAML type: lower case, spaces as underscores
        PROPERTIES = (
            Prop("strength", "float", 0.5, "How strongly highlights are warmed.", min=0.0, max=1.0),
        )

        def apply(self, img):
            pixels = bgra_view(img)  # HxWx4 uint8 view, channel order B, G, R, A; edit in place
            ...
            return img

Script rules: edit the image in place with vectorized NumPy and return it; honor
self.opacity (blend_opacity(original, result, self.opacity) mixes float arrays);
Prop kinds are float, int, bool, color, choice (with choices=(...)) and text;
import only numpy, math and slip modules; no file, network or process access.
"""

RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "reply": {"type": "string"},
        "yaml": {"type": "string"},
        "actions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"layer": {"type": "string"}, "action": {"type": "string"}},
                "required": ["layer", "action"],
            },
        },
        "scripts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"file": {"type": "string"}, "code": {"type": "string"}},
                "required": ["file", "code"],
            },
        },
    },
    "required": ["reply", "yaml", "actions", "scripts"],
}


@dataclass(frozen=True)
class TokenUsage:
    """Token counts the API reports for one request, plus the model's limits."""
    prompt: int = 0    # everything sent: instructions, history, YAML, image
    cached: int = 0    # part of `prompt` served from the API's cache
    thoughts: int = 0  # thinking tokens (billed as output)
    output: int = 0    # answer tokens
    total: int = 0
    input_limit: int | None = None   # context window
    output_limit: int | None = None


@dataclass
class ChatReply:
    text: str
    yaml: str  # "" when the model proposes no document change
    raw: str   # exact model JSON, kept so the conversation history is faithful
    actions: list[tuple[str, str]] = field(default_factory=list)  # (layer name, action name)
    scripts: list[tuple[str, str]] = field(default_factory=list)  # (file name, Python source)
    usage: TokenUsage = field(default_factory=TokenUsage)


def parse_reply(raw: str) -> ChatReply:
    """Parse the model's JSON answer; raises ValueError when it breaks the schema."""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise ValueError(f"The model did not return valid JSON: {e}") from e
    if not isinstance(data, dict):
        raise ValueError("The model's JSON answer is not an object.")
    text, yaml_text, actions = data.get("reply"), data.get("yaml", ""), data.get("actions", [])
    if not isinstance(text, str) or not isinstance(yaml_text, str):
        raise ValueError("The model's JSON answer is missing 'reply' or 'yaml' strings.")
    if not isinstance(actions, list) or not all(
        isinstance(step, dict) and isinstance(step.get("layer"), str) and isinstance(step.get("action"), str)
        for step in actions
    ):
        raise ValueError("The model's 'actions' must be a list of {layer, action} strings.")
    steps = [(step["layer"], step["action"]) for step in actions]
    scripts = data.get("scripts", [])
    if not isinstance(scripts, list) or not all(
        isinstance(script, dict) and isinstance(script.get("file"), str) and isinstance(script.get("code"), str)
        for script in scripts
    ):
        raise ValueError("The model's 'scripts' must be a list of {file, code} strings.")
    files = [(script["file"], script["code"]) for script in scripts]
    return ChatReply(text.strip(), yaml_text.strip(), raw, steps, files)


def token_usage(metadata, limits: tuple[int | None, int | None]) -> TokenUsage:
    """TokenUsage from the SDK's usage_metadata (fields may be None)."""
    def count(name: str) -> int:
        return getattr(metadata, name, None) or 0

    return TokenUsage(
        prompt=count("prompt_token_count"),
        cached=count("cached_content_token_count"),
        thoughts=count("thoughts_token_count"),
        output=count("candidates_token_count"),
        total=count("total_token_count"),
        input_limit=limits[0],
        output_limit=limits[1],
    )


# Model token limits never change during a session: fetched once per model.
_MODEL_LIMITS: dict[str, tuple[int | None, int | None]] = {}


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
    """Stream one generate_content request off the GUI thread."""

    thoughtReceived = Signal(str)  # a thought summary chunk (markdown)
    answerStarted = Signal()       # first answer text arrived: thinking is over
    replyReady = Signal(object)    # ChatReply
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
            if self._model not in _MODEL_LIMITS:
                info = client.models.get(model=self._model)
                _MODEL_LIMITS[self._model] = (info.input_token_limit, info.output_token_limit)

            answer_parts: list[str] = []
            usage_metadata = None
            for chunk in client.models.generate_content_stream(
                model=self._model,
                contents=self._contents,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    response_mime_type="application/json",
                    response_json_schema=RESPONSE_SCHEMA,
                    thinking_config=types.ThinkingConfig(include_thoughts=True),
                ),
            ):
                usage_metadata = chunk.usage_metadata or usage_metadata
                content = chunk.candidates[0].content if chunk.candidates else None
                for part in (content.parts or []) if content else []:
                    if not part.text:
                        continue
                    if part.thought:
                        self.thoughtReceived.emit(part.text)
                    else:
                        if not answer_parts:
                            self.answerStarted.emit()
                        answer_parts.append(part.text)

            reply = parse_reply("".join(answer_parts))
            reply.usage = token_usage(usage_metadata, _MODEL_LIMITS[self._model])
        except ValueError as e:
            self.requestFailed.emit(str(e))
            return
        except Exception as e:
            self.requestFailed.emit(describe_api_error(e, self._model))
            return
        self.replyReady.emit(reply)
