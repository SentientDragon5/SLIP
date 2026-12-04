"""Chat history stored beside the project: <project folder>/chat_hist.yaml.

The file holds the transcript and, for each applied edit, a diff of the project
YAML that can be reverted and reapplied after the project is reopened. The diff
is difflib's ndiff form: every line of both documents marked "  ", "- " or
"+ ", so difflib.restore() rebuilds either side exactly.

Only the newest `max_changes` edits keep their diff; older messages keep their
text, so the file stays small for long conversations.
"""

import difflib
from pathlib import Path

import yaml

from slip.core.project_folder import CHAT_HISTORY_FILE


def history_path(project_path: str | None) -> Path | None:
    """chat_hist.yaml in the folder holding the project file; None while unsaved."""
    return Path(project_path).parent / CHAT_HISTORY_FILE if project_path else None


def change_diff(yaml_before: str, yaml_after: str) -> str:
    """Full line diff from which both documents can be restored."""
    lines = difflib.ndiff(yaml_before.strip().splitlines(), yaml_after.strip().splitlines())
    return "\n".join(line for line in lines if not line.startswith("? ")) + "\n"  # drop intraline hints


def change_sides(diff: str) -> tuple[str, str]:
    """(yaml_before, yaml_after) rebuilt from a change_diff()."""
    lines = diff.splitlines()
    before = "\n".join(difflib.restore(lines, 1)) + "\n"
    after = "\n".join(difflib.restore(lines, 2)) + "\n"
    return before, after


class _LiteralBlockDumper(yaml.SafeDumper):
    """Dump multi-line strings (diffs, replies) as readable `|` blocks."""


_LiteralBlockDumper.add_representer(
    str,
    lambda dumper, text: dumper.represent_scalar(
        "tag:yaml.org,2002:str", text, style="|" if "\n" in text else None
    ),
)


def load_history(path: Path) -> list[dict]:
    """The saved messages, oldest first ([] when the file does not exist)."""
    if not path.is_file():
        return []
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    messages = data.get("messages", []) if isinstance(data, dict) else None
    if not isinstance(messages, list) or not all(isinstance(m, dict) for m in messages):
        raise ValueError(f"{path} is not a SLIP chat history (expected a 'messages' list).")
    return messages


def save_history(path: Path, messages: list[dict], max_changes: int):
    """Write the transcript, dropping the diffs of all but the newest `max_changes` edits."""
    changed = [message for message in messages if "change" in message]
    for message in changed[:-max_changes] if max_changes > 0 else changed:
        del message["change"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        yaml.dump({"messages": messages}, Dumper=_LiteralBlockDumper, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
