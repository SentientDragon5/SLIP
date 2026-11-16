import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication


@pytest.fixture(scope="session")
def qapp():
    """Session-wide QApplication for tests that need the Qt event loop."""
    app = QApplication.instance() or QApplication([])
    yield app
