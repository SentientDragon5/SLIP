"""
SLIP Layer Viewer: Dockable Layer Stack Panel.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget, QVBoxLayout, QListWidget, QListWidgetItem
from slip.layers.base_layer import BaseLayer


class LayerViewer(QWidget):
    """Dockable panel displaying the stack of active layers."""
    layerSelected = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.layers = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)

        self.list_widget = QListWidget()
        self.list_widget.setStyleSheet("""
            QListWidget {
                background-color: transparent;
                border: none;
                font-size: 11px;
            }
            QListWidget::item {
                padding: 6px 10px;
                border-radius: 4px;
                margin-bottom: 2px;
            }
            QListWidget::item:selected {
                background-color: #262933;
                color: #00E599;
                font-weight: 600;
            }
        """)
        self.list_widget.currentRowChanged.connect(self._on_row_changed)
        layout.addWidget(self.list_widget)

    def _get_layer_label(self, layer: BaseLayer) -> str:
        if hasattr(layer, "width") and hasattr(layer, "height") and layer.width > 0 and layer.height > 0:
            return f"{layer.name} ({layer.width}x{layer.height})"
        return f"{layer.name} [{layer.LAYER_TYPE}]"

    def add_layer(self, layer: BaseLayer):
        """Add a layer to the top of the stack and select it."""
        self.layers.insert(0, layer)
        item = QListWidgetItem(self._get_layer_label(layer))
        self.list_widget.insertItem(0, item)
        self.list_widget.setCurrentRow(0)

    def refresh(self):
        """Update layer labels from their current names/dimensions."""
        for i, layer in enumerate(self.layers):
            item = self.list_widget.item(i)
            if item:
                item.setText(self._get_layer_label(layer))

    def _on_row_changed(self, row: int):
        if 0 <= row < len(self.layers):
            self.layerSelected.emit(self.layers[row])
        else:
            self.layerSelected.emit(None)
