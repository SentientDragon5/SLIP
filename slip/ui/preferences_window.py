"""
Preferences window (Edit > Preferences): Editor and Project tabs, categories on
the left, rows built from the declared `Pref`s with the inspector's row builders,
so every value away from its default shows the reset arrow.
"""

from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QListWidget, QStackedWidget, QTabWidget, QVBoxLayout, QWidget,
)

from slip.core import preferences
from slip.core.preferences import CATEGORY_LABELS, EDITOR, PROJECT, prefs_in
from slip.ui.inspector_widgets import inspector_property_rows
from slip.ui.theme import COLOR_TEXT_MUTED


class _PreferenceTarget:
    """Lets inspector_property_rows read and write one category of preferences."""

    class _NoSignal:
        def emit(self):
            pass

    changed = _NoSignal()  # each set already saves and notifies

    def __init__(self, category: str, get, set_):
        object.__setattr__(self, "_category", category)
        object.__setattr__(self, "_get", get)
        object.__setattr__(self, "_set", set_)

    def __getattr__(self, name):
        return self._get(f"{self._category}.{name}")

    def __setattr__(self, name, value):
        self._set(f"{self._category}.{name}", value)


def preference_rows(prefs, get, set_, parent: QWidget = None) -> QWidget:
    """Inspector rows for `prefs` (one category) read with `get(key)` and written with `set_(key, value)`."""
    shown = [pref for pref in prefs if pref.shown]
    if len({pref.category for pref in shown}) > 1:
        raise ValueError("preference_rows takes the preferences of one category")
    category = shown[0].category if shown else ""
    return inspector_property_rows(_PreferenceTarget(category, get, set_), shown, parent)


def _categories(scope: str) -> list[str]:
    seen = []
    for pref in prefs_in(scope):
        if pref.shown and pref.category not in seen:
            seen.append(pref.category)
    return seen


class PreferencesWindow(QDialog):
    """Editor preferences apply to this installation; project preferences save with the document."""

    def __init__(self, layer_tree, commit_project_change, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Preferences")
        self.resize(560, 380)
        self._layer_tree = layer_tree
        self._commit_project_change = commit_project_change

        tabs = QTabWidget(self)
        editor = preferences.editor()
        tabs.addTab(self._scope_page(EDITOR, editor.get, editor.set,
                                     "Saved for this installation in preferences.yaml."), "Editor")
        tabs.addTab(self._scope_page(PROJECT, layer_tree.project_preference, self._set_project,
                                     "Saved in this project's YAML (preferences: block). Undo reverts changes."), "Project")
        layout = QVBoxLayout(self)
        layout.addWidget(tabs)

    def _set_project(self, key: str, value):
        if value == self._layer_tree.project_preference(key):
            return
        self._layer_tree.set_project_preference(key, value)
        self._commit_project_change(f"Set {key}")

    def _scope_page(self, scope: str, get, set_, note: str) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        note_label = QLabel(note)
        note_label.setWordWrap(True)
        note_label.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 11px;")
        layout.addWidget(note_label)

        body = QHBoxLayout()
        category_list = QListWidget()
        category_list.setFixedWidth(130)
        pages = QStackedWidget()
        for category in _categories(scope):
            category_list.addItem(CATEGORY_LABELS.get(category, category.title()))
            rows = preference_rows(prefs_in(scope, category), get, set_)
            holder = QWidget()
            holder_layout = QVBoxLayout(holder)
            holder_layout.setContentsMargins(4, 0, 4, 0)
            holder_layout.addWidget(rows)
            holder_layout.addStretch(1)
            pages.addWidget(holder)
        category_list.currentRowChanged.connect(pages.setCurrentIndex)
        category_list.setCurrentRow(0)
        body.addWidget(category_list)
        body.addWidget(pages, 1)
        layout.addLayout(body, 1)
        return page
