"""
SLIP Crop Layer: Procedural Output Cropping Transform Layer.
Defines the final spatial framing / crop window applied to the composite image.
"""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QImage, QPainter, QTransform
from PySide6.QtWidgets import QWidget, QVBoxLayout
from slip.layers.transform_layer import TransformLayer
from slip.core.auto_crop import recommend_crop
from slip.ui.inspector_widgets import (
    FieldOverride, inspector_action_buttons, inspector_header, inspector_row, make_bindable, make_reset_btn,
    reset_field, track_override
)
from slip.ui.field_editors import ChoiceBox, Vector2Edit
from slip.layers.properties import Action, Prop


ASPECT_RATIO_PRESETS = [
    ("Freeform", None),
    ("1:1 (Square)", 1.0),
    ("16:9 (Widescreen)", 16.0 / 9.0),
    ("4:3 (Standard)", 4.0 / 3.0),
    ("3:2 (Classic 35mm)", 3.0 / 2.0),
    ("9:16 (Vertical)", 9.0 / 16.0),
]


class CropLayer(TransformLayer):
    """Output transform layer defining the final crop window of the composite image."""

    LAYER_TYPE = "Crop"
    ICON_NAME = "layer_crop"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 2v14a2 2 0 0 0 2 2h14"/><path d="M18 22V8a2 2 0 0 0-2-2H2"/></svg>'
    CLI_FLAG = "--crop"
    MENU_PARENT = ("&Layer",)
    MENU_LABEL = "&Crop Layer"
    MENU_SHORTCUT = None

    ACTIONS = (
        Action("recommend", "Recommend from Preview",
               "Frame the visually interesting content of the image below, keeping the aspect preset."),
    )
    # The crop is the output window, centered on the canvas: no anchors, and it
    # rotates about its center.
    REMOVED_PROPERTIES = ("pivot", "anchor_min", "anchor_max", "wrap")
    PROPERTIES = (
        Prop("aspect_preset", "choice", "Freeform", "Aspect ratio the crop box is locked to.",
             choices=tuple(name for name, _ratio in ASPECT_RATIO_PRESETS)),
        Prop("dim_opacity", "float", 0.4, "How strongly the area outside the crop is dimmed in the viewport.",
             min=0.0, max=1.0),
    )
    YAML_FIELDS = (
        Prop("width", "int", 0, "Crop window width in pixels (0 uses the document width).", min=0, step=1),
        Prop("height", "int", 0, "Crop window height in pixels (0 uses the document height).", min=0, step=1),
    )

    def __init__(self, name: str = "Crop", width: int = 0, height: int = 0):
        super().__init__(name=name)
        self.width = max(0, int(width))
        self.height = max(0, int(height))
        self.aspect_preset: str = "Freeform"
        self.dim_opacity: float = 0.4  # Viewport out-of-bounds darkening level

    @classmethod
    def create_layer(cls, parent_widget=None):
        # Dynamically adopt active document bounds if available
        w, h = 0, 0
        if parent_widget is not None:
            lt = getattr(parent_widget, "layer_tree", None)
            if lt is not None and lt.width > 0 and lt.height > 0:
                w, h = lt.width, lt.height
            elif hasattr(parent_widget, "canvas") and getattr(parent_widget.canvas, "canvas_width", 0) > 0:
                w = parent_widget.canvas.canvas_width
                h = parent_widget.canvas.canvas_height
        if w <= 0 or h <= 0:
            w, h = 1920, 1080
        return cls(name="Crop", width=w, height=h)

    def set_size(self, width: float, height: float):
        """Set the crop window dimensions in pixels."""
        self.width = max(1, int(round(width)))
        self.height = max(1, int(round(height)))
        self.changed.emit()

    def set_aspect_preset(self, preset_name: str):
        self.aspect_preset = preset_name
        ratio = None
        for name, r in ASPECT_RATIO_PRESETS:
            if name == preset_name:
                ratio = r
                break
        if ratio is not None and self.height > 0:
            # Adjust width to match ratio with current height
            new_w = max(1, int(round(self.height * ratio)))
            self.width = new_w
        self.changed.emit()

    def get_window_size(self, doc_width: int, doc_height: int) -> tuple[float, float]:
        """On-screen crop window size in document pixels (dimension x scale, clamped >= 1).

        The document size is unused here; subclasses that derive their window
        from it (HorizonLayer) override this.

        Single source of truth shared by the renderer, the crop overlay, and any
        rect framing the crop, so the framed rectangles can never drift apart.
        """
        return (
            max(1.0, float(self.width) * float(self.scale_x)),
            max(1.0, float(self.height) * float(self.scale_y)),
        )

    def get_crop_rect(self, source_w: int, source_h: int) -> tuple[float, float, float, float]:
        """Return (left, top, crop_w, crop_h) in document coordinate space."""
        cw, ch = self.get_window_size(source_w, source_h)
        cx = source_w / 2.0 + self.x
        cy = source_h / 2.0 + self.y
        left = cx - cw / 2.0
        top = cy - ch / 2.0
        return (left, top, cw, ch)

    def crop_transform(self, src_w: int, src_h: int) -> tuple[QTransform, tuple[int, int]]:
        """Document pixels -> pixels of the cropped output, and the output's size."""
        _left, _top, cw, ch = self.get_crop_rect(src_w, src_h)
        out_w, out_h = max(1, int(round(cw))), max(1, int(round(ch)))
        transform = QTransform().translate(out_w / 2.0, out_h / 2.0)
        if abs(self.rotation) > 1e-4:
            transform.rotate(-self.rotation)
        transform.translate(-src_w / 2.0 - self.x, -src_h / 2.0 - self.y)
        return transform, (out_w, out_h)

    def apply_crop(self, source: QImage) -> QImage:
        """Apply crop transform to source image, returning the cropped/framed QImage."""
        if not self.visible or self.opacity <= 0.0:
            return source

        src_w, src_h = source.width(), source.height()
        if src_w <= 0 or src_h <= 0:
            return source

        transform, (out_w, out_h) = self.crop_transform(src_w, src_h)
        result = QImage(out_w, out_h, QImage.Format_ARGB32_Premultiplied)
        result.fill(Qt.transparent)

        painter = QPainter(result)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setTransform(transform)
        painter.drawImage(0, 0, source)
        painter.end()

        return result

    def create_inspector_widget(self, parent=None) -> QWidget:
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(inspector_header("Crop Framing"))

        # Aspect Ratio Presets
        aspect_combo = ChoiceBox([name for name, _ in ASPECT_RATIO_PRESETS])
        # Shrink to a fixed minimum instead of sizing to the longest preset
        # label ("3:2 (Classic 35mm)"); the popup shows the full text.
        aspect_combo.setSizeAdjustPolicy(ChoiceBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        aspect_combo.setMinimumContentsLength(10)
        idx = aspect_combo.findText(self.aspect_preset)
        if idx >= 0:
            aspect_combo.setCurrentIndex(idx)

        def on_aspect_changed(text):
            self.set_aspect_preset(text)
            # Preset drives the size link state: Freeform unlocks, ratios lock
            size_edit.set_locked(text != "Freeform")
            show_aspect()

        aspect_combo.currentTextChanged.connect(on_aspect_changed)

        def reset_aspect():
            aspect_combo.setCurrentText("Freeform")
            self.set_aspect_preset("Freeform")
            size_edit.set_locked(False)

        aspect_override = FieldOverride(self, "aspect_preset")
        aspect_reset = make_reset_btn(lambda: reset_field(reset_aspect, aspect_override, show_aspect),
                                      "Reset Aspect Ratio to Freeform")
        show_aspect = track_override(aspect_reset, aspect_combo.userEdited, aspect_override, None)
        make_bindable(aspect_combo, (self, "aspect_preset"))
        layout.addWidget(inspector_row("Aspect Ratio", aspect_combo, aspect_reset))

        # Crop Size: editable pixel dimensions with aspect-ratio lock
        size_edit = Vector2Edit(
            suffix=" px", single_step=1.0, has_link=True,
            min_val=1.0, max_val=10000.0, x_label="W", y_label="H"
        )
        size_edit.set_values(float(self.width), float(self.height))
        size_edit.set_locked(self.aspect_preset != "Freeform")

        def on_size_changed(w, h):
            if getattr(widget, "_internal_updating", False):
                return
            self.set_size(w, h)

        size_edit.valueChanged.connect(on_size_changed)
        make_bindable(size_edit.spin_x, (self, "width"))
        make_bindable(size_edit.spin_y, (self, "height"))

        # Reset Size reverts the crop frame to the active document frame (the
        # same bounds CropLayer.create_layer adopts on creation).
        # The crop always saves its size; typing a size (even the document's) is an override too.
        def reset_size():
            layer_tree = widget.window().layer_tree
            size_edit.set_values(float(layer_tree.width), float(layer_tree.height))
            self.set_size(float(layer_tree.width), float(layer_tree.height))
            self.clear_override("width")
            self.clear_override("height")
            update_reset_visibility()

        size_reset = make_reset_btn(reset_size, "Reset Size")

        def update_reset_visibility():
            win = widget.window()
            layer_tree = getattr(win, "layer_tree", None)
            if layer_tree is not None:
                size_reset.setVisible(
                    {"width", "height"} & self.overridden_fields != set()
                    or self.width != layer_tree.width or self.height != layer_tree.height
                )

        def on_size_typed(axis: int):
            self.mark_override("width" if axis == 0 else "height")
            update_reset_visibility()

        size_edit.valueChanged.connect(lambda *_: update_reset_visibility())
        size_edit.userEdited.connect(on_size_typed)
        layout.addWidget(inspector_row("Size", size_edit, size_reset))

        layout.addWidget(inspector_action_buttons(self, widget))

        # Real-time synchronization when gizmo, presets, or undo change the crop size
        def sync_size():
            if getattr(widget, "_internal_updating", False):
                return
            widget._internal_updating = True
            try:
                size_edit.set_values(float(self.width), float(self.height))
            finally:
                widget._internal_updating = False
            update_reset_visibility()

        def _safe_disconnect():
            try:
                self.changed.disconnect(sync_size)
            except (RuntimeError, TypeError):
                pass

        self.changed.connect(sync_size)
        widget.destroyed.connect(_safe_disconnect)

        # Initial visibility: deferred until the widget has a window to resolve
        # the layer tree from (it is unparented at construction time).
        QTimer.singleShot(0, widget, update_reset_visibility)

        # Include standard Transform controls (Position, Rotation, Scale)
        transform_widget = super().create_inspector_widget(parent=widget, show_size=False, show_layout=False)
        if transform_widget:
            layout.addWidget(transform_widget)

        return widget

    def recommend(self, image_below: QImage) -> str:
        """Action: frame the visually interesting content of `image_below` (the
        document-sized composite under this layer), keeping the aspect preset."""
        ratio = next((r for name, r in ASPECT_RATIO_PRESETS if name == self.aspect_preset), None)
        rec = recommend_crop(image_below, aspect=ratio)
        self.set_size(rec.width, rec.height)
        self.set_scale(1.0, 1.0)
        self.set_position(
            rec.left + rec.width / 2.0 - image_below.width() / 2.0,
            rec.top + rec.height / 2.0 - image_below.height() / 2.0,
        )
        return f"Crop set to {self.width}x{self.height} px at ({self.x:.0f}, {self.y:.0f})."

    def clone(self) -> "CropLayer":
        new_l = super().clone()
        new_l.aspect_preset = self.aspect_preset
        new_l.dim_opacity = self.dim_opacity
        return new_l

    def to_dict(self) -> dict:
        d = super().to_dict()
        d["type"] = "crop"
        d["width"] = self.width
        d["height"] = self.height
        if self.aspect_preset != "Freeform":
            d["aspect_preset"] = self.aspect_preset
        if abs(self.dim_opacity - 0.4) > 1e-3:
            d["dim_opacity"] = self.dim_opacity
        return d

    def written_keys(self, d: dict):
        """Width and height are always saved, so writing them says nothing about an edit."""
        return d.keys() - {"width", "height"}

    def update_from_dict(self, d: dict) -> bool:
        changed = super().update_from_dict(d)
        if "width" in d and d["width"] != self.width:
            self.width = max(1, int(d["width"]))
            changed = True
        if "height" in d and d["height"] != self.height:
            self.height = max(1, int(d["height"]))
            changed = True
        if "aspect_preset" in d and d["aspect_preset"] != self.aspect_preset:
            self.aspect_preset = str(d["aspect_preset"])
            changed = True
        if "dim_opacity" in d and abs(d["dim_opacity"] - self.dim_opacity) > 1e-3:
            self.dim_opacity = float(d["dim_opacity"])
            changed = True
        if changed:
            self.changed.emit()
        return changed

    def __repr__(self) -> str:
        return f"<CropLayer '{self.name}' ({self.width}x{self.height})>"

