"""
SLIP FontBox: a font family dropdown filtered by typing, like font pickers in other software.

Clicking the text or the arrow puts the caret in the text (selected, so typing
replaces it) and lists the fonts under it; typing narrows the list to the
families containing what was typed, the text keeping focus. Enter or a click
picks a family; leaving the box without picking one restores the current family.
`familyChosen` reports picks only (QFontComboBox's currentFontChanged also fires
for every typed prefix).
"""

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtWidgets import QComboBox, QCompleter, QFontComboBox

from slip.ui.theme import COLOR_BG_HOVER, COLOR_BG_INPUT, COLOR_BORDER, COLOR_SELECTION, COLOR_TEXT_PRIMARY

# The completer's list is a top-level window the dropdown styles do not reach.
_LIST_STYLE = f"""
QListView {{ background-color: {COLOR_BG_INPUT}; color: {COLOR_TEXT_PRIMARY};
             border: 1px solid {COLOR_BORDER}; outline: none; }}
QListView::item {{ padding: 3px 6px; }}
QListView::item:hover {{ background-color: {COLOR_BG_HOVER}; }}
QListView::item:selected {{ background-color: {COLOR_SELECTION}; color: #FFFFFF; }}
"""


class FontBox(QFontComboBox):
    """QFontComboBox whose list is the completer's: it filters as the user types."""

    familyChosen = Signal(str)
    userEdited = Signal()  # the user picked a family, even the current one

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setInsertPolicy(QComboBox.NoInsert)
        self.activated.connect(lambda _index: self.userEdited.emit())
        self.currentIndexChanged.connect(lambda index: self.familyChosen.emit(self.itemText(index)))
        completer = QCompleter(self.model(), self)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        completer.setCompletionMode(QCompleter.PopupCompletion)
        completer.setMaxVisibleItems(16)
        completer.popup().setStyleSheet(_LIST_STYLE)
        self.setCompleter(completer)  # the combo box picks the family a completion names
        self.lineEdit().installEventFilter(self)

    def showPopup(self):
        """The arrow: focus the text and list every font under it, instead of a separate list."""
        self.open_list()

    def open_list(self):
        edit = self.lineEdit()
        edit.setFocus(Qt.MouseFocusReason)
        edit.selectAll()
        completer = self.completer()
        completer.setCompletionPrefix("")
        completer.complete()

    def eventFilter(self, watched, event):
        if watched is self.lineEdit():
            if event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
                QTimer.singleShot(0, self, self.open_list)  # after the line edit places its caret
            elif event.type() == QEvent.FocusOut and not self.completer().popup().isVisible():
                self.setEditText(self.itemText(self.currentIndex()))  # typed text that picked nothing
        return super().eventFilter(watched, event)
