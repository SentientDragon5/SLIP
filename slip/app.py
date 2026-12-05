"""
SLIP Application Entry Point.
"""

import os
import sys
import argparse
from PySide6.QtWidgets import QApplication
from slip.layers import discover_layer_types, get_layer_class_for_file
from slip.ui.theme import apply_theme
from slip.ui import stray_window_guard, wheel_guard
from slip.ui.main_window import SlipMainWindow


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]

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
    app.setOrganizationName("SLIP")
    app.setApplicationName("SLIP")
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
