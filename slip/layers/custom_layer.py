"""
SLIP Custom Layers: layers written as Python scripts or GLSL shaders, by the user
or the chat assistant. Templates for both are in slip/templates/.

A Python script defines exactly one subclass of `CustomLayer` with a `process(rgba)`
method (see the example in slip/chat/worker.py). `rgba` is the image below as a
float32 array of shape (height, width, 4) in [0, 1] with straight alpha, top
row first; process returns an array of the same shape. The engine mixes the
result with the image below by the layer's opacity. YAML uses the layer by
type, script reference and properties:

    - name: Warm Glow
      type: warm_glow
      script: layers/warm_glow.py
      strength: 0.4

A script reference is either a path relative to the project folder (the folder
holding the .slip file; scripts live in its layers/ subfolder) or
`library:<file>.py` for the shared library every project can use.

A GLSL shader (`.frag`) is one file: `// @layer <Type>` names the layer, one
`// @prop <name> <float|int|bool|color> <default> [min=..] [max=..] [step=..] "description"`
line per property, each bound to `uniform <type> u_<name>;` (and `u_opacity` is
the layer's opacity), and `vec4 process(vec4 color, vec2 uv)` returns the new
premultiplied color, like a built-in adjustment layer. It runs on the GPU as a
filter node.

Python scripts run with the user's permissions, so one only runs after the user
trusts it. Trust is remembered by the SHA-256 of the file, so any edit asks
again. A shader cannot read files or run programs, so it needs no trust; it is
compiled when loaded. Until a script is trusted, and when it is missing, broken
or does not compile, the layer loads as a placeholder that keeps its settings,
passes the image through unchanged, and says in the inspector what is needed.
"""

import ast
import hashlib
import importlib.util
import re
import shlex
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PySide6.QtCore import QSettings, QStandardPaths
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from slip.layers.base_layer import BINDINGS_KEY, COMMON_PROPERTIES, BaseLayer
from slip.layers.properties import Prop

LIBRARY_PREFIX = "library:"
PROJECT_SCRIPTS_DIR = "layers"
TRUST_SETTINGS_KEY = "custom_layers/trusted_sha256"
SCRIPT_FILE_NAME = re.compile(r"^[a-z][a-z0-9_]*\.py$")
SCRIPT_SUFFIXES = (".py", ".frag")
TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "templates"  # custom_layer.py, custom_layer.frag
NOT_TRUSTED = "not trusted"
SHADER_PROP_KINDS = ("float", "int", "bool", "color")
_SHADER_ANNOTATION = re.compile(r"^\s*//\s*@(layer|prop)\b(.*)$")

SCRIPT_FIELD = Prop(
    "script", "text", "",
    "Python (.py) or GLSL (.frag) file defining this layer: a path relative to the project "
    "folder (layers/<file>) or library:<file> for the shared layer library.",
)
CODE_ICON_SVG = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" '
    'stroke-linejoin="round"><polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></svg>'
)
_COMMON_KEYS = frozenset(spec.name for spec in COMMON_PROPERTIES)

# The folder holding the open project file; relative script paths resolve against it.
_project_dir: Path | None = None
# (resolved path, sha256) -> layer class, so an unchanged script loads once.
_class_cache: dict[tuple[str, str], type] = {}


def set_project_dir(project_dir: str | Path | None):
    global _project_dir
    _project_dir = Path(project_dir).resolve() if project_dir else None


def project_dir() -> Path | None:
    return _project_dir


def library_dir() -> Path:
    """The shared custom layer library, usable from every project."""
    data_root = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)
    return Path(data_root) / "SLIP" / "layers"


def yaml_type(layer_type: str) -> str:
    return layer_type.lower().replace(" ", "_")


def resolve_script(ref: str) -> Path:
    """The file a script reference names; raises ValueError when it cannot be found."""
    if ref.startswith(LIBRARY_PREFIX):
        path = library_dir() / ref[len(LIBRARY_PREFIX):]
    elif Path(ref).is_absolute():
        path = Path(ref)
    elif _project_dir is None:
        raise ValueError(f"'{ref}' is relative to the project folder; save the project first.")
    else:
        path = _project_dir / ref
    if path.suffix not in SCRIPT_SUFFIXES or not path.is_file():
        raise ValueError(f"Script not found: {path}")
    return path.resolve()


def is_project_script(ref: str) -> bool:
    return not ref.startswith(LIBRARY_PREFIX) and not Path(ref).is_absolute()


# ---------------------------------------------------------------------------
# Trust
# ---------------------------------------------------------------------------

def _trust_settings() -> QSettings:
    return QSettings()


def file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def trusted_digests() -> set[str]:
    return set(_trust_settings().value(TRUST_SETTINGS_KEY, [], type=list))


def trust_script(path: Path):
    """Allow this exact file content to run (any later edit needs trust again)."""
    settings = _trust_settings()
    settings.setValue(TRUST_SETTINGS_KEY, sorted(trusted_digests() | {file_digest(path)}))
    settings.sync()


# ---------------------------------------------------------------------------
# Static inspection (never runs the code)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ScriptInfo:
    class_name: str
    layer_type: str
    summary: str
    properties_source: str


def _base_names(node: ast.ClassDef) -> set[str]:
    return {base.id if isinstance(base, ast.Name) else getattr(base, "attr", "") for base in node.bases}


def inspect_script(code: str) -> ScriptInfo:
    """Check a script's shape without running it; raises ValueError naming the problem."""
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        raise ValueError(f"syntax error on line {e.lineno}: {e.msg}") from e
    classes = [node for node in tree.body if isinstance(node, ast.ClassDef) and "CustomLayer" in _base_names(node)]
    if len(classes) != 1:
        raise ValueError(f"must define exactly one CustomLayer subclass, found {len(classes)}")
    layer_class = classes[0]
    layer_type, properties_source = "", ""
    for statement in layer_class.body:
        if isinstance(statement, ast.Assign) and len(statement.targets) == 1:
            target = getattr(statement.targets[0], "id", "")
            if target == "LAYER_TYPE" and isinstance(statement.value, ast.Constant):
                layer_type = str(statement.value.value).strip()
            elif target == "PROPERTIES":
                properties_source = ast.get_source_segment(code, statement) or ""
    if not layer_type:
        raise ValueError(f"{layer_class.name} needs a LAYER_TYPE string")
    if not any(isinstance(node, ast.FunctionDef) and node.name == "process" for node in layer_class.body):
        raise ValueError(f"{layer_class.name} needs a process(self, rgba) method")
    docstring = (ast.get_docstring(layer_class) or "").strip()
    return ScriptInfo(layer_class.name, layer_type, docstring.split("\n")[0], properties_source)


@dataclass(frozen=True)
class ShaderInfo:
    layer_type: str
    summary: str
    properties: tuple[Prop, ...]


def inspect_shader(code: str) -> ShaderInfo:
    """Read a GLSL layer's `@layer` and `@prop` lines; raises ValueError naming the problem."""
    layer_type, properties = "", []
    for line_number, line in enumerate(code.splitlines(), start=1):
        match = _SHADER_ANNOTATION.match(line)
        if match is None:
            continue
        if match.group(1) == "layer":
            layer_type = match.group(2).strip()
            continue
        try:
            properties.append(_shader_prop(match.group(2)))
        except ValueError as e:
            raise ValueError(f"line {line_number}: {e}") from e
    if not layer_type:
        raise ValueError("needs a '// @layer <Layer Type>' line")
    if "vec4 process(" not in code:
        raise ValueError("needs a 'vec4 process(vec4 color, vec2 uv)' function")
    summary = next((line.strip().lstrip("/").strip() for line in code.splitlines()
                    if line.strip().startswith("//") and not _SHADER_ANNOTATION.match(line)), "")
    return ShaderInfo(layer_type, summary, tuple(properties))


def _shader_prop(text: str) -> Prop:
    """`amount float 0.5 min=0 max=1 "How strong."` as a Prop."""
    tokens = shlex.split(text)
    if len(tokens) < 3:
        raise ValueError(f"@prop needs a name, a kind and a default, got {text.strip()!r}")
    name, kind, default_text = tokens[:3]
    if not re.fullmatch(r"[a-z][a-z0-9_]*", name):
        raise ValueError(f"@prop name must be snake_case, got {name!r}")
    if kind not in SHADER_PROP_KINDS:
        raise ValueError(f"@prop kind must be one of {', '.join(SHADER_PROP_KINDS)}, got {kind!r}")
    if kind == "bool" and default_text not in ("true", "false"):
        raise ValueError(f"a bool default is true or false, got {default_text!r}")
    default = {"float": float, "int": int, "bool": lambda value: value == "true", "color": str}[kind](default_text)
    options, description = {}, ""
    for token in tokens[3:]:
        key, separator, value = token.partition("=")
        if not separator:
            description = token
        elif key in ("min", "max", "step"):
            options[key] = float(value)
        elif key == "label":
            options[key] = value
        else:
            raise ValueError(f"unknown @prop option {key!r} (min, max, step, label)")
    return Prop(name, kind, default, description, **options)


# ---------------------------------------------------------------------------
# Layer classes
# ---------------------------------------------------------------------------

def _initial_value(spec: Prop):
    if spec.kind == "color":
        return QColor(spec.default)
    if isinstance(spec.default, (list, dict)):
        return type(spec.default)(spec.default)
    return spec.default


def _script_buttons(layer, include_trust: bool) -> QWidget:
    """Full-width buttons acting on the layer's script (stacked, so they never force
    the inspector wider); the main window does the work."""
    from slip.ui.inspector_widgets import inspector_button

    widget = QWidget()
    column = QVBoxLayout(widget)
    column.setContentsMargins(0, 2, 0, 2)
    column.setSpacing(4)
    buttons = [("Open in VS Code", "open_custom_layer_in_vscode", "Open the project folder and this script in VS Code.")]
    if include_trust:
        buttons.append(("Trust and Run", "trust_custom_layer", "Run this exact file. Editing it asks again."))
    else:
        buttons.append(("Reload", "reload_custom_layers", "Load the script again after editing it."))
    for label, method_name, tooltip in buttons:
        column.addWidget(inspector_button(
            label, tooltip, lambda _checked=False, name=method_name: getattr(widget.window(), name)(layer)
        ))
    return widget


class CustomLayer(BaseLayer):
    """Base class for layers defined in a Python script (see module docs)."""

    ICON_SVG = CODE_ICON_SVG
    YAML_FIELDS = (SCRIPT_FIELD,)

    def __init__(self, name: str | None = None, script: str = ""):
        super().__init__(name=name or self.LAYER_TYPE)
        self.script = script
        for spec in self.property_specs():
            setattr(self, spec.name, _initial_value(spec))

    def process(self, rgba: np.ndarray) -> np.ndarray:
        """The script's operation: straight-alpha float32 RGBA (height, width, 4) in, same shape out."""
        raise NotImplementedError(f"{type(self).__name__} needs a process(self, rgba) method")

    def process_premultiplied(self, color: np.ndarray) -> np.ndarray:
        """Run process() on premultiplied float RGBA pixels (top row first): unpremultiply,
        process, mix with the input by opacity and premultiply again."""
        alpha = color[..., 3:4]
        straight = color.copy()
        np.divide(color[..., :3], alpha, out=straight[..., :3], where=alpha > 0.0)
        result = self.process(straight.copy())
        if not isinstance(result, np.ndarray) or result.shape != straight.shape:
            got = result.shape if isinstance(result, np.ndarray) else type(result).__name__
            raise ValueError(f"{self.LAYER_TYPE}: process() must return an array of shape {straight.shape}, got {got}")
        result = np.clip(result.astype(np.float32), 0.0, 1.0)
        result[..., :3] *= result[..., 3:4]
        return color + (result - color) * float(self.opacity)

    def to_dict(self) -> dict:
        data = super().to_dict()
        return {"name": data.pop("name"), "type": data.pop("type"), "script": self.script, **data}

    def update_from_dict(self, d: dict) -> bool:
        changed = super().update_from_dict(d)
        if d.get("script", self.script) != self.script:
            self.script = d["script"]
            changed = True
        return changed

    def clone(self) -> "CustomLayer":
        copy = super().clone()
        copy.script = self.script
        return copy

    def create_inspector_widget(self, parent=None):
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        from slip.ui.inspector_widgets import inspector_checkbox_row, inspector_row

        source = QLabel(self.script)
        source.setWordWrap(True)
        layout.addWidget(inspector_row("Script", source, tooltip=SCRIPT_FIELD.description))
        layout.addWidget(inspector_checkbox_row(
            "Library", "Use the shared library copy",
            lambda: self.script.startswith(LIBRARY_PREFIX),
            lambda in_library: widget.window().set_custom_layer_in_library(self, in_library),
            default_val=False,
            tooltip="Library layers can be used from every project. Off uses the copy in this project's layers/ folder.",
        ))
        layout.addWidget(_script_buttons(self, include_trust=False))
        generated = super().create_inspector_widget(widget)
        if generated is not None:
            layout.addWidget(generated)
        return widget


class ShaderLayer(CustomLayer):
    """A layer defined by a GLSL file: a filter node running its SHADER_FILE (see module docs)."""

    SHADER_FILE = ""  # the .frag file, set per shader by _shader_class
    SHADER_DIGEST = ""  # its SHA-256: an edited shader compiles and renders anew

    def process(self, rgba: np.ndarray) -> np.ndarray:
        raise TypeError(f"{self.LAYER_TYPE} is a shader layer; it renders on the GPU")


class ScriptPlaceholderLayer(BaseLayer):
    """Stands in for a custom layer that cannot run yet: its script is not trusted,
    missing or broken. Keeps the layer's settings and passes the image through."""

    ICON_SVG = CODE_ICON_SVG
    YAML_FIELDS = (SCRIPT_FIELD,)
    PROBLEM = NOT_TRUSTED  # set per script by _placeholder_class

    def __init__(self, name: str | None = None, script: str = ""):
        super().__init__(name=name or self.LAYER_TYPE)
        self.script = script
        self.settings: dict = {}  # the script's own properties, kept verbatim

    def to_dict(self) -> dict:
        data = super().to_dict()
        return {"name": data.pop("name"), "type": data.pop("type"), "script": self.script, **data, **self.settings}

    def update_from_dict(self, d: dict) -> bool:
        changed = super().update_from_dict(d)
        settings = {key: value for key, value in d.items() if key not in _COMMON_KEYS and key not in ("script", BINDINGS_KEY)}
        script = d.get("script", self.script)
        if settings != self.settings or script != self.script:
            self.settings, self.script = settings, script
            changed = True
        return changed

    def clone(self) -> "ScriptPlaceholderLayer":
        copy = super().clone()
        copy.script, copy.settings = self.script, dict(self.settings)
        return copy

    def create_inspector_widget(self, parent=None):
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        if self.PROBLEM == NOT_TRUSTED:
            text = (f"{self.script} is Python code that runs with your permissions. "
                    "Read it, then trust it to run it. Until then this layer changes nothing.")
        else:
            text = f"{self.script} cannot run: {self.PROBLEM}. Until it is fixed this layer changes nothing."
        from slip.ui.inspector_widgets import inspector_notice

        layout.addWidget(inspector_notice(text))
        layout.addWidget(_script_buttons(self, include_trust=self.PROBLEM == NOT_TRUSTED))
        return widget


def _placeholder_class(layer_type: str, problem: str) -> type[ScriptPlaceholderLayer]:
    return type("ScriptPlaceholder", (ScriptPlaceholderLayer,), {"LAYER_TYPE": layer_type, "PROBLEM": problem})


def _load_class(path: Path, digest: str) -> type[CustomLayer]:
    """Run a trusted script and return its CustomLayer subclass."""
    module_name = f"slip_custom_layers.{path.stem}_{digest[:12]}"
    spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except Exception as e:  # boundary: arbitrary user code
        del sys.modules[module_name]
        raise ValueError(f"{type(e).__name__}: {e}") from e
    classes = [value for value in vars(module).values()
               if isinstance(value, type) and issubclass(value, CustomLayer) and value.__module__ == module_name]
    if len(classes) != 1:
        raise ValueError(f"must define exactly one CustomLayer subclass, found {len(classes)}")
    return classes[0]


def layer_class_for_script(ref: str, layer_type: str = "") -> type[BaseLayer]:
    """The class for a `script:` reference: the script's own class once trusted,
    otherwise a placeholder saying why it cannot run. `layer_type` (the YAML type)
    names the placeholder when the script cannot be read."""
    fallback_type = layer_type.replace("_", " ").title() or Path(ref).stem.replace("_", " ").title()
    try:
        path = resolve_script(ref)
    except ValueError as e:
        key = (ref, str(e), fallback_type)
        if key not in _class_cache:
            _class_cache[key] = _placeholder_class(fallback_type, str(e))
        return _class_cache[key]
    digest = file_digest(path)
    trusted = path.suffix == ".frag" or digest in trusted_digests()  # a shader cannot run code
    key = (str(path), digest, trusted)  # one class per file content and trust state
    if key not in _class_cache:
        _class_cache[key] = _build_class(path, digest, trusted, fallback_type)
    return _class_cache[key]


def _build_class(path: Path, digest: str, trusted: bool, fallback_type: str) -> type[BaseLayer]:
    if path.suffix == ".frag":
        return _shader_class(path, digest, fallback_type)
    try:
        info = inspect_script(path.read_text(encoding="utf-8"))
    except ValueError as e:
        return _placeholder_class(fallback_type, str(e))
    if not trusted:
        return _placeholder_class(info.layer_type, NOT_TRUSTED)
    try:
        return _load_class(path, digest)
    except ValueError as e:
        return _placeholder_class(info.layer_type, str(e))


def _shader_class(path: Path, digest: str, fallback_type: str) -> type[BaseLayer]:
    """The layer class of a GLSL file, or a placeholder naming why it cannot run."""
    from slip.core.gpu_engine import gui_thread_renderer

    try:
        info = inspect_shader(path.read_text(encoding="utf-8"))
    except ValueError as e:
        return _placeholder_class(fallback_type, str(e))
    problem = gui_thread_renderer().filter_shader_problem(str(path), {f"u_{spec.name}" for spec in info.properties})
    if problem:
        return _placeholder_class(info.layer_type, problem)
    class_name = re.sub(r"\W", "", info.layer_type.title()) or "Shader"
    return type(class_name, (ShaderLayer,), {
        "LAYER_TYPE": info.layer_type, "PROPERTIES": info.properties, "__doc__": info.summary,
        "SHADER_FILE": str(path), "SHADER_DIGEST": digest,
    })


# ---------------------------------------------------------------------------
# Script files
# ---------------------------------------------------------------------------

def write_project_script(file_name: str, code: str) -> str:
    """Save a script in the project's layers/ folder; returns its reference.
    Raises ValueError for a bad file name, invalid code or an unsaved project."""
    if not SCRIPT_FILE_NAME.match(file_name):
        raise ValueError(f"file name must be snake_case ending in .py, got {file_name!r}")
    inspect_script(code)
    if _project_dir is None:
        raise ValueError("custom layers are saved in the project folder; save the project first")
    folder = _project_dir / PROJECT_SCRIPTS_DIR
    folder.mkdir(parents=True, exist_ok=True)
    (folder / file_name).write_text(code, encoding="utf-8")
    return f"{PROJECT_SCRIPTS_DIR}/{file_name}"


def new_script_from_template(suffix: str) -> str:
    """Copy the Python (".py") or GLSL (".frag") template into the project's layers/ folder as
    custom_<n> (the first n free for both kinds), its layer named "Custom <n>"; returns its
    reference. The Python copy is trusted: SLIP wrote it. Raises ValueError for an unsaved project."""
    if suffix not in SCRIPT_SUFFIXES:
        raise ValueError(f"template suffix must be one of {SCRIPT_SUFFIXES}, got {suffix!r}")
    if _project_dir is None:
        raise ValueError("Save the project first: custom layers live in its layers/ folder.")
    folder = _project_dir / PROJECT_SCRIPTS_DIR
    number = 1
    while any((folder / f"custom_{number}{other}").exists() for other in SCRIPT_SUFFIXES):
        number += 1
    code = (TEMPLATE_DIR / f"custom_layer{suffix}").read_text(encoding="utf-8")
    code = code.replace("MyLayer", f"Custom{number}").replace("My Layer", f"Custom {number}")
    code = code.replace("my_layer", f"custom_{number}")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"custom_{number}{suffix}"
    path.write_text(code, encoding="utf-8")
    if suffix == ".py":
        trust_script(path)
    return f"{PROJECT_SCRIPTS_DIR}/{path.name}"


def copy_to_library(ref: str) -> str:
    """Copy a project script into the shared library; returns its library reference.
    The project copy stays, so undoing the switch to the library still resolves."""
    source = resolve_script(ref)
    return _copy_script(source, library_dir() / source.name, f"{LIBRARY_PREFIX}{source.name}")


def copy_to_project(ref: str) -> str:
    """Copy a library script into the project's layers/ folder; returns its project reference."""
    source = resolve_script(ref)
    if _project_dir is None:
        raise ValueError("save the project first; project layers live in its folder")
    project_ref = f"{PROJECT_SCRIPTS_DIR}/{source.name}"
    return _copy_script(source, _project_dir / project_ref, project_ref)


def _copy_script(source: Path, destination: Path, destination_ref: str) -> str:
    if destination.exists() and destination.read_bytes() != source.read_bytes():
        raise ValueError(f"{destination} already exists with different code; rename one of them first.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if not destination.exists():
        shutil.copy2(source, destination)
    return destination_ref


def copy_project_scripts(refs: set[str], destination_dir: Path):
    """Copy the project scripts `refs` (relative to the current project folder)
    beside a project saved to another folder, so its references still resolve.
    Missing scripts are skipped: their layers already show the problem."""
    for ref in sorted(ref for ref in refs if is_project_script(ref)):
        try:
            source = resolve_script(ref)
        except ValueError:
            continue
        target = destination_dir / ref
        if target.resolve() != source:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)


def available_scripts_text() -> str:
    """One entry per project and library script, for the chat assistant."""
    folders = [(library_dir(), LIBRARY_PREFIX)]
    if _project_dir is not None:
        folders.insert(0, (_project_dir / PROJECT_SCRIPTS_DIR, f"{PROJECT_SCRIPTS_DIR}/"))
    entries = []
    for folder, prefix in folders:
        for path in sorted(folder.glob("*.py")) if folder.is_dir() else ():
            ref = prefix + path.name
            try:
                info = inspect_script(path.read_text(encoding="utf-8"))
            except ValueError as e:
                entries.append(f"- script: {ref} (broken: {e})")
                continue
            entries.append(f"- type: {yaml_type(info.layer_type)}, script: {ref}: {info.summary}\n"
                           f"  {info.properties_source or 'PROPERTIES = ()'}")
    return "\n".join(entries)
