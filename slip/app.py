"""
SLIP Application Entry Point.
"""

import sys
import argparse
from PySide6.QtWidgets import QApplication
from slip.layers import discover_layer_types, get_layer_class_for_file
from slip.ui.theme import apply_theme
from slip.ui.main_window import SlipMainWindow


def build_cli_parser(layer_classes):
    """Build dynamic CLI parser from discovered layer types."""
    parser = argparse.ArgumentParser(description="SLIP: Scriptable Layered Image Processor")

    for cls in layer_classes:
        flag = getattr(cls, "CLI_FLAG", None)
        if not flag and getattr(cls, "FILE_EXTENSIONS", ()):
            ext = cls.FILE_EXTENSIONS[0].lstrip(".")
            flag = f"--import_{ext}"

        if flag:
            if getattr(cls, "FILE_EXTENSIONS", ()):
                parser.add_argument(
                    flag,
                    action="append",
                    default=[],
                    help=f"Path to a {cls.LAYER_TYPE} file to import as a layer."
                )
            else:
                parser.add_argument(
                    flag,
                    action="count",
                    default=0,
                    help=f"Add a new {cls.LAYER_TYPE} adjustment layer."
                )

    parser.add_argument(
        "files",
        nargs="*",
        default=[],
        help="Optional positional image files to import sequentially."
    )
    return parser


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]

    # 1. Discover all modular layer classes
    layer_classes = discover_layer_types()
    parser = build_cli_parser(layer_classes)
    args, _ = parser.parse_known_args(argv)

    # 2. Initialize Qt Application
    app = QApplication(sys.argv[:1])
    app.setApplicationName("SLIP")
    app.setOrganizationName("SLIP Project")
    apply_theme(app)

    # 3. Launch Main Window
    window = SlipMainWindow()
    window.show()

    # 4. Sequentially import layers from CLI flags
    for cls in layer_classes:
        flag = getattr(cls, "CLI_FLAG", None) or (f"--import_{cls.FILE_EXTENSIONS[0].lstrip('.')}" if getattr(cls, "FILE_EXTENSIONS", ()) else None)
        if flag:
            dest = flag.lstrip("-").replace("-", "_")
            if getattr(cls, "FILE_EXTENSIONS", ()):
                paths = getattr(args, dest, [])
                for path in paths:
                    layer = cls.from_file(path)
                    if layer:
                        window.add_layer(layer)
                    else:
                        print(f"[SLIP] Warning: Failed to import {cls.LAYER_TYPE} from {path}")
            else:
                count = getattr(args, dest, 0)
                for _ in range(count):
                    layer = cls.create_layer()
                    if layer:
                        window.add_layer(layer)

    # 5. Sequentially import positional files by matching extensions
    for path in args.files:
        cls = get_layer_class_for_file(path, layer_classes)
        if cls:
            layer = cls.from_file(path)
            if layer:
                window.add_layer(layer)
            else:
                print(f"[SLIP] Warning: Failed to import {cls.LAYER_TYPE} from {path}")
        else:
            print(f"[SLIP] Warning: No layer handler found for {path}")

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
