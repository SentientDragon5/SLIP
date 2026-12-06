import os
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QCoreApplication, QSettings
from PySide6.QtWidgets import QApplication

from slip.ui import stray_window_guard, wheel_guard

# Tests must never touch the user's real settings (window layout, script trust):
# every QSettings() goes to a throwaway INI file instead. Editor preferences get
# a per-test file (isolated_preferences below).
QCoreApplication.setOrganizationName("SLIP")
QCoreApplication.setApplicationName("SLIP-tests")
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, tempfile.mkdtemp(prefix="slip-settings-"))

# Hardware OpenGL as the app would pick it, or Mesa with SLIP_SOFTWARE_GL=1 (make test-software).
from slip import gl_backend  # noqa: E402

gl_backend.select()


_stray_windows: list[str] = []
_guard = None


@pytest.fixture(scope="session")
def qapp():
    """Session-wide QApplication for tests that need the Qt event loop."""
    app = QApplication.instance() or QApplication([])
    global _guard
    if _guard is None:
        _guard = stray_window_guard.install(app, _stray_windows.append)
        wheel_guard.install(app)
    yield app


@pytest.fixture(autouse=True)
def isolated_preferences(tmp_path):
    """Each test gets its own empty editor preferences.yaml (never the user's)."""
    from slip.core import preferences
    preferences.use_editor_file(tmp_path / "preferences.yaml")
    yield


@pytest.fixture(autouse=True)
def no_stray_windows(qapp):
    """Fail any test during which a plain widget opened as its own window."""
    _stray_windows.clear()
    yield
    if _stray_windows:
        found = "\n".join(_stray_windows)
        _stray_windows.clear()
        pytest.fail(f"Stray top-level window shown:\n{found}", pytrace=False)
