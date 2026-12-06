"""
SLIP Procedural Layer: a layer computed per pixel from layer-local coordinates.

A subclass gives its color twice with the same formula: `generate` in NumPy for
the CPU and `vec4 generate(vec2 local, vec2 frame_size)` in its GENERATOR_SHADER
(after its GENERATOR_LIBRARY, if any) for the GPU. Both evaluate the layer at
each canvas pixel through the layer's transform, so rotation and scale stay
sharp and CPU and GPU agree. FilledShapeLayer builds shapes on top of this.

GPU: slip/core/gpu_engine.py (_GENERATOR_HEAD / _GENERATOR_MAIN) binds every
`u_<name>` uniform the shaders declare from the Prop `name`.
"""

import math

import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from slip.layers.blend import paint_blended
from slip.layers.image_math import bgra_view
from slip.layers.properties import Prop
from slip.layers.transform_layer import TransformLayer
from slip.ui.field_editors import Vector2Edit
from slip.ui.theme import COLOR_TEXT_SECONDARY
from slip.ui.inspector_widgets import (
    inspector_header, inspector_property_rows, inspector_row, make_reset_btn, make_vector_bindable,
)


UNBOUNDED = "Unbounded"  # frame_wrap() of a layer generated everywhere (no clip, no tiling)


def wrap_coordinates(local_x, local_y, frame_w: float, frame_h: float, mode: str):
    """Layer-local points folded into the frame for Repeat / Mirror (mirrors wrap_local in frame_wrap.glsl)."""
    if mode == "Repeat":
        return np.mod(local_x, frame_w), np.mod(local_y, frame_h)
    if mode == "Mirror":
        return (frame_w - np.abs(np.mod(local_x, 2.0 * frame_w) - frame_w),
                frame_h - np.abs(np.mod(local_y, 2.0 * frame_h) - frame_h))
    return local_x, local_y


class ProceduralLayer(TransformLayer):
    """A layer generated from layer-local coordinates; its size defaults to the parent frame (the canvas)."""

    GENERATOR_LIBRARY = ""  # optional shader file placed before GENERATOR_SHADER (shared by a family of layers)
    GENERATOR_SHADER = ""  # file in slip/layers/shaders/ defining generate(local, frame_size), or what the library needs

    PAIR_FIELDS = {**TransformLayer.PAIR_FIELDS, "size": ("width", "height")}
    YAML_FIELDS = (
        Prop("size", "vector2", [0, 0], "Size in pixels as [w, h]; 0 on an axis uses the parent's size (the canvas)."),
    )

    def __init__(self, name: str = "Procedural"):
        super().__init__(name=name)
        self._image_cache_key = None
        self._image_cache = QImage()

    def generate(self, local_x: np.ndarray, local_y: np.ndarray, frame_w: float, frame_h: float,
                 pixels_per_unit: float) -> np.ndarray:
        """Premultiplied RGBA (0..1, last axis) at layer-local points."""
        raise NotImplementedError(f"{type(self).__name__} must define generate")

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------

    def has_frame(self) -> bool:
        """False for a layer generated everywhere (infinite noise): no size, no wrap."""
        return True

    def frame_size(self, parent_w: float, parent_h: float) -> tuple[float, float]:
        if not self.has_frame():
            return float(parent_w), float(parent_h)
        return float(self.width or parent_w), float(self.height or parent_h)

    def frame_wrap(self) -> str:
        """The wrap actually applied: `wrap`, or UNBOUNDED when there is no frame."""
        return self.wrap if self.has_frame() else UNBOUNDED

    def pixels_per_unit(self, parent_w: float, parent_h: float) -> float:
        """Canvas pixels per layer pixel (shapes antialias over one canvas pixel)."""
        transform = self.local_to_parent(parent_w, parent_h)
        return math.sqrt(abs(transform.m11() * transform.m22() - transform.m12() * transform.m21())) or 1.0

    def local_coordinates(self, parent_w: int, parent_h: int) -> tuple[np.ndarray, np.ndarray]:
        """Layer-local position of every parent pixel center, each shaped (parent_h, parent_w)."""
        to_local = self.local_to_parent(parent_w, parent_h).inverted()[0]
        xs = np.arange(parent_w, dtype=np.float64)[None, :] + 0.5
        ys = np.arange(parent_h, dtype=np.float64)[:, None] + 0.5
        return (
            to_local.m11() * xs + to_local.m21() * ys + to_local.m31(),
            to_local.m12() * xs + to_local.m22() * ys + to_local.m32(),
        )

    # ------------------------------------------------------------------
    # CPU rendering (the oracle for the GPU generator pass)
    # ------------------------------------------------------------------

    def layer_image(self, parent_w: int, parent_h: int) -> QImage:
        """The layer over the whole parent, premultiplied, before opacity and blending (cached)."""
        transform = self.local_to_parent(parent_w, parent_h)
        key = (
            parent_w, parent_h, self.frame_size(parent_w, parent_h),
            tuple(getattr(transform, name)() for name in ("m11", "m12", "m21", "m22", "m31", "m32")),
            tuple(_hashable(getattr(self, spec.name)) for spec in self.property_specs()),
        )
        if key != self._image_cache_key:
            image = QImage(parent_w, parent_h, QImage.Format_ARGB32_Premultiplied)
            image.fill(Qt.transparent)
            frame_w, frame_h = self.frame_size(parent_w, parent_h)
            if frame_w > 0 and frame_h > 0:
                rgba = self.wrapped_rgba(parent_w, parent_h, frame_w, frame_h)
                bgra_view(image)[:] = np.clip(rgba[..., (2, 1, 0, 3)] * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)
            self._image_cache_key, self._image_cache = key, image
        return self._image_cache

    def wrapped_rgba(self, parent_w: int, parent_h: int, frame_w: float, frame_h: float) -> np.ndarray:
        """generate() at every parent pixel with the frame wrap applied (mirrors _GENERATOR_MAIN)."""
        local_x, local_y = self.local_coordinates(parent_w, parent_h)
        mode = self.frame_wrap()
        rgba = self.generate(*wrap_coordinates(local_x, local_y, frame_w, frame_h, mode), frame_w, frame_h,
                             self.pixels_per_unit(parent_w, parent_h))
        if mode == "Clip":
            inside = (local_x >= 0.0) & (local_x < frame_w) & (local_y >= 0.0) & (local_y < frame_h)
            rgba = rgba * inside[..., None]
        return rgba

    def render(self, target: QImage, render_child_fn=None):
        image = self.layer_image(target.width(), target.height())
        paint_blended(target, self.blend_mode, self.opacity, lambda painter: painter.drawImage(0, 0, image))

    def frame_image(self, parent_w: float, parent_h: float) -> None:
        """Generated per canvas pixel, not drawn from a frame image."""
        return None

    # ------------------------------------------------------------------
    # Inspector
    # ------------------------------------------------------------------

    def create_inspector_widget(self, parent=None) -> QWidget:
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(inspector_header(self.LAYER_TYPE))

        # Size: 0 follows the parent frame; the fields show the resolved size.
        size_edit = Vector2Edit(suffix=" px", single_step=1.0, min_val=0.0, max_val=16384.0, x_label="W", y_label="H")
        def reset_size():
            self.width = self.height = 0
            self.clear_override("size")
            sync_size()
            self.changed.emit()

        size_reset = make_reset_btn(reset_size, "Reset Size to the canvas")

        def document_size():
            tree = getattr(widget.window(), "layer_tree", None)
            return (tree.width, tree.height) if tree is not None else (0, 0)

        def sync_size():
            size_edit.blockSignals(True)
            size_edit.set_values(*self.frame_size(*document_size()))
            size_edit.blockSignals(False)
            size_reset.setVisible(self.is_overridden("size"))

        def set_size(width, height):
            doc_w, doc_h = document_size()
            # The axis not edited still shows the canvas size: it keeps following the canvas.
            self.width = 0 if int(round(width)) == doc_w and self.width == 0 else int(round(width))
            self.height = 0 if int(round(height)) == doc_h and self.height == 0 else int(round(height))
            sync_size()
            self.changed.emit()

        def pin_axis(axis: int):
            """Typing an axis pins it, even to the canvas size."""
            if axis == 0:
                self.width = int(round(size_edit.spin_x.value()))
            else:
                self.height = int(round(size_edit.spin_y.value()))
            self.mark_override("size")
            sync_size()
            self.changed.emit()

        size_edit.valueChanged.connect(set_size)
        size_edit.userEdited.connect(pin_axis)
        make_vector_bindable(size_edit, self, "size")
        size_spec = next(spec for spec in self.yaml_field_specs() if spec.name == "size")
        size_row = inspector_row("Size", size_edit, size_reset, size_spec.description)
        layout.addWidget(size_row)
        QTimer.singleShot(0, widget, sync_size)  # needs the window; dropped if the widget is gone first

        def show_size_row():  # infinite noise has no frame to size
            size_row.setVisible(self.has_frame())

        def disconnect_size_row():
            try:
                self.changed.disconnect(show_size_row)
            except (RuntimeError, TypeError):
                pass

        show_size_row()
        self.changed.connect(show_size_row)
        widget.destroyed.connect(disconnect_size_row)
        transform_names = {spec.name for spec in TransformLayer.property_specs()}
        shape_specs = tuple(spec for spec in self.property_specs() if spec.name not in transform_names)
        # Lists (polygon points) are edited on the canvas: show how instead of a field.
        for spec in shape_specs:
            if spec.kind == "list":
                note = QLabel(f"{spec.display_label}: {spec.description}")
                note.setWordWrap(True)
                note.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 11px;")
                layout.addWidget(note)
        layout.addWidget(inspector_property_rows(self, tuple(s for s in shape_specs if s.kind != "list"), widget))
        layout.addWidget(super().create_inspector_widget(parent=widget, show_size=False))
        return widget

    # ------------------------------------------------------------------
    # Serialization (size is the frame: 0 on an axis follows the parent)
    # ------------------------------------------------------------------

    def clone(self) -> "ProceduralLayer":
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


def premultiplied_rgba(color: QColor) -> np.ndarray:
    alpha = color.alphaF()
    return np.array([color.redF() * alpha, color.greenF() * alpha, color.blueF() * alpha, alpha])


def _hashable(value):
    return value.rgba() if isinstance(value, QColor) else value if not isinstance(value, list) else tuple(value)
