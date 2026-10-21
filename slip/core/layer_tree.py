"""
SLIP LayerTree: UI-Independent Document Model and Declarative Reconciliation Engine.
Acts as the single authoritative source of truth for layer hierarchy, properties, and YAML serialization.
"""

import os
import re
import yaml
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QColor, QImage
from slip.layers.base_layer import BaseLayer, get_unique_layer_name
from slip.layers.group_layer import GroupLayer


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


class LayerTree(QObject):
    """Authoritative document model for the layer hierarchy, document dimensions, and background."""

    # Reactive signals for decoupled observers (Canvas, LayerViewer, LayerInspector, TextEditor)
    topology_changed = Signal()
    node_modified = Signal(object)
    document_resized = Signal(int, int)
    document_bg_changed = Signal(object)
    selection_changed = Signal(list)
    fake_user_changed = Signal(str, bool)
    export_path_changed = Signal(object)

    def __init__(self, width: int = 0, height: int = 0, bg_color: QColor | None = None, parent=None):
        super().__init__(parent)
        self.root_layers: list[BaseLayer] = []
        self.width = width
        self.height = height
        self.bg_color = bg_color
        self.export_path: str | None = None
        self.selected_layers: list[BaseLayer] = []
        self.primary_layer: BaseLayer | None = None
        self.clipboard: list[BaseLayer] = []
        self._is_updating = False
        self.fake_user_textures: set[str] = set()
        self.is_canvas_established: bool = False

    @property
    def has_data(self) -> bool:
        """Return True if project contains active layers, fake user textures, established canvas, or project configurations."""
        if bool(self.root_layers):
            return True
        if bool(self.fake_user_textures):
            return True
        if bool(self.export_path):
            return True
        if self.bg_color is not None:
            return True
        if self.is_canvas_established:
            return True
        return False

    def set_export_path(self, path: str | None):
        """Set cached export destination path."""
        norm = os.path.abspath(path) if path else None
        if self.export_path != norm:
            self.export_path = norm
            self.export_path_changed.emit(norm)
            self.topology_changed.emit()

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
            self.fake_user_textures.add(norm)
        else:
            self.fake_user_textures.discard(norm)
        self.fake_user_changed.emit(norm, enabled)
        self.topology_changed.emit()

    def all_layers(self) -> list[BaseLayer]:
        """Return a flat list of all layers across the entire tree hierarchy."""
        results = []
        def walk(layers):
            for l in layers:
                results.append(l)
                if isinstance(l, GroupLayer) and hasattr(l, "layers"):
                    walk(l.layers)
        walk(self.root_layers)
        return results


    def find_parent(self, layer: BaseLayer) -> tuple[list[BaseLayer], int]:
        """Find the containing list and index of a layer (root_layers or GroupLayer.layers)."""
        if layer in self.root_layers:
            return self.root_layers, self.root_layers.index(layer)
        for l in self.all_layers():
            if isinstance(l, GroupLayer) and layer in l.layers:
                return l.layers, l.layers.index(layer)
        return None, -1

    def set_canvas_size(self, width: int, height: int, is_user_set: bool = True):
        """Set document canvas dimensions."""
        if width <= 0 or height <= 0:
            return
        if is_user_set:
            self.is_canvas_established = True
        if self.width != width or self.height != height:
            self.width = width
            self.height = height
            self.document_resized.emit(width, height)

    def set_canvas_bg(self, color: QColor | None):
        """Set document canvas background color."""
        if self.bg_color != color:
            self.bg_color = color
            self.document_bg_changed.emit(color)

    def add_layer(self, layer: BaseLayer, parent: GroupLayer | None = None, index: int = 0) -> BaseLayer:
        """Add a layer to the document root or into a group folder."""
        if not getattr(layer, "is_valid", True):
            return layer

        # Ensure unique name
        layer.name = get_unique_layer_name(layer.name, [l.name for l in self.all_layers()])

        # Connect property change hook
        layer.changed.connect(lambda l=layer: self._on_node_changed(l))

        target_list = parent.layers if parent is not None else self.root_layers
        if index < 0 or index > len(target_list):
            target_list.append(layer)
        else:
            target_list.insert(index, layer)

        # Auto-size canvas on first layer only if not already established
        if not self.is_canvas_established:
            if hasattr(layer, "width") and hasattr(layer, "height") and layer.width > 0 and layer.height > 0:
                self.set_canvas_size(layer.width, layer.height, is_user_set=True)
            elif len(self.root_layers) == 1:
                self.set_canvas_size(512, 512, is_user_set=False)

        self.selected_layers = [layer]
        self.primary_layer = layer
        self.topology_changed.emit()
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
            self.topology_changed.emit()
            self.selection_changed.emit(self.selected_layers)

    def move_layer(self, layer: BaseLayer, delta: int) -> bool:
        """Move a layer up (-1) or down (+1) within its containing list."""
        container, idx = self.find_parent(layer)
        if container is None or idx < 0:
            return False

        new_idx = idx + delta
        if 0 <= new_idx < len(container):
            container[idx], container[new_idx] = container[new_idx], container[idx]
            self.topology_changed.emit()
            return True
        return False

    def group_layers(self, layers: list[BaseLayer], group_name: str = "Group") -> GroupLayer | None:
        """Wrap specified layers into a new GroupLayer placed at the position of the first selected layer."""
        if not layers:
            return None

        # Filter out children if ancestor is also selected
        sel_set = set(layers)
        top_selected = []
        for l in layers:
            p, _ = self.find_parent(l)
            # Find if any parent group is in sel_set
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

        # Remove items from current containers and place into group
        group_children = []
        for l in top_selected:
            c, idx = self.find_parent(l)
            if c is not None and idx >= 0:
                group_children.append(c.pop(idx))
                # Adjust insert_idx if we removed an item before it in the same container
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

        container, idx = self.find_parent(target_layer) if target_layer else (self.root_layers, 0)
        if container is None:
            container = self.root_layers
            idx = 0

        pasted = []
        for i, l in enumerate(self.clipboard):
            clone = l.clone()
            clone.name = get_unique_layer_name(clone.name, [x.name for x in self.all_layers()])
            clone.changed.connect(lambda c=clone: self._on_node_changed(c))
            container.insert(idx + i, clone)
            pasted.append(clone)

        self.selected_layers = list(pasted)
        self.primary_layer = pasted[0] if pasted else None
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
            if not self.is_canvas_established:
                if node and hasattr(node, "width") and hasattr(node, "height") and node.width > 0 and node.height > 0:
                    self.set_canvas_size(node.width, node.height, is_user_set=True)
            self.node_modified.emit(node)

    # -------------------------------------------------------------------------
    # Declarative YAML Serialization & Diff-Aware Reconciliation
    # -------------------------------------------------------------------------

    def to_dict(self) -> dict:
        """Serialize full document model to a structured dictionary."""
        doc_data = {
            "width": int(self.width),
            "height": int(self.height),
            "background": self.bg_color.name().upper() if self.bg_color else None,
        }
        if self.export_path:
            doc_data["export_path"] = self.export_path

        data = {
            "document": doc_data,
            "layers": [l.to_dict() for l in self.root_layers],
        }
        if self.fake_user_textures:
            data["textures"] = [{"path": p, "fake_user": True} for p in sorted(self.fake_user_textures)]
        return data

    def to_yaml(self) -> str:
        """Serialize document to a formatted YAML string with clean indentation and vector formatting."""
        return yaml.dump(self.to_dict(), Dumper=IndentedYamlDumper, sort_keys=False, default_flow_style=False, indent=2)

    def from_dict(self, data: dict):
        """Reconstruct document directly from dictionary in-place."""
        if not isinstance(data, dict):
            return

        self._is_updating = True
        try:
            doc_info = data.get("document", {})
            w = doc_info.get("width", self.width)
            h = doc_info.get("height", self.height)
            bg = doc_info.get("background", None)
            self.width = int(w)
            self.height = int(h)
            self.bg_color = QColor(bg) if bg else None
            self.is_canvas_established = True
            new_export = doc_info.get("export_path", None)
            self.export_path = os.path.abspath(new_export) if new_export else None

            # Restore fake user textures
            self.fake_user_textures = set()
            if "textures" in data and isinstance(data["textures"], list):
                for item in data["textures"]:
                    if isinstance(item, dict) and item.get("fake_user", False):
                        p = item.get("path")
                        if p:
                            self.fake_user_textures.add(os.path.abspath(p))
                    elif isinstance(item, str):
                        self.fake_user_textures.add(os.path.abspath(item))

            layers_data = data.get("layers", [])
            reconciled, _, _ = self._reconcile_layer_list(layers_data, self.root_layers)
            self.root_layers = reconciled
            self.selected_layers = [self.root_layers[0]] if self.root_layers else []
        finally:
            self._is_updating = False

        self.document_resized.emit(self.width, self.height)
        self.document_bg_changed.emit(self.bg_color)
        self.export_path_changed.emit(self.export_path)
        self.topology_changed.emit()
        self.selection_changed.emit(self.selected_layers)

    def apply_yaml(self, yaml_text: str) -> tuple[bool, list[dict]]:
        """Parse, validate, and reconcile YAML text directly into LayerTree internal structure in-place.
        Returns: (success: bool, errors: list[dict])
        Each error dict contains:
            - 'type': 'syntax' | 'validation'
            - 'line': int | None (1-indexed)
            - 'column': int | None (1-indexed)
            - 'problem': str
            - 'context': str | None
            - 'snippet': str | None
            - 'message': str
        """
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
                "problem": "YAML root must be a mapping (dictionary), e.g. 'document:' and 'layers:'.",
                "context": "Top-level structure",
                "snippet": first_line,
                "message": "Expected a YAML dictionary at the root.",
            }]

        # 2. Logical Semantic Validation
        validation_errors = self._validate_yaml_dict(data, yaml_text, lines)
        if validation_errors:
            return False, validation_errors

        # 3. Normalize data format (support both standard 'layers: [...]' and shorthand 'layers: {name: props}')
        layers_data = []
        if "layers" in data:
            raw_layers = data["layers"]
            if isinstance(raw_layers, list):
                layers_data = raw_layers
            elif isinstance(raw_layers, dict):
                # Shorthand mapping: layers: { exposure: {...}, image_layer: {...} }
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
            # 4. Reconcile document properties
            doc_info = data.get("document", {})
            if isinstance(doc_info, dict):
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
            topology_altered = topo_changed
            property_altered = prop_changed

            # 6. Reconcile fake users from textures section
            if "textures" in data and isinstance(data["textures"], list):
                new_fake = set()
                for item in data["textures"]:
                    if isinstance(item, dict) and item.get("fake_user", False):
                        p = item.get("path")
                        if p:
                            new_fake.add(os.path.abspath(p))
                    elif isinstance(item, str):
                        new_fake.add(os.path.abspath(item))
                if new_fake != self.fake_user_textures:
                    self.fake_user_textures = new_fake
                    topology_altered = True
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

        # Check document section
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

        # Check textures section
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

        # Check layers section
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
                valid_types = {
                    "solid", "base", "base_layer", "solid_layer",
                    "image", "import", "import_layer", "image_layer",
                    "transform", "transform_layer",
                    "group", "group_layer", "folder",
                    "exposure", "exposure_layer",
                    "colorize", "colorize_layer", "color_adjust",
                    "saturation", "saturation_layer", "hsl",
                    "remove_background", "remove_bg", "removebackgroundlayer",
                }
                for i, layer_item in enumerate(layers):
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

                    # Validate type if present
                    if "type" in layer_item:
                        raw_type = str(layer_item["type"])
                        norm_type = raw_type.lower().replace(" ", "_")
                        if norm_type not in valid_types:
                            l, c = find_loc(raw_type)
                            errors.append({
                                "type": "validation",
                                "line": l,
                                "column": c,
                                "problem": f"Unknown layer type '{raw_type}'.",
                                "context": "Available: solid, image, exposure, colorize, saturation, remove_background, transform, group",
                                "snippet": lines[l - 1] if 1 <= l <= len(lines) else None,
                                "message": f"Unrecognized layer type: {raw_type}",
                            })

                    # If group layer, check children
                    if str(layer_item.get("type", "")).lower() in ("group", "group_layer", "folder"):
                        if "layers" in layer_item and not isinstance(layer_item["layers"], list):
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
                # Check type compatibility
                cand_type = getattr(matched_layer, "LAYER_TYPE", "").lower().replace(" ", "_")
                if type_str and type_str not in (cand_type, matched_layer.__class__.__name__.lower()):
                    matched_layer = None  # Type changed, need re-creation

            if matched_layer is not None:
                # Update properties in-place (preserves textures!)
                if matched_layer.update_from_dict(d):
                    property_changed = True

                # If it is a group, recursively reconcile children
                if isinstance(matched_layer, GroupLayer) and "layers" in d:
                    child_dicts = d.get("layers", [])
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
                # New layer created
                from slip.layers import create_layer_from_dict
                new_l = create_layer_from_dict(d)
                if new_l:
                    new_l.changed.connect(lambda l=new_l: self._on_node_changed(l))
                    reconciled.append(new_l)
                    topology_changed = True

        return reconciled, topology_changed, property_changed
