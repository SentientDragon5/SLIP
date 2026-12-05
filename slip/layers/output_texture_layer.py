"""
SLIP Render Texture Layer: samples another Output Texture's live composite.

Game-engine render-texture semantics: an Output Texture is a render target; a
Render Texture layer inside another output's stack draws that target's current
result as a transformed raster layer. The reference is by output name and is
re-wired automatically when the referenced output is renamed. Cycles (A in B in
A) are detected at spec-build time; cyclic layers render as transparent.
"""

import copy

from PySide6.QtGui import QImage
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QComboBox, QLabel, QLineEdit, QPushButton
from slip.layers.transform_layer import TransformLayer
from slip.ui.inspector_widgets import inspector_header, inspector_row
from slip.layers.properties import Prop
from slip.ui.theme import COLOR_CAUTION, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY


class OutputTextureLayer(TransformLayer):
    """Transformable layer drawing the live composite of a referenced Output Texture."""

    LAYER_TYPE = "Render Texture"
    FRAME_RESIZABLE = False  # the frame is the referenced output's size: the handles scale it
    ICON_NAME = "output_texture"
    CLI_FLAG = None
    MENU_PARENT = None
    MENU_LABEL = None
    MENU_SHORTCUT = None
    PROPERTIES = (
        Prop("output_name", "text", "", "Name of the output texture rendered into this layer (a prefab instance)."),
        Prop("overrides", "mapping", {}, "Per-layer property overrides for the instanced output: {layer name: {property: value}}."),
    )

    # Properties a prefab instance may override on layers inside the target.
    OVERRIDABLE_COMMON = ("opacity", "visible", "x", "y", "scale_x", "scale_y", "rotation")

    def __init__(self, output_name: str = "", name: str = None):
        layer_name = name or (f"{output_name} (RT)" if output_name else "Render Texture")
        super().__init__(name=layer_name)
        self.output_name = str(output_name)
        # Godot-style prefab overrides: {target layer name: {property: value}}.
        self.overrides: dict[str, dict] = {}
        self._layer_tree_ref = None  # set by LayerTree registration; used for target lookups
        # Set at RenderSpec build time; None means unresolvable or cyclic.
        self.nested_spec = None

    @property
    def is_valid(self) -> bool:
        return bool(self.output_name)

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
            warn = QLabel("Target unresolvable or cyclic (renders transparent).")
            warn.setStyleSheet(f"color: {COLOR_CAUTION}; font-size: 10px;")
            layout.addWidget(warn)

        layout.addWidget(inspector_header("Prefab Overrides"))
        self._override_hint = QLabel(
            "Override properties of layers inside the referenced output, like a Godot scene instance."
        )
        self._override_hint.setWordWrap(True)
        self._override_hint.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 10px;")
        layout.addWidget(self._override_hint)

        self._override_list = QVBoxLayout()
        self._override_list.setSpacing(2)
        layout.addLayout(self._override_list)

        add_row = QHBoxLayout()
        add_row.setSpacing(4)
        self._override_layer_combo = QComboBox()
        self._override_prop_combo = QComboBox()
        self._override_value = QLineEdit()
        self._override_value.setPlaceholderText("value")
        add_btn = QPushButton("Add")
        add_btn.clicked.connect(self._add_override)
        add_row.addWidget(self._override_layer_combo, 1)
        add_row.addWidget(self._override_prop_combo, 1)
        add_row.addWidget(self._override_value, 1)
        add_row.addWidget(add_btn)
        layout.addLayout(add_row)

        self._override_status = QLabel("")
        self._override_status.setStyleSheet(f"color: {COLOR_CAUTION}; font-size: 10px;")
        layout.addWidget(self._override_status)

        self._override_layer_combo.currentTextChanged.connect(self._on_override_layer_changed)
        self._refresh_override_controls()
        return widget

    # ------------------------------------------------------------------
    # Prefab override editing
    # ------------------------------------------------------------------

    def _target_layers(self) -> list:
        tree = getattr(self, "_layer_tree_ref", None)
        target = tree.get_output_by_name(self.output_name) if tree else None
        return target.all_layers() if target else []

    def _refresh_override_controls(self):
        layers = self._target_layers()
        self._override_layer_combo.clear()
        self._override_layer_combo.addItems([l.name for l in layers])

        while self._override_list.count():
            item = self._override_list.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        self._override_types: dict[tuple[str, str], type] = {}
        for layer in layers:
            for prop in self._overridable_props(layer):
                self._override_types[(layer.name, prop)] = type(getattr(layer, prop, 0.0))
        for layer_name, props in self.overrides.items():
            for prop, value in props.items():
                self._add_override_row(layer_name, prop, value)
        self._on_override_layer_changed(self._override_layer_combo.currentText())

    def _overridable_props(self, layer) -> list[str]:
        props = list(self.OVERRIDABLE_COMMON)
        for extra in layer._get_all_properties():
            if extra not in props and hasattr(layer, extra):
                props.append(extra)
        return props

    def _on_override_layer_changed(self, layer_name: str):
        self._override_prop_combo.clear()
        layer = next((l for l in self._target_layers() if l.name == layer_name), None)
        if layer is not None:
            self._override_prop_combo.addItems(self._overridable_props(layer))
        self._override_status.setText("")

    def _override_value_from_text(self, layer_name: str, prop: str, text: str):
        """Parse an override value using the target property's declared type."""
        kind = self._override_types.get((layer_name, prop), float)
        if kind is bool:
            lowered = text.strip().lower()
            if lowered in ("true", "1", "yes"):
                return True
            if lowered in ("false", "0", "no"):
                return False
            raise ValueError("Expected true or false")
        if kind is int:
            return int(text)
        if kind is float:
            return float(text)
        return text

    def _add_override_row(self, layer_name: str, prop: str, value):
        row = QHBoxLayout()
        row.setSpacing(4)
        label = QLabel(f"{layer_name}.{prop}")
        label.setStyleSheet(f"color: {COLOR_TEXT_PRIMARY}; font-size: 10px;")
        row.addWidget(label, 1)

        editor = QLineEdit(str(value))
        editor.setObjectName("override_value")

        def commit():
            try:
                parsed = self._override_value_from_text(layer_name, prop, editor.text())
            except (ValueError, TypeError) as e:
                self._override_status.setText(f"Invalid value for {prop}: {e}")
                return
            self.overrides.setdefault(layer_name, {})[prop] = parsed
            self._override_status.setText("")
            self.changed.emit()

        editor.editingFinished.connect(commit)
        row.addWidget(editor, 1)

        remove = QPushButton("x")
        remove.setFixedWidth(22)

        def on_remove():
            props = self.overrides.get(layer_name, {})
            props.pop(prop, None)
            if not props:
                self.overrides.pop(layer_name, None)
            self._refresh_override_controls()
            self.changed.emit()

        remove.clicked.connect(on_remove)
        row.addWidget(remove)

        container = QWidget()
        container.setLayout(row)
        self._override_list.addWidget(container)

    def _add_override(self):
        layer_name = self._override_layer_combo.currentText()
        prop = self._override_prop_combo.currentText()
        if not layer_name or not prop:
            self._override_status.setText("Choose a target layer and property first.")
            return
        try:
            value = self._override_value_from_text(layer_name, prop, self._override_value.text())
        except (ValueError, TypeError) as e:
            self._override_status.setText(f"Invalid value: {e}")
            return
        self.overrides.setdefault(layer_name, {})[prop] = value
        self._override_value.clear()
        self._refresh_override_controls()
        self.changed.emit()

    def _available_output_names(self) -> list[str]:
        """Names of all outputs in the document except this layer's own host output."""
        tree = getattr(self, "_layer_tree_ref", None)
        if tree is None:
            return [self.output_name] if self.output_name else []
        return [o.name for o in tree.output_textures]

    def frame_size(self, parent_w: float, parent_h: float) -> tuple[float, float]:
        """The referenced output's size (the resolved spec while rendering)."""
        if self.nested_spec is not None:
            return float(self.nested_spec.width), float(self.nested_spec.height)
        width, height = self.render_dimensions()
        return float(width), float(height)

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

        self.draw_in_frame(target, nested)

    def clone(self) -> "OutputTextureLayer":
        new_l = super().clone()
        new_l.output_name = self.output_name
        new_l.overrides = copy.deepcopy(self.overrides)
        new_l.nested_spec = None  # re-resolved at spec build; never share render state
        return new_l

    def to_dict(self) -> dict:
        d = super().to_dict()
        d["type"] = "render_texture"
        if self.output_name:
            d["output_name"] = self.output_name
        if self.overrides:
            d["overrides"] = copy.deepcopy(self.overrides)
        return d

    def update_from_dict(self, d: dict) -> bool:
        changed = super().update_from_dict(d)
        new_target = str(d.get("output_name", ""))
        if new_target != self.output_name:
            self.output_name = new_target
            changed = True
        if "overrides" in d:
            new_overrides = d["overrides"]
            if not isinstance(new_overrides, dict) or any(
                not isinstance(v, dict) for v in new_overrides.values()
            ):
                raise ValueError("'overrides' must be a mapping of layer names to property maps")
            if new_overrides != self.overrides:
                self.overrides = copy.deepcopy(new_overrides)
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
