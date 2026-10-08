"""
SLIP Application Entry Point.
"""

import sys
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt

from slip.ui.theme import apply_theme
from slip.ui.main_window import SlipMainWindow


def main():
    # Enable high-DPI scaling
    app = QApplication(sys.argv)
    app.setApplicationName("SLIP")
    app.setOrganizationName("SLIP Project")

    # Apply modern dark grey with mint highlight stylesheet
    apply_theme(app)

    # Launch Main Window
    window = SlipMainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
