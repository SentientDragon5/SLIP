"""
SLIP Transform Layer: Abstract Base Class for Layers with Dimensions and Transform.
"""

import math

from PySide6.QtCore import QPointF, QRectF, QTimer
from PySide6.QtGui import QImage, QTransform
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QMessageBox
from slip.layers.base_layer import BaseLayer
from slip.ui.field_editors import DraggableDoubleSpinBox, Vector2Edit
from slip.ui.inspector_widgets import (
    FieldOverride, inspector_header, inspector_property_rows, inspector_row, make_bindable, make_vector_bindable,
    make_reset_btn, reset_field, track_override
)
from slip.layers.properties import Prop
from slip.ui.theme import COLOR_TEXT_SECONDARY
from slip.ui.transform_tools import TRANSFORM_TOOLS


WRAP_MODES = ("Clip", "Repeat", "Mirror")  # outside the frame; the order is the GPU index (shaders/frame_wrap.glsl)



class TransformLayer(BaseLayer):
    """Abstract base layer with inherent dimensions, position, scale, and rotation."""

    CANVAS_TOOLS = TRANSFORM_TOOLS  # Move, Rotate, Scale and Move Pivot belong to layers that have a transform
    PAIR_FIELDS = {"position": ("x", "y"), "scale": ("scale_x", "scale_y")}
    PROPERTIES = (
        Prop("x", "float", 0.0, "Horizontal offset in pixels; written as position: [x, y].", suffix=" px"),
        Prop("y", "float", 0.0, "Vertical offset in pixels; written as position: [x, y].", suffix=" px"),
        Prop("scale_x", "float", 1.0, "Horizontal scale; written as scale: [x, y].", min=0.01, max=1000.0),
        Prop("scale_y", "float", 1.0, "Vertical scale; written as scale: [x, y].", min=0.01, max=1000.0),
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

    def resize_box(self, initial_frame: tuple[float, float], initial_scale: tuple[float, float],
                   factor_x: float, factor_y: float) -> tuple[float, float]:
        """Make the box the initial one times the factors: through the frame (width / height,
        so content stays sharp) when the layer owns it, else through scale. An axis stretched
        between anchors has no frame size of its own, so there scale multiplies the span.
        Returns the factors applied (frames are whole pixels)."""
        init_sx, init_sy = initial_scale
        if not self.FRAME_RESIZABLE:
            self.set_scale(round(init_sx * factor_x, 3), round(init_sy * factor_y, 3))
            return factor_x, factor_y
        frame_w, frame_h = initial_frame
        stretched_x = self.anchor_min[0] != self.anchor_max[0]
        stretched_y = self.anchor_min[1] != self.anchor_max[1]
        new_frame_w = frame_w if stretched_x else max(1, round(frame_w * factor_x))
        new_frame_h = frame_h if stretched_y else max(1, round(frame_h * factor_y))
        self.resize_frame(new_frame_w, new_frame_h)
        self.set_scale(round(init_sx * factor_x, 3) if stretched_x else init_sx,
                       round(init_sy * factor_y, 3) if stretched_y else init_sy)
        return (factor_x if stretched_x or not frame_w else new_frame_w / frame_w,
                factor_y if stretched_y or not frame_h else new_frame_h / frame_h)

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

    def pixels_per_unit(self, parent_w: float, parent_h: float) -> float:
        """Parent pixels per layer pixel (shapes antialias over one canvas pixel)."""
        transform = self.local_to_parent(parent_w, parent_h)
        return math.sqrt(abs(transform.m11() * transform.m22() - transform.m12() * transform.m21())) or 1.0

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
            wrap_rows = inspector_property_rows(self, wrap_specs, widget)
            layout.addWidget(wrap_rows)

            def show_wrap_rows():
                wrap_rows.setVisible(self.has_frame())

            def disconnect_wrap_rows():
                try:
                    self.changed.disconnect(show_wrap_rows)
                except (RuntimeError, TypeError):
                    pass

            show_wrap_rows()
            self.changed.connect(show_wrap_rows)
            widget.destroyed.connect(disconnect_wrap_rows)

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
            elif any(spec.name == "size" for spec in self.yaml_field_specs()):  # a frame of its own (procedural, draw)
                layout.addWidget(self.frame_size_row(widget))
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

    def placed_image_rect(self, parent_w: float, parent_h: float, image_size: tuple[int, int],
                          image_rect: QRectF | None = None) -> QRectF:
        """Where every renderer draws an image of `image_size` in layer pixels: `image_rect` (default: image_rect()),
        moved by under a pixel so that, when the layer is only moved and the image is drawn 1:1,
        its pixels land on whole parent pixels. Drawn between pixels, every pixel would blend two
        (a one-pixel line turning half transparent); Qt's raster engine snaps such draws itself,
        so the GPU must snap the same way to agree with it."""
        rect = self.image_rect(parent_w, parent_h) if image_rect is None else image_rect
        to_parent = self.local_to_parent(parent_w, parent_h)
        moved_only = to_parent.type() in (QTransform.TxNone, QTransform.TxTranslate)
        if not moved_only or (rect.width(), rect.height()) != image_size:
            return rect
        corner = to_parent.map(rect.topLeft())
        return rect.translated(math.floor(corner.x() + 0.5) - corner.x(), math.floor(corner.y() + 0.5) - corner.y())

    def frame_size_row(self, widget: QWidget) -> QWidget:
        """The editable Size row of a layer whose frame is its own (0 on an axis follows the
        parent, the canvas): the fields show the resolved size, typing an axis pins it, and the
        reset arrow goes back to following the canvas. `widget` is the inspector it is shown in."""
        # Size: 0 follows the parent frame; the fields show the resolved size.
        size_edit = Vector2Edit(suffix=" px", single_step=1.0, has_link=True, min_val=0.0, max_val=16384.0,
                                x_label="W", y_label="H")
        size_edit.set_locked(self.width > 0 and self.height > 0)  # an axis following the canvas (0) cannot keep a ratio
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
        QTimer.singleShot(0, widget, sync_size)  # needs the window; dropped if the widget is gone first

        def show_size_row():  # a layer generated everywhere has no frame to size
            size_row.setVisible(self.has_frame())

        def disconnect_size_row():
            try:
                self.changed.disconnect(show_size_row)
            except (RuntimeError, TypeError):
                pass

        if not self.has_frame():  # the row is not in a layout yet: showing it now would make it a window
            size_row.hide()
        self.changed.connect(show_size_row)
        widget.destroyed.connect(disconnect_size_row)
        return size_row

    def has_frame(self) -> bool:
        """False for a layer generated everywhere (infinite noise): no frame to wrap."""
        return True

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
