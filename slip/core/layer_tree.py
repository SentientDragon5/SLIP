"""
SLIP LayerTree: UI-Independent Document Model and Declarative Reconciliation Engine.
Acts as the single authoritative source of truth for output textures, layer hierarchy,
project variables, properties, and YAML serialization.
"""

import os
import re
import copy
import yaml
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QColor, QImage
from slip.layers.base_layer import BaseLayer, get_unique_layer_name
from slip.layers.group_layer import GroupLayer
from slip.core.texture_format import TextureFormat

# Layer types whose full-strength effect renders single-channel (grayscale) output.
GRAYSCALE_LAYER_TYPES = frozenset({"Heightmap"})


class IndentedYamlDumper(yaml.SafeDumper):
    """YAML Dumper ensuring sequence blocks indent with 2 spaces and short coordinate lists use flow style."""
    def increase_indent(self, flow=False, indentless=False):
        return super().increase_indent(flow, False)


def _flow_seq_rep(dumper, data):
    return dumper.represent_sequence("tag:yaml.org,2002:seq", data, flow_style=True)


IndentedYamlDumper.add_representer(
    list,
    lambda dumper, data: (
        _flow_seq_rep(dumper, data)
        if all(isinstance(x, (int, float)) for x in data) and len(data) <= 4
        else dumper.represent_list(data)
    ),
)


class OutputTexture:
    """Represents an output texture composition: a collection of layers with canvas & export settings."""

    def __init__(
        self,
        name: str = "Output Texture",
        width: int = 512,
        height: int = 512,
        bg_color: QColor | None = None,
        export_path: str | None = None,
        layers: list[BaseLayer] | None = None,
        group: str = "Textures",
        is_canvas_established: bool = True,
        exports: bool = True,
        dims_manual: bool = False,
    ):
        self.name: str = name
        self.width: int = int(width) if width > 0 else 512
        self.height: int = int(height) if height > 0 else 512
        self.bg_color: QColor | None = bg_color
        self.export_path: str | None = export_path
        self.layers: list[BaseLayer] = list(layers) if layers is not None else []
        self.group: str = group or "Textures"
        self.is_canvas_established: bool = bool(is_canvas_established)
        self.exports: bool = bool(exports)
        self.dims_manual: bool = bool(dims_manual)
        self.texture_format: TextureFormat = TextureFormat()
        self.preview_image: QImage | None = None

    def all_layers(self) -> list[BaseLayer]:
        """Return a flat list of all layers in this output texture."""
        results = []
        def walk(layer_list):
            for l in layer_list:
                results.append(l)
                if isinstance(l, GroupLayer) and hasattr(l, "layers"):
                    walk(l.layers)
        walk(self.layers)
        return results

    def to_dict(self) -> dict:
        """Serialize this output texture to a dictionary, storing only overridden parameters."""
        d = {
            "name": self.name,
            "type": "output_texture",
        }
        if int(self.width) != 512:
            d["width"] = int(self.width)
        if int(self.height) != 512:
            d["height"] = int(self.height)
        if self.bg_color is not None:
            d["background"] = self.bg_color.name().upper()
        if self.export_path:
            d["export_path"] = self.export_path
        if not self.exports:
            d["exports"] = False
        if self.dims_manual:
            d["dims_manual"] = True
        fmt_dict = self.texture_format.to_dict()
        if fmt_dict:
            d["format"] = fmt_dict
        if self.layers:
            d["layers"] = [l.to_dict() for l in self.layers]
        return d

    def apply_export_flags(self, data: dict) -> bool:
        """Restore exports/dims_manual flags from a serialized dict; True when a value changed."""
        changed = False
        if "exports" in data:
            val = bool(data["exports"])
            if self.exports != val:
                self.exports = val
                changed = True
        if "dims_manual" in data:
            val = bool(data["dims_manual"])
            if self.dims_manual != val:
                self.dims_manual = val
                changed = True
        if "format" in data:
            new_fmt = TextureFormat.from_dict(data["format"])
            if new_fmt != self.texture_format:
                self.texture_format = new_fmt
                changed = True
        return changed

    def get_visible_crop(self) -> BaseLayer | None:
        """First visible, fully-effective Crop layer in this output, or None."""
        for l in self.all_layers():
            if (
                getattr(l, "LAYER_TYPE", None) == "Crop"
                and getattr(l, "visible", True)
                and getattr(l, "opacity", 1.0) > 0
            ):
                return l
        return None

    def get_effective_dimensions(self) -> tuple[int, int]:
        """Dimensions of this output's rendered result: crop window size when a visible crop exists, else canvas size."""
        crop = self.get_visible_crop()
        if crop is not None:
            crop_w, crop_h = crop.get_window_size()
            return max(1, int(round(crop_w))), max(1, int(round(crop_h)))
        return int(self.width), int(self.height)

    def is_grayscale_stack(self) -> bool:
        """True when the visible layer stack produces grayscale (single-channel) output."""
        for l in self.all_layers():
            if not getattr(l, "visible", True) or getattr(l, "opacity", 1.0) <= 0:
                continue
            layer_type = getattr(l, "LAYER_TYPE", None)
            if layer_type in GRAYSCALE_LAYER_TYPES:
                return True
            # A full-strength desaturation also renders single-channel output
            if layer_type == "Saturation" and getattr(l, "saturation", 1.0) <= 1e-4:
                return True
        return False

    def get_effective_format(self) -> TextureFormat:
        """Declared format with stack-driven overrides applied (layers win over manual)."""
        manual = self.texture_format
        channels = "R" if self.is_grayscale_stack() else manual.channels
        return TextureFormat(channels=channels, bit_depth=manual.bit_depth, color_space=manual.color_space)


class LayerTree(QObject):
    """Authoritative document model for output textures, layer hierarchy, variables, and background."""

    # Reactive signals for decoupled observers (Canvas, LayerHierarchy, Inspector, VariablesPanel, TextEditor)
    topology_changed = Signal()
    node_modified = Signal(object)
    document_resized = Signal(int, int)
    document_bg_changed = Signal(object)
    selection_changed = Signal(list)
    fake_user_changed = Signal(str, bool)
    export_path_changed = Signal(object)
    active_output_changed = Signal(object)
    variables_changed = Signal()
    output_preview_updated = Signal(object)

    def __init__(self, width: int = 0, height: int = 0, bg_color: QColor | None = None, parent=None):
        super().__init__(parent)
        self._width: int = width
        self._height: int = height
        self._bg_color: QColor | None = bg_color
        self._export_path: str | None = None
        self._is_canvas_established: bool = False
        self._fallback_layers: list[BaseLayer] = []

        self.output_textures: list[OutputTexture] = []
        self._active_output: OutputTexture | None = None

        self.variable_groups: list[dict] = [{"name": "Textures", "expanded": True}]
        self.texture_variable_groups: dict[str, str] = {}
        self.fake_user_textures: set[str] = set()

        self.selected_layers: list[BaseLayer] = []
        self.primary_layer: BaseLayer | None = None
        self.clipboard: list[BaseLayer] = []
        self._is_updating: bool = False

        if width > 0 and height > 0:
            initial_out = OutputTexture(
                name="Output Texture",
                width=width,
                height=height,
                bg_color=bg_color,
                group="Outputs",
                is_canvas_established=True,
            )
            self.output_textures.append(initial_out)
            self._active_output = initial_out
            self.ensure_variable_group("Outputs")

    # -------------------------------------------------------------------------
    # Active Output Texture Delegation Properties
    # -------------------------------------------------------------------------

    @property
    def active_output(self) -> OutputTexture | None:
        return self._active_output

    @property
    def root_layers(self) -> list[BaseLayer]:
        if self._active_output is not None:
            return self._active_output.layers
        return self._fallback_layers

    @root_layers.setter
    def root_layers(self, layers: list[BaseLayer]):
        layers_list = list(layers) if layers is not None else []
        if layers_list and self._active_output is None:
            self.ensure_active_output()
        if self._active_output is not None:
            self._active_output.layers = layers_list
            self._auto_register_layer_textures(layers_list)
        else:
            self._fallback_layers = layers_list

    @property
    def width(self) -> int:
        if self._active_output is not None:
            return self._active_output.width
        return self._width

    @width.setter
    def width(self, val: int):
        self._width = int(val)
        if self._active_output is not None and val > 0:
            self._active_output.width = int(val)

    @property
    def height(self) -> int:
        if self._active_output is not None:
            return self._active_output.height
        return self._height

    @height.setter
    def height(self, val: int):
        self._height = int(val)
        if self._active_output is not None and val > 0:
            self._active_output.height = int(val)

    @property
    def bg_color(self) -> QColor | None:
        if self._active_output is not None:
            return self._active_output.bg_color
        return self._bg_color

    @bg_color.setter
    def bg_color(self, val: QColor | None):
        self._bg_color = val
        if self._active_output is not None:
            self._active_output.bg_color = val

    @property
    def export_path(self) -> str | None:
        if self._active_output is not None:
            return self._active_output.export_path
        return self._export_path

    @export_path.setter
    def export_path(self, val: str | None):
        self._export_path = val
        if self._active_output is not None:
            self._active_output.export_path = val

    @property
    def is_canvas_established(self) -> bool:
        if self._active_output is not None:
            return self._active_output.is_canvas_established
        return self._is_canvas_established

    @is_canvas_established.setter
    def is_canvas_established(self, val: bool):
        self._is_canvas_established = bool(val)
        if self._active_output is not None:
            self._active_output.is_canvas_established = bool(val)

    @property
    def has_data(self) -> bool:
        """Return True if there is a currently selected output texture in the workspace."""
        return self._active_output is not None

    # -------------------------------------------------------------------------
    # Output Texture & Variable Group Management
    # -------------------------------------------------------------------------

    def ensure_active_output(
        self,
        name: str = "Output Texture",
        width: int = 512,
        height: int = 512,
        is_canvas_established: bool = False,
    ) -> OutputTexture:
        """Ensure at least one OutputTexture exists and is currently selected."""
        if self._active_output is not None:
            return self._active_output

        if self.output_textures:
            self._active_output = self.output_textures[0]
        else:
            w = self._width if self._width > 0 else width
            h = self._height if self._height > 0 else height
            out = OutputTexture(
                name=name,
                width=w,
                height=h,
                bg_color=self._bg_color,
                export_path=self._export_path,
                layers=list(self._fallback_layers),
                group="Outputs",
                is_canvas_established=is_canvas_established or self._is_canvas_established,
            )
            self._fallback_layers = []
            self.output_textures.append(out)
            self._active_output = out

        self.ensure_variable_group("Outputs")
        if not self._is_updating:
            self.active_output_changed.emit(self._active_output)
            self.variables_changed.emit()
        return self._active_output

    def add_output_texture(
        self,
        name: str = "Output Texture",
        width: int = 512,
        height: int = 512,
        bg_color: QColor | None = None,
        group: str = "Outputs",
        select: bool = True,
    ) -> OutputTexture:
        """Create a new OutputTexture, add it to the project, and optionally set it as active."""
        existing_names = [o.name for o in self.output_textures]
        unique_name = get_unique_layer_name(name, existing_names)
        self.ensure_variable_group(group or "Outputs")
        out = OutputTexture(
            name=unique_name,
            width=width,
            height=height,
            bg_color=bg_color,
            group=group or "Textures",
            is_canvas_established=True,
        )
        self.output_textures.append(out)
        if select or self._active_output is None:
            self.set_active_output(out)
        else:
            self.variables_changed.emit()
            self.topology_changed.emit()
        return out

    def rename_output(self, output_tex: OutputTexture, new_name: str) -> str:
        """Rename an OutputTexture uniquely and update all render-texture layer references.

        Returns the unique name actually applied (unchanged if rename was rejected).
        """
        new_clean = (new_name or "").strip()
        if not new_clean or new_clean == output_tex.name:
            return output_tex.name
        existing = [o.name for o in self.output_textures if o is not output_tex]
        unique = get_unique_layer_name(new_clean, existing)
        old_name = output_tex.name
        output_tex.name = unique
        for out in self.output_textures:
            for layer in out.all_layers():
                if getattr(layer, "LAYER_TYPE", None) == "Render Texture" and layer.output_name == old_name:
                    layer.output_name = unique
                    layer.changed.emit()
        return unique

    def remove_output_texture(self, output_tex: OutputTexture):
        """Remove an OutputTexture. Selects another if available, or sets active_output to None (Welcome Screen)."""
        if output_tex not in self.output_textures:
            return
        idx = self.output_textures.index(output_tex)
        self.output_textures.remove(output_tex)
        if self._active_output is output_tex:
            if self.output_textures:
                next_idx = min(idx, len(self.output_textures) - 1)
                self.set_active_output(self.output_textures[next_idx])
            else:
                self._active_output = None
                self.selected_layers = []
                self.primary_layer = None
                self.active_output_changed.emit(None)
                self.variables_changed.emit()
                self.topology_changed.emit()
                self.selection_changed.emit([])
        else:
            self.variables_changed.emit()
            self.topology_changed.emit()

    def set_active_output(self, output_tex: OutputTexture | None):
        """Set the currently active OutputTexture in view."""
        if output_tex is not None and output_tex not in self.output_textures:
            self.output_textures.append(output_tex)

        if output_tex is None and self.output_textures:
            output_tex = self.output_textures[0]

        self._active_output = output_tex
        if output_tex is not None:
            self.selected_layers = [output_tex.layers[0]] if output_tex.layers else []
            self.primary_layer = self.selected_layers[0] if self.selected_layers else None
            self.document_resized.emit(output_tex.width, output_tex.height)
            self.document_bg_changed.emit(output_tex.bg_color)
            self.export_path_changed.emit(output_tex.export_path)
        else:
            self.selected_layers = []
            self.primary_layer = None
            self.document_bg_changed.emit(None)
            self.export_path_changed.emit(None)

        self.active_output_changed.emit(output_tex)
        self.variables_changed.emit()
        self.topology_changed.emit()
        self.selection_changed.emit(self.selected_layers)

    def ensure_variable_group(self, group_name: str, expanded: bool = True) -> dict:
        """Ensure a variable group exists in variable_groups."""
        name = (group_name or "Textures").strip() or "Textures"
        for g in self.variable_groups:
            if g["name"] == name:
                return g
        new_g = {"name": name, "expanded": bool(expanded)}
        self.variable_groups.append(new_g)
        return new_g

    def add_variable_group(self, base_name: str = "New Group") -> str:
        """Create a new foldable variable group and return its unique name."""
        existing = [g["name"] for g in self.variable_groups]
        unique = get_unique_layer_name(base_name, existing)
        self.variable_groups.append({"name": unique, "expanded": True})
        self.variables_changed.emit()
        return unique

    def rename_variable_group(self, old_name: str, new_name: str) -> str:
        """Rename an existing variable group and update all assigned variables."""
        new_clean = new_name.strip()
        if not new_clean or new_clean == old_name:
            return old_name
        existing = [g["name"] for g in self.variable_groups if g["name"] != old_name]
        unique = get_unique_layer_name(new_clean, existing)
        for g in self.variable_groups:
            if g["name"] == old_name:
                g["name"] = unique
                break
        for o in self.output_textures:
            if o.group == old_name:
                o.group = unique
        for k, v in list(self.texture_variable_groups.items()):
            if v == old_name:
                self.texture_variable_groups[k] = unique
        self.variables_changed.emit()
        return unique

    def remove_variable_group(self, group_name: str):
        """Remove a custom variable group, moving its variables to 'Textures'."""
        if group_name == "Textures":
            return
        self.ensure_variable_group("Textures")
        self.variable_groups = [g for g in self.variable_groups if g["name"] != group_name]
        for o in self.output_textures:
            if o.group == group_name:
                o.group = "Textures"
        for k, v in list(self.texture_variable_groups.items()):
            if v == group_name:
                self.texture_variable_groups[k] = "Textures"
        self.variables_changed.emit()

    def set_variable_group_expanded(self, group_name: str, expanded: bool):
        """Set the expanded/collapsed state of a foldable group."""
        for g in self.variable_groups:
            if g["name"] == group_name:
                g["expanded"] = bool(expanded)
                break

    def set_texture_group(self, file_path: str, group_name: str):
        """Assign an imported texture variable to a group."""
        if not file_path:
            return
        norm = os.path.abspath(file_path)
        target_group = (group_name or "Textures").strip() or "Textures"
        self.ensure_variable_group(target_group)
        self.texture_variable_groups[norm] = target_group
        self.variables_changed.emit()

    def get_texture_group(self, file_path: str) -> str:
        """Return the group name for a texture variable (defaults to 'Textures')."""
        if not file_path:
            return "Textures"
        norm = os.path.abspath(file_path)
        grp = self.texture_variable_groups.get(norm, "Textures")
        valid_names = {g["name"] for g in self.variable_groups}
        return grp if grp in valid_names else "Textures"

    def _auto_register_layer_textures(self, layers: list[BaseLayer]):
        """Automatically register any textures from layers into the 'Textures' variable group."""
        self.ensure_variable_group("Textures")
        def walk(layer_list):
            for l in layer_list:
                fp = getattr(l, "file_path", None)
                if fp:
                    norm = os.path.abspath(fp)
                    self.fake_user_textures.add(norm)
                    self.texture_variable_groups.setdefault(norm, "Textures")
                if isinstance(l, GroupLayer) and hasattr(l, "layers"):
                    walk(l.layers)
        walk(layers)

    # -------------------------------------------------------------------------
    # Standard LayerTree Operations
    # -------------------------------------------------------------------------

    def set_export_path(self, path: str | None):
        """Set cached export destination path on the active output texture."""
        norm = os.path.abspath(path) if path else None
        if self.export_path != norm:
            self.export_path = norm
            self.export_path_changed.emit(norm)
            self.topology_changed.emit()

    def get_output_by_name(self, name: str) -> OutputTexture | None:
        """Look up an OutputTexture by name (render-texture target resolution)."""
        return next((o for o in self.output_textures if o.name == name), None)

    def get_export_targets(self, project_path: str | None = None) -> list[tuple[OutputTexture, str]]:
        """Resolve (output_texture, absolute_path) for every output texture with exports enabled.

        An explicit per-output export path wins (relative paths resolve against
        the project file's directory). Otherwise a single exporting output saves
        as a sibling of the project (<project_stem>.png) and multiple exporting
        outputs save into a <project_stem>_export folder, one file per output
        name. Unsaved projects resolve relative to the working directory with
        the stem "output".
        """
        if project_path:
            project_dir = os.path.dirname(os.path.abspath(project_path))
            project_stem = os.path.splitext(os.path.basename(project_path))[0]
        else:
            project_dir = os.getcwd()
            project_stem = "output"

        exporting = [o for o in self.output_textures if o.exports]
        targets: list[tuple[OutputTexture, str]] = []
        for out in exporting:
            if out.export_path:
                path = out.export_path
                if not os.path.isabs(path):
                    path = os.path.join(project_dir, path)
                targets.append((out, os.path.abspath(path)))
            elif len(exporting) == 1:
                targets.append((out, os.path.join(project_dir, f"{project_stem}.png")))
            else:
                export_dir = os.path.join(project_dir, f"{project_stem}_export")
                targets.append((out, os.path.join(export_dir, f"{out.name}.png")))
        return targets

    def has_fake_user(self, file_path: str) -> bool:
        """Check if a texture file has a fake user enabled."""
        if not file_path:
            return False
        return os.path.abspath(file_path) in self.fake_user_textures

    def set_fake_user(self, file_path: str, enabled: bool):
        """Set or remove fake user for a texture file."""
        if not file_path:
            return
        norm = os.path.abspath(file_path)
        if enabled:
            self.ensure_variable_group("Textures")
            self.fake_user_textures.add(norm)
            self.texture_variable_groups.setdefault(norm, "Textures")
        else:
            self.fake_user_textures.discard(norm)
        self.fake_user_changed.emit(norm, enabled)
        self.variables_changed.emit()
        self.topology_changed.emit()

    def all_layers(self) -> list[BaseLayer]:
        """Return a flat list of all layers in the active output texture."""
        if self._active_output is not None:
            return self._active_output.all_layers()
        results = []
        def walk(layers):
            for l in layers:
                results.append(l)
                if isinstance(l, GroupLayer) and hasattr(l, "layers"):
                    walk(l.layers)
        walk(self._fallback_layers)
        return results

    def all_project_layers(self) -> list[BaseLayer]:
        """Return a flat list of all layers across all output textures in the project."""
        results = []
        for out in self.output_textures:
            results.extend(out.all_layers())
        return results

    def find_parent(self, layer: BaseLayer) -> tuple[list[BaseLayer], int]:
        """Find the containing list and index of a layer (root_layers or GroupLayer.layers)."""
        if layer in self.root_layers:
            return self.root_layers, self.root_layers.index(layer)
        for l in self.all_layers():
            if isinstance(l, GroupLayer) and layer in l.layers:
                return l.layers, l.layers.index(layer)
        return None, -1

    def compute_effective_canvas_dimensions(self) -> tuple[int, int] | None:
        """Live calculate canvas dimensions adapting to the largest item in the layer stack."""
        all_l = self.all_layers()
        if not all_l:
            return None

        # Largest item with dimensions (e.g. image / vector layer)
        max_w, max_h = 0, 0
        max_area = 0
        for l in all_l:
            if getattr(l, "LAYER_TYPE", None) != "Crop" and getattr(l, "visible", True):
                if hasattr(l, "render_dimensions"):
                    w, h = l.render_dimensions()
                else:
                    w = getattr(l, "width", 0)
                    h = getattr(l, "height", 0)
                if w > 0 and h > 0:
                    sx = getattr(l, "scale_x", 1.0)
                    sy = getattr(l, "scale_y", 1.0)
                    scaled_w = int(round(float(w) * float(sx)))
                    scaled_h = int(round(float(h) * float(sy)))
                    area = scaled_w * scaled_h
                    if area > max_area:
                        max_area = area
                        max_w, max_h = scaled_w, scaled_h

        if max_w > 0 and max_h > 0:
            return max_w, max_h
        return None

    def update_live_canvas_dimensions(self):
        """Update active output texture dimensions to live-calculated constraint dimensions."""
        if self._active_output is not None and self._active_output.dims_manual:
            return  # manually pinned dimensions in the inspector win over auto-sizing
        dims = self.compute_effective_canvas_dimensions()
        if dims is not None:
            new_w, new_h = dims
            if self.width != new_w or self.height != new_h:
                self.width = new_w
                self.height = new_h
                self.document_resized.emit(new_w, new_h)
                self.variables_changed.emit()

    def set_canvas_size(self, width: int, height: int, is_user_set: bool = True):
        """Set active output texture canvas dimensions."""
        if width <= 0 or height <= 0:
            return
        if self._active_output is None and is_user_set:
            self.ensure_active_output(width=width, height=height, is_canvas_established=True)
        if is_user_set:
            self.is_canvas_established = True
        if self.width != width or self.height != height:
            self.width = width
            self.height = height
            self.document_resized.emit(width, height)
            self.variables_changed.emit()

    def set_canvas_bg(self, color: QColor | None):
        """Set active output texture canvas background color."""
        if self.bg_color != color:
            self.bg_color = color
            self.document_bg_changed.emit(color)
            self.variables_changed.emit()

    def add_layer(self, layer: BaseLayer, parent: GroupLayer | None = None, index: int = 0) -> BaseLayer:
        """Add a layer to the active output texture (creating one if none exists) or into a group folder."""
        if not getattr(layer, "is_valid", True):
            return layer

        was_empty_project = (self._active_output is None)
        self.ensure_active_output(is_canvas_established=False)

        # Ensure unique name within active output texture
        layer.name = get_unique_layer_name(layer.name, [l.name for l in self.all_layers()])

        # Connect property change hook
        layer.changed.connect(lambda l=layer: self._on_node_changed(l))

        # Render Texture layers resolve their target through this tree
        if getattr(layer, "LAYER_TYPE", None) == "Render Texture":
            layer._layer_tree_ref = self

        # Auto-register any texture file into the 'Textures' variable group
        self._auto_register_layer_textures([layer])

        target_list = parent.layers if parent is not None else self.root_layers
        if index < 0 or index > len(target_list):
            target_list.append(layer)
        else:
            target_list.insert(index, layer)

        # Live update canvas dimensions based on constraints
        self.update_live_canvas_dimensions()

        self.selected_layers = [layer]
        self.primary_layer = layer
        if self._active_output is not None:
            self._active_output.preview_image = None
        self.topology_changed.emit()
        self.variables_changed.emit()
        self.selection_changed.emit(self.selected_layers)
        return layer

    def remove_layers(self, layers: list[BaseLayer]):
        """Remove specified layers from the tree."""
        if not layers:
            return
        removed = False
        for l in layers:
            container, idx = self.find_parent(l)
            if container is not None and idx >= 0:
                container.pop(idx)
                removed = True

        if removed:
            self.selected_layers = [l for l in self.selected_layers if l not in layers]
            if self._active_output is not None:
                self._active_output.preview_image = None
            self.update_live_canvas_dimensions()
            self.topology_changed.emit()
            self.variables_changed.emit()
            self.selection_changed.emit(self.selected_layers)

    def move_layer(self, layer: BaseLayer, delta: int) -> bool:
        """Move a layer up (-1) or down (+1) within its containing list."""
        container, idx = self.find_parent(layer)
        if container is None or idx < 0:
            return False

        new_idx = idx + delta
        if 0 <= new_idx < len(container):
            container[idx], container[new_idx] = container[new_idx], container[idx]
            if self._active_output is not None:
                self._active_output.preview_image = None
            self.topology_changed.emit()
            self.variables_changed.emit()
            return True
        return False

    def group_layers(self, layers: list[BaseLayer], group_name: str = "Group") -> GroupLayer | None:
        """Wrap specified layers into a new GroupLayer placed at the position of the first selected layer."""
        if not layers:
            return None

        sel_set = set(layers)
        top_selected = []
        for l in layers:
            has_ancestor = False
            for cand in self.all_layers():
                if isinstance(cand, GroupLayer) and cand in sel_set and l in cand.layers:
                    has_ancestor = True
                    break
            if not has_ancestor:
                top_selected.append(l)

        if not top_selected:
            return None

        first = top_selected[0]
        container, insert_idx = self.find_parent(first)
        if container is None:
            container = self.root_layers
            insert_idx = 0

        unique_group_name = get_unique_layer_name(group_name, [l.name for l in self.all_layers()])
        group = GroupLayer(name=unique_group_name)
        group.changed.connect(lambda g=group: self._on_node_changed(g))

        group_children = []
        for l in top_selected:
            c, idx = self.find_parent(l)
            if c is not None and idx >= 0:
                group_children.append(c.pop(idx))
                if c is container and idx < insert_idx:
                    insert_idx -= 1

        group.layers = group_children
        container.insert(insert_idx, group)

        self.selected_layers = [group]
        self.primary_layer = group
        self.topology_changed.emit()
        self.selection_changed.emit(self.selected_layers)
        return group

    def copy_selection(self):
        """Copy selected layers into internal clipboard."""
        if not self.selected_layers:
            return
        self.clipboard = [l.clone() for l in self.selected_layers]

    def cut_selection(self):
        """Cut selected layers to clipboard and remove them from document."""
        self.copy_selection()
        self.remove_layers(self.selected_layers)

    def paste(self, target_layer: BaseLayer | None = None) -> list[BaseLayer]:
        """Paste layers from clipboard as siblings next to target_layer or at root."""
        if not self.clipboard:
            return []

        self.ensure_active_output()
        container, idx = self.find_parent(target_layer) if target_layer else (self.root_layers, 0)
        if container is None:
            container = self.root_layers
            idx = 0

        pasted = []
        for i, l in enumerate(self.clipboard):
            clone = l.clone()
            clone.name = get_unique_layer_name(clone.name, [x.name for x in self.all_layers()])
            clone.changed.connect(lambda c=clone: self._on_node_changed(c))
            self._auto_register_layer_textures([clone])
            container.insert(idx + i, clone)
            pasted.append(clone)

        self.selected_layers = list(pasted)
        self.primary_layer = pasted[0] if pasted else None
        self.variables_changed.emit()
        self.topology_changed.emit()
        self.selection_changed.emit(self.selected_layers)
        return pasted

    def set_selection(self, layers: list[BaseLayer], primary: BaseLayer | None = None):
        """Update active selection, ensuring primary layer is first element."""
        layers_list = list(layers)
        if primary and primary in layers_list:
            self.primary_layer = primary
            ordered = [primary] + [l for l in layers_list if l is not primary]
        else:
            self.primary_layer = layers_list[0] if layers_list else None
            ordered = layers_list
        self.selected_layers = ordered
        self.selection_changed.emit(self.selected_layers)

    def _on_node_changed(self, node: BaseLayer):
        """Internal callback when a layer's changed signal fires."""
        if not self._is_updating:
            if self._active_output is not None:
                self._active_output.preview_image = None
            self.update_live_canvas_dimensions()
            self.node_modified.emit(node)

    # -------------------------------------------------------------------------
    # Declarative YAML Serialization & Diff-Aware Reconciliation
    # -------------------------------------------------------------------------

    def _collect_all_texture_paths(self) -> list[str]:
        """Collect all unique texture file paths across all output layers and fake-user variables."""
        paths = []
        seen = set()
        for l in self.all_project_layers():
            fp = getattr(l, "file_path", None)
            if fp:
                norm = os.path.abspath(fp)
                if norm not in seen:
                    seen.add(norm)
                    paths.append(norm)
        for fp in sorted(self.fake_user_textures):
            norm = os.path.abspath(fp)
            if norm not in seen:
                seen.add(norm)
                paths.append(norm)
        return paths

    def to_dict(self) -> dict:
        """Serialize full project hierarchically by variable groups, storing only overridden parameters."""
        self.ensure_variable_group("Textures")
        data: dict = {}
        valid_groups = [g["name"] for g in self.variable_groups]
        valid_group_set = set(valid_groups)
        all_tex_paths = self._collect_all_texture_paths()

        for g in self.variable_groups:
            gname = g["name"]
            items = []

            # 1. Output Textures in this group
            for out_tex in self.output_textures:
                out_grp = out_tex.group if out_tex.group in valid_group_set else "Textures"
                if out_grp != gname:
                    continue
                out_dict = out_tex.to_dict()
                if len(self.output_textures) > 1 and out_tex is self._active_output:
                    out_dict["active"] = True
                items.append(out_dict)

            # 2. Input Textures in this group
            for norm_path in all_tex_paths:
                t_grp = self.texture_variable_groups.get(norm_path, "Textures")
                if t_grp not in valid_group_set:
                    t_grp = "Textures"
                if t_grp != gname:
                    continue
                tex_entry = {
                    "name": os.path.basename(norm_path),
                    "type": "texture",
                    "path": norm_path,
                }
                if norm_path not in self.fake_user_textures:
                    tex_entry["fake_user"] = False
                items.append(tex_entry)

            data[gname] = items

        return data

    def to_yaml(self) -> str:
        """Serialize project variable groups, output textures, layers, and input textures to YAML."""
        d = self.to_dict()
        if not d:
            return "{}\n"
        return yaml.dump(d, Dumper=IndentedYamlDumper, sort_keys=False, default_flow_style=False, indent=2)

    def _is_legacy_format(self, data: dict) -> bool:
        """Return True if data uses the legacy top-level 'document'/'layers'/'outputs' schema."""
        legacy_keys = {"document", "layers", "outputs", "variable_groups", "has_active_output", "active_output"}
        if any(k in data for k in legacy_keys):
            return True
        if "textures" in data and "Textures" not in data:
            tex_val = data["textures"]
            if isinstance(tex_val, list) and all(
                isinstance(x, str) or (isinstance(x, dict) and "type" not in x and "path" in x)
                for x in tex_val
            ):
                return True
        return False

    def from_dict(self, data: dict):
        """Reconstruct document directly from hierarchical group dictionary (or legacy dict) in-place."""
        if not isinstance(data, dict):
            return

        if not self._is_legacy_format(data):
            self._from_hierarchical_dict(data)
            return

        self._is_updating = True
        try:
            # Legacy format support (.slip / .yaml files saved with 'document:' / 'layers:' / 'outputs:')
            self.variable_groups = [{"name": "Textures", "expanded": True}]
            if "variable_groups" in data and isinstance(data["variable_groups"], list):
                seen = {"Textures"}
                for g in data["variable_groups"]:
                    if isinstance(g, dict) and g.get("name"):
                        gname = str(g["name"])
                        if gname == "Textures":
                            self.variable_groups[0]["expanded"] = bool(g.get("expanded", True))
                        elif gname not in seen:
                            seen.add(gname)
                            self.variable_groups.append({"name": gname, "expanded": bool(g.get("expanded", True))})

            self.fake_user_textures = set()
            self.texture_variable_groups = {}
            if "textures" in data and isinstance(data["textures"], list):
                for item in data["textures"]:
                    if isinstance(item, dict):
                        p = item.get("path")
                        if p:
                            norm = os.path.abspath(p)
                            if item.get("fake_user", True):
                                self.fake_user_textures.add(norm)
                            grp = item.get("group", "Textures")
                            self.ensure_variable_group(grp)
                            self.texture_variable_groups[norm] = grp
                    elif isinstance(item, str):
                        norm = os.path.abspath(item)
                        self.fake_user_textures.add(norm)
                        self.texture_variable_groups[norm] = "Textures"

            if data.get("has_active_output") is False and not data.get("outputs") and not data.get("layers"):
                self.output_textures = []
                self._active_output = None
                self.selected_layers = []
                self.primary_layer = None
            elif "outputs" in data and isinstance(data["outputs"], list) and len(data["outputs"]) > 0:
                existing_by_name = {o.name: o for o in self.output_textures}
                new_outputs = []
                for i, od in enumerate(data["outputs"]):
                    if not isinstance(od, dict):
                        continue
                    oname = str(od.get("name", f"Output Texture {i + 1}"))
                    ow = int(od.get("width", 512))
                    oh = int(od.get("height", 512))
                    obg = od.get("background", None)
                    oexp = od.get("export_path", None)
                    ogrp = str(od.get("group", "Textures"))
                    self.ensure_variable_group(ogrp)

                    matched_out = existing_by_name.get(oname)
                    old_layers = matched_out.layers if matched_out else []
                    reconciled_layers, _, _ = self._reconcile_layer_list(od.get("layers", []), old_layers)

                    if matched_out is None:
                        matched_out = OutputTexture(
                            name=oname,
                            width=ow,
                            height=oh,
                            bg_color=QColor(obg) if obg else None,
                            export_path=os.path.abspath(oexp) if oexp else None,
                            layers=reconciled_layers,
                            group=ogrp,
                            is_canvas_established=True,
                        )
                    else:
                        matched_out.width = ow
                        matched_out.height = oh
                        matched_out.bg_color = QColor(obg) if obg else None
                        matched_out.export_path = os.path.abspath(oexp) if oexp else None
                        matched_out.layers = reconciled_layers
                        matched_out.group = ogrp
                        matched_out.is_canvas_established = True
                    matched_out.apply_export_flags(od)

                    self._auto_register_layer_textures(reconciled_layers)
                    new_outputs.append(matched_out)

                self.output_textures = new_outputs
                active_name = data.get("active_output")
                self._active_output = next(
                    (o for o in self.output_textures if o.name == active_name),
                    self.output_textures[0] if self.output_textures else None,
                )
                self.selected_layers = [self.root_layers[0]] if self.root_layers else []
                self.primary_layer = self.selected_layers[0] if self.selected_layers else None
            else:
                doc_info = data.get("document", {})
                oname = str(doc_info.get("name", "Output Texture"))
                w = int(doc_info.get("width", self.width if self.width > 0 else 512))
                h = int(doc_info.get("height", self.height if self.height > 0 else 512))
                bg = doc_info.get("background", None)
                new_export = doc_info.get("export_path", None)

                target_out = self._active_output or (self.output_textures[0] if self.output_textures else None)
                old_layers = target_out.layers if target_out else []
                layers_data = data.get("layers", [])
                reconciled, _, _ = self._reconcile_layer_list(layers_data, old_layers)

                if target_out is None:
                    target_out = OutputTexture(
                        name=oname,
                        width=w,
                        height=h,
                        bg_color=QColor(bg) if bg else None,
                        export_path=os.path.abspath(new_export) if new_export else None,
                        layers=reconciled,
                        group="Textures",
                        is_canvas_established=True,
                    )
                else:
                    target_out.name = oname
                    target_out.width = w
                    target_out.height = h
                    target_out.bg_color = QColor(bg) if bg else None
                    target_out.export_path = os.path.abspath(new_export) if new_export else None
                    target_out.layers = reconciled
                    target_out.is_canvas_established = True
                target_out.apply_export_flags(doc_info)

                self._auto_register_layer_textures(reconciled)
                self.output_textures = [target_out]
                self._active_output = target_out
                self.selected_layers = [self.root_layers[0]] if self.root_layers else []
                self.primary_layer = self.selected_layers[0] if self.selected_layers else None
        finally:
            self._is_updating = False

        if self._active_output is not None:
            self.document_resized.emit(self.width, self.height)
            self.document_bg_changed.emit(self.bg_color)
            self.export_path_changed.emit(self.export_path)
        self.active_output_changed.emit(self._active_output)
        self.variables_changed.emit()
        self.topology_changed.emit()
        self.selection_changed.emit(self.selected_layers)

    def _from_hierarchical_dict(self, data: dict) -> tuple[bool, bool]:
        """Reconcile hierarchical variable-group dictionary in-place. Returns (topology_changed, property_changed)."""
        self._is_updating = True
        topology_altered = False
        property_altered = False
        old_active = self._active_output
        old_w = self.width
        old_h = self.height
        old_bg = self.bg_color
        old_exp = self.export_path
        try:
            old_expanded = {g["name"]: g.get("expanded", True) for g in self.variable_groups}
            new_groups = []
            seen_groups = set()

            existing_outputs_by_name = {o.name: o for o in self.output_textures}
            new_outputs: list[OutputTexture] = []
            explicit_active: OutputTexture | None = None
            new_fake_users: set[str] = set()
            new_tex_groups: dict[str, str] = {}

            for gname_raw, group_val in data.items():
                gname = str(gname_raw).strip() or "Textures"
                expanded = old_expanded.get(gname, True)
                items_list = []
                if isinstance(group_val, list):
                    items_list = group_val
                elif isinstance(group_val, dict):
                    if "expanded" in group_val:
                        expanded = bool(group_val["expanded"])
                    if isinstance(group_val.get("variables"), list):
                        items_list = group_val["variables"]
                    elif isinstance(group_val.get("items"), list):
                        items_list = group_val["items"]

                if gname not in seen_groups:
                    seen_groups.add(gname)
                    new_groups.append({"name": gname, "expanded": expanded})

                for i, item in enumerate(items_list):
                    if not isinstance(item, dict):
                        continue
                    itype = str(item.get("type", "")).lower().replace(" ", "_")
                    # Infer type if omitted
                    if not itype:
                        if "layers" in item or "width" in item or "height" in item or "background" in item:
                            itype = "output_texture"
                        elif "path" in item or "file_path" in item:
                            itype = "texture"
                        else:
                            itype = "output_texture"

                    if itype in ("output_texture", "output"):
                        oname = str(item.get("name", f"Output Texture {len(new_outputs) + 1}")).strip() or "Output Texture"
                        ow = int(item.get("width", 512))
                        oh = int(item.get("height", 512))
                        obg = item.get("background", None)
                        oexp = item.get("export_path", None)

                        matched_out = existing_outputs_by_name.get(oname)
                        if matched_out is None and len(self.output_textures) == 1 and len(new_outputs) == 0:
                            # If user renamed the single output texture in YAML, preserve its instance
                            only_out = self.output_textures[0]
                            if only_out.name not in [
                                str(x.get("name", "")) for grp_v in data.values() if isinstance(grp_v, list) for x in grp_v if isinstance(x, dict)
                            ]:
                                matched_out = only_out
                                matched_out.name = oname
                                topology_altered = True

                        old_layers = matched_out.layers if matched_out else []
                        raw_layers = item.get("layers", [])
                        layer_dicts = []
                        if isinstance(raw_layers, list):
                            layer_dicts = raw_layers
                        elif isinstance(raw_layers, dict):
                            for lk, lv in raw_layers.items():
                                if isinstance(lv, dict):
                                    ld = dict(lv)
                                    ld.setdefault("name", str(lk))
                                    ld.setdefault("type", str(lk).split()[0].lower())
                                    layer_dicts.append(ld)

                        reconciled_layers, l_topo, l_prop = self._reconcile_layer_list(layer_dicts, old_layers)
                        if l_topo:
                            topology_altered = True
                        if l_prop:
                            property_altered = True

                        new_bg_col = QColor(obg) if obg else None
                        new_exp_abs = os.path.abspath(oexp) if oexp else None

                        if matched_out is None:
                            matched_out = OutputTexture(
                                name=oname,
                                width=ow,
                                height=oh,
                                bg_color=new_bg_col,
                                export_path=new_exp_abs,
                                layers=reconciled_layers,
                                group=gname,
                                is_canvas_established=True,
                            )
                            topology_altered = True
                        else:
                            if (
                                matched_out.width != ow
                                or matched_out.height != oh
                                or matched_out.bg_color != new_bg_col
                                or matched_out.export_path != new_exp_abs
                                or matched_out.group != gname
                            ):
                                property_altered = True
                            matched_out.width = ow
                            matched_out.height = oh
                            matched_out.bg_color = new_bg_col
                            matched_out.export_path = new_exp_abs
                            matched_out.layers = reconciled_layers
                            matched_out.group = gname
                            matched_out.is_canvas_established = True
                            if l_topo or l_prop:
                                matched_out.preview_image = None
                        if matched_out.apply_export_flags(item):
                            property_altered = True

                        if item.get("active", False):
                            explicit_active = matched_out

                        new_outputs.append(matched_out)
                    elif itype in ("texture", "input_texture", "image"):
                        p = item.get("path", item.get("file_path"))
                        if p:
                            norm = os.path.abspath(str(p))
                            new_tex_groups[norm] = gname
                            if item.get("fake_user", True):
                                new_fake_users.add(norm)

            if "Textures" not in seen_groups:
                new_groups.insert(0, {"name": "Textures", "expanded": old_expanded.get("Textures", True)})

            if [g["name"] for g in new_groups] != [g["name"] for g in self.variable_groups]:
                topology_altered = True
            self.variable_groups = new_groups

            if len(new_outputs) != len(self.output_textures) or any(a is not b for a, b in zip(new_outputs, self.output_textures)):
                topology_altered = True
            self.output_textures = new_outputs

            for out_tex in self.output_textures:
                for l in out_tex.all_layers():
                    fp = getattr(l, "file_path", None)
                    if fp:
                        norm = os.path.abspath(fp)
                        new_tex_groups.setdefault(norm, "Textures")
                        if norm not in new_fake_users and norm in self.fake_user_textures:
                            new_fake_users.add(norm)

            if new_fake_users != self.fake_user_textures or new_tex_groups != self.texture_variable_groups:
                topology_altered = True
            self.fake_user_textures = new_fake_users
            self.texture_variable_groups = new_tex_groups

            if explicit_active is not None:
                self._active_output = explicit_active
            elif old_active in self.output_textures:
                self._active_output = old_active
            elif self.output_textures:
                self._active_output = self.output_textures[0]
            else:
                self._active_output = None

            if self._active_output is not None:
                valid_sel = [l for l in self.selected_layers if l in self.all_layers()]
                if valid_sel:
                    self.selected_layers = valid_sel
                    self.primary_layer = valid_sel[0]
                else:
                    self.selected_layers = [self.root_layers[0]] if self.root_layers else []
                    self.primary_layer = self.selected_layers[0] if self.selected_layers else None
            else:
                self.selected_layers = []
                self.primary_layer = None
        finally:
            self._is_updating = False

        if self._active_output is not old_active:
            self.active_output_changed.emit(self._active_output)
        if self._active_output is not None:
            if self.width != old_w or self.height != old_h or self._active_output is not old_active:
                self.document_resized.emit(self.width, self.height)
            if self.bg_color != old_bg or self._active_output is not old_active:
                self.document_bg_changed.emit(self.bg_color)
            if self.export_path != old_exp or self._active_output is not old_active:
                self.export_path_changed.emit(self.export_path)
        self.variables_changed.emit()
        self.topology_changed.emit()
        self.selection_changed.emit(self.selected_layers)
        return topology_altered, property_altered

    def apply_yaml(self, yaml_text: str) -> tuple[bool, list[dict]]:
        """Parse, validate, and reconcile YAML text directly into LayerTree internal structure in-place."""
        lines = yaml_text.splitlines()

        # 1. Parse YAML syntax
        try:
            data = yaml.safe_load(yaml_text)
        except yaml.YAMLError as e:
            pm = getattr(e, "problem_mark", None)
            line_num = (pm.line + 1) if pm else None
            col_num = (pm.column + 1) if pm else None
            snippet = lines[line_num - 1] if (line_num and 1 <= line_num <= len(lines)) else None

            problem = getattr(e, "problem", str(e))
            if problem:
                problem = problem[0].upper() + problem[1:]

            context = getattr(e, "context", None)
            cm = getattr(e, "context_mark", None)
            if cm:
                context_str = f"{context} (line {cm.line + 1}, col {cm.column + 1})" if context else f"Line {cm.line + 1}"
            else:
                context_str = context

            err_dict = {
                "type": "syntax",
                "line": line_num,
                "column": col_num,
                "problem": problem or "YAML syntax error",
                "context": context_str,
                "snippet": snippet,
                "message": str(e),
            }
            return False, [err_dict]

        if not isinstance(data, dict):
            first_line = lines[0] if lines else None
            return False, [{
                "type": "validation",
                "line": 1,
                "column": 1,
                "problem": "YAML root must be a mapping of variable groups (e.g. 'Textures:').",
                "context": "Top-level structure",
                "snippet": first_line,
                "message": "Expected a YAML dictionary at the root.",
            }]

        # 2. Logical Semantic Validation
        validation_errors = self._validate_yaml_dict(data, yaml_text, lines)
        if validation_errors:
            return False, validation_errors

        if not self._is_legacy_format(data):
            try:
                topo_changed, prop_changed = self._from_hierarchical_dict(data)
                if not topo_changed and prop_changed:
                    self.node_modified.emit(None)
                return True, []
            except Exception as e:
                return False, [{
                    "type": "validation",
                    "line": None,
                    "column": None,
                    "problem": f"Reconciliation error: {e}",
                    "context": "Applying hierarchical group changes",
                    "snippet": None,
                    "message": str(e),
                }]

        # 3. Legacy format fallback ('document:' / 'layers:')
        layers_data = []
        if "layers" in data:
            raw_layers = data["layers"]
            if isinstance(raw_layers, list):
                layers_data = raw_layers
            elif isinstance(raw_layers, dict):
                for k, v in raw_layers.items():
                    if isinstance(v, dict):
                        d = dict(v)
                        if "name" not in d:
                            d["name"] = str(k)
                        if "type" not in d:
                            d["type"] = str(k).split()[0].lower()
                        layers_data.append(d)

        self._is_updating = True
        topology_altered = False
        property_altered = False
        try:
            self.ensure_active_output(is_canvas_established=True)

            # 4. Reconcile document properties
            doc_info = data.get("document", {})
            if isinstance(doc_info, dict):
                if "name" in doc_info and doc_info["name"]:
                    new_name = str(doc_info["name"]).strip()
                    if new_name and new_name != self._active_output.name:
                        self._active_output.name = new_name
                        topology_altered = True

                new_w = doc_info.get("width", self.width)
                new_h = doc_info.get("height", self.height)
                new_bg = doc_info.get("background", None)
                new_bg_color = QColor(new_bg) if new_bg else None

                if new_w != self.width or new_h != self.height:
                    self.width = int(new_w)
                    self.height = int(new_h)
                    self.document_resized.emit(self.width, self.height)

                if new_bg_color != self.bg_color:
                    self.bg_color = new_bg_color
                    self.document_bg_changed.emit(self.bg_color)

            # 5. In-place layer reconciliation
            reconciled_layers, topo_changed, prop_changed = self._reconcile_layer_list(layers_data, self.root_layers)
            self.root_layers = reconciled_layers
            topology_altered = topology_altered or topo_changed
            property_altered = prop_changed

            # 6. Reconcile fake users from textures section
            if "textures" in data and isinstance(data["textures"], list):
                new_fake = set()
                for item in data["textures"]:
                    if isinstance(item, dict) and item.get("fake_user", False):
                        p = item.get("path")
                        if p:
                            norm = os.path.abspath(p)
                            new_fake.add(norm)
                            grp = item.get("group", "Textures")
                            self.ensure_variable_group(grp)
                            self.texture_variable_groups[norm] = grp
                    elif isinstance(item, str):
                        norm = os.path.abspath(item)
                        new_fake.add(norm)
                        self.texture_variable_groups.setdefault(norm, "Textures")
                if new_fake != self.fake_user_textures:
                    self.fake_user_textures = new_fake
                    topology_altered = True

            self._auto_register_layer_textures(self.root_layers)
        except Exception as e:
            return False, [{
                "type": "validation",
                "line": None,
                "column": None,
                "problem": f"Reconciliation error: {e}",
                "context": "Applying layer changes",
                "snippet": None,
                "message": str(e),
            }]
        finally:
            self._is_updating = False

        self.variables_changed.emit()
        if topology_altered:
            self.topology_changed.emit()
        elif property_altered:
            self.node_modified.emit(None)

        return True, []

    def _validate_yaml_dict(self, data: dict, yaml_text: str, lines: list[str]) -> list[dict]:
        """Validate logical structure of parsed YAML and collect all errors with line/column."""
        errors = []

        def find_loc(target: str, start_line: int = 1) -> tuple[int, int]:
            if not target:
                return 1, 1
            pattern = re.compile(rf"\b{re.escape(str(target))}\b")
            for idx in range(start_line - 1, len(lines)):
                m = pattern.search(lines[idx])
                if m:
                    return idx + 1, m.start() + 1
            for idx in range(start_line - 1, len(lines)):
                pos = lines[idx].find(str(target))
                if pos >= 0:
                    return idx + 1, pos + 1
            return 1, 1

        from slip.layers import discover_layer_types
        valid_layer_types = {
            "solid", "base", "base_layer", "solid_layer",
            "image", "import", "import_layer", "image_layer",
            "transform", "transform_layer",
            "group", "group_layer", "folder",
            "exposure", "exposure_layer",
            "colorize", "colorize_layer", "color_adjust",
            "saturation", "saturation_layer", "hsl",
            "remove_background", "remove_bg", "removebackgroundlayer",
        }
        for cls in discover_layer_types():
            lt = getattr(cls, "LAYER_TYPE", "").lower().replace(" ", "_")
            if lt:
                valid_layer_types.add(lt)
            valid_layer_types.add(cls.__name__.lower())

        def validate_layers_list(layers_list: list):
            for i, layer_item in enumerate(layers_list):
                if not isinstance(layer_item, dict):
                    errors.append({
                        "type": "validation",
                        "line": None,
                        "column": None,
                        "problem": f"Layer #{i + 1} must be a mapping of layer properties.",
                        "context": "Layer specifications",
                        "snippet": None,
                        "message": f"Layer #{i + 1} is not a dictionary.",
                    })
                    continue

                if "type" in layer_item:
                    raw_type = str(layer_item["type"])
                    norm_type = raw_type.lower().replace(" ", "_")
                    if norm_type not in valid_layer_types:
                        l, c = find_loc(raw_type)
                        errors.append({
                            "type": "validation",
                            "line": l,
                            "column": c,
                            "problem": f"Unknown layer type '{raw_type}'.",
                            "context": "Available: import, exposure, colorize, saturation, remove_background, color_grading, tint, brightness_contrast, invert, vignette, guides, group",
                            "snippet": lines[l - 1] if 1 <= l <= len(lines) else None,
                            "message": f"Unrecognized layer type: {raw_type}",
                        })

                if str(layer_item.get("type", "")).lower() in ("group", "group_layer", "folder"):
                    if "layers" in layer_item:
                        if not isinstance(layer_item["layers"], list):
                            l, c = find_loc(layer_item.get("name", "group"))
                            errors.append({
                                "type": "validation",
                                "line": l,
                                "column": c,
                                "problem": f"Group '{layer_item.get('name', 'group')}' 'layers' must be a list of child layers.",
                                "context": "Nested group layers",
                                "snippet": lines[l - 1] if 1 <= l <= len(lines) else None,
                                "message": "Group layers property is not a list.",
                            })
                        else:
                            validate_layers_list(layer_item["layers"])

        if not self._is_legacy_format(data):
            valid_var_types = {"output_texture", "output", "texture", "input_texture", "image"}
            for gname, gval in data.items():
                if not isinstance(gval, (list, dict)):
                    l, c = find_loc(str(gname))
                    errors.append({
                        "type": "validation",
                        "line": l,
                        "column": c,
                        "problem": f"Variable group '{gname}' must be a list of variables.",
                        "context": "Variable group structure",
                        "snippet": lines[l - 1] if 1 <= l <= len(lines) else None,
                        "message": f"Invalid group '{gname}'.",
                    })
                    continue

                items = gval if isinstance(gval, list) else gval.get("variables", gval.get("items", []))
                if not isinstance(items, list):
                    continue
                for v_idx, item in enumerate(items):
                    if not isinstance(item, dict):
                        errors.append({
                            "type": "validation",
                            "line": None,
                            "column": None,
                            "problem": f"Variable #{v_idx + 1} in group '{gname}' must be a mapping.",
                            "context": f"Group '{gname}'",
                            "snippet": None,
                            "message": "Variable item is not a dictionary.",
                        })
                        continue

                    if "type" in item:
                        raw_vtype = str(item["type"])
                        norm_vtype = raw_vtype.lower().replace(" ", "_")
                        if norm_vtype not in valid_var_types:
                            l, c = find_loc(raw_vtype)
                            errors.append({
                                "type": "validation",
                                "line": l,
                                "column": c,
                                "problem": f"Unknown variable type '{raw_vtype}'.",
                                "context": "Available variable types: output_texture, texture",
                                "snippet": lines[l - 1] if 1 <= l <= len(lines) else None,
                                "message": f"Unrecognized variable type: {raw_vtype}",
                            })

                    for dim_key in ("width", "height"):
                        if dim_key in item:
                            try:
                                val = int(item[dim_key])
                                if val <= 0:
                                    raise ValueError()
                            except (ValueError, TypeError):
                                l, c = find_loc(str(item[dim_key]))
                                errors.append({
                                    "type": "validation",
                                    "line": l,
                                    "column": c,
                                    "problem": f"Output Texture '{dim_key}' must be a positive integer, got '{item[dim_key]}'.",
                                    "context": "Output Texture dimensions",
                                    "snippet": lines[l - 1] if 1 <= l <= len(lines) else None,
                                    "message": f"Invalid {dim_key}.",
                                })

                    if "layers" in item:
                        if not isinstance(item["layers"], (list, dict)):
                            l, c = find_loc("layers")
                            errors.append({
                                "type": "validation",
                                "line": l,
                                "column": c,
                                "problem": "'layers' in output_texture must be a list of layer configurations.",
                                "context": "Output Texture layers",
                                "snippet": lines[l - 1] if 1 <= l <= len(lines) else None,
                                "message": "Invalid 'layers' format.",
                            })
                        elif isinstance(item["layers"], list):
                            validate_layers_list(item["layers"])
            return errors

        # Check legacy document section
        if "document" in data:
            doc = data["document"]
            if not isinstance(doc, dict):
                l, c = find_loc("document")
                errors.append({
                    "type": "validation",
                    "line": l,
                    "column": c,
                    "problem": "'document' must be a mapping (e.g. width: 1920, height: 1080).",
                    "context": "Document settings",
                    "snippet": lines[l - 1] if 1 <= l <= len(lines) else None,
                    "message": "Invalid 'document' format.",
                })
            else:
                if "width" in doc:
                    try:
                        w = int(doc["width"])
                        if w <= 0:
                            raise ValueError()
                    except (ValueError, TypeError):
                        l, c = find_loc(str(doc["width"]))
                        errors.append({
                            "type": "validation",
                            "line": l,
                            "column": c,
                            "problem": f"Document 'width' must be a positive integer, got '{doc['width']}'.",
                            "context": "Document dimensions",
                            "snippet": lines[l - 1] if 1 <= l <= len(lines) else None,
                            "message": "Invalid document width.",
                        })
                if "height" in doc:
                    try:
                        h = int(doc["height"])
                        if h <= 0:
                            raise ValueError()
                    except (ValueError, TypeError):
                        l, c = find_loc(str(doc["height"]))
                        errors.append({
                            "type": "validation",
                            "line": l,
                            "column": c,
                            "problem": f"Document 'height' must be a positive integer, got '{doc['height']}'.",
                            "context": "Document dimensions",
                            "snippet": lines[l - 1] if 1 <= l <= len(lines) else None,
                            "message": "Invalid document height.",
                        })

        # Check legacy textures section
        if "textures" in data:
            texs = data["textures"]
            if not isinstance(texs, list):
                l, c = find_loc("textures")
                errors.append({
                    "type": "validation",
                    "line": l,
                    "column": c,
                    "problem": "'textures' must be a list of texture objects.",
                    "context": "Texture library",
                    "snippet": lines[l - 1] if 1 <= l <= len(lines) else None,
                    "message": "Invalid 'textures' format.",
                })

        # Check legacy layers section
        if "layers" in data:
            layers = data["layers"]
            if not isinstance(layers, (list, dict)):
                l, c = find_loc("layers")
                errors.append({
                    "type": "validation",
                    "line": l,
                    "column": c,
                    "problem": "'layers' must be a list or mapping of layer configurations.",
                    "context": "Layer hierarchy",
                    "snippet": lines[l - 1] if 1 <= l <= len(lines) else None,
                    "message": "Invalid 'layers' format.",
                })
            elif isinstance(layers, list):
                validate_layers_list(layers)

        return errors

    def _reconcile_layer_list(
        self, target_dicts: list[dict], existing_layers: list[BaseLayer]
    ) -> tuple[list[BaseLayer], bool, bool]:
        """Reconcile a list of layer dictionaries against existing layer nodes in-place.
        Preserves existing QImage textures, caches, and identities.
        """
        existing_by_name = {l.name: l for l in existing_layers}
        reconciled = []
        topology_changed = len(target_dicts) != len(existing_layers)
        property_changed = False

        for i, d in enumerate(target_dicts):
            name = d.get("name", f"Layer {i + 1}")
            type_str = str(d.get("type", "")).lower().replace(" ", "_")

            matched_layer = existing_by_name.get(name)
            if matched_layer is not None:
                cand_type = getattr(matched_layer, "LAYER_TYPE", "").lower().replace(" ", "_")
                if type_str and type_str not in (cand_type, matched_layer.__class__.__name__.lower()):
                    matched_layer = None

            if matched_layer is not None:
                if matched_layer.update_from_dict(d):
                    property_changed = True

                if isinstance(matched_layer, GroupLayer):
                    child_dicts = d.get("layers", []) if isinstance(d.get("layers"), list) else []
                    reconciled_children, c_topo, c_prop = self._reconcile_layer_list(child_dicts, matched_layer.layers)
                    matched_layer.layers = reconciled_children
                    if c_topo:
                        topology_changed = True
                    if c_prop:
                        property_changed = True

                reconciled.append(matched_layer)
                if i < len(existing_layers) and existing_layers[i] is not matched_layer:
                    topology_changed = True
            else:
                from slip.layers import create_layer_from_dict
                new_l = create_layer_from_dict(d)
                if new_l:
                    new_l.changed.connect(lambda l=new_l: self._on_node_changed(l))
                    reconciled.append(new_l)
                    topology_changed = True

        return reconciled, topology_changed, property_changed
