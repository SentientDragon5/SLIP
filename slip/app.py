"""
SLIP Application Entry Point.
"""

import os
import sys
import argparse
from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication, QMessageBox
from slip import gl_backend
from slip.core import gpu_engine, preferences
from slip.core.layer_tree import LayerTree
from slip.core.project_io import ProjectIO
from slip.layers import discover_layer_types, get_layer_class_for_file
from slip.ui.icons import app_icon
from slip.ui.theme import apply_theme
from slip.ui import stray_window_guard, wheel_guard
from slip.ui.main_window import SlipMainWindow


def start_renderer(headless: bool):
    """Pick hardware OpenGL or Mesa and open the GUI thread's context; without one SLIP
    cannot render anything, so it says why (on stderr when headless) and exits."""
    try:
        gl_backend.select(force_software=preferences.editor().get("renderer.force_software"))
        gpu_engine.gui_thread_renderer()
    except (gpu_engine.GpuUnavailableError, RuntimeError) as error:
        message = f"SLIP renders with OpenGL 3.3 and could not start it.\n\n{error}"
        if headless:
            print(message, file=sys.stderr)
        else:
            QApplication.instance() or QApplication(sys.argv[:1])
            QMessageBox.critical(None, "SLIP cannot start", message)
        sys.exit(1)


def export_projects(project_paths: list[str]) -> int:
    """Headless export (`slip --export project.slip ...`): load each project, export each of its
    exporting outputs to its target, print what was written. Returns the process exit code."""
    if not project_paths:
        print("slip --export: name at least one project file", file=sys.stderr)
        return 2
    for project_path in project_paths:
        layer_tree = LayerTree()
        if not ProjectIO.load_project(layer_tree, project_path):
            print(f"slip --export: could not load {project_path}", file=sys.stderr)
            return 1
        try:
            written = ProjectIO.export_all(layer_tree, project_path)
        except (ValueError, RuntimeError) as error:
            print(f"slip --export: {project_path}: {error}", file=sys.stderr)
            return 1
        for path in written:
            print(f"Exported {path}")
    return 0


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]

    QCoreApplication.setOrganizationName("SLIP")
    QCoreApplication.setApplicationName("SLIP")
    start_renderer(headless="--export" in argv)

    layer_classes = discover_layer_types()
    parser = argparse.ArgumentParser(description="SLIP: Scriptable Layered Image Processor")

    for cls in layer_classes:
        flag = getattr(cls, "CLI_FLAG", None)
        if flag:
            action = "append" if getattr(cls, "FILE_EXTENSIONS", ()) else "count"
            dest = flag.lstrip("-").replace("-", "_")
            parser.add_argument(flag, dest=dest, action=action, default=[] if action == "append" else 0)

    parser.add_argument("files", nargs="*", default=[])
    parser.add_argument("--export", action="store_true",
                        help="Export every exporting output of each project file, then exit (no window).")
    args, _ = parser.parse_known_args(argv)

    app = QApplication.instance() or QApplication(sys.argv[:1])
    if args.export:
        sys.exit(export_projects(args.files))
    app.setWindowIcon(app_icon())
    apply_theme(app)
    stray_window_guard.install(app, lambda message: print(f"[SLIP] Stray window: {message}", file=sys.stderr))
    wheel_guard.install(app)

    window = SlipMainWindow()
    window.show()

    # CLI flag imports
    for cls in layer_classes:
        flag = getattr(cls, "CLI_FLAG", None)
        if flag:
            val = getattr(args, flag.lstrip("-").replace("-", "_"), None)
            if isinstance(val, list):
                for p in val:
                    l = cls.from_file(p)
                    if l: window.add_layer(l)
            elif isinstance(val, int) and val > 0:
                for _ in range(val):
                    l = cls.create_layer()
                    if l: window.add_layer(l)

    # Positional files (projects or image layers)
    for p in args.files:
        ext = os.path.splitext(p)[1].lower()
        if ext in (".slip", ".yaml", ".yml") and os.path.isfile(p):
            window.open_project(p)
        else:
            cls = get_layer_class_for_file(p, layer_classes)
            if cls:
                l = cls.from_file(p)
                if l: window.add_layer(l)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
