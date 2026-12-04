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

import numpy as np
from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QImage

from slip.layers.image_math import bgra_view
from slip.layers.properties import Prop
from slip.layers.transform_layer import TransformLayer

TILE_SIZE = 64


class PixelTiles:
    """Sparse premultiplied BGRA pixels (uint8) in TILE_SIZE tiles keyed by tile index."""

    def __init__(self):
        self.tiles: dict[tuple[int, int], np.ndarray] = {}
        self.revision = 0
        self.owner = None  # the DrawLayer showing these pixels; undo re-bakes it

    def keys_overlapping(self, x0: int, y0: int, x1: int, y1: int) -> list[tuple[int, int]]:
        """Tile keys covering the pixel box [x0, x1) x [y0, y1)."""
        return [
            (tile_x, tile_y)
            for tile_y in range(y0 // TILE_SIZE, (y1 - 1) // TILE_SIZE + 1)
            for tile_x in range(x0 // TILE_SIZE, (x1 - 1) // TILE_SIZE + 1)
        ]

    def bounds(self) -> tuple[int, int, int, int] | None:
        """Pixel box (x0, y0, x1, y1) covering every tile, or None when empty."""
        if not self.tiles:
            return None
        xs = [key[0] for key in self.tiles]
        ys = [key[1] for key in self.tiles]
        return min(xs) * TILE_SIZE, min(ys) * TILE_SIZE, (max(xs) + 1) * TILE_SIZE, (max(ys) + 1) * TILE_SIZE

    def tight_bounds(self) -> tuple[int, int, int, int] | None:
        """Pixel box of the non-transparent pixels, or None when nothing is painted."""
        box = self.bounds()
        if box is None:
            return None
        alpha = self.read(*box)[..., 3]
        rows, columns = np.flatnonzero(alpha.any(axis=1)), np.flatnonzero(alpha.any(axis=0))
        if rows.size == 0:
            return None
        return box[0] + int(columns[0]), box[1] + int(rows[0]), box[0] + int(columns[-1]) + 1, box[1] + int(rows[-1]) + 1

    def read(self, x0: int, y0: int, x1: int, y1: int, tiles: dict | None = None) -> np.ndarray:
        """Copy of the pixel box; missing tiles are transparent. `tiles` reads another tile set (a stroke's before)."""
        source = self.tiles if tiles is None else tiles
        pixels = np.zeros((y1 - y0, x1 - x0, 4), dtype=np.uint8)
        for key in self.keys_overlapping(x0, y0, x1, y1):
            tile = source.get(key)
            if tile is None:
                continue
            tile_x0, tile_y0 = key[0] * TILE_SIZE, key[1] * TILE_SIZE
            left, top = max(x0, tile_x0), max(y0, tile_y0)
            right, bottom = min(x1, tile_x0 + TILE_SIZE), min(y1, tile_y0 + TILE_SIZE)
            pixels[top - y0:bottom - y0, left - x0:right - x0] = tile[top - tile_y0:bottom - tile_y0, left - tile_x0:right - tile_x0]
        return pixels

    def write(self, x0: int, y0: int, pixels: np.ndarray):
        """Store a pixel box; tiles are created as needed and dropped when they end up empty."""
        y1, x1 = y0 + pixels.shape[0], x0 + pixels.shape[1]
        for key in self.keys_overlapping(x0, y0, x1, y1):
            tile = self.tiles.get(key)
            if tile is None:
                tile = np.zeros((TILE_SIZE, TILE_SIZE, 4), dtype=np.uint8)
            tile_x0, tile_y0 = key[0] * TILE_SIZE, key[1] * TILE_SIZE
            left, top = max(x0, tile_x0), max(y0, tile_y0)
            right, bottom = min(x1, tile_x0 + TILE_SIZE), min(y1, tile_y0 + TILE_SIZE)
            tile[top - tile_y0:bottom - tile_y0, left - tile_x0:right - tile_x0] = pixels[top - y0:bottom - y0, left - x0:right - x0]
            if tile.any():
                self.tiles[key] = tile
            else:
                self.tiles.pop(key, None)

    def copy_tiles(self, keys) -> dict:
        """The given tiles as copies (None for a tile that does not exist)."""
        return {key: (self.tiles[key].copy() if key in self.tiles else None) for key in keys}

    def put_tiles(self, tiles_by_key: dict):
        """Restore tiles from copy_tiles (None removes the tile) and show the change."""
        for key, tile in tiles_by_key.items():
            if tile is None:
                self.tiles.pop(key, None)
            else:
                self.tiles[key] = tile.copy()
        self.changed()

    def changed(self):
        self.revision += 1
        if self.owner is not None:
            self.owner.pixels_changed()


# Pixel stores by DrawLayer id. Undo can rebuild a deleted draw layer from YAML; the id
# in its YAML finds its unsaved pixels here. Copies (clone) get a new id and store.
_PIXELS_BY_ID: dict[str, PixelTiles] = {}


# ----------------------------------------------------------------------
# Brush geometry (hard-edged pixels)
# ----------------------------------------------------------------------

def disk_footprint(size: int) -> np.ndarray:
    """Boolean (size, size) mask of a round brush: pixels whose centers lie inside the circle."""
    radius = size / 2.0
    centers = np.arange(size) + 0.5 - radius
    return centers[None, :] ** 2 + centers[:, None] ** 2 <= radius * radius + 1e-9


def line_points(x0: int, y0: int, x1: int, y1: int) -> list[tuple[int, int]]:
    """Pixels of the line from (x0, y0) to (x1, y1), both ends included (Bresenham)."""
    points = []
    dx, dy = abs(x1 - x0), -abs(y1 - y0)
    step_x, step_y = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
    error = dx + dy
    while True:
        points.append((x0, y0))
        if x0 == x1 and y0 == y1:
            return points
        doubled = 2 * error
        if doubled >= dy:
            error += dy
            x0 += step_x
        if doubled <= dx:
            error += dx
            y0 += step_y


def stamp_mask(points, size: int) -> tuple[int, int, np.ndarray]:
    """(x0, y0, mask): the brush footprint stamped at every point (the point is the footprint's center pixel)."""
    footprint = disk_footprint(size)
    offset = (size - 1) // 2
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    x0, y0 = min(xs) - offset, min(ys) - offset
    mask = np.zeros((max(ys) - min(ys) + size, max(xs) - min(xs) + size), dtype=bool)
    for x, y in points:
        mask[y - offset - y0:y - offset - y0 + size, x - offset - x0:x - offset - x0 + size] |= footprint
    return x0, y0, mask


def flood_mask(pixels: np.ndarray, seed_x: int, seed_y: int) -> np.ndarray:
    """4-connected region of pixels equal to the seed pixel (scanline fill)."""
    matches = np.all(pixels == pixels[seed_y, seed_x], axis=2)
    filled = np.zeros_like(matches)
    height, width = matches.shape
    pending = [(seed_x, seed_y)]
    while pending:
        x, y = pending.pop()
        if filled[y, x] or not matches[y, x]:
            continue
        row = matches[y]
        left = x
        while left > 0 and row[left - 1]:
            left -= 1
        right = x
        while right < width - 1 and row[right + 1]:
            right += 1
        filled[y, left:right + 1] = True
        for neighbor_y in (y - 1, y + 1):
            if 0 <= neighbor_y < height:
                open_span = matches[neighbor_y, left:right + 1] & ~filled[neighbor_y, left:right + 1]
                # One seed per run of fillable pixels in the neighboring row.
                starts = np.flatnonzero(open_span & ~np.concatenate(([False], open_span[:-1])))
                pending.extend((left + int(start), neighbor_y) for start in starts)
    return filled


def premultiplied_bgra(color: QColor) -> np.ndarray:
    alpha = color.alpha() / 255.0
    return np.array([color.blue() * alpha, color.green() * alpha, color.red() * alpha, color.alpha()])


class Stroke:
    """One paint operation on a PixelTiles. Remembers every tile it touches as it was
    before, so paint composites over the stroke's starting pixels and undo restores them."""

    def __init__(self, pixels: PixelTiles):
        self.pixels = pixels
        self.before: dict = {}

    def paint(self, x0: int, y0: int, mask: np.ndarray, color: QColor | None):
        """Composite `color` over the starting pixels where `mask` is set; None erases them."""
        height, width = mask.shape
        x1, y1 = x0 + width, y0 + height
        for key in self.pixels.keys_overlapping(x0, y0, x1, y1):
            if key not in self.before:
                self.before.update(self.pixels.copy_tiles([key]))
        start = self.pixels.read(x0, y0, x1, y1, tiles=self.before)
        if color is None:
            painted = np.zeros_like(start)
        else:
            source = premultiplied_bgra(color)
            painted = np.round(source + start * (1.0 - source[3] / 255.0)).astype(np.uint8)
        current = self.pixels.read(x0, y0, x1, y1)
        self.pixels.write(x0, y0, np.where(mask[..., None], painted, current))
        self.pixels.changed()

    def reset(self):
        """Back to the pixels the stroke started from (the line tool redraws its preview)."""
        if self.before:
            self.pixels.put_tiles(self.before)

    def after(self) -> dict:
        return self.pixels.copy_tiles(self.before.keys())


class DrawLayer(TransformLayer):
    """Pixels painted on the canvas with the brush, eraser, line and fill tools.

    The drawing is stored in layer space and can extend past the frame in any
    direction. Saving writes it to `textures/` as a PNG cropped to the painted
    pixels (`path`), placed at `origin`."""

    LAYER_TYPE = "Draw"
    ICON_NAME = "layer_draw"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4z"/></svg>'
    CLI_FLAG = "--add_draw"
    MENU_PARENT = ("&Layer",)
    MENU_LABEL = "&Draw Layer"
    MENU_SHORTCUT = None
    REMOVED_PROPERTIES = ("wrap",)  # the drawing is unbounded: there is no outside to wrap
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
