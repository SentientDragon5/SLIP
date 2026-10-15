"""
SLIP Import Layer: Raster image layer with file metadata and modular loader for PNG, JPG, and JPEG.
"""

import os
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QFileDialog
from slip.layers.transform_layer import TransformLayer


class ImportLayer(TransformLayer):
    """Layer representing an imported raster image (PNG, JPG, JPEG)."""

    # Modular Layer Registration Metadata
    LAYER_TYPE = "Import Layer"
    ICON_NAME = "layer_image"
    FILE_EXTENSIONS = (".png", ".jpg", ".jpeg")
    CLI_FLAG = "--import"
    MENU_PARENT = ("&File", "&Import")
    MENU_LABEL = "&Import Layer"
    MENU_SHORTCUT = None

    def __init__(self, file_path: str = "", name: str = None, image: QImage = None):
        layer_name = name or (os.path.basename(file_path) if file_path else "Import Layer")
        super().__init__(name=layer_name)
        self.file_path = file_path

        if image is not None:
            self.image = image
        elif file_path and os.path.isfile(file_path):
            self.image = QImage(file_path)
        else:
            self.image = QImage()

        self.width = self.image.width()
        self.height = self.image.height()

    @property
    def is_valid(self) -> bool:
        return not self.image.isNull()

    @classmethod
    def from_file(cls, file_path: str):
        """Modular constructor from an image file path (PNG, JPG, JPEG)."""
        if os.path.isfile(file_path):
            layer = cls(file_path=file_path)
            if layer.is_valid:
                return layer
        return None

    @classmethod
    def create_layer(cls, parent_widget=None):
        """Interactive file dialog creation."""
        path, _ = QFileDialog.getOpenFileName(
            parent_widget,
            "Import Image",
            "",
            "Image Files (*.png *.jpg *.jpeg);;PNG Images (*.png);;JPEG Images (*.jpg *.jpeg);;All Files (*.*)"
        )
        if path:
            return cls.from_file(path)
        return None


    def to_dict(self) -> dict:
        d = super().to_dict()
        d["type"] = "import"
        d["path"] = self.file_path
        return d

    def update_from_dict(self, d: dict) -> bool:
        changed = super().update_from_dict(d)
        new_path = d.get("path", d.get("file_path", None))
        if new_path and new_path != self.file_path and os.path.isfile(new_path):
            self.file_path = new_path
            self.image = QImage(new_path)
            self.width = self.image.width()
            self.height = self.image.height()
            changed = True
        if changed:
            self.changed.emit()
        return changed

    @classmethod
    def from_dict(cls, d: dict) -> "ImportLayer":
        path = d.get("path", d.get("file_path", ""))
        name = d.get("name", None)
        layer = cls(file_path=path, name=name)
        layer.update_from_dict(d)
        return layer

    def __repr__(self) -> str:
        return f"<ImportLayer '{self.name}' ({self.width}x{self.height}) pos=({self.x},{self.y})>"


