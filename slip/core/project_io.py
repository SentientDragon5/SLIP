"""
SLIP Project I/O: Headless Project Serialization, Bundle Archiving, and Image Export.
Provides full GUI-independent saving, loading, relative-path normalization,
ZIP-based `.slip` bundling, and high-resolution composite image exporting.
"""

import os
import shutil
import zipfile
import tempfile
from pathlib import Path

import yaml
from PySide6.QtGui import QImage, QColor
from slip.layers import custom_layer
from slip.core.layer_tree import LayerTree, IndentedYamlDumper, OutputTexture
from slip.core.renderer import SlipRenderer
from slip.core.render_spec import RenderSpec
from slip.core.texture_format import TextureFormat, export_file_format


def _relativize_path(path: str, base_dir: str) -> str:
    """Convert an absolute texture path to a clean relative path using forward slashes."""
    if not path:
        return path
    try:
        norm_p = os.path.abspath(path)
        norm_b = os.path.abspath(base_dir)
        if os.path.splitdrive(norm_p)[0].lower() == os.path.splitdrive(norm_b)[0].lower():
            rel = os.path.relpath(norm_p, norm_b)
            # Only use relative if it's within same directory tree (doesn't start with excessive ../)
            if not rel.startswith(".." + os.sep + ".." + os.sep + ".."):
                return rel.replace("\\", "/")
    except Exception:
        pass
    return path.replace("\\", "/")


def _absolutize_path(path: str, base_dir: str) -> str:
    """Convert a relative texture path to an absolute path resolved against base_dir."""
    if not path:
        return path
    if not os.path.isabs(path):
        resolved = os.path.normpath(os.path.join(base_dir, path))
        return resolved
    return os.path.normpath(path)


def _walk_dict_paths(data, transform_fn):
    """Recursively transform all 'path' fields in layers, textures, outputs, and child groups."""
    if isinstance(data, dict):
        new_d = {}
        for k, v in data.items():
            if k in ("path", "file_path", "export_path") and isinstance(v, str):
                new_d[k] = transform_fn(v)
            elif k in ("layers", "textures", "outputs") and isinstance(v, list):
                new_d[k] = [_walk_dict_paths(item, transform_fn) for item in v]
            elif isinstance(v, (dict, list)):
                new_d[k] = _walk_dict_paths(v, transform_fn)
            else:
                new_d[k] = v
        return new_d
    elif isinstance(data, list):
        return [_walk_dict_paths(item, transform_fn) for item in data]
    return data


class ProjectIO:
    """Static project manager for saving, loading, bundling, and exporting SLIP projects."""

    @classmethod
    def save_project(cls, layer_tree: LayerTree, file_path: str) -> bool:
        """Save project to file_path (.slip bundle or .yaml / .yml file).

        Custom layer scripts stay files beside the project (layers/), not inside
        the bundle; saving to another folder copies the ones the project uses."""
        script_refs = {l.script for l in layer_tree.all_project_layers() if getattr(l, "script", "")}
        destination_dir = os.path.dirname(os.path.abspath(file_path))
        if script_refs and custom_layer.project_dir() is not None:
            custom_layer.copy_project_scripts(script_refs, Path(destination_dir))
        ext = os.path.splitext(file_path)[1].lower()
        if ext == ".slip":
            return cls.save_bundle(layer_tree, file_path)
        return cls.save_yaml(layer_tree, file_path)

    @classmethod
    def load_project(cls, layer_tree: LayerTree, file_path: str) -> bool:
        """Load project from file_path (.slip bundle or .yaml / .yml file).
        Its folder becomes the project folder custom layer scripts resolve against."""
        if not os.path.isfile(file_path):
            return False
        custom_layer.set_project_dir(os.path.dirname(os.path.abspath(file_path)))
        ext = os.path.splitext(file_path)[1].lower()
        if ext == ".slip":
            return cls.load_bundle(layer_tree, file_path)
        return cls.load_yaml(layer_tree, file_path)

    # -------------------------------------------------------------------------
    # Standalone YAML Files
    # -------------------------------------------------------------------------

    @classmethod
    def save_yaml(cls, layer_tree: LayerTree, file_path: str) -> bool:
        """Save layer tree document model to a clean declarative YAML file."""
        try:
            base_dir = os.path.dirname(os.path.abspath(file_path))
            raw_dict = layer_tree.to_dict()
            rel_dict = _walk_dict_paths(raw_dict, lambda p: _relativize_path(p, base_dir))

            yaml_str = yaml.dump(
                rel_dict,
                Dumper=IndentedYamlDumper,
                sort_keys=False,
                default_flow_style=False,
                indent=2
            )

            os.makedirs(base_dir, exist_ok=True)
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(yaml_str)
            return True
        except Exception as e:
            print(f"[ProjectIO] Error saving YAML {file_path}: {e}")
            return False

    @classmethod
    def load_yaml(cls, layer_tree: LayerTree, file_path: str) -> bool:
        """Load and reconcile layer tree from a YAML file with relative path resolution."""
        try:
            if not os.path.isfile(file_path):
                return False

            base_dir = os.path.dirname(os.path.abspath(file_path))
            with open(file_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)

            if not isinstance(data, dict):
                return False

            abs_dict = _walk_dict_paths(data, lambda p: _absolutize_path(p, base_dir))
            layer_tree.from_dict(abs_dict)
            return True
        except Exception as e:
            print(f"[ProjectIO] Error loading YAML {file_path}: {e}")
            return False

    # -------------------------------------------------------------------------
    # Bundled .slip ZIP Archives
    # -------------------------------------------------------------------------

    @classmethod
    def save_bundle(cls, layer_tree: LayerTree, file_path: str) -> bool:
        """Package the document manifest and all referenced textures into a portable .slip ZIP bundle."""
        temp_dir = tempfile.mkdtemp(prefix="slip_bundle_")
        try:
            textures_dir = os.path.join(temp_dir, "textures")
            os.makedirs(textures_dir, exist_ok=True)

            # Collect all texture paths across all output textures in the project
            all_paths = set()
            project_layers = layer_tree.all_project_layers() if hasattr(layer_tree, "all_project_layers") else layer_tree.all_layers()
            for l in project_layers:
                p = getattr(l, "file_path", None)
                if p and os.path.isfile(p):
                    all_paths.add(os.path.abspath(p))

            for fp in layer_tree.fake_user_textures:
                if os.path.isfile(fp):
                    all_paths.add(os.path.abspath(fp))

            # Copy textures with sanitized collision-free filenames
            path_mapping = {}  # original_abs_path -> relative_in_bundle
            for original_path in all_paths:
                bname = os.path.basename(original_path)
                dest_name = bname
                idx = 1
                while os.path.exists(os.path.join(textures_dir, dest_name)):
                    stem, ext = os.path.splitext(bname)
                    dest_name = f"{stem}_{idx}{ext}"
                    idx += 1

                dest_path = os.path.join(textures_dir, dest_name)
                shutil.copy2(original_path, dest_path)
                path_mapping[original_path] = f"textures/{dest_name}"

            # Prepare bundle manifest
            raw_dict = layer_tree.to_dict()
            bundle_dict = _walk_dict_paths(raw_dict, lambda p: path_mapping.get(os.path.abspath(p), p))

            manifest_path = os.path.join(temp_dir, "project.yaml")
            with open(manifest_path, "w", encoding="utf-8") as f:
                yaml.dump(
                    bundle_dict,
                    f,
                    Dumper=IndentedYamlDumper,
                    sort_keys=False,
                    default_flow_style=False,
                    indent=2
                )

            # Zip the directory into target file_path
            out_dir = os.path.dirname(os.path.abspath(file_path))
            os.makedirs(out_dir, exist_ok=True)

            with zipfile.ZipFile(file_path, "w", zipfile.ZIP_DEFLATED) as zf:
                for root, _, files in os.walk(temp_dir):
                    for file in files:
                        abs_file = os.path.join(root, file)
                        rel_file = os.path.relpath(abs_file, temp_dir)
                        zf.write(abs_file, rel_file)

            return True
        except Exception as e:
            print(f"[ProjectIO] Error saving bundle {file_path}: {e}")
            return False
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    @classmethod
    def load_bundle(cls, layer_tree: LayerTree, file_path: str, extract_dir: str = None) -> bool:
        """Extract and load a .slip ZIP bundle into a dedicated project cache directory."""
        try:
            if not zipfile.is_zipfile(file_path):
                return False

            if extract_dir is None:
                base_name = os.path.splitext(os.path.basename(file_path))[0]
                extract_dir = os.path.join(tempfile.gettempdir(), "slip_cache", base_name)

            os.makedirs(extract_dir, exist_ok=True)
            with zipfile.ZipFile(file_path, "r") as zf:
                zf.extractall(extract_dir)

            manifest_path = os.path.join(extract_dir, "project.yaml")
            if not os.path.isfile(manifest_path):
                manifest_path = os.path.join(extract_dir, "manifest.yaml")
                if not os.path.isfile(manifest_path):
                    return False

            return cls.load_yaml(layer_tree, manifest_path)
        except Exception as e:
            print(f"[ProjectIO] Error loading bundle {file_path}: {e}")
            return False

    # -------------------------------------------------------------------------
    # Image Export (PNG / JPEG)
    # -------------------------------------------------------------------------

    @classmethod
    def export_image(
        cls,
        layer_tree: LayerTree,
        file_path: str,
        image_format: str = "PNG",
        include_background: bool = True,
        quality: int = 95,
        output_tex: OutputTexture | None = None,
    ) -> bool:
        """Render the composite layer hierarchy and write to disk.

        output_tex exports a specific output texture's layers/dimensions/
        background instead of the layer tree's active output, enabling batch
        export of non-active outputs.
        """
        try:
            layers = layer_tree.root_layers
            w, h = layer_tree.width, layer_tree.height
            bg_color_src = layer_tree.bg_color
            if output_tex is not None:
                layers = output_tex.layers
                w, h = output_tex.width, output_tex.height
                bg_color_src = output_tex.bg_color
            if w <= 0 or h <= 0:
                # Fallback to 512x512 if uninitialized
                w, h = 512, 512

            bg_color = bg_color_src if include_background else None
            out_format = output_tex.get_effective_format() if output_tex is not None else TextureFormat()
            spec = RenderSpec.from_layers(
                layers, w, h, bg_color,
                format=out_format,
                outputs=layer_tree.output_textures,
                owner_output=output_tex.name if output_tex is not None else None,
            )
            composite: QImage = SlipRenderer.render_final(
                spec,
                include_background=include_background and (bg_color is not None),
                apply_output_crop=True
            )

            if composite.isNull():
                return False

            out_dir = os.path.dirname(os.path.abspath(file_path))
            if out_dir:
                os.makedirs(out_dir, exist_ok=True)

            fmt_upper = image_format.upper()
            # Declared 32-bit float storage requires TIFF (PNG has no float container)
            save_fmt, corrected_ext = export_file_format(out_format, fmt_upper)
            if corrected_ext:
                file_path = os.path.splitext(file_path)[0] + corrected_ext
                print(f"[ProjectIO] 32-bit float export requires TIFF; writing {file_path}")
            return composite.save(file_path, save_fmt, quality=quality)
        except Exception as e:
            print(f"[ProjectIO] Error exporting image {file_path}: {e}")
            return False
