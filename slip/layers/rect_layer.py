"""
SLIP Rect Layer: a filled rectangle with beveled (chamfered) or rounded corners.
"""

import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QVBoxLayout, QWidget

from slip.layers.image_math import bgra_view
from slip.layers.properties import Prop
from slip.layers.transform_layer import TransformLayer
from slip.ui.field_editors import Vector2Edit
from slip.ui.inspector_widgets import inspector_header, inspector_property_rows, inspector_row, make_reset_btn

BEVEL_SHAPES = ("Chamfer", "Round")


def rect_coverage(width: int, height: int, bevel: float, bevel_shape: str) -> np.ndarray:
    """Anti-aliased coverage (0..1, shape height x width) of a box filling the frame,
    with its corners cut straight (Chamfer) or rounded (Round) by `bevel` pixels.
    Signed distance at each pixel center; one pixel of falloff across the edge."""
    half = np.array([width / 2.0, height / 2.0])
    bevel = float(np.clip(bevel, 0.0, half.min()))
    xs = np.abs(np.arange(width) + 0.5 - half[0])[None, :]
    ys = np.abs(np.arange(height) + 0.5 - half[1])[:, None]
    if bevel_shape == "Round":
        qx, qy = xs - (half[0] - bevel), ys - (half[1] - bevel)
        outside = np.hypot(np.maximum(qx, 0.0), np.maximum(qy, 0.0))
        distance = outside + np.minimum(np.maximum(qx, qy), 0.0) - bevel
    elif bevel_shape == "Chamfer":
        dx, dy = xs - half[0], ys - half[1]
        distance = np.maximum(np.maximum(dx, dy), (dx + dy + bevel) / np.sqrt(2.0))
    else:
        raise ValueError(f"bevel_shape must be one of {', '.join(BEVEL_SHAPES)}, got {bevel_shape!r}")
    return np.clip(0.5 - distance, 0.0, 1.0)


class RectLayer(TransformLayer):
    """A filled rectangle; its size defaults to the parent frame (the canvas)."""

    LAYER_TYPE = "Rect"
    ICON_NAME = "layer_rect"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round"><path d="M7 4h10l3 3v10l-3 3H7l-3-3V7z"/></svg>'
    CLI_FLAG = "--add_rect"
    MENU_PARENT = ("&Layer",)
    MENU_LABEL = "&Rect Layer"
    MENU_SHORTCUT = None
    PROPERTIES = (
        Prop("color", "color", "#FFFFFF", "Fill color."),
        Prop("bevel", "float", 0.0, "Size of the corner cut in pixels (clamped to half the short side).",
             min=0.0, max=10000.0, step=1.0, suffix=" px"),
        Prop("bevel_shape", "choice", "Chamfer", "Chamfer cuts the corners straight; Round rounds them.",
             choices=BEVEL_SHAPES),
    )
    YAML_FIELDS = (
        Prop("size", "vector2", [0, 0], "Size in pixels as [w, h]; 0 on an axis uses the parent's size (the canvas)."),
    )

    def __init__(self, name: str = "Rect"):
        super().__init__(name=name)
        self.color = QColor("#FFFFFF")
        self.bevel = 0.0
        self.bevel_shape = "Chamfer"
        self._image_cache_key = None
        self._image_cache = QImage()

    def frame_size(self, parent_w: float, parent_h: float) -> tuple[float, float]:
        return float(self.width or parent_w), float(self.height or parent_h)

    def frame_image(self, parent_w: float, parent_h: float) -> QImage:
        """The rect drawn at its frame size (cached until a setting changes)."""
        frame_w, frame_h = (max(0, int(round(v))) for v in self.frame_size(parent_w, parent_h))
        key = (frame_w, frame_h, self.color.rgba(), self.bevel, self.bevel_shape)
        if key != self._image_cache_key:
            image = QImage(frame_w, frame_h, QImage.Format_ARGB32_Premultiplied)
            image.fill(Qt.transparent)
            if frame_w > 0 and frame_h > 0:
                coverage = rect_coverage(frame_w, frame_h, self.bevel, self.bevel_shape)[..., None]
                straight = np.array([self.color.blue(), self.color.green(), self.color.red(), 255.0])
                alpha = coverage * (self.color.alpha() / 255.0)
                bgra_view(image)[:] = np.rint(straight * alpha).astype(np.uint8)
            self._image_cache_key, self._image_cache = key, image
        return self._image_cache

    def create_inspector_widget(self, parent=None) -> QWidget:
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(inspector_header("Rect"))

        # Size: 0 follows the parent frame; the fields show the resolved size.
        size_edit = Vector2Edit(suffix=" px", single_step=1.0, min_val=0.0, max_val=16384.0, x_label="W", y_label="H")
        size_reset = make_reset_btn(lambda: set_size(0, 0), "Reset Size to the canvas")

        def document_size():
            tree = getattr(widget.window(), "layer_tree", None)
            return (tree.width, tree.height) if tree is not None else (0, 0)

        def sync_size():
            size_edit.blockSignals(True)
            size_edit.set_values(*self.frame_size(*document_size()))
            size_edit.blockSignals(False)
            size_reset.setVisible(self.width != 0 or self.height != 0)

        def set_size(width, height):
            doc_w, doc_h = document_size()
            # Typing the canvas size back keeps following the canvas.
            self.width = 0 if int(round(width)) == doc_w else int(round(width))
            self.height = 0 if int(round(height)) == doc_h else int(round(height))
            sync_size()
            self.changed.emit()

        size_edit.valueChanged.connect(set_size)
        layout.addWidget(inspector_row("Size", size_edit, size_reset, self.yaml_field_specs()[-1].description))
        QTimer.singleShot(0, widget, sync_size)  # needs the window; dropped if the widget is gone first
        layout.addWidget(inspector_property_rows(self, self.PROPERTIES, widget))
        layout.addWidget(super().create_inspector_widget(parent=widget, show_size=False))
        return widget

    def clone(self) -> "RectLayer":
        new_l = super().clone()
        new_l.width, new_l.height = self.width, self.height
        return new_l

    def to_dict(self) -> dict:
        d = super().to_dict()
        if self.width or self.height:
            d["size"] = [self.width, self.height]
        return d

    def update_from_dict(self, d: dict) -> bool:
        changed = super().update_from_dict(d)
        size = d.get("size", [0, 0])
        width, height = (size, size) if isinstance(size, (int, float)) else size
        if (int(width), int(height)) != (self.width, self.height):
            self.width, self.height = int(width), int(height)
            changed = True
            self.changed.emit()
        return changed
