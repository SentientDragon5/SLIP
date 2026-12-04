import os
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QCoreApplication, QSettings
from PySide6.QtWidgets import QApplication

# Tests must never touch the user's real settings (window layout, chat model,
# script trust): every QSettings() goes to a throwaway INI file instead.
QCoreApplication.setOrganizationName("SLIP")
QCoreApplication.setApplicationName("SLIP-tests")
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, tempfile.mkdtemp(prefix="slip-settings-"))


@pytest.fixture(scope="session")
def qapp():
    """Session-wide QApplication for tests that need the Qt event loop."""
    app = QApplication.instance() or QApplication([])
    yield app
