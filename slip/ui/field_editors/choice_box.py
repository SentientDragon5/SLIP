"""
SLIP ChoiceBox: a dropdown for an enum Prop. The list shows each choice's index
(greyed, right-aligned): the Int that selects it when a variable drives the field.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QComboBox, QStyledItemDelegate

from slip.ui.theme import COLOR_TEXT_MUTED


class _IndexedItemDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        painter.save()
        painter.setPen(QColor(COLOR_TEXT_MUTED))
        painter.drawText(option.rect.adjusted(0, 0, -8, 0), Qt.AlignRight | Qt.AlignVCenter, str(index.row()))
        painter.restore()


class ChoiceBox(QComboBox):
    """Dropdown of `choices`, listing each with its index."""

    userEdited = Signal()  # the user picked a choice, even the current one

    def __init__(self, choices=(), parent=None):
        super().__init__(parent)
        self.activated.connect(lambda _index: self.userEdited.emit())
        self.setItemDelegate(_IndexedItemDelegate(self))
        self.addItems([str(choice) for choice in choices])
