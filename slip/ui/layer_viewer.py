"""
SLIP Layer Viewer: Blender-style Thin Layer Stack with Drag-and-Drop Reordering.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QListWidget, QListWidgetItem, QAbstractItemView
from slip.layers.base_layer import BaseLayer
from slip.layers.exposure_layer import ExposureLayer
from slip.ui.icons import get_icon, get_pixmap


class LayerItemWidget(QWidget):
    """Layer row widget with type icon, name, and visibility eye button."""
    visibilityToggled = Signal(object)

    def __init__(self, layer: BaseLayer, parent=None):
        super().__init__(parent)
        self.layer = layer
        self.setFixedHeight(24)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 0, 6, 0)
        layout.setSpacing(6)

        self.type_icon = QLabel()
        self.type_icon.setFixedSize(14, 14)
        self.type_icon.setScaledContents(True)
        layout.addWidget(self.type_icon)

        self.name_lbl = QLabel(layer.name)
        self.name_lbl.setStyleSheet("color: #EDEFF4; font-size: 11px; font-weight: 500;")
        layout.addWidget(self.name_lbl, 1)

        self.eye_btn = QPushButton()
        self.eye_btn.setFixedSize(20, 20)
        self.eye_btn.setCursor(Qt.PointingHandCursor)
        self.eye_btn.setStyleSheet("QPushButton { background: transparent; border: none; border-radius: 3px; padding: 2px; } QPushButton:hover { background-color: #2D303B; }")
        self.eye_btn.clicked.connect(self._toggle)
        layout.addWidget(self.eye_btn)

        self.update_state()

    def update_state(self):
        self.name_lbl.setText(self.layer.name)
        icons = {
            "Exposure": "layer_exposure",
            "Saturation": "layer_saturation",
            "Colorize": "layer_colorize",
            "Remove Background": "layer_remove_bg",
            "Import Layer": "layer_image",
        }
        icon_name = icons.get(getattr(self.layer, "LAYER_TYPE", ""), "layer_image")
        col = "#00E599" if self.layer.visible else "#555968"
        self.type_icon.setPixmap(get_pixmap(icon_name, col, 14))
        self.eye_btn.setIcon(get_icon("eye_open" if self.layer.visible else "eye_closed", col, 14))
        self.eye_btn.setToolTip("Toggle Visibility" if self.layer.visible else "Layer Hidden")

    def _toggle(self):
        self.layer.visible = not self.layer.visible
        self.update_state()
        self.visibilityToggled.emit(self.layer)


class LayerViewer(QWidget):
    """Blender-style Outliner panel for layer hierarchy and reordering."""
    layerSelected = Signal(object)
    layerModified = Signal(object)
    orderChanged = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.layers: list[BaseLayer] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        self.list_widget = QListWidget(self)
        self.list_widget.setDragDropMode(QAbstractItemView.InternalMove)
        self.list_widget.setDefaultDropAction(Qt.MoveAction)
        self.list_widget.setSelectionMode(QAbstractItemView.SingleSelection)
        self.list_widget.setDragEnabled(True)
        self.list_widget.setAcceptDrops(True)
        self.list_widget.setDropIndicatorShown(True)
        self.list_widget.setStyleSheet("QListWidget { background-color: transparent; border: none; padding: 4px; } QListWidget::item { background-color: #22242B; border: 1px solid #2B2E37; border-radius: 4px; margin-bottom: 3px; min-height: 24px; } QListWidget::item:hover { border-color: #3D4250; background-color: #2D303B; } QListWidget::item:selected { background-color: #262933; border: 1px solid #00E599; }")

        self.list_widget.currentRowChanged.connect(self._on_row_changed)
        self.list_widget.model().rowsMoved.connect(self._on_reordered)
        layout.addWidget(self.list_widget)

    def add_layer(self, layer: BaseLayer):
        self.layers.insert(0, layer)
        item = QListWidgetItem()
        item.layer = layer
        row_widget = LayerItemWidget(layer)
        row_widget.visibilityToggled.connect(self.layerModified.emit)

        self.list_widget.insertItem(0, item)
        self.list_widget.setItemWidget(item, row_widget)
        self.list_widget.setCurrentRow(0)

    def refresh(self):
        for i in range(self.list_widget.count()):
            w = self.list_widget.itemWidget(self.list_widget.item(i))
            if w:
                w.update_state()

    def _on_row_changed(self, row: int):
        self.layerSelected.emit(self.layers[row] if 0 <= row < len(self.layers) else None)

    def _on_reordered(self):
        new_layers = []
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            layer = getattr(item, "layer", None) or getattr(self.list_widget.itemWidget(item), "layer", None)
            if layer:
                item.layer = layer
                new_layers.append(layer)
                if self.list_widget.itemWidget(item) is None:
                    rw = LayerItemWidget(layer)
                    rw.visibilityToggled.connect(self.layerModified.emit)
                    self.list_widget.setItemWidget(item, rw)

        self.layers = new_layers
        self.orderChanged.emit(self.layers)
        self._on_row_changed(self.list_widget.currentRow())
