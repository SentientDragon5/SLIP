"""
Preferences window (Edit > Preferences): Editor and Project tabs, categories on
the left, rows built from the declared `Pref`s with the inspector's row builders,
so every overridden value (edited, or away from its default) shows the reset arrow.
"""

from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QListWidget, QStackedWidget, QTabWidget, QVBoxLayout, QWidget,
)

from slip.core import preferences
from slip.core.preferences import CATEGORY_LABELS, EDITOR, PROJECT, prefs_in
from slip.ui.inspector_widgets import inspector_property_rows
from slip.ui.theme import COLOR_TEXT_MUTED


class _PreferenceTarget:
    """Lets inspector_property_rows read, write and override one category of preferences."""

    class _NoSignal:
        def emit(self):
            pass

    changed = _NoSignal()  # each set already saves and notifies

    def __init__(self, category: str, store):
        object.__setattr__(self, "_category", category)
        object.__setattr__(self, "_store", store)

    def _key(self, name: str) -> str:
        return f"{self._category}.{name}"

    def __getattr__(self, name):
        return self._store.get(self._key(name))

    def __setattr__(self, name, value):
        self._store.set(self._key(name), value)

    def is_overridden(self, name: str) -> bool:
        return self._store.is_overridden(self._key(name))

    def mark_override(self, name: str):
        self._store.mark_override(self._key(name))

    def clear_override(self, name: str):
        self._store.clear_override(self._key(name))


class _ProjectPreferences:
    """The project's preferences as a preference store; each change is one undo step."""

    def __init__(self, layer_tree, commit_project_change):
        self._layer_tree, self._commit = layer_tree, commit_project_change

    def get(self, key: str):
        return self._layer_tree.project_preference(key)

    def set(self, key: str, value):
        if value == self.get(key):
            return
        self._layer_tree.set_project_preference(key, value)
        self._commit(f"Set {key}")

    def is_overridden(self, key: str) -> bool:
        return self._layer_tree.is_project_preference_overridden(key)

    def mark_override(self, key: str):
        if not self.is_overridden(key):
            self._layer_tree.set_project_preference(key, self.get(key))
            self._commit(f"Set {key}")

    def clear_override(self, key: str):
        if self.is_overridden(key):
            self._layer_tree.clear_project_preference(key)
            self._commit(f"Reset {key}")


def preference_rows(prefs, store, parent: QWidget = None) -> QWidget:
    """Inspector rows for `prefs` (one category) of `store`, which provides get(key), set(key, value),
    is_overridden(key), mark_override(key) and clear_override(key) (EditorPreferences does)."""
    shown = [pref for pref in prefs if pref.shown]
    if len({pref.category for pref in shown}) > 1:
        raise ValueError("preference_rows takes the preferences of one category")
    category = shown[0].category if shown else ""
    return inspector_property_rows(_PreferenceTarget(category, store), shown, parent)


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
        self._project = _ProjectPreferences(layer_tree, commit_project_change)

        tabs = QTabWidget(self)
        tabs.addTab(self._scope_page(EDITOR, preferences.editor(),
                                     "Saved for this installation in preferences.yaml."), "Editor")
        tabs.addTab(self._scope_page(PROJECT, self._project,
                                     "Saved in this project's YAML (preferences: block). Undo reverts changes."), "Project")
        layout = QVBoxLayout(self)
        layout.addWidget(tabs)

    def _set_project(self, key: str, value):
        self._project.set(key, value)

    def _scope_page(self, scope: str, store, note: str) -> QWidget:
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
            rows = preference_rows(prefs_in(scope, category), store)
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
