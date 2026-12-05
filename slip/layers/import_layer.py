"""
SLIP Import Layer: Raster image layer with file metadata and modular loader for PNG, JPG, and JPEG.
"""

import os
from PySide6.QtGui import QImage, QImageReader
from PySide6.QtWidgets import QFileDialog
from slip.layers.transform_layer import TransformLayer
from slip.core.image_loader import ImageLoader
from slip.layers.properties import Prop


class ImportLayer(TransformLayer):
    """Layer representing an imported raster image (PNG, JPG, JPEG) with background loading."""

    # Modular Layer Registration Metadata
    LAYER_TYPE = "Import Layer"
    PAIR_FIELDS = {**TransformLayer.PAIR_FIELDS, "size": ("width", "height")}
    YAML_FIELDS = (
        Prop("path", "text", "", "Image file to load, relative to the project or absolute."),
        Prop("file_path", "text", "", "Older spelling of 'path'."),
        Prop("size", "vector2", [0, 0], "Drawn size in pixels as [w, h] (the image resamples to it); "
             "left out, the image's own size."),
    )
    ICON_NAME = "layer_image"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"><rect x="3" y="3" width="18" height="18" rx="2" ry="2"/><circle cx="8.5" cy="8.5" r="1.5" fill="{color}"/><polyline points="21 15 16 10 5 21"/></svg>'
    FILE_EXTENSIONS = (".png", ".jpg", ".jpeg")
    CLI_FLAG = "--import"
    MENU_PARENT = ("&File", "&Import")
    MENU_LABEL = "&Import Layer"
    MENU_SHORTCUT = None

    def __init__(self, file_path: str = "", name: str = None, image: QImage = None):
        layer_name = name or (os.path.basename(file_path) if file_path else "Import Layer")
        super().__init__(name=layer_name)
        self.file_path = file_path

        if image is not None and not image.isNull():
            self.image = image
            self.width = self.image.width()
            self.height = self.image.height()
        elif file_path and os.path.isfile(file_path):
            cached = ImageLoader.instance().get_cached(file_path)
            if cached is not None and not cached.isNull():
                self.image = cached
                self.width = self.image.width()
                self.height = self.image.height()
            else:
                img = QImage(file_path)
                if not img.isNull():
                    self.image = img
                    self.width = img.width()
                    self.height = img.height()
                    try:
                        mtime = os.path.getmtime(file_path)
                    except OSError:
                        mtime = 0
                    ImageLoader.instance()._cache[os.path.abspath(file_path)] = (mtime, img)
                else:
                    self.image = QImage()
                    self.width = 0
                    self.height = 0
        else:
            self.image = QImage()
            self.width = 0
            self.height = 0

    @property
    def is_valid(self) -> bool:
        return (not self.image.isNull()) or (bool(self.file_path) and os.path.isfile(self.file_path))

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


    def clone(self) -> "ImportLayer":
        new_l = super().clone()
        new_l.file_path = self.file_path
        return new_l

    def to_dict(self) -> dict:
        d = super().to_dict()
        d["type"] = "import"
        d["path"] = self.file_path
        if (self.width, self.height) != self._native_dimensions():
            d["size"] = [int(self.width), int(self.height)]
        return d

    def update_from_dict(self, d: dict) -> bool:
        changed = super().update_from_dict(d)
        new_path = d.get("path", d.get("file_path", None))
        if new_path and new_path != self.file_path and os.path.isfile(new_path):
            self.file_path = new_path
            cached = ImageLoader.instance().get_cached(new_path)
            if cached is not None and not cached.isNull():
                self.image = cached
                self.width = cached.width()
                self.height = cached.height()
                changed = True
            else:
                img = QImage(new_path)
                if not img.isNull():
                    self.image = img
                    self.width = img.width()
                    self.height = img.height()
                    try:
                        mtime = os.path.getmtime(new_path)
                    except OSError:
                        mtime = 0
                    ImageLoader.instance()._cache[os.path.abspath(new_path)] = (mtime, img)
                    changed = True
        size = d.get("size")
        width, height = (int(size[0]), int(size[1])) if size else self._native_dimensions()
        if (width, height) != (self.width, self.height):
            self.width, self.height = width, height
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


