"""
SLIP PNG Layer: Raster image layer with file metadata and menu registration info.
"""

import os
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QFileDialog
from slip.layers.base_layer import BaseLayer


class PNGLayer(BaseLayer):
    """Layer representing an imported PNG raster image."""

    # Menu Registration Metadata
    LAYER_TYPE = "PNG Image"
    MENU_PARENT = ("&File", "&Import")
    MENU_LABEL = "&PNG"
    MENU_SHORTCUT = None

    def __init__(self, file_path: str = "", name: str = None, image: QImage = None):
        layer_name = name or (os.path.basename(file_path) if file_path else "PNG Layer")
        super().__init__(name=layer_name)
        self.file_path = file_path
        if image is not None:
            self.image = image
        elif file_path:
            self.image = QImage(file_path)
        else:
            self.image = QImage()
        self.pixmap = QPixmap.fromImage(self.image)
        self.width = self.image.width()
        self.height = self.image.height()

    @property
    def is_valid(self) -> bool:
        return not self.image.isNull()

    @classmethod
    def create_layer(cls, parent_widget=None):
        """Prompt user with file dialog to create a new PNGLayer."""
        path, _ = QFileDialog.getOpenFileName(
            parent_widget, "Import PNG", "", "PNG Images (*.png);;All Files (*.*)"
        )
        if path:
            layer = cls(path)
            if layer.is_valid:
                return layer
        return None

    def __repr__(self) -> str:
        return f"<PNGLayer '{self.name}' ({self.width}x{self.height}) pos=({self.x},{self.y})>"
