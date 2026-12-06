"""
SLIP Transform Layer: Abstract Base Class for Layers with Dimensions and Transform.
"""

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QImage, QPainter, QTransform
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QMessageBox
from slip.layers.base_layer import BaseLayer
from slip.layers.blend import paint_blended
from slip.ui.canvas_tools import CanvasTool
from slip.ui.field_editors import DraggableDoubleSpinBox, Vector2Edit
from slip.ui.inspector_widgets import (
    FieldOverride, inspector_header, inspector_property_rows, inspector_row, make_bindable, make_vector_bindable,
    make_reset_btn, reset_field, track_override
)
from slip.layers.properties import Prop
from slip.ui.theme import COLOR_TEXT_SECONDARY


WRAP_MODES = ("Clip", "Repeat", "Mirror")  # outside the frame; the order is the GPU index (shaders/frame_wrap.glsl)



class MoveTool(CanvasTool):
    """Move, scale and rotate the selected layer with the transform gizmo (the canvas
    handles the mouse)."""

    NAME, LABEL, SHORTCUT = "move", "Move", "V"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="5 9 2 12 5 15"/><polyline points="9 5 12 2 15 5"/><polyline points="15 19 12 22 9 19"/><polyline points="19 9 22 12 19 15"/><line x1="2" y1="12" x2="22" y2="12"/><line x1="12" y1="2" x2="12" y2="22"/></svg>'
    TAKES_INPUT = False

class TransformLayer(BaseLayer):
    """Abstract base layer with inherent dimensions, position, scale, and rotation."""
    PAIR_FIELDS = {"position": ("x", "y"), "scale": ("scale_x", "scale_y")}
    CANVAS_TOOLS = (MoveTool,)
    PROPERTIES = (
        Prop("x", "float", 0.0, "Horizontal offset in pixels. Usually written as position: [x, y].", suffix=" px"),
        Prop("y", "float", 0.0, "Vertical offset in pixels. Usually written as position: [x, y].", suffix=" px"),
        Prop("scale_x", "float", 1.0, "Horizontal scale. Usually written as scale: [x, y].", min=0.01, max=1000.0),
        Prop("scale_y", "float", 1.0, "Vertical scale. Usually written as scale: [x, y].", min=0.01, max=1000.0),
        Prop("rotation", "float", 0.0, "Rotation in degrees.", min=-360.0, max=360.0, suffix=" deg"),
        Prop("pivot", "vector2", [0.5, 0.5],
             "Point of the layer that position places and that rotation and scale turn around, "
             "as a fraction of its size: [0, 0] top left, [1, 1] bottom right."),
        Prop("anchor_min", "vector2", [0.5, 0.5],
             "Top-left anchor on the parent (the canvas, or the frame of the group the layer is in) "
             "as a fraction of its size. Equal to anchor_max on an axis: position is measured from that point."),
        Prop("anchor_max", "vector2", [0.5, 0.5],
             "Bottom-right anchor on the parent. Different from anchor_min on an axis: the layer stretches "
             "to span the anchors on that axis (scale multiplies the span) and the pivot is placed between them."),
        Prop("wrap", "choice", "Clip",
             "What shows outside the layer's frame: Clip shows nothing, Repeat tiles the frame, "
             "Mirror tiles it flipped back and forth (ping-pong).", choices=WRAP_MODES),
    )
    YAML_FIELDS = (
        Prop("position", "vector2", [0.0, 0.0], "Offset in pixels as [x, y]."),
        Prop("scale", "vector2", [1.0, 1.0], "Scale as [x, y], or one number for both."),
    )

    def __init__(self, name: str = "Transform Layer"):
        super().__init__(name=name)
        self.width = 0
        self.height = 0
        self.x = 0.0
        self.y = 0.0
        self.scale_x = 1.0
        self.scale_y = 1.0
        self.rotation = 0.0  # Degrees
        self.pivot = [0.5, 0.5]
        self.anchor_min = [0.5, 0.5]
        self.anchor_max = [0.5, 0.5]
        self.wrap = "Clip"

    # ------------------------------------------------------------------
    # Layout: the one place that maps layer pixels onto the parent
    # ------------------------------------------------------------------

    # Whether the frame is the layer's own, so the canvas handles resize it (width / height)
    # instead of scaling; False for a frame taken from elsewhere (a group's is its parent's).
    FRAME_RESIZABLE = True

    def frame_size(self, parent_w: float, parent_h: float) -> tuple[float, float]:
        """Size of the layer's local pixel frame (its image), before scale."""
        return float(self.width), float(self.height)

    def resize_frame(self, width: int, height: int):
        """Set the frame to whole pixels (the canvas handles); what the content does with it is
        the layer's: an image resamples, a shape regenerates, text wraps at the width."""
        self.width, self.height = int(width), int(height)

    def content_rect(self, parent_w: float, parent_h: float) -> QRectF:
        """Area of the local frame that holds content (the gizmo box and snap edges)."""
        frame_w, frame_h = self.frame_size(parent_w, parent_h)
        return QRectF(0.0, 0.0, frame_w, frame_h)

    def frame_image(self, parent_w: float, parent_h: float) -> QImage | None:
        """Pixels drawn over the local frame: the raster image, or one a procedural
        layer generates. The GPU draws any layer that has one as a textured quad."""
        return getattr(self, "image", None)

    def pivot_in_parent(self, parent_w: float, parent_h: float) -> QPointF:
        """Where the pivot sits on the parent: its anchor point plus position."""
        anchor_x = _lerp(self.anchor_min[0], self.anchor_max[0], self.pivot[0]) * parent_w
        anchor_y = _lerp(self.anchor_min[1], self.anchor_max[1], self.pivot[1]) * parent_h
        return QPointF(anchor_x + self.x, anchor_y + self.y)

    def scale_about_pivot(self, parent_w: float, parent_h: float) -> QTransform:
        """Local pixels -> unrotated offsets from the pivot: moves the pivot to the
        origin, then scales (stretched axes span the anchors, times scale)."""
        frame_w, frame_h = self.frame_size(parent_w, parent_h)
        scale_x = self.scale_x * _stretch(self.anchor_min[0], self.anchor_max[0], parent_w, frame_w)
        scale_y = self.scale_y * _stretch(self.anchor_min[1], self.anchor_max[1], parent_h, frame_h)
        return QTransform.fromTranslate(-self.pivot[0] * frame_w, -self.pivot[1] * frame_h) * QTransform.fromScale(scale_x, scale_y)

    def local_to_parent(self, parent_w: float, parent_h: float) -> QTransform:
        """Layer-local pixels (0..frame) -> parent pixels. Every renderer, the GPU quad,
        the gizmo and snapping use this, so they cannot disagree."""
        pivot = self.pivot_in_parent(parent_w, parent_h)
        rotation = QTransform()
        rotation.rotate(self.rotation)
        return self.scale_about_pivot(parent_w, parent_h) * rotation * QTransform.fromTranslate(pivot.x(), pivot.y())

    def parent_rect(self, parent_w: float, parent_h: float) -> QRectF:
        """Axis-aligned bounds of the layer's content on the parent."""
        return self.local_to_parent(parent_w, parent_h).mapRect(self.content_rect(parent_w, parent_h))

    def set_position(self, x: float, y: float):
        self.x = float(x)
        self.y = float(y)
        self.changed.emit()

    def set_scale(self, sx: float, sy: float):
        self.scale_x = float(sx)
        self.scale_y = float(sy)
        self.changed.emit()

    def set_rotation(self, deg: float):
        self.rotation = float(deg)
        self.changed.emit()

    def create_inspector_widget(self, parent=None, show_size: bool = True, show_layout: bool = True) -> QWidget:
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(inspector_header("Transform"))

        # Position
        pos_edit = Vector2Edit(suffix=" px", single_step=1.0)
        pos_edit.set_values(self.x, self.y)
        pos_override = FieldOverride(self, "position")
        pos_reset = make_reset_btn(lambda: reset_field(
            lambda: (pos_edit.set_values(0, 0), on_pos(0, 0)), pos_override, show_pos), "Reset Position")
        show_pos = track_override(pos_reset, pos_edit.userEdited, pos_override, None)

        def on_pos(x, y):
            if getattr(widget, "_internal_updating", False):
                return
            self.set_position(x, y)
            show_pos()

        pos_edit.valueChanged.connect(on_pos)
        make_vector_bindable(pos_edit, self, "position")
        layout.addWidget(inspector_row("Position", pos_edit, pos_reset))

        # Rotation
        rot_spin = DraggableDoubleSpinBox()
        rot_spin.setRange(-360.0, 360.0)
        rot_spin.setSingleStep(1.0)
        rot_spin.setDecimals(1)
        rot_spin.setValue(self.rotation)
        rot_spin.setSuffix(" deg")
        rot_override = FieldOverride(self, "rotation")
        rot_reset = make_reset_btn(lambda: reset_field(
            lambda: (rot_spin.setValue(0.0), on_rot(0.0)), rot_override, show_rot), "Reset Rotation")
        show_rot = track_override(rot_reset, rot_spin.userEdited, rot_override, None)

        def on_rot(deg):
            if getattr(widget, "_internal_updating", False):
                return
            self.set_rotation(deg)
            show_rot()

        rot_spin.valueChanged.connect(on_rot)
        make_bindable(rot_spin, (self, "rotation"))
        layout.addWidget(inspector_row("Rotation", rot_spin, rot_reset))

        # Scale
        scale_edit = Vector2Edit(single_step=0.1, has_link=True, min_val=0.01, max_val=1000.0)
        scale_edit.set_values(self.scale_x, self.scale_y)
        scale_override = FieldOverride(self, "scale")
        scale_reset = make_reset_btn(lambda: reset_field(
            lambda: (scale_edit.set_values(1, 1), on_scale(1, 1)), scale_override, show_scale), "Reset Scale")
        show_scale = track_override(scale_reset, scale_edit.userEdited, scale_override, None)

        def on_scale(sx, sy):
            if getattr(widget, "_internal_updating", False):
                return
            self.set_scale(sx, sy)
            show_scale()

        scale_edit.valueChanged.connect(on_scale)
        make_vector_bindable(scale_edit, self, "scale")
        layout.addWidget(inspector_row("Scale", scale_edit, scale_reset))

        layout_rows = []
        if show_layout:
            from slip.ui.inspector_widgets import anchor_preset_row, fraction_pair_row

            layout_rows = [
                fraction_pair_row(self, "pivot", "Pivot"),
                fraction_pair_row(self, "anchor_min", "Anchor Min"),
                fraction_pair_row(self, "anchor_max", "Anchor Max"),
            ]
            layout.addWidget(anchor_preset_row(self))
            for row in layout_rows:
                layout.addWidget(row)
        wrap_specs = tuple(spec for spec in self.property_specs() if spec.name == "wrap")  # crop removes it
        if wrap_specs:
            layout.addWidget(inspector_property_rows(self, wrap_specs, widget))

        # Size (editable for raster layers: width/height resample the source)
        if show_size:
            native_w, native_h = self._native_dimensions()
            if native_w > 0 and native_h > 0:
                size_edit = Vector2Edit(suffix=" px", single_step=1.0, has_link=True, min_val=1.0, max_val=16384.0)
                size_edit.set_values(self.width, self.height)
                size_override = FieldOverride(self, "size")
                size_reset = make_reset_btn(lambda: reset_field(
                    lambda: (size_edit.set_values(native_w, native_h), on_size(native_w, native_h)),
                    size_override, show_size_reset), "Reset Size")
                show_size_reset = track_override(size_reset, size_edit.userEdited, size_override, None)

                def on_size(w_val, h_val):
                    if getattr(widget, "_internal_updating", False):
                        return
                    new_w, new_h = max(1, int(round(w_val))), max(1, int(round(h_val)))
                    self.width, self.height = new_w, new_h
                    self.changed.emit()
                    show_size_reset()
                    if new_w > native_w or new_h > native_h:
                        self._offer_upscale_layer(widget, native_w, native_h, new_w, new_h, size_edit)

                size_edit.valueChanged.connect(on_size)
                layout.addWidget(inspector_row("Size", size_edit, size_reset))
            else:
                size_lbl = QLabel(f"{self.width} x {self.height} px")
                size_lbl.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 11px;")
                layout.addWidget(inspector_row("Size", size_lbl))

        # Real-time synchronization when gizmo or undo changes the layer properties
        def sync_ui():
            if getattr(widget, "_internal_updating", False):
                return
            widget._internal_updating = True
            try:
                pos_edit.set_values(self.x, self.y)
                rot_spin.setValue(self.rotation)
                scale_edit.set_values(self.scale_x, self.scale_y)
                for show in (show_pos, show_rot, show_scale):
                    show()
                for row in layout_rows:
                    row.sync()
            finally:
                widget._internal_updating = False

        def _safe_disconnect():
            try:
                self.changed.disconnect(sync_ui)
            except (RuntimeError, TypeError):
                pass

        self.changed.connect(sync_ui)
        widget.destroyed.connect(_safe_disconnect)

        return widget

    def image_rect(self, parent_w: float, parent_h: float) -> QRectF:
        """Where frame_image() goes in layer-local pixels: the frame, unless the image
        covers another area (a draw layer's painted pixels)."""
        return QRectF(0.0, 0.0, *self.frame_size(parent_w, parent_h))

    def placed_image_rect(self, parent_w: float, parent_h: float, image: QImage,
                          image_rect: QRectF | None = None) -> QRectF:
        """Where every renderer draws `image` in layer pixels: `image_rect` (default: image_rect()),
        moved by under a pixel so that, when the layer is only moved and the image is drawn 1:1,
        its pixels land on whole parent pixels. Drawn between pixels, every pixel would blend two
        (a one-pixel line turning half transparent); Qt's raster engine snaps such draws itself,
        so the GPU must snap the same way to agree with it."""
        rect = self.image_rect(parent_w, parent_h) if image_rect is None else image_rect
        to_parent = self.local_to_parent(parent_w, parent_h)
        moved_only = to_parent.type() in (QTransform.TxNone, QTransform.TxTranslate)
        if not moved_only or (rect.width(), rect.height()) != (image.width(), image.height()):
            return rect
        corner = to_parent.map(rect.topLeft())
        return rect.translated(math.floor(corner.x() + 0.5) - corner.x(), math.floor(corner.y() + 0.5) - corner.y())

    def render(self, target: QImage, render_child_fn=None):
        """Render transformed image into target buffer."""
        image = self.frame_image(target.width(), target.height())
        if image is None or image.isNull():
            return

        self.draw_in_frame(target, image, self.image_rect(target.width(), target.height()))

    def draw_in_frame(self, target: QImage, image: QImage, image_rect: QRectF | None = None):
        """Draw `image` stretched over `image_rect` (default: the layer's local frame), placed
        on `target` (the parent) by local_to_parent with this layer's opacity and blend mode."""
        if image_rect is None:
            image_rect = QRectF(0.0, 0.0, *self.frame_size(target.width(), target.height()))
        image_rect = self.placed_image_rect(target.width(), target.height(), image, image_rect)

        to_parent = self.local_to_parent(target.width(), target.height())

        def paint(painter: QPainter):
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.setTransform(to_parent)
            if self.wrap == "Clip":
                # Rect-based draw: the frame (width/height) declares the drawn size and
                # resamples the source when it differs from the native image dimensions.
                painter.drawImage(image_rect, image)
                return
            # Repeat / Mirror: fill the whole target with the frame as a tiled brush;
            # Mirror tiles a 2x2 block of the image flipped across each edge.
            tile = image if self.wrap == "Repeat" else _mirror_tile(image)
            brush = QBrush(tile)
            brush.setTransform(QTransform.fromScale(image_rect.width() / image.width(), image_rect.height() / image.height())
                               * QTransform.fromTranslate(image_rect.x(), image_rect.y()))
            painter.fillRect(to_parent.inverted()[0].mapRect(QRectF(0.0, 0.0, target.width(), target.height())), brush)

        paint_blended(target, self.blend_mode, self.opacity, paint)

    def _native_dimensions(self) -> tuple[int, int]:
        """Natural source dimensions (raster image), or (0, 0) when non-raster."""
        image = getattr(self, "image", None)
        if image is not None and not image.isNull():
            return image.width(), image.height()
        return 0, 0

    def _offer_upscale_layer(self, widget, native_w: int, native_h: int, new_w: int, new_h: int, size_edit):
        """Y/N offer when declared dimensions exceed the source resolution.

        Yes: adds a real Upscale layer (factor = requested/native) at the top of
        the stack and reverts this layer's dimensions to native. No: keeps the
        manual dimensions (render resamples the source via the rect draw).
        """
        answer = QMessageBox.question(
            widget,
            "Add Upscale Layer?",
            "Image dimensions are greater than source. Add an upscale layer?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        from slip.layers.upscale_layer import UpscaleLayer

        upscale = UpscaleLayer(scale_x=new_w / native_w, scale_y=new_h / native_h)
        main_window = widget.window()
        if hasattr(main_window, "add_layer"):
            widget._internal_updating = True
            try:
                self.width, self.height = native_w, native_h
                size_edit.set_values(native_w, native_h)
            finally:
                widget._internal_updating = False
            main_window.add_layer(upscale)
        self.changed.emit()

    def clone(self) -> "TransformLayer":
        new_l = super().clone()
        new_l.width = self.width
        new_l.height = self.height
        new_l.x = self.x
        new_l.y = self.y
        new_l.scale_x = self.scale_x
        new_l.scale_y = self.scale_y
        new_l.rotation = self.rotation
        new_l.pivot = list(self.pivot)
        new_l.anchor_min = list(self.anchor_min)
        new_l.anchor_max = list(self.anchor_max)
        if hasattr(self, "image") and not self.image.isNull():
            new_l.image = self.image.copy()
        return new_l

    def to_dict(self) -> dict:
        d = super().to_dict()
        for k in ("x", "y", "scale_x", "scale_y"):
            d.pop(k, None)
        if abs(self.x) > 1e-4 or abs(self.y) > 1e-4:
            d["position"] = [round(self.x, 2), round(self.y, 2)]
        if abs(self.rotation) > 1e-4:
            d["rotation"] = round(self.rotation, 2)
        if abs(self.scale_x - 1.0) > 1e-4 or abs(self.scale_y - 1.0) > 1e-4:
            d["scale"] = [round(self.scale_x, 3), round(self.scale_y, 3)]
        return d

    def update_from_dict(self, d: dict) -> bool:
        changed = super().update_from_dict(d)
        if "position" in d:
            pos = d["position"]
            if isinstance(pos, (list, tuple)) and len(pos) >= 2:
                nx, ny = float(pos[0]), float(pos[1])
            else:
                nx, ny = 0.0, 0.0
        elif "x" in d or "y" in d:
            nx = float(d.get("x", 0.0))
            ny = float(d.get("y", 0.0))
        else:
            nx, ny = 0.0, 0.0
        if abs(nx - self.x) > 1e-4 or abs(ny - self.y) > 1e-4:
            self.x, self.y = nx, ny
            changed = True

        new_rot = float(d.get("rotation", 0.0))
        if abs(new_rot - self.rotation) > 1e-4:
            self.rotation = new_rot
            changed = True

        if "scale" in d:
            sc = d["scale"]
            if isinstance(sc, (int, float)):
                nsx, nsy = float(sc), float(sc)
            elif isinstance(sc, (list, tuple)) and len(sc) >= 2:
                nsx, nsy = float(sc[0]), float(sc[1])
            else:
                nsx, nsy = 1.0, 1.0
        elif "scale_x" in d or "scale_y" in d:
            nsx = float(d.get("scale_x", 1.0))
            nsy = float(d.get("scale_y", 1.0))
        else:
            nsx, nsy = 1.0, 1.0
        if abs(nsx - self.scale_x) > 1e-4 or abs(nsy - self.scale_y) > 1e-4:
            self.scale_x, self.scale_y = nsx, nsy
            changed = True

        for name in ("pivot", "anchor_min", "anchor_max"):
            setattr(self, name, _fraction_pair(name, getattr(self, name)))

        if changed:
            self.changed.emit()
        return changed




def _mirror_tile(image: QImage) -> QImage:
    """The image and its mirror images as a 2x2 block that tiles seamlessly."""
    tile = QImage(image.width() * 2, image.height() * 2, QImage.Format_ARGB32_Premultiplied)
    tile.fill(0)
    painter = QPainter(tile)
    painter.setCompositionMode(QPainter.CompositionMode_Source)
    for column, row in ((0, 0), (1, 0), (0, 1), (1, 1)):
        painter.drawImage(column * image.width(), row * image.height(), _flipped(image, bool(column), bool(row)))
    painter.end()
    return tile


def _flipped(image: QImage, horizontally: bool, vertically: bool) -> QImage:
    orientations = (Qt.Horizontal if horizontally else Qt.Orientation(0)) | (Qt.Vertical if vertically else Qt.Orientation(0))
    return image.flipped(orientations) if orientations else image


def _lerp(start: float, end: float, fraction: float) -> float:
    return start + (end - start) * fraction


def _stretch(anchor_start: float, anchor_end: float, parent_extent: float, frame_extent: float) -> float:
    """Scale that makes the frame span the anchors on one axis (1 when they are equal)."""
    span = (anchor_end - anchor_start) * parent_extent
    if abs(anchor_end - anchor_start) < 1e-9 or frame_extent <= 0:
        return 1.0
    return span / frame_extent


def _fraction_pair(name: str, value) -> list[float]:
    """[x, y] floats from YAML (one number means both)."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return [float(value), float(value)]
    if isinstance(value, (list, tuple)) and len(value) == 2:
        return [float(value[0]), float(value[1])]
    raise ValueError(f"{name} must be [x, y], got {value!r}")
