"""
SLIP Project I/O: headless project saving and loading (project folders and plain
YAML files), relative-path normalization, and composite image export.
"""

import filecmp
import os
import shutil
import struct
from pathlib import Path

import yaml
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PySide6.QtGui import QImage
from slip.layers import custom_layer
from slip.core import preferences, project_folder
from slip.core.layer_tree import LayerTree
from slip.core.output_texture import OutputTexture, OutputVector
from slip.core.svg_export import write_svg
from slip.core.layer_yaml import IndentedYamlDumper
from slip.core.gpu_engine import gui_thread_renderer
from slip.core.render_spec import RenderSpec
from slip.core.texture_format import TextureFormat, export_file_format
from slip.core.export_settings import default_export_settings, write_image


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
    """Recursively transform every `path` and `export_path` value."""
    if isinstance(data, dict):
        new_d = {}
        for k, v in data.items():
            if k in ("path", "export_path") and isinstance(v, str):
                new_d[k] = transform_fn(v)
            elif isinstance(v, (dict, list)):
                new_d[k] = _walk_dict_paths(v, transform_fn)
            else:
                new_d[k] = v
        return new_d
    elif isinstance(data, list):
        return [_walk_dict_paths(item, transform_fn) for item in data]
    return data


def _texture_paths(layer_tree: LayerTree) -> set[str]:
    """Absolute paths of every image file the project uses."""
    paths = {os.path.abspath(p) for p in layer_tree.fake_user_textures if os.path.isfile(p)}
    for layer in layer_tree.all_project_layers():
        path = getattr(layer, "file_path", None)
        if path and os.path.isfile(path):
            paths.add(os.path.abspath(path))
    return paths


def _gather_textures(layer_tree: LayerTree, project_dir: Path) -> dict[str, str]:
    """Copy images from outside the project folder into textures/; returns old -> new path."""
    textures_dir = project_dir / project_folder.TEXTURES_DIR
    moved = {}
    for source in sorted(_texture_paths(layer_tree)):
        if Path(source).resolve().is_relative_to(project_dir.resolve()):
            continue
        destination = textures_dir / Path(source).name
        index = 1
        while destination.exists() and not filecmp.cmp(source, destination, shallow=False):
            destination = textures_dir / f"{Path(source).stem}_{index}{Path(source).suffix}"
            index += 1
        if not destination.exists():
            shutil.copy2(source, destination)
        moved[source] = str(destination)
    return moved


def _write_draw_pixels(layer_tree: LayerTree, textures_dir: Path):
    """Save every draw layer's painted pixels as a cropped PNG in textures/ (its `path` and `origin`)."""
    draw_layers = [layer for layer in layer_tree.all_project_layers() if hasattr(layer, "save_png")]
    if draw_layers:
        textures_dir.mkdir(parents=True, exist_ok=True)
    for layer in draw_layers:
        layer.save_png(str(textures_dir))


class ProjectIO:
    """Static project manager for saving, loading and exporting SLIP projects."""

    @classmethod
    def save_project(cls, layer_tree: LayerTree, file_path: str) -> bool:
        """Save to a project file (`.slip`, the document of a project folder) or a plain YAML file.

        A `.slip` makes its folder a project (see slip.core.project_folder): images
        from elsewhere are copied into textures/ and the saved file points at the
        copies (the open document is not changed). Custom layer scripts stay files
        in layers/; saving to another folder copies the ones the project uses."""
        script_refs = {l.script for l in layer_tree.all_project_layers() if getattr(l, "script", "")}
        destination_dir = Path(file_path).resolve().parent
        if script_refs and custom_layer.project_dir() is not None:
            custom_layer.copy_project_scripts(script_refs, destination_dir)
        _write_draw_pixels(layer_tree, destination_dir / project_folder.TEXTURES_DIR)
        if Path(file_path).suffix.lower() != ".slip":
            return cls.save_yaml(layer_tree, file_path)

        is_new = project_folder.ensure_layout(destination_dir)
        moved = _gather_textures(layer_tree, destination_dir)
        if not cls.save_yaml(layer_tree, file_path, moved):
            return False
        if is_new:
            cls._set_up_new_project(destination_dir)
        return True

    @staticmethod
    def _set_up_new_project(project_dir: Path):
        """Optional extras for a new project folder, chosen in Preferences > Files."""
        editor = preferences.editor()
        if editor.get("files.new_project_agents_md"):
            project_folder.write_agents_guide(project_dir)
        if editor.get("files.new_project_git"):
            try:
                project_folder.git_init(project_dir)
            except RuntimeError as e:
                print(f"[ProjectIO] {e}")

    @classmethod
    def load_project(cls, layer_tree: LayerTree, file_path: str) -> bool:
        """Load a project file (`.slip`) or plain YAML file.
        Its folder becomes the project folder custom layer scripts resolve against."""
        if not os.path.isfile(file_path):
            return False
        custom_layer.set_project_dir(os.path.dirname(os.path.abspath(file_path)))
        return cls.load_yaml(layer_tree, file_path)

    # -------------------------------------------------------------------------
    # YAML Files
    # -------------------------------------------------------------------------

    @classmethod
    def save_yaml(cls, layer_tree: LayerTree, file_path: str, moved_paths: dict | None = None) -> bool:
        """Save the document to a YAML file with paths relative to it; `moved_paths`
        (old absolute path -> new) redirects files that were copied for this save."""
        moved_paths = moved_paths or {}
        try:
            base_dir = os.path.dirname(os.path.abspath(file_path))
            raw_dict = layer_tree.to_dict()
            rel_dict = _walk_dict_paths(
                raw_dict, lambda p: _relativize_path(moved_paths.get(os.path.abspath(p), p), base_dir)
            )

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
    # Image Export (PNG / JPEG / WebP / ICO, and SVG for an Output Vector)
    # -------------------------------------------------------------------------

    @classmethod
    def export_output(cls, layer_tree: LayerTree, output: OutputTexture, file_path: str) -> bool:
        """Export one output to `file_path`: an Output Vector as SVG, an Output Texture in the
        image format its extension names. Raises ValueError for a vector layer with no SVG form."""
        if isinstance(output, OutputVector):
            write_svg(layer_tree, output, file_path)
            return True
        extension = os.path.splitext(file_path)[1].lower()
        image_format = IMAGE_FORMATS_BY_EXTENSION.get(extension, "PNG")
        return cls.export_image(layer_tree, file_path, image_format=image_format, output_tex=output)

    @classmethod
    def export_all(cls, layer_tree: LayerTree, project_path: str | None) -> list[str]:
        """Export every exporting output to its target; returns the written paths."""
        written = []
        for output, path in layer_tree.get_export_targets(project_path):
            if not cls.export_output(layer_tree, output, path):
                raise RuntimeError(f"Could not export {output.name} to {path}")
            written.append(path)
        return written

    @classmethod
    def export_image(
        cls,
        layer_tree: LayerTree,
        file_path: str,
        image_format: str = "PNG",
        include_background: bool = True,
        output_tex: OutputTexture | None = None,
    ) -> bool:
        """Render the composite layer hierarchy and write to disk.

        output_tex exports a specific output texture's layers/dimensions/
        background instead of the layer tree's active output, enabling batch
        export of non-active outputs. Its export settings (compression, quality) apply;
        without one, the defaults.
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
                raise ValueError(f"Cannot export a {w}x{h} output")

            bg_color = bg_color_src if include_background else None
            out_format = output_tex.get_effective_format() if output_tex is not None else TextureFormat()
            spec = RenderSpec.from_layers(
                layers, w, h, bg_color,
                format=out_format,
                outputs=layer_tree.output_textures,
                owner_output=output_tex.name if output_tex is not None else None,
            )
            composite: QImage = gui_thread_renderer().render_final(
                spec, include_background=include_background, apply_output_crop=True)

            if composite.isNull():
                return False

            out_dir = os.path.dirname(os.path.abspath(file_path))
            if out_dir:
                os.makedirs(out_dir, exist_ok=True)

            fmt_upper = image_format.upper()
            if fmt_upper == "ICO":
                write_ico(composite, file_path)
                return True
            # Declared 32-bit float storage requires TIFF (PNG has no float container)
            save_fmt, corrected_ext = export_file_format(out_format, fmt_upper)
            if corrected_ext:
                file_path = os.path.splitext(file_path)[0] + corrected_ext
                print(f"[ProjectIO] 32-bit float export requires TIFF; writing {file_path}")
            settings = output_tex.export_settings() if output_tex is not None else default_export_settings()
            return write_image(composite, file_path, save_fmt, settings)
        except Exception as e:
            print(f"[ProjectIO] Error exporting image {file_path}: {e}")
            return False


IMAGE_FORMATS_BY_EXTENSION = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP", ".ico": "ICO"}
ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)  # what Windows picks from for title bars, taskbars and Explorer


def write_ico(image: QImage, file_path: str):
    """A Windows icon: `image` scaled to every ICO_SIZES entry up to its short side, one PNG per size
    (256 is stored as 0, the format's convention)."""
    largest = min(image.width(), image.height(), 256)
    sizes = [size for size in ICO_SIZES if size <= largest]
    if not sizes:
        raise ValueError(f"An icon needs at least 16x16 pixels, got {image.width()}x{image.height()}")
    blobs = []
    for size in sizes:
        scaled = image.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        data = QByteArray()
        buffer = QBuffer(data)
        buffer.open(QIODevice.WriteOnly)
        scaled.save(buffer, "PNG")
        blobs.append(bytes(data))
    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = len(header) + 16 * len(sizes)
    entries = b""
    for size, blob in zip(sizes, blobs):
        side = size if size < 256 else 0
        entries += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(blob), offset)
        offset += len(blob)
    with open(file_path, "wb") as ico_file:
        ico_file.write(header + entries + b"".join(blobs))
