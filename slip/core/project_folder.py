"""
Project folder layout. A SLIP project is a folder:

    <project>/
        project.slip      the document (YAML)
        textures/         images the project uses (copied in on save)
        layers/           custom layer scripts
        chat_hist.yaml    the chat transcript
        .cache/           regenerable data (thumbnails); never needed to open
        .gitignore        keeps .cache/ out of version control
"""

import subprocess
from pathlib import Path

PROJECT_FILE = "project.slip"
TEXTURES_DIR = "textures"
SCRIPTS_DIR = "layers"
CACHE_DIR = ".cache"
CHAT_HISTORY_FILE = "chat_hist.yaml"
GITIGNORE_TEXT = "# Regenerable data: SLIP rebuilds it when missing.\n.cache/\n"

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
