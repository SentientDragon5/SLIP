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
from slip.layers import discover_layer_types, get_layer_class_for_file
from slip.ui.theme import apply_theme
from slip.ui import stray_window_guard, wheel_guard
from slip.ui.main_window import SlipMainWindow


def start_renderer():
    """Pick hardware OpenGL or Mesa and open the GUI thread's context; without one SLIP
    cannot render anything, so it says why and exits."""
    try:
        gl_backend.select(force_software=preferences.editor().get("renderer.force_software"))
        gpu_engine.gui_thread_renderer()
    except (gpu_engine.GpuUnavailableError, RuntimeError) as error:
        QApplication.instance() or QApplication(sys.argv[:1])
        QMessageBox.critical(None, "SLIP cannot start",
                             f"SLIP renders with OpenGL 3.3 and could not start it.\n\n{error}")
        sys.exit(1)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]

    QCoreApplication.setOrganizationName("SLIP")
    QCoreApplication.setApplicationName("SLIP")
    start_renderer()

    layer_classes = discover_layer_types()
    parser = argparse.ArgumentParser(description="SLIP: Scriptable Layered Image Processor")

    for cls in layer_classes:
        flag = getattr(cls, "CLI_FLAG", None)
        if flag:
            action = "append" if getattr(cls, "FILE_EXTENSIONS", ()) else "count"
            dest = flag.lstrip("-").replace("-", "_")
            parser.add_argument(flag, dest=dest, action=action, default=[] if action == "append" else 0)

    parser.add_argument("files", nargs="*", default=[])
    args, _ = parser.parse_known_args(argv)

    app = QApplication.instance() or QApplication(sys.argv[:1])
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
