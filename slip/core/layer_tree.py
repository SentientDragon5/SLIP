"""
SLIP LayerTree: UI-independent document model for layers, outputs and variables.
YAML work lives in slip.core.layer_yaml (mixed in); the OutputTexture model lives
in slip.core.output_texture.
"""

import os
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QColor, QTransform
from slip.layers.base_layer import BaseLayer, get_unique_layer_name
from slip.layers.group_layer import GroupLayer
from slip.layers.transform_layer import TransformLayer
from slip.core.texture_format import TextureFormat
from slip.core.preferences import PREFERENCES_BY_KEY, PROJECT, validated
from slip.core import project_folder
from slip.core.output_texture import OutputTexture
from slip.core.layer_yaml import LayerYamlMixin
from slip.core.variables import (
    VARIABLE_DEFAULTS, VARIABLE_GROUP, ProjectVariable, binding_problem, name_problem, normalized_value,
    set_bound_value, unique_variable_name, value_problem, variable_for_field,
)



class LayerTree(LayerYamlMixin, QObject):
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
    variable_value_changed = Signal(str)  # a value variable's value (the list of variables is unchanged)
    output_preview_updated = Signal(object)

    def __init__(self, width: int = 0, height: int = 0, bg_color: QColor | None = None, parent=None):
        super().__init__(parent)
        self._width: int = width
        self._height: int = height
        self._bg_color: QColor | None = bg_color
        self._export_path: str | None = None
        self._is_canvas_established: bool = False

        self.output_textures: list[OutputTexture] = []
        self._active_output: OutputTexture | None = None
        # Overridden project preferences ('textures.bit_depth': 16), even those at their default.
        # Saved as the `preferences:` block; the default output format comes from here.
        self.project_preferences: dict = {}

        self.variable_groups: list[dict] = [{"name": "Textures", "expanded": True}]
        self.texture_variable_groups: dict[str, str] = {}
        self.fake_user_textures: set[str] = set()
        self.variables: list[ProjectVariable] = []  # Float / Int / Bool / Color values layer fields bind to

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
            initial_out.set_default_format(self.default_texture_format)
            self.output_textures.append(initial_out)
            self._active_output = initial_out
            self.ensure_variable_group("Outputs")

    def project_preference(self, key: str):
        pref = PREFERENCES_BY_KEY[key]
        if pref.scope != PROJECT:
            raise KeyError(f"{key} is an editor preference; read it from slip.core.preferences.editor()")
        return self.project_preferences.get(key, pref.default)

    def set_project_preferences(self, values: dict):
        """Replace the project preferences (validated) and rebase outputs onto the default format."""
        self.project_preferences = {key: validated(key, value) for key, value in values.items()}
        fmt = self.default_texture_format
        for out in self.output_textures:
            out.set_default_format(fmt)

    def set_project_preference(self, key: str, value):
        """Override a project preference (kept even at its default value until cleared)."""
        self.set_project_preferences({**self.project_preferences, key: value})

    def is_project_preference_overridden(self, key: str) -> bool:
        return key in self.project_preferences

    def clear_project_preference(self, key: str):
        self.set_project_preferences({name: value for name, value in self.project_preferences.items() if name != key})

    @property
    def default_texture_format(self) -> TextureFormat:
        """Project default output format; each output stores only overrides of it."""
        return TextureFormat(
            channels=self.project_preference("textures.channels"),
            bit_depth=self.project_preference("textures.bit_depth"),
            color_space=self.project_preference("textures.color_space"),
        )

    def set_default_texture_format(self, fmt: TextureFormat):
        """Set the project default output format and rebase every output onto it
        (only the fields that change become overrides)."""
        requested = {"textures.channels": fmt.channels, "textures.bit_depth": fmt.bit_depth,
                     "textures.color_space": fmt.color_space}
        self.set_project_preferences({
            **self.project_preferences,
            **{key: value for key, value in requested.items() if value != self.project_preference(key)},
        })

    # -------------------------------------------------------------------------
    # Active Output Texture Delegation Properties
    # -------------------------------------------------------------------------

    @property
    def active_output(self) -> OutputTexture | None:
        return self._active_output

    @property
    def root_layers(self) -> list[BaseLayer]:
        return self._active_output.layers if self._active_output is not None else []

    @root_layers.setter
    def root_layers(self, layers: list[BaseLayer]):
        layers_list = list(layers) if layers is not None else []
        if layers_list and self._active_output is None:
            self.ensure_active_output()
        if self._active_output is not None:
            self._active_output.layers = layers_list
            self._auto_register_layer_textures(layers_list)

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
                layers=[],
                group="Outputs",
                is_canvas_established=is_canvas_established or self._is_canvas_established,
            )
            out.set_default_format(self.default_texture_format)
            self.output_textures.append(out)
            self._active_output = out

        self.ensure_variable_group("Outputs")
        if not self._is_updating:
            self.active_output_changed.emit(self._active_output)
            self.variables_changed.emit()
        return self._active_output

    def add_output_texture(
        self,
        name: str | None = None,
        width: int = 512,
        height: int = 512,
        bg_color: QColor | None = None,
        group: str = "Outputs",
        select: bool = True,
        output_class: type[OutputTexture] = OutputTexture,
    ) -> OutputTexture:
        """Create a new output (an OutputTexture, or an OutputVector), add it to the project,
        and optionally set it as active. The name defaults to the class's DEFAULT_NAME."""
        existing_names = [o.name for o in self.output_textures]
        unique_name = get_unique_layer_name(name or output_class.DEFAULT_NAME, existing_names)
        self.ensure_variable_group(group or "Outputs")
        out = output_class(
            name=unique_name,
            width=width,
            height=height,
            bg_color=bg_color,
            group=group or "Textures",
            is_canvas_established=True,
        )
        out.set_default_format(self.default_texture_format)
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
        for variable in self.variables:
            if variable.group == old_name:
                variable.group = unique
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
        for variable in self.variables:
            if variable.group == group_name:
                variable.group = "Textures"
        self.variables_changed.emit()

    # ------------------------------------------------------------------
    # Value variables (Float / Int / Bool / Color) and the fields bound to them
    # ------------------------------------------------------------------

    def variable(self, name: str) -> ProjectVariable | None:
        return next((variable for variable in self.variables if variable.name == name), None)

    def add_variable(self, kind: str, group: str = VARIABLE_GROUP) -> ProjectVariable:
        """A new variable of `kind` with a unique name and the kind's default value."""
        if kind not in VARIABLE_DEFAULTS:
            raise ValueError(f"Unknown variable type {kind!r}")
        self.ensure_variable_group(group)
        name = unique_variable_name(kind, [variable.name for variable in self.variables])
        variable = ProjectVariable(name, kind, normalized_value(kind, VARIABLE_DEFAULTS[kind]), group)
        self.variables.append(variable)
        self.variables_changed.emit()
        return variable

    def bound_fields(self, name: str) -> list[tuple[BaseLayer, str]]:
        """Every (layer, field path) bound to the variable `name`, across all outputs."""
        return [(layer, path) for layer in self.all_project_layers()
                for path, variable_name in layer.bindings.items() if variable_name == name]

    def set_variable_value(self, name: str, value):
        """Change a variable and every field bound to it."""
        variable = self.variable(name)
        problem = value_problem(variable.kind, value)
        if problem:
            raise ValueError(f"${name} {problem}")
        variable.value = normalized_value(variable.kind, value)
        for layer, prop in self.bound_fields(name):
            set_bound_value(layer, prop, variable.value)
            layer.changed.emit()
        self.variable_value_changed.emit(name)

    def rename_variable(self, old_name: str, new_name: str) -> str:
        """Rename a variable (made unique) and the references to it; returns the name used."""
        new_name = new_name.strip()
        if new_name == old_name or name_problem(new_name):
            return old_name
        new_name = unique_variable_name(new_name, [v.name for v in self.variables if v.name != old_name])
        for layer, prop in self.bound_fields(old_name):
            layer.bindings[prop] = new_name
        self.variable(old_name).name = new_name
        self.variables_changed.emit()
        return new_name

    def remove_variable(self, name: str):
        """Delete a variable; the fields bound to it keep its value."""
        for layer, prop in self.bound_fields(name):
            del layer.bindings[prop]
            layer.changed.emit()
        self.variables = [variable for variable in self.variables if variable.name != name]
        self.variables_changed.emit()

    def bind_field(self, layer: BaseLayer, path: str, name: str):
        """Bind a layer field (a field path, see BaseLayer.field_target) to a variable:
        the field takes the variable's value from now on."""
        problem = binding_problem(type(layer), path, self.variable(name), name)
        if problem:
            raise ValueError(f"{path} {problem}")
        layer.bindings[path] = name
        set_bound_value(layer, path, self.variable(name).value)
        layer.changed.emit()

    def bind_new_variable(self, layer: BaseLayer, path: str, name: str) -> ProjectVariable:
        """Create the variable `name` holding the field's current value, typed like the field,
        and bind the field to it (typing `$bevel` into a field with no $bevel yet)."""
        problem = name_problem(name)
        if problem:
            raise ValueError(problem)
        if self.variable(name) is not None:
            raise ValueError(f"${name} already exists")
        target = type(layer).field_target(path)
        if target is None:
            raise ValueError(f"{path} cannot reference a variable")
        attribute, index, spec = target
        current = getattr(layer, attribute)
        kind, value = variable_for_field(spec, current[index] if index is not None else current)
        self.ensure_variable_group(VARIABLE_GROUP)
        variable = ProjectVariable(name, kind, value, VARIABLE_GROUP)
        self.variables.append(variable)
        self.variables_changed.emit()
        self.bind_field(layer, path, name)
        return variable

    def unbind_field(self, layer: BaseLayer, path: str):
        """Detach a field from its variable; it keeps the current value."""
        del layer.bindings[path]
        layer.changed.emit()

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
        as a sibling of the project file (<project_stem>.png, or .svg for an OutputVector; the project folder name for <folder>/project.slip) and multiple exporting
        outputs save into a <project_stem>_export folder, one file per output
        name. Unsaved projects resolve relative to the working directory with
        the stem "output".
        """
        if project_path:
            project_dir = os.path.dirname(os.path.abspath(project_path))
            project_stem = project_folder.project_name(project_path)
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
                targets.append((out, os.path.join(project_dir, f"{project_stem}{out.EXPORT_EXTENSION}")))
            else:
                export_dir = os.path.join(project_dir, f"{project_stem}_export")
                targets.append((out, os.path.join(export_dir, f"{out.name}{out.EXPORT_EXTENSION}")))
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

    def texture_users(self, file_path: str) -> list[BaseLayer]:
        """Every layer, across all outputs, that draws the texture file `file_path`."""
        norm = os.path.abspath(file_path)
        return [layer for layer in self.all_project_layers()
                if getattr(layer, "file_path", None) and os.path.abspath(layer.file_path) == norm]

    def remove_texture(self, file_path: str) -> int:
        """Take a texture out of the project: the layers drawing it (in every output) and its
        fake user and group. The file on disk stays. Returns how many layers were removed."""
        norm = os.path.abspath(file_path)
        users = set(map(id, self.texture_users(norm)))

        def without_users(layers: list[BaseLayer]) -> list[BaseLayer]:
            kept = [layer for layer in layers if id(layer) not in users]
            for layer in kept:
                if isinstance(layer, GroupLayer):
                    layer.layers = without_users(layer.layers)
            return kept

        for out in self.output_textures:
            out.layers = without_users(out.layers)
            out.preview_image = None
        self.fake_user_textures.discard(norm)
        self.texture_variable_groups.pop(norm, None)
        self.selected_layers = [layer for layer in self.selected_layers if id(layer) not in users]
        self.update_live_canvas_dimensions()
        self.fake_user_changed.emit(norm, False)
        self.topology_changed.emit()
        self.variables_changed.emit()
        self.selection_changed.emit(self.selected_layers)
        return len(users)

    def all_layers(self) -> list[BaseLayer]:
        """Return a flat list of all layers in the active output texture."""
        return self._active_output.all_layers() if self._active_output is not None else []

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

    def parent_group(self, layer: BaseLayer) -> GroupLayer | None:
        """The group directly containing `layer`, or None at the top of the stack."""
        for candidate in self.all_layers():
            if isinstance(candidate, GroupLayer) and layer in candidate.layers:
                return candidate
        return None

    def parent_to_document(self, layer: BaseLayer) -> QTransform:
        """Maps the space `layer` is placed in (the canvas, or the frame of its group)
        to document pixels: the transforms of its enclosing groups, innermost first.
        A group's frame is the canvas size, so each uses the document size."""
        transform = QTransform()
        group = self.parent_group(layer)
        while group is not None:
            transform = transform * group.local_to_parent(self.width, self.height)
            group = self.parent_group(group)
        return transform

    def compute_effective_canvas_dimensions(self) -> tuple[int, int] | None:
        """Live calculate canvas dimensions adapting to the largest item in the layer stack."""
        all_l = self.all_layers()
        if not all_l:
            return None

        # Largest item with dimensions (e.g. image / vector layer)
        max_w, max_h = 0, 0
        max_area = 0
        for l in all_l:
            # Stretched layers follow the canvas, so they cannot size it.
            if (isinstance(l, TransformLayer) and l.LAYER_TYPE != "Crop" and l.visible
                    and l.anchor_min == l.anchor_max):
                w, h = l.frame_size(0.0, 0.0)
                if w > 0 and h > 0:
                    scaled_w = int(round(w * l.scale_x))
                    scaled_h = int(round(h * l.scale_y))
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
            clone = self._adopt_clone(l.clone())
            container.insert(idx + i, clone)
            pasted.append(clone)

        self.selected_layers = list(pasted)
        self.primary_layer = pasted[0] if pasted else None
        self.variables_changed.emit()
        self.topology_changed.emit()
        self.selection_changed.emit(self.selected_layers)
        return pasted

    def duplicate_selection(self) -> list[BaseLayer]:
        """Copy each selected layer (a selected group brings its children) just above its original;
        the copies become the selection."""
        duplicates = []
        for layer in self._outermost(self.selected_layers):
            container, index = self.find_parent(layer)
            if container is None or index < 0:
                continue
            duplicate = self._adopt_clone(layer.clone())
            container.insert(index, duplicate)
            duplicates.append(duplicate)
        if not duplicates:
            return []
        self.selected_layers = list(duplicates)
        self.primary_layer = duplicates[0]
        if self._active_output is not None:
            self._active_output.preview_image = None
        self.variables_changed.emit()
        self.topology_changed.emit()
        self.selection_changed.emit(self.selected_layers)
        return duplicates

    def _outermost(self, layers: list[BaseLayer]) -> list[BaseLayer]:
        """`layers` without those inside another of them (a group and its child: just the group)."""
        chosen = set(map(id, layers))

        def inside_chosen(layer) -> bool:
            return any(id(group) in chosen and group is not layer and layer in group.descendants()
                       for group in layers if isinstance(group, GroupLayer))
        return [layer for layer in layers if not inside_chosen(layer)]

    def _adopt_clone(self, clone: BaseLayer) -> BaseLayer:
        """Make a cloned layer (and, for a group, its children) part of the active output: unique
        names (names match layers to YAML), change signals, texture registration."""
        members = [clone, *(clone.descendants() if isinstance(clone, GroupLayer) else ())]
        names = [layer.name for layer in self.all_layers()]
        for member in members:
            member.name = get_unique_layer_name(member.name, names)
            names.append(member.name)
            member.changed.connect(lambda m=member: self._on_node_changed(m))
        self._auto_register_layer_textures(members)
        return clone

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

