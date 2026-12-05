"""SLIP Layer YAML: serialization, validation and reconciliation of project documents.

Holds the ~800 lines of declarative YAML work that used to live in layer_tree.py.
Applied as a mixin so every method keeps its original `self` semantics.
"""

import os
import re
import yaml
from PySide6.QtGui import QColor
from slip.layers.base_layer import BaseLayer
from slip.layers.group_layer import GroupLayer
from slip.core.preferences import PROJECT, from_nested, prefs_in, to_nested

PREFERENCES_BLOCK = "preferences"
from slip.core.output_texture import OutputTexture, GRAYSCALE_LAYER_TYPES
from slip.core.variables import (
    VARIABLE_KINDS, binding_problem, field_references, name_problem, reference_name, resolve_references,
    value_problem,
    variables_from_groups,
)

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
        if all(isinstance(x, (int, float)) or reference_name(x) is not None for x in data) and len(data) <= 4
        else dumper.represent_list(data)
    ),
)


def layer_dicts_from_yaml(raw_layers) -> list:
    """Normalize an output's `layers` (a list, or a mapping keyed by layer name) to a list."""
    if isinstance(raw_layers, list):
        return raw_layers
    if not isinstance(raw_layers, dict):
        return []
    layer_dicts = []
    for key, value in raw_layers.items():
        if isinstance(value, dict):
            layer_dict = dict(value)
            layer_dict.setdefault("name", str(key))
            layer_dict.setdefault("type", str(key).split()[0].lower())
            layer_dicts.append(layer_dict)
    return layer_dicts


class LayerYamlMixin:
    """YAML serialization / validation / reconciliation methods for LayerTree."""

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

            # 3. Value variables in this group
            items.extend(variable.to_dict() for variable in self.variables
                         if (variable.group if variable.group in valid_group_set else "Textures") == gname)

            data[gname] = items

        project_preferences = to_nested(self.project_preferences)
        if project_preferences:
            data[PREFERENCES_BLOCK] = project_preferences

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

            # Project preferences are metadata, not a variable group. validate_yaml
            # reports problems; here invalid entries are skipped.
            project_preferences, _problems = from_nested(data.get(PREFERENCES_BLOCK), PROJECT)
            variables = variables_from_groups(data)

            for gname_raw, group_val in data.items():
                if str(gname_raw) == PREFERENCES_BLOCK:
                    continue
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
                        layer_dicts = resolve_references(layer_dicts_from_yaml(item.get("layers", [])), variables)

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
            if list(variables.values()) != self.variables:
                topology_altered = True
            self.variables = list(variables.values())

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
        # Rebase every output's overrides onto the document default format.
        self.set_project_preferences(project_preferences)
        self.variables_changed.emit()
        self.topology_changed.emit()
        self.selection_changed.emit(self.selected_layers)
        return topology_altered, property_altered

    def validate_yaml(self, yaml_text: str) -> list[dict]:
        """Return syntax/semantic errors for YAML text without touching the document."""
        errors, _ = self._parse_and_validate_yaml(yaml_text)
        return errors

    def apply_yaml(self, yaml_text: str) -> tuple[bool, list[dict]]:
        """Parse, validate, and reconcile YAML text directly into LayerTree internal structure in-place."""
        errors, data = self._parse_and_validate_yaml(yaml_text)
        if errors:
            return False, errors
        return self._reconcile_yaml_dict(data)

    def _parse_and_validate_yaml(self, yaml_text: str) -> tuple[list[dict], dict | None]:
        """Parse YAML and run semantic validation; returns (errors, parsed_root)."""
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
            return [err_dict], None

        if not isinstance(data, dict):
            first_line = lines[0] if lines else None
            return [{
                "type": "validation",
                "line": 1,
                "column": 1,
                "problem": "YAML root must be a mapping of variable groups (e.g. 'Textures:').",
                "context": "Top-level structure",
                "snippet": first_line,
                "message": "Expected a YAML dictionary at the root.",
            }], None

        # 2. Logical Semantic Validation
        return self._validate_yaml_dict(data, yaml_text, lines), data

    def _reconcile_yaml_dict(self, data: dict) -> tuple[bool, list[dict]]:
        """Reconcile an already-validated YAML root into the document in-place."""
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

        from slip.layers import discover_layer_types, layer_class_for_type
        from slip.layers.custom_layer import NOT_TRUSTED, SCRIPT_FIELD, layer_class_for_script, yaml_type
        layer_classes = discover_layer_types()
        declared_variables = variables_from_groups(data) if not self._is_legacy_format(data) else {}
        available_types = ", ".join(
            getattr(cls, "LAYER_TYPE", "").lower().replace(" ", "_") for cls in layer_classes
        )

        def validation_error(line, column, problem, context, message):
            return {
                "type": "validation",
                "line": line,
                "column": column,
                "problem": problem,
                "context": context,
                "snippet": lines[line - 1] if line and 1 <= line <= len(lines) else None,
                "message": message,
            }

        def validate_layers_list(layers_list: list):
            for i, layer_item in enumerate(layers_list):
                if not isinstance(layer_item, dict):
                    errors.append(validation_error(
                        None, None,
                        f"Layer #{i + 1} must be a mapping of layer properties.",
                        "Layer specifications",
                        f"Layer #{i + 1} is not a dictionary.",
                    ))
                    continue
                if "type" not in layer_item:
                    continue

                raw_type = str(layer_item["type"])
                layer_name = str(layer_item.get("name", raw_type))
                layer_line, _ = find_loc(layer_name)
                if "script" in layer_item:
                    layer_class = layer_class_for_script(str(layer_item["script"]), raw_type)
                    script_problem = getattr(layer_class, "PROBLEM", None)
                    if script_problem and script_problem != NOT_TRUSTED:
                        l, c = find_loc("script", layer_line)
                        errors.append(validation_error(
                            l, c, f"Layer '{layer_name}' script {layer_item['script']}: {script_problem}.",
                            SCRIPT_FIELD.description, "Custom layer script cannot run",
                        ))
                        continue
                    if raw_type.lower().replace(" ", "_") != yaml_type(layer_class.LAYER_TYPE):
                        l, c = find_loc(raw_type, layer_line)
                        errors.append(validation_error(
                            l, c, f"Layer '{layer_name}' type '{raw_type}' does not match its script, "
                            f"which defines '{yaml_type(layer_class.LAYER_TYPE)}'.",
                            str(layer_item["script"]), "Custom layer type mismatch",
                        ))
                        continue
                    if script_problem == NOT_TRUSTED:
                        continue  # its properties are unknown until the user trusts and runs it
                else:
                    layer_class = layer_class_for_type(raw_type, layer_classes)
                if layer_class is None:
                    l, c = find_loc(raw_type, layer_line)
                    errors.append(validation_error(
                        l, c, f"Unknown layer type '{raw_type}'.",
                        f"Available: {available_types}",
                        f"Unrecognized layer type: {raw_type}",
                    ))
                    continue

                allowed_keys = layer_class.yaml_keys()
                for key, value in layer_item.items():
                    spec = layer_class.field_spec(str(key))
                    references = field_references(str(key), value) if spec is not None else []
                    for path, variable_name in references:
                        problem = binding_problem(layer_class, path, declared_variables.get(variable_name), variable_name)
                        if problem:
                            l, c = find_loc(str(key), layer_line)
                            errors.append(validation_error(
                                l, c, f"Layer '{layer_name}' ({raw_type}) '{path}' {problem}.",
                                "Fields reference project variables as $name.", f"Invalid reference in {key}",
                            ))
                    if references:
                        if not isinstance(value, list):
                            continue
                        # Check the pair's other items: references stand in as the default.
                        value = [spec.default[index] if reference_name(item) is not None else item
                                 for index, item in enumerate(value)]
                    if spec is None:
                        l, c = find_loc(str(key), layer_line)
                        errors.append(validation_error(
                            l, c,
                            f"Layer '{layer_name}' ({raw_type}) has no property '{key}'.",
                            "Allowed: " + ", ".join(sorted(allowed_keys)),
                            f"Unknown property: {key}",
                        ))
                        continue
                    if spec.name in ("name", "type"):
                        continue  # identity keys: checked above / matched by name
                    problem = spec.validate(value)
                    if problem:
                        l, c = find_loc(str(key), layer_line)
                        errors.append(validation_error(
                            l, c,
                            f"Layer '{layer_name}' ({raw_type}) '{key}' {problem}.",
                            spec.description,
                            f"Invalid value for {key}",
                        ))

                if issubclass(layer_class, GroupLayer) and "layers" in layer_item:
                    if isinstance(layer_item["layers"], list):
                        validate_layers_list(layer_item["layers"])
                    else:
                        l, c = find_loc(layer_name)
                        errors.append(validation_error(
                            l, c,
                            f"Group '{layer_name}' 'layers' must be a list of child layers.",
                            "Nested group layers",
                            "Group layers property is not a list.",
                        ))

        if not self._is_legacy_format(data):
            valid_var_types = {"output_texture", "output", "texture", "input_texture", "image", *VARIABLE_KINDS}
            seen_variable_names = set()
            for gname, gval in data.items():
                if str(gname) == PREFERENCES_BLOCK:
                    for problem in from_nested(gval, PROJECT)[1]:
                        l, c = find_loc(PREFERENCES_BLOCK)
                        errors.append(validation_error(
                            l, c, f"Project {problem}.",
                            "Project preferences: " + ", ".join(p.key for p in prefs_in(PROJECT)),
                            "Invalid project preference",
                        ))
                    continue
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
                                "context": "Available variable types: output_texture, texture, " + ", ".join(VARIABLE_KINDS),
                                "snippet": lines[l - 1] if 1 <= l <= len(lines) else None,
                                "message": f"Unrecognized variable type: {raw_vtype}",
                            })

                    variable_kind = str(item.get("type", "")).lower()
                    if variable_kind in VARIABLE_KINDS:
                        variable_name = item.get("name")
                        problem = name_problem(variable_name)
                        if not problem and variable_name in seen_variable_names:
                            problem = f"variable ${variable_name} is declared twice"
                        if not problem and "value" in item:
                            problem = value_problem(variable_kind, item["value"])
                            problem = problem and f"${variable_name} value {problem}"
                        seen_variable_names.add(variable_name)
                        if problem:
                            l, c = find_loc(str(variable_name))
                            errors.append(validation_error(
                                l, c, problem[0].upper() + problem[1:] + ".",
                                f"{VARIABLE_KINDS[variable_kind]} variable", "Invalid variable",
                            ))
                        continue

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
                        else:
                            validate_layers_list(layer_dicts_from_yaml(item["layers"]))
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
                elif "script" in d:
                    # A trusted, edited or moved script resolves to another class: rebuild the layer.
                    from slip.layers.custom_layer import layer_class_for_script
                    if type(matched_layer) is not layer_class_for_script(str(d["script"]), type_str):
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
