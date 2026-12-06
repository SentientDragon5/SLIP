"""
Preferences: every setting is declared once as a `Pref` (a `Prop` plus where it
lives), so the Preferences window, validation and saving all come from one list,
the same way `PROPERTIES` drives the inspector.

Two scopes, two YAML files, and only values that differ from the default are saved:

* editor  (this installation): `<user data>/SLIP/preferences.yaml`
* project (one document):      the `preferences:` block of the project YAML,
  stored on the LayerTree so it saves, loads and undoes with the document.

Both files group keys by category:

    chat:
      model: gemini-3.5-flash
    textures:
      bit_depth: 16
"""

from dataclasses import dataclass
from pathlib import Path

import yaml
from PySide6.QtCore import QObject, QSettings, QStandardPaths, Signal

from slip.core.texture_format import BIT_DEPTH_OPTIONS, CHANNELS_OPTIONS, COLOR_SPACE_OPTIONS
from slip.layers.properties import Prop

EDITOR = "editor"
PROJECT = "project"

CATEGORY_LABELS = {
    "renderer": "Renderer",
    "chat": "Chat",
    "files": "Files",
    "textures": "Textures",
}


@dataclass(frozen=True)
class Pref(Prop):
    """One preference: a Prop (kind, default, range, description) plus where it lives."""

    category: str = ""
    scope: str = EDITOR
    shown: bool = True  # False: kept in the file but not edited in the Preferences window

    @property
    def key(self) -> str:
        return f"{self.category}.{self.name}"


PREFERENCES: list[Pref] = [
    Pref("use_gpu", "bool", True, "Composite on the GPU (OpenGL 3.3). A layer the GPU cannot draw falls back to the CPU for that frame.",
         category="renderer", label="GPU Renderer", check_text="Use the GPU shader renderer"),
    Pref("recent", "list", [], "Recently opened projects, newest first.", category="files", shown=False),
    Pref("new_project_agents_md", "bool", False, "When a project folder is created, write agents.md and the layer reference (docs/layers/) into it, for people and AI agents.",
         category="files", label="agents.md", check_text="Write agents.md and docs/layers/ in new projects"),
    Pref("new_project_git", "bool", False, "When a project folder is created, make it a git repository (needs git on PATH).",
         category="files", label="Git", check_text="Run git init in new projects"),
    Pref("channels", "choice", "RGBA", "Channels of new output textures (and of outputs that do not override it).",
         choices=CHANNELS_OPTIONS, category="textures", scope=PROJECT, label="Default Channels"),
    Pref("bit_depth", "choice", 8, "Bit depth of new output textures (and of outputs that do not override it).",
         choices=BIT_DEPTH_OPTIONS, category="textures", scope=PROJECT, label="Default Bit Depth"),
    Pref("color_space", "choice", "sRGB", "Color space of new output textures (and of outputs that do not override it).",
         choices=COLOR_SPACE_OPTIONS, category="textures", scope=PROJECT, label="Default Color Space"),
]
PREFERENCES_BY_KEY: dict[str, Pref] = {pref.key: pref for pref in PREFERENCES}


def register(*prefs: Pref):
    """Add the preferences of an optional module (e.g. chat), keeping core free of it."""
    for pref in prefs:
        if pref.key in PREFERENCES_BY_KEY:
            raise ValueError(f"Preference {pref.key} is declared twice")
        PREFERENCES.append(pref)
        PREFERENCES_BY_KEY[pref.key] = pref

# Keys that used to live in QSettings, moved once into preferences.yaml.
_QSETTINGS_KEYS = {
    "renderer/use_gpu": "renderer.use_gpu",
    "chat/model": "chat.model",
    "chat/max_image_size": "chat.max_image_size",
    "chat/rescale_percent": "chat.rescale_percent",
    "chat/max_changes": "chat.max_changes",
    "recent_files": "files.recent",
}


def prefs_in(scope: str, category: str | None = None) -> list[Pref]:
    return [p for p in PREFERENCES if p.scope == scope and (category is None or p.category == category)]


def validated(key: str, value):
    """Return `value` for preference `key`, raising ValueError when it is not acceptable."""
    pref = PREFERENCES_BY_KEY.get(key)
    if pref is None:
        raise ValueError(f"Unknown preference {key!r}")
    if pref.kind == "int" and isinstance(value, float) and value.is_integer():
        value = int(value)
    problem = pref.validate(value)
    if problem:
        raise ValueError(f"Preference {key} {problem}")
    return value


def to_nested(values: dict) -> dict:
    """{'chat.model': x} -> {'chat': {'model': x}}, in declaration order."""
    nested: dict = {}
    for pref in PREFERENCES:
        if pref.key in values:
            nested.setdefault(pref.category, {})[pref.name] = values[pref.key]
    return nested


def from_nested(data, scope: str) -> tuple[dict, list[str]]:
    """Parse a {category: {name: value}} block for `scope`; returns (values, problems)."""
    values, problems = {}, []
    if data is None:
        return values, problems
    if not isinstance(data, dict):
        return values, [f"preferences must be a mapping of categories, got {data!r}"]
    for category, entries in data.items():
        if not isinstance(entries, dict):
            problems.append(f"preferences.{category} must be a mapping, got {entries!r}")
            continue
        for name, value in entries.items():
            key = f"{category}.{name}"
            pref = PREFERENCES_BY_KEY.get(key)
            if pref is None or pref.scope != scope:
                problems.append(f"unknown {scope} preference {key!r}")
                continue
            try:
                values[key] = validated(key, value)
            except ValueError as e:
                problems.append(str(e))
    return values, problems


def default_editor_path() -> Path:
    data_root = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)
    return Path(data_root) / "SLIP" / "preferences.yaml"


class EditorPreferences(QObject):
    """Editor (per-installation) preferences, backed by preferences.yaml."""

    changed = Signal(str)  # preference key

    def __init__(self, path: Path):
        super().__init__()
        self.path = Path(path)
        self._values: dict = {}  # overridden preferences: edited by the user, or away from their default
        self._unregistered: dict = {}  # keys of modules not loaded yet: kept as written
        if self.path.exists():
            data = yaml.safe_load(self.path.read_text(encoding="utf-8")) or {}
            if not isinstance(data, dict):
                raise ValueError(f"{self.path} must be a mapping of categories")
            for category, entries in data.items():
                for name, value in (entries or {}).items() if isinstance(entries, dict) else ():
                    key = f"{category}.{name}"
                    if key in PREFERENCES_BY_KEY:
                        self._load_value(key, value)
                    else:
                        self._unregistered[key] = value
        else:
            self._migrate_from_qsettings()

    def _load_value(self, key: str, value):
        try:
            self._values[key] = validated(key, value)
        except ValueError as e:
            print(f"[SLIP] {self.path}: {e} (default used)")

    def get(self, key: str):
        pref = PREFERENCES_BY_KEY[key]
        if pref.scope != EDITOR:
            raise KeyError(f"{key} is a project preference; read it from the LayerTree")
        if key in self._unregistered:  # registered after this file was read
            self._load_value(key, self._unregistered.pop(key))
        return self._values.get(key, pref.default)

    def set(self, key: str, value):
        """Set a preference. An overridden one stays overridden even at its default value
        (only reset ends that); setting the default on one that is not changes nothing."""
        value = validated(key, value)
        if key in self._values:
            if self._values[key] == value:
                return
        elif value == PREFERENCES_BY_KEY[key].default:
            return
        self._values[key] = value
        self._save()
        self.changed.emit(key)

    def is_overridden(self, key: str) -> bool:
        return key in self._values

    def mark_override(self, key: str):
        """The user edited `key`: it is saved, whatever its value, until reset."""
        if key not in self._values:
            self._values[key] = self.get(key)
            self._save()
            self.changed.emit(key)

    def clear_override(self, key: str):
        if key in self._values:
            del self._values[key]
            self._save()
            self.changed.emit(key)

    def reset(self, key: str):
        self.clear_override(key)

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        nested = to_nested(self._values)
        for key, value in self._unregistered.items():
            category, name = key.split(".", 1)
            nested.setdefault(category, {})[name] = value
        text = yaml.safe_dump(nested, sort_keys=False) if nested else ""
        self.path.write_text(text, encoding="utf-8")

    def _migrate_from_qsettings(self):
        """First run with preferences.yaml: take over the values that lived in QSettings."""
        stored = QSettings()
        for old_key, key in _QSETTINGS_KEYS.items():
            if key not in PREFERENCES_BY_KEY or not stored.contains(old_key):
                continue  # e.g. chat keys while the chat module is not loaded
            raw = stored.value(old_key)
            pref = PREFERENCES_BY_KEY[key]
            try:
                if pref.kind == "bool":
                    raw = str(raw).lower() != "false"
                elif pref.kind == "int":
                    raw = int(raw)
                elif pref.kind == "list":
                    raw = [str(p) for p in (raw if isinstance(raw, list) else [raw] if raw else [])]
                value = validated(key, raw)
            except (TypeError, ValueError):
                continue  # e.g. a retired chat model: keep the default
            if value != pref.default:
                self._values[key] = value
            stored.remove(old_key)
        if self._values:
            self._save()


_editor: EditorPreferences | None = None


def editor() -> EditorPreferences:
    """The app-wide editor preferences (created on first use)."""
    global _editor
    if _editor is None:
        _editor = EditorPreferences(default_editor_path())
    return _editor


def use_editor_file(path: Path) -> EditorPreferences:
    """Point the app-wide editor preferences at another file (tests)."""
    global _editor
    _editor = EditorPreferences(path)
    return _editor
