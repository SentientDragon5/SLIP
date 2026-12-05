"""
SLIP Text Layer: text drawn with a reusable style, like Affinity's text styles.

The text's look (font, size, color, bold, italic, alignment, outline, shadow) is
TEXT_STYLE_PROPERTIES. A Text Style project variable holds a set of them:

    Variables:
    - name: title
      type: text_style
      value: {font: Helvetica, size: 18, color: '#FFFFFF', outline_width: 2,
              outline_color: '#000000', shadow_offset: [-2, -2], shadow_color: '#000000'}

and a text layer references it with `style: $title` (a mapping written in place
works too). The style's fields are the layer's defaults: the inspector shows
them, its reset arrows return to them, and changing the style restyles every
layer using it. A field set on the layer itself is an override, saved on the
layer and kept when the style changes; setting it back to the style's value
removes the override.

The text is drawn on the CPU into an image from its glyph outlines (so the
outline and shadow follow the shapes) and the GPU draws that image like any
raster layer; unrotated and unscaled it lands on whole canvas pixels. The frame is the text block; outline and shadow may spill past
it (image_rect).
"""

import math

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen, QTransform
from PySide6.QtWidgets import QComboBox, QPlainTextEdit, QVBoxLayout, QWidget

from slip.layers.base_layer import BaseLayer
from slip.layers.properties import Prop
from slip.layers.transform_layer import TransformLayer
from slip.ui.field_editors import Color
from slip.ui.inspector_widgets import inspector_header, inspector_property_rows, inspector_row

ALIGNMENTS = ("Left", "Center", "Right")

TEXT_STYLE_PROPERTIES = (
    Prop("font", "font", "Arial", "Font family (a family the system does not have falls back to a similar one)."),
    Prop("size", "float", 48.0, "Font size in pixels.", min=1.0, max=2000.0, step=1.0, decimals=1, suffix=" px"),
    Prop("color", "color", "#FFFFFF", "Fill color of the glyphs."),
    Prop("bold", "bool", False, "Bold weight.", check_text="Bold"),
    Prop("italic", "bool", False, "Italic.", check_text="Italic"),
    Prop("align", "choice", "Left", "Alignment of the lines within the text block.", choices=ALIGNMENTS),
    Prop("outline_width", "float", 0.0, "Outline around the glyphs in pixels (0: none).",
         min=0.0, max=200.0, step=0.5, decimals=1, suffix=" px", label="Width", section="Outline"),
    Prop("outline_color", "color", "#000000", "Outline color.", label="Color"),
    Prop("shadow_offset", "vector2", [0, 0], "Shadow offset in pixels as [x, y] ([0, 0]: no shadow).",
         step=1.0, label="Offset", section="Shadow"),
    Prop("shadow_color", "color", "#000000", "Shadow color (its alpha is the shadow's opacity).", label="Color"),
)
_STYLE_SPECS = {spec.name: spec for spec in TEXT_STYLE_PROPERTIES}


def _attribute_value(spec: Prop, value):
    """A style field's YAML value as the layer attribute holds it."""
    if spec.kind == "color":
        return Color.from_any(value).to_qcolor()
    if spec.kind == "vector2":
        return [float(value)] * 2 if isinstance(value, (int, float)) else [float(item) for item in value]
    if spec.kind == "float":
        return float(value)
    if spec.kind == "bool":
        return bool(value)
    return str(value)


def _yaml_value(spec: Prop, value):
    """A style field's attribute value as YAML writes it (whole numbers without '.0')."""
    if spec.kind == "vector2":
        return [_yaml_number(item) for item in value]
    if spec.kind == "float":
        return _yaml_number(value)
    serialized = BaseLayer._serialize_prop_value(value)
    return serialized.upper() if spec.kind == "color" else serialized


def _yaml_number(value: float):
    return int(value) if float(value).is_integer() else round(float(value), 4)


def _same(spec: Prop, first, second) -> bool:
    return _yaml_value(spec, first) == _yaml_value(spec, second)


def style_problem(value) -> str | None:
    """Why `value` is not a text style (a mapping of TEXT_STYLE_PROPERTIES fields), or None."""
    if not isinstance(value, dict):
        return f"must be a mapping of text style fields, got {value!r}"
    for key, field_value in value.items():
        spec = _STYLE_SPECS.get(key)
        if spec is None:
            return f"has no text style field {key!r} (fields: {', '.join(_STYLE_SPECS)})"
        problem = spec.validate(field_value)
        if problem:
            return f"{key} {problem}"
    return None


def normalized_style(value: dict) -> dict:
    """A new mapping of the fields the style sets, in YAML form and field order."""
    return {spec.name: _yaml_value(spec, _attribute_value(spec, value[spec.name]))
            for spec in TEXT_STYLE_PROPERTIES if spec.name in value}


def style_field_value(style: dict, name: str):
    """A style's value of a field as a layer attribute holds it (the field's default when the
    style leaves it out)."""
    spec = _STYLE_SPECS[name]
    return _attribute_value(spec, style.get(name, spec.default))


def with_style_field(style: dict, name: str, value) -> dict:
    """A copy of `style` with one field set (`value` as a layer attribute holds it)."""
    return {**style, name: _yaml_value(_STYLE_SPECS[name], value)}


class _StyleField:
    """A text layer's style field: the layer's override if it has one, else the style's value."""

    def __init__(self, spec: Prop):
        self.spec = spec

    def __get__(self, layer, owner=None):
        if layer is None:
            return self
        if self.spec.name in layer.style_overrides:
            return layer.style_overrides[self.spec.name]
        return layer.style_value(self.spec.name)

    def __set__(self, layer, value):
        name = self.spec.name
        value = _attribute_value(self.spec, _yaml_value(self.spec, value))
        overrides = {key: item for key, item in layer.style_overrides.items() if key != name}
        if not _same(self.spec, value, layer.style_value(name)):
            overrides[name] = value
        layer.style_overrides = overrides  # replaced, never mutated: render snapshots share it


class TextLayer(TransformLayer):
    """Text in a style; fields set on the layer override the style's."""

    LAYER_TYPE = "Text"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="4 7 4 4 20 4 20 7"/><line x1="9" y1="20" x2="15" y2="20"/><line x1="12" y1="4" x2="12" y2="20"/></svg>'
    CLI_FLAG = "--add_text"
    MENU_PARENT = ("&Layer",)
    MENU_LABEL = "&Text Layer"
    MENU_SHORTCUT = None
    REMOVED_PROPERTIES = ("wrap",)  # the outline and shadow spill past the frame: nothing to tile
    PROPERTIES = (
        Prop("text", "text", "Text", "The text; each new line starts a line."),
        Prop("style", "text_style", {},
             "Text style: a Text Style variable ($name) or a mapping of style fields written in place. "
             "Its fields are this layer's defaults; a field set on the layer overrides it."),
        *TEXT_STYLE_PROPERTIES,
    )

    def __init__(self, name: str = "Text"):
        super().__init__(name=name)
        self.text = "Text"
        self._style = {}
        self.style_overrides = {}
        self._layout_cache = (None, QPainterPath(), 0.0, 0.0)
        self._render_cache = (None, QImage(), QRectF())

    # ------------------------------------------------------------------
    # Style and overrides
    # ------------------------------------------------------------------

    @property
    def style(self) -> dict:
        return self._style

    @style.setter
    def style(self, value: dict):
        self._style = normalized_style(value)
        self.style_overrides = {name: item for name, item in self.style_overrides.items()
                                if not _same(_STYLE_SPECS[name], item, self.style_value(name))}

    def style_value(self, name: str):
        """The style's value of a field (the field's default when the style leaves it out)."""
        return style_field_value(self._style, name)

    def field_default(self, name: str):
        if name in _STYLE_SPECS:
            return self._style.get(name, _STYLE_SPECS[name].default)
        return super().field_default(name)

    # ------------------------------------------------------------------
    # Layout and drawing
    # ------------------------------------------------------------------

    def _text_font(self) -> QFont:
        font = QFont(self.font)
        font.setPixelSize(max(1, round(self.size)))
        font.setBold(self.bold)
        font.setItalic(self.italic)
        return font

    def _layout(self) -> tuple[QPainterPath, float, float]:
        """The glyph outlines in layer pixels and the text block's size (widest line, all lines),
        cached on the text and its style."""
        key = (self.text, *(_yaml_value(spec, getattr(self, spec.name)) for spec in TEXT_STYLE_PROPERTIES))
        key = tuple(tuple(item) if isinstance(item, list) else item for item in key)
        if self._layout_cache[0] != key:
            font = self._text_font()
            metrics = QFontMetricsF(font)
            lines = self.text.split("\n")
            widths = [metrics.horizontalAdvance(line) for line in lines]
            block_w = max(widths)
            block_h = metrics.height() + metrics.lineSpacing() * (len(lines) - 1)
            path = QPainterPath()
            for index, (line, width) in enumerate(zip(lines, widths)):
                x = {"Left": 0.0, "Center": (block_w - width) / 2.0, "Right": block_w - width}[self.align]
                path.addText(x, metrics.ascent() + index * metrics.lineSpacing(), font, line)
            self._layout_cache = (key, path, block_w, block_h)
        return self._layout_cache[1:]

    def _rendered(self, parent_w: float, parent_h: float) -> tuple[QImage, QRectF]:
        """(image, where it goes in layer pixels), cached. Unrotated and unscaled, the image is
        shifted by the layer's sub-pixel offset so it lands on whole canvas pixels: the glyphs
        stay sharp and every renderer draws them alike (otherwise it is resampled like any image)."""
        to_parent = self.local_to_parent(parent_w, parent_h)
        shift = (0.0, 0.0)
        if to_parent.type() in (QTransform.TxNone, QTransform.TxTranslate):
            shift = (to_parent.dx() - math.floor(to_parent.dx()), to_parent.dy() - math.floor(to_parent.dy()))
        key = (self._layout_cache[0], shift)
        if self._render_cache[0] != key:
            self._render_cache = (key, *self._draw(*shift))
        return self._render_cache[1:]

    def _draw(self, shift_x: float, shift_y: float) -> tuple[QImage, QRectF]:
        path = self._layout()[0]
        if path.isEmpty():
            return QImage(), QRectF()
        outline = self.outline_width
        shadow_x, shadow_y = self.shadow_offset
        has_shadow = bool(shadow_x or shadow_y)
        glyphs = path.boundingRect().adjusted(-outline, -outline, outline, outline)
        bounds = glyphs.united(glyphs.translated(shadow_x, shadow_y)) if has_shadow else glyphs
        left, top = math.floor(bounds.left()) - 1, math.floor(bounds.top()) - 1
        width, height = math.ceil(bounds.right()) + 2 - left, math.ceil(bounds.bottom()) + 2 - top
        image = QImage(width, height, QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)

        def paint_glyphs(painter: QPainter, fill: QColor, stroke: QColor):
            if outline > 0:
                painter.strokePath(path, QPen(stroke, outline * 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.fillPath(path, fill)

        if has_shadow:
            # One opaque silhouette (glyphs and outline) drawn at the shadow color's alpha,
            # so where the outline overlaps the glyphs the shadow does not darken twice.
            silhouette = QImage(width, height, QImage.Format_ARGB32_Premultiplied)
            silhouette.fill(Qt.transparent)
            painter = QPainter(silhouette)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.translate(shift_x + shadow_x - left, shift_y + shadow_y - top)
            opaque = QColor(self.shadow_color)
            opaque.setAlpha(255)
            paint_glyphs(painter, opaque, opaque)
            painter.end()
        painter = QPainter(image)
        painter.setRenderHint(QPainter.Antialiasing)
        if has_shadow:
            painter.setOpacity(self.shadow_color.alphaF())
            painter.drawImage(0, 0, silhouette)
            painter.setOpacity(1.0)
        painter.translate(shift_x - left, shift_y - top)
        paint_glyphs(painter, self.color, self.outline_color)
        painter.end()
        return image, QRectF(left - shift_x, top - shift_y, width, height)

    def frame_size(self, parent_w: float, parent_h: float) -> tuple[float, float]:
        return self._layout()[1:]

    def frame_image(self, parent_w: float, parent_h: float) -> QImage:
        return self._rendered(parent_w, parent_h)[0]

    def image_rect(self, parent_w: float, parent_h: float) -> QRectF:
        return self._rendered(parent_w, parent_h)[1]

    # ------------------------------------------------------------------
    # Inspector
    # ------------------------------------------------------------------

    def create_inspector_widget(self, parent=None) -> QWidget:
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(inspector_header("Text"))
        text_edit = QPlainTextEdit(self.text)
        text_edit.setFixedHeight(64)
        text_edit.setToolTip(self.field_spec("text").description)

        def set_text():
            self.text = text_edit.toPlainText()
            self.changed.emit()

        text_edit.textChanged.connect(set_text)
        layout.addWidget(text_edit)

        layout.addWidget(inspector_header("Style"))
        style_box = QComboBox()
        style_box.setFixedHeight(24)
        layout.addWidget(inspector_row("Style", style_box, tooltip=self.field_spec("style").description))
        style_rows = QWidget(widget)
        style_layout = QVBoxLayout(style_rows)
        style_layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(style_rows)
        shown = {"style": None}

        def show_style_rows():
            """The style fields, their defaults (reset arrows) taken from the current style."""
            if shown["style"] is self._style:
                return
            shown["style"] = self._style
            while style_layout.count():
                style_layout.takeAt(0).widget().deleteLater()
            style_layout.addWidget(inspector_property_rows(self, TEXT_STYLE_PROPERTIES, style_rows))

        def fill_style_box():
            tree = getattr(widget.window(), "layer_tree", None)
            names = [variable.name for variable in tree.variables if variable.kind == "text_style"] if tree else []
            style_box.blockSignals(True)
            style_box.clear()
            style_box.addItem("No Style", None)
            bound = self.bindings.get("style")
            if bound is None and self._style:
                style_box.addItem("Local Style", "")  # a mapping written on the layer itself
            for name in names:
                style_box.addItem(f"${name}", name)
            style_box.setCurrentIndex(max(0, style_box.findData(bound if bound is not None else
                                                                ("" if self._style else None))))
            style_box.blockSignals(False)

        def choose_style(index: int):
            name = style_box.itemData(index)
            window = widget.window()
            if name == "":
                return
            if name is None:
                if "style" in self.bindings:
                    window.layer_tree.unbind_field(self, "style")
                self.style = {}
                self.changed.emit()
                window.commit_undo(f"Clear {self.name} style")
            else:
                window.layer_tree.bind_field(self, "style", name)
                window.commit_undo(f"Set {self.name} style to ${name}")

        def on_layer_changed():
            show_style_rows()
            fill_style_box()

        style_box.currentIndexChanged.connect(choose_style)
        show_style_rows()
        self.changed.connect(on_layer_changed)

        def disconnect():
            try:
                self.changed.disconnect(on_layer_changed)
            except (RuntimeError, TypeError):
                pass

        widget.destroyed.connect(disconnect)
        QTimer.singleShot(0, widget, fill_style_box)  # needs the window; dropped if the widget is gone first
        layout.addWidget(super().create_inspector_widget(parent=widget, show_size=False))
        return widget

    # ------------------------------------------------------------------
    # Serialization: style fields are written only where the layer overrides its style
    # ------------------------------------------------------------------

    def to_dict(self) -> dict:
        d = super().to_dict()
        for spec in TEXT_STYLE_PROPERTIES:
            d.pop(spec.name, None)
            if spec.name in self.style_overrides:
                d[spec.name] = _yaml_value(spec, self.style_overrides[spec.name])
        return d

    def update_from_dict(self, d: dict) -> bool:
        style = d.get("style", {})
        problem = style_problem(style)
        if problem:
            raise ValueError(f"Text layer {d.get('name', self.name)!r} style {problem}")
        style = normalized_style(style)
        # A style field the dict leaves out takes the style's value (not an override).
        fields = {spec.name: style.get(spec.name, spec.default) for spec in TEXT_STYLE_PROPERTIES}
        return super().update_from_dict({**fields, **d})


for _spec in TEXT_STYLE_PROPERTIES:
    setattr(TextLayer, _spec.name, _StyleField(_spec))
