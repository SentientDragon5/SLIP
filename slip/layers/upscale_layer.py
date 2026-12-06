"""
SLIP Upscale Layer: full-frame resampling point in the composite stack.

Resamples everything composited below it by a scale factor about the canvas
center, through a declared filter. This is the resolution node of the stack:
later layers composite against the resampled result. Typically added via the
inspector offer when image dimensions exceed the source resolution.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QWidget, QVBoxLayout
from slip.layers.base_layer import BaseLayer
from slip.layers.blend import paint_blended
from slip.ui.field_editors import Vector2Edit
from slip.ui.inspector_widgets import (
    FieldOverride, inspector_choice_row, inspector_header, inspector_row, make_bindable, make_reset_btn,
)
from slip.layers.properties import Prop

FILTER_OPTIONS = ("Smooth", "Nearest")


class UpscaleLayer(BaseLayer):
    """Full-frame resample layer: scales the composite below it by scale_x/scale_y."""

    LAYER_TYPE = "Upscale"
    SHADER_FILE = "upscale.frag"
    ICON_NAME = "layer_upscale"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="15 3 21 3 21 9"/><polyline points="9 21 3 21 3 15"/><line x1="21" y1="3" x2="14" y2="10"/><line x1="3" y1="21" x2="10" y2="14"/></svg>'
    CLI_FLAG = "--add_upscale"
    MENU_PARENT = ("&Layer",)
    MENU_LABEL = "&Upscale Layer"
    MENU_SHORTCUT = None
    PROPERTIES = (
        Prop("scale_x", "float", 1.0, "Horizontal resample factor for the composite below.", min=0.01, max=100.0),
        Prop("scale_y", "float", 1.0, "Vertical resample factor for the composite below.", min=0.01, max=100.0),
        Prop("filter", "choice", "Smooth", "Resampling filter: Smooth interpolates, Nearest keeps hard pixels.",
             choices=FILTER_OPTIONS),
    )

    def __init__(self, name: str = "Upscale", scale_x: float = 1.0, scale_y: float = 1.0, filter: str = "Smooth"):
        super().__init__(name=name)
        self.scale_x = float(scale_x)
        self.scale_y = float(scale_y)
        self.filter = str(filter)

    @classmethod
    def create_layer(cls, parent_widget=None):
        return cls(name="Upscale")

    def create_inspector_widget(self, parent=None) -> QWidget:
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(inspector_header("Resample"))

        scale_edit = Vector2Edit(single_step=0.25, has_link=True, min_val=0.01, max_val=100.0)
        scale_edit.set_values(self.scale_x, self.scale_y)
        scale_overrides = (FieldOverride(self, "scale_x"), FieldOverride(self, "scale_y"))

        def show_scale_reset():
            scale_reset.setVisible(any(override.is_overridden() for override in scale_overrides))

        def reset_scale():
            scale_edit.set_values(1, 1)
            on_scale(1, 1)
            for override in scale_overrides:
                override.clear()
            show_scale_reset()

        def on_scale_typed(axis: int):
            # Linked, typing one factor sets both.
            for override in (scale_overrides if scale_edit.is_locked else (scale_overrides[axis],)):
                override.mark()
            show_scale_reset()

        scale_reset = make_reset_btn(reset_scale, "Reset Scale")

        def on_scale(sx, sy):
            self.scale_x = sx
            self.scale_y = sy
            self.changed.emit()
            show_scale_reset()

        scale_edit.valueChanged.connect(on_scale)
        scale_edit.userEdited.connect(on_scale_typed)
        make_bindable(scale_edit.spin_x, (self, "scale_x"))
        make_bindable(scale_edit.spin_y, (self, "scale_y"))
        layout.addWidget(inspector_row("Scale", scale_edit, scale_reset))
        show_scale_reset()

        def set_filter(text):
            self.filter = str(text)
            self.changed.emit()

        layout.addWidget(inspector_choice_row(
            "Filter", FILTER_OPTIONS, lambda: self.filter, set_filter, self.field_default("filter"),
            self.field_spec("filter").description, (self, "filter"), FieldOverride(self, "filter"),
        ))

        return widget

    def render(self, target: QImage, render_child_fn=None):
        """Resample the accumulated composite below this layer by the scale factor."""
        if abs(self.scale_x - 1.0) <= 1e-6 and abs(self.scale_y - 1.0) <= 1e-6:
            return

        w, h = target.width(), target.height()
        source = QImage(target)
        mode = Qt.TransformationMode.FastTransformation if self.filter == "Nearest" else Qt.TransformationMode.SmoothTransformation

        # Clear first: regions no longer covered by the resampled content must
        # fall back to transparent, not keep the pre-resample pixels.
        target.fill(Qt.transparent)

        def paint(painter: QPainter):
            painter.setRenderHint(QPainter.SmoothPixmapTransform, mode == Qt.TransformationMode.SmoothTransformation)
            painter.translate(w / 2.0, h / 2.0)
            painter.scale(self.scale_x, self.scale_y)
            painter.drawImage(-w / 2.0, -h / 2.0, source)

        paint_blended(target, self.blend_mode, self.opacity, paint)

    def __repr__(self) -> str:
        return f"<UpscaleLayer '{self.name}' scale=({self.scale_x:.2f},{self.scale_y:.2f}) filter={self.filter}>"
