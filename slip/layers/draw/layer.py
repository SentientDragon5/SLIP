"""
SLIP Draw Layer: pixels painted on the canvas, stored in layer space.

Pixels live in 64x64 tiles created where something is painted (the MyPaint and
Krita approach), so a drawing can grow past the canvas in any direction. Layer
pixel (0, 0) is the top left of the layer's frame; the frame is pinned to the
canvas size when the layer is made, so resizing the canvas later does not move
the drawing. Painting happens in `Stroke`s: each remembers the tiles it touched
as they were before, which makes painting composite over the stroke's starting
pixels (no build-up where a stroke crosses itself) and is the stroke's undo.

Rendering never reads the tiles: after every change the tiles are baked into
`image` (a new QImage placed at `image_origin` in layer pixels), so the render
thread's snapshot holds pixels nobody mutates.
"""


import os
import uuid

from PySide6.QtCore import QRectF
from PySide6.QtGui import QImage

from slip.layers.draw.pixels import _PIXELS_BY_ID, PixelTiles
from slip.layers.draw.tools import BrushTool, EraserTool, FillTool, LineTool
from slip.layers.image_math import bgra_view
from slip.layers.properties import Prop
from slip.layers.transform_layer import TransformLayer


class DrawLayer(TransformLayer):
    """Pixels painted on the canvas with the brush, eraser, line and fill tools.

    The drawing is stored in layer space and can extend past the frame in any
    direction. Saving writes it to `textures/` as a PNG cropped to the painted
    pixels (`path`), placed at `origin`.
    """

    LAYER_TYPE = "Draw"
    ICON_NAME = "layer_draw"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4z"/></svg>'
    CLI_FLAG = "--add_draw"
    MENU_PARENT = ("&Layer",)
    MENU_LABEL = "&Draw Layer"
    MENU_SHORTCUT = None
    REMOVED_PROPERTIES = ("wrap",)  # the drawing is unbounded: there is no outside to wrap
    SEARCH_TERMS = ("paint", "paint layer")
    CANVAS_TOOLS = (BrushTool, EraserTool, LineTool, FillTool)
    PAIR_FIELDS = {**TransformLayer.PAIR_FIELDS, "size": ("width", "height")}
    YAML_FIELDS = (
        Prop("size", "vector2", [0, 0], "Frame size in pixels as [w, h] (set to the canvas size when the layer "
             "is made); pivot and anchors refer to it. The drawing may extend past it."),
        Prop("path", "text", "", "PNG holding the saved pixels (written to textures/ on save)."),
        Prop("origin", "vector2", [0, 0], "Layer pixel where the top left of the saved PNG goes."),
        Prop("id", "text", "", "Identifies the layer's pixels in memory, so undo can bring back unsaved painting. "
             "Written automatically."),
    )

    def __init__(self, name: str = "Draw"):
        super().__init__(name=name)
        self.file_path = ""
        self.origin = [0, 0]
        self.image = QImage()
        self.image_origin = (0, 0)
        self.id = uuid.uuid4().hex
        self._adopt(PixelTiles())

    @classmethod
    def create_layer(cls, parent_widget=None):
        """A transparent layer whose frame is the current canvas."""
        layer = cls()
        tree = getattr(parent_widget, "layer_tree", None)
        if tree is not None:
            layer.pin_frame(tree.width, tree.height)
        return layer

    def _adopt(self, pixels: PixelTiles):
        self.pixels = pixels
        pixels.owner = self
        _PIXELS_BY_ID[self.id] = pixels
        self._bake()

    # ------------------------------------------------------------------
    # Frame and pixels
    # ------------------------------------------------------------------

    def frame_size(self, parent_w: float, parent_h: float) -> tuple[float, float]:
        return float(self.width or parent_w), float(self.height or parent_h)

    def pin_frame(self, parent_w: int, parent_h: int):
        """Fix the frame to the parent's size (until then it follows the parent)."""
        if self.width == 0 and parent_w > 0 and parent_h > 0:
            self.width, self.height = int(parent_w), int(parent_h)

    def image_rect(self, parent_w: float, parent_h: float) -> QRectF:
        return QRectF(self.image_origin[0], self.image_origin[1], self.image.width(), self.image.height())

    def frame_image(self, parent_w: float, parent_h: float) -> QImage:
        return self.image

    def pixels_changed(self):
        self._bake()
        self.changed.emit()

    def _bake(self):
        """Tiles -> a new QImage over their bounds (never mutated afterwards: render snapshots share it)."""
        box = self.pixels.bounds()
        if box is None:
            self.image, self.image_origin = QImage(), (0, 0)
        else:
            image = QImage(box[2] - box[0], box[3] - box[1], QImage.Format_ARGB32_Premultiplied)
            bgra_view(image)[:] = self.pixels.read(*box)
            self.image, self.image_origin = image, (box[0], box[1])
        self.texture_key = ("draw", self.id, self.pixels.revision)  # the GPU re-uploads only on change

    def _load_png(self, path: str, origin):
        image = QImage(path)
        if image.isNull():
            raise ValueError(f"Draw layer '{self.name}': cannot read {path}")
        image = image.convertToFormat(QImage.Format_ARGB32_Premultiplied)
        pixels = PixelTiles()
        pixels.write(int(origin[0]), int(origin[1]), bgra_view(image).copy())
        self._adopt(pixels)

    def save_png(self, directory: str) -> bool:
        """Write the painted pixels, cropped, to `directory`; sets `path` and `origin`. False when empty."""
        box = self.pixels.tight_bounds()
        if box is None:
            self.file_path, self.origin = "", [0, 0]  # erased: nothing to load next time
            return False
        image = QImage(box[2] - box[0], box[3] - box[1], QImage.Format_ARGB32_Premultiplied)
        bgra_view(image)[:] = self.pixels.read(*box)
        safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in self.name) or "draw"
        path = os.path.join(directory, f"{safe_name}_{self.id[:8]}.png")
        if not image.save(path):
            raise OSError(f"Could not write {path}")
        self.file_path, self.origin = path, [box[0], box[1]]
        return True

    # ------------------------------------------------------------------
    # Serialization
    # ------------------------------------------------------------------

    def clone(self) -> "DrawLayer":
        new_l = super().clone()
        new_l.width, new_l.height = self.width, self.height
        copy = PixelTiles()
        copy.tiles = {key: tile.copy() for key, tile in self.pixels.tiles.items()}
        new_l._adopt(copy)
        return new_l

    def to_dict(self) -> dict:
        d = super().to_dict()
        d["type"] = "draw"
        if self.width or self.height:
            d["size"] = [int(self.width), int(self.height)]
        if self.file_path:
            d["path"] = self.file_path
            d["origin"] = [int(self.origin[0]), int(self.origin[1])]
        d["id"] = self.id
        return d

    def update_from_dict(self, d: dict) -> bool:
        changed = super().update_from_dict(d)
        size = d.get("size", [0, 0])
        if [int(size[0]), int(size[1])] != [self.width, self.height]:
            self.width, self.height = int(size[0]), int(size[1])
            changed = True
        layer_id = str(d.get("id", "")) or self.id
        path, origin = d.get("path", ""), d.get("origin", [0, 0])
        if layer_id != self.id:
            if _PIXELS_BY_ID.get(self.id) is self.pixels:
                del _PIXELS_BY_ID[self.id]
            self.id = layer_id
            remembered = _PIXELS_BY_ID.get(layer_id)
            if remembered is None:
                _PIXELS_BY_ID[layer_id] = self.pixels
            else:
                self._adopt(remembered)  # undo of a deletion: the unsaved pixels are still here
                self.file_path, self.origin = path, list(origin)
                return True
            changed = True
        if path and (path != self.file_path or list(origin) != list(self.origin)) and not self.pixels.tiles:
            self._load_png(path, origin)
            changed = True
        self.file_path, self.origin = path, list(origin)
        return changed

    def __repr__(self) -> str:
        return f"<DrawLayer '{self.name}' tiles={len(self.pixels.tiles)}>"
