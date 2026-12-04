"""
Project folder layout. A SLIP project is a folder:

    <project>/
        project.slip      the document (YAML)
        textures/         images the project uses (copied in on save)
        layers/           custom layer scripts
        chat_hist.yaml    the chat transcript
        .cache/           regenerable data (thumbnails); never needed to open
        .gitignore        keeps .cache/ out of version control

Opening an old single-file ZIP `.slip` converts it into such a folder beside it
and leaves the ZIP untouched (`convert_bundle`).
"""

import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

import yaml

PROJECT_FILE = "project.slip"
TEXTURES_DIR = "textures"
SCRIPTS_DIR = "layers"
CACHE_DIR = ".cache"
CHAT_HISTORY_FILE = "chat_hist.yaml"
GITIGNORE_TEXT = "# Regenerable data: SLIP rebuilds it when missing.\n.cache/\n"
_BUNDLE_MANIFESTS = ("project.yaml", "manifest.yaml")

AGENTS_TEXT = """# SLIP project

This folder is a SLIP (Scriptable Layered Image Processor) project.

- `project.slip` is the whole document as YAML: output textures, their layer
  stacks and every layer's settings. Edit it directly; SLIP reloads it.
- `textures/` holds the images the layers use (paths in the YAML are relative).
- `layers/` holds custom layer scripts (`script: layers/<file>.py`).
- `docs/layers/` describes every layer type, its YAML fields, defaults and ranges.
- `.cache/` is regenerable and not committed.
"""


def project_file_for(chosen_path: str | Path) -> Path:
    """The project file for a path picked in a save dialog: `<folder>/project.slip`.
    'X/project.slip' stays; 'X/Name.slip' and 'X/Name' become 'X/Name/project.slip'."""
    chosen = Path(chosen_path)
    if chosen.name == PROJECT_FILE:
        return chosen
    folder = chosen.with_suffix("") if chosen.suffix.lower() == ".slip" else chosen
    return folder / PROJECT_FILE


def project_name(project_path: str | Path) -> str:
    """Display and export name: the folder name for `<folder>/project.slip`, else the file stem."""
    path = Path(project_path)
    return path.parent.name if path.name == PROJECT_FILE else path.stem


def is_bundle(path: str | Path) -> bool:
    """True for an old single-file ZIP `.slip` project."""
    return Path(path).suffix.lower() == ".slip" and zipfile.is_zipfile(path)


def ensure_layout(project_dir: Path) -> bool:
    """Create the folders and .gitignore a project needs; True when the folder is new."""
    is_new = not (project_dir / PROJECT_FILE).exists()
    for name in (TEXTURES_DIR, CACHE_DIR):
        (project_dir / name).mkdir(parents=True, exist_ok=True)
    gitignore = project_dir / ".gitignore"
    if not gitignore.exists():
        gitignore.write_text(GITIGNORE_TEXT, encoding="utf-8")
    return is_new


def write_agents_guide(project_dir: Path):
    """agents.md plus the layer reference in docs/layers/, for people and AI agents."""
    from slip.layers.reference import reference_pages

    (project_dir / "agents.md").write_text(AGENTS_TEXT, encoding="utf-8")
    docs_dir = project_dir / "docs" / "layers"
    docs_dir.mkdir(parents=True, exist_ok=True)
    for file_name, markdown in reference_pages().items():
        (docs_dir / file_name).write_text(markdown, encoding="utf-8")


def git_init(project_dir: Path):
    """Make the project folder a git repository. Raises RuntimeError when git fails."""
    try:
        subprocess.run(["git", "init", "--quiet"], cwd=project_dir, check=True, capture_output=True, text=True)
    except FileNotFoundError as e:
        raise RuntimeError("git is not installed or not on PATH") from e
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"git init failed: {e.stderr.strip()}") from e


def _script_refs(data) -> set[str]:
    """Project-relative `script:` references anywhere in a document dict."""
    refs = set()
    if isinstance(data, dict):
        for key, value in data.items():
            if key == "script" and isinstance(value, str) and not value.startswith("library:"):
                refs.add(value)
            else:
                refs |= _script_refs(value)
    elif isinstance(data, list):
        for item in data:
            refs |= _script_refs(item)
    return refs


def convert_bundle(bundle_path: str | Path) -> Path:
    """Convert an old ZIP `.slip` into a project folder beside it; returns its project file.

    The ZIP is left untouched. Its textures go to textures/, the scripts it
    references and the chat history beside it are copied in. Converting again
    reopens the folder made the first time. Raises ValueError when the folder
    name is taken by something else.
    """
    bundle = Path(bundle_path)
    project_dir = bundle.with_suffix("")
    project_file = project_dir / PROJECT_FILE
    if project_file.exists():
        return project_file
    if project_dir.exists() and any(project_dir.iterdir()):
        raise ValueError(f"Cannot convert {bundle.name}: the folder {project_dir} already exists and is not a project")

    with tempfile.TemporaryDirectory(prefix="slip_convert_") as temp:
        extracted = Path(temp)
        with zipfile.ZipFile(bundle) as archive:
            archive.extractall(extracted)
        manifest = next((extracted / name for name in _BUNDLE_MANIFESTS if (extracted / name).is_file()), None)
        if manifest is None:
            raise ValueError(f"{bundle.name} has no project.yaml inside")
        manifest_text = manifest.read_text(encoding="utf-8")

        project_dir.mkdir(parents=True, exist_ok=True)
        if (extracted / TEXTURES_DIR).is_dir():
            shutil.copytree(extracted / TEXTURES_DIR, project_dir / TEXTURES_DIR)
        ensure_layout(project_dir)

    for ref in sorted(_script_refs(yaml.safe_load(manifest_text) or {})):
        source = bundle.parent / ref
        if source.is_file():
            (project_dir / ref).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, project_dir / ref)
    history = bundle.parent / CHAT_HISTORY_FILE
    if history.is_file():
        shutil.copy2(history, project_dir / CHAT_HISTORY_FILE)

    project_file.write_text(manifest_text, encoding="utf-8")  # written last: its presence marks a finished conversion
    return project_file
