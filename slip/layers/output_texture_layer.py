"""
SLIP Render Texture Layer: samples another Output Texture's live composite.

Game-engine render-texture semantics: an Output Texture is a render target; a
Render Texture layer inside another output's stack draws that target's current
result as a transformed raster layer. The reference is by output name and is
re-wired automatically when the referenced output is renamed. Cycles (A in B in
A) are detected at spec-build time; cyclic layers render as transparent.
"""

from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QWidget, QVBoxLayout, QComboBox
from slip.layers.transform_layer import TransformLayer
from slip.layers.base_layer import get_composition_mode
from slip.ui.inspector_widgets import inspector_header, inspector_row


class OutputTextureLayer(TransformLayer):
    """Transformable layer drawing the live composite of a referenced Output Texture."""

    LAYER_TYPE = "Render Texture"
    ICON_NAME = "output_texture"
    CLI_FLAG = None
    MENU_PARENT = None
    MENU_LABEL = None
    MENU_SHORTCUT = None
    LAYER_PROPERTIES = ("output_name",)

    def __init__(self, output_name: str = "", name: str = None):
        layer_name = name or (f"{output_name} (RT)" if output_name else "Render Texture")
        super().__init__(name=layer_name)
        self.output_name = str(output_name)
        self._layer_tree_ref = None  # set by LayerTree registration; used for target lookups
        # Set at RenderSpec build time; None means unresolvable or cyclic.
        self.nested_spec = None

    @property
    def is_valid(self) -> bool:
        return bool(self.output_name) and self.nested_spec is not None

    def create_inspector_widget(self, parent=None) -> QWidget:
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(inspector_header("Render Texture"))

        target_combo = QComboBox()
        target_combo.setFixedHeight(24)
        available = self._available_output_names()
        if self.output_name and self.output_name not in available:
            available.insert(0, self.output_name)
        target_combo.addItems(available)
        if self.output_name:
            target_combo.setCurrentText(self.output_name)

        def on_target(text: str):
            self.output_name = str(text)
            self.changed.emit()

        target_combo.currentTextChanged.connect(on_target)
        layout.addWidget(inspector_row("Target", target_combo))

        if self.nested_spec is None and self.output_name:
            from PySide6.QtWidgets import QLabel
            warn = QLabel("Target unresolvable or cyclic (renders transparent).")
            warn.setStyleSheet("color: #E5A640; font-size: 10px;")
            layout.addWidget(warn)

        return widget

    def _available_output_names(self) -> list[str]:
        """Names of all outputs in the document except this layer's own host output."""
        tree = getattr(self, "_layer_tree_ref", None)
        if tree is None:
            return [self.output_name] if self.output_name else []
        return [o.name for o in tree.output_textures]

    def render_dimensions(self) -> tuple[int, int]:
        """Dimensions this layer paints at (the referenced output's canvas size)."""
        tree = getattr(self, "_layer_tree_ref", None)
        out = tree.get_output_by_name(self.output_name) if tree else None
        if out is not None:
            return out.width, out.height
        return self.width, self.height

    def render(self, target: QImage, render_child_fn=None):
        """Composite the referenced output's current result as a transformed raster."""
        if self.nested_spec is None or not self.visible or self.opacity <= 0.0:
            return

        # Lazy import: slip.core.renderer imports slip.layers, so a module-level
        # import here would be circular.
        from slip.core.renderer import SlipRenderer

        nested = SlipRenderer.render(self.nested_spec, include_background=False)
        if nested.isNull():
            return

        w, h = target.width(), target.height()
        painter = QPainter(target)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.setOpacity(self.opacity)
        painter.setCompositionMode(get_composition_mode(self.blend_mode))
        painter.translate(w / 2.0 + self.x, h / 2.0 + self.y)
        painter.rotate(self.rotation)
        painter.scale(self.scale_x, self.scale_y)
        painter.drawImage(-nested.width() / 2.0, -nested.height() / 2.0, nested)
        painter.end()

    def clone(self) -> "OutputTextureLayer":
        new_l = super().clone()
        new_l.output_name = self.output_name
        new_l.nested_spec = None  # re-resolved at spec build; never share render state
        return new_l

    def to_dict(self) -> dict:
        d = super().to_dict()
        d["type"] = "render_texture"
        if self.output_name:
            d["output_name"] = self.output_name
        return d

    def update_from_dict(self, d: dict) -> bool:
        changed = super().update_from_dict(d)
        new_target = str(d.get("output_name", ""))
        if new_target != self.output_name:
            self.output_name = new_target
            changed = True
        if changed:
            self.changed.emit()
        return changed

    @classmethod
    def from_dict(cls, d: dict) -> "OutputTextureLayer":
        layer = cls(output_name=str(d.get("output_name", "")), name=d.get("name"))
        layer.update_from_dict(d)
        return layer

    def __repr__(self) -> str:
        return f"<OutputTextureLayer '{self.name}' target={self.output_name!r}>"
