import os
import copy
import shutil
import subprocess
import sys
from PySide6.QtCore import Qt, QTimer, QSettings, QUrl
from PySide6.QtGui import QCursor, QUndoStack, QUndoCommand, QKeySequence, QDesktopServices
from PySide6.QtWidgets import (
    QMainWindow, QDockWidget, QLabel, QMenu, QApplication, QTabWidget,
    QWidget, QFileDialog, QMessageBox, QPushButton, QHBoxLayout, QVBoxLayout
)
from slip import __version__
from slip.ui.tool_options import ToolOptionsBar
from slip.layers import discover_layer_types, is_menu_creatable, custom_layer
from slip.core.layer_actions import run_layer_action
from slip.core.layer_tree import LayerTree
from slip.core.output_texture import OutputTexture, OutputVector
from slip.core.project_io import ProjectIO
from slip.ui.theme import COLOR_HIGHLIGHT, COLOR_TEXT_MUTED, BUTTON_STYLE, ICON_BUTTON_STYLE
from slip.ui.icons import get_icon
from slip.ui.canvas import CanvasView
from slip.ui.layer_hierarchy import LayerHierarchy
from slip.ui.inspector import Inspector
from slip.ui.text_editor import LayerTextEditor
from slip.ui.status_bar import SlipStatusBar
from slip.ui.preferences_window import PreferencesWindow
from slip.core import preferences, project_folder
from slip.ui.global_colors import global_colors
from slip.ui.variables_panel import VariablesPanel
from slip.ui.dock_title_bar import SlipDockTitleBar, DockTabBarFilter, create_dock_context_menu
from slip.ui.quick_add_palette import QuickAddCommandPalette
from slip.ui.console_panel import ConsolePanel
from slip.ui.layer_reference_panel import LayerReferencePanel, layer_type_at_line
from slip.chat import ChatContext, ChatPanel


class DocumentSnapshotCommand(QUndoCommand):
    """Undoable document command restoring full layer hierarchy snapshots."""

    def __init__(self, description: str, old_state: dict, new_state: dict, restore_fn):
        super().__init__(description)
        self.old_state = old_state
        self.new_state = new_state
        self.restore_fn = restore_fn
        self._initial = True

    def undo(self):
        self.restore_fn(self.old_state)

    def redo(self):
        if self._initial:
            self._initial = False
            return
        self.restore_fn(self.new_state)


# Bump when the default dock layout changes, so stale saved layouts are ignored once.
LAYOUT_STATE_VERSION = 2


class SlipMainWindow(QMainWindow):
    """Main application window connecting LayerTree backend with Canvas, Variables, Outliner, Inspector, and Text Editor."""

    def __init__(self):
        super().__init__()
        self.resize(1280, 800)
        self.setDockOptions(
            QMainWindow.DockOption.AllowNestedDocks |
            QMainWindow.DockOption.AllowTabbedDocks
        )
        self.setDockNestingEnabled(True)
        self.setTabPosition(Qt.DockWidgetArea.AllDockWidgetAreas, QTabWidget.TabPosition.North)

        # Backend Model
        self.layer_tree = LayerTree()

        # Global Undo/Redo Stack
        self.undo_stack = QUndoStack(self)
        self._last_undo_state: dict = self.layer_tree.to_dict()
        self._is_restoring_undo: bool = False
        self._undo_debounce_timer = QTimer(self)
        self._undo_debounce_timer.setSingleShot(True)
        self._undo_debounce_timer.timeout.connect(lambda: self.commit_undo("Modify Layer"))

        # Workspace Viewport. The canvas is a dock like every other panel (see
        # _init_docks), so documents such as the Layer Reference can tab beside it.
        # QMainWindow requires a central widget; a hidden placeholder lets docks fill.
        self.canvas = CanvasView(self, layer_tree=self.layer_tree)
        placeholder = QWidget(self)
        self.setCentralWidget(placeholder)
        placeholder.hide()

        # Document File State & Dirty Tracking
        self.current_project_path: str | None = None
        self.settings = QSettings()
        self._update_window_title()

        # VS Code-Style Quick-Add Layer Command Palette (Ctrl+Shift+A)
        self.quick_add_palette = QuickAddCommandPalette(self)

        self._init_menus()
        self._init_docks()

        # Wiring
        self.undo_stack.cleanChanged.connect(self._on_undo_clean_changed)
        self.layer_tree.selection_changed.connect(self._on_tree_selection_changed)
        self.layer_hierarchy.stateCommitted.connect(self.commit_undo)
        self.layer_hierarchy.documentationRequested.connect(self._open_layer_reference)
        self.text_editor.stateCommitted.connect(self.commit_undo)
        self.inspector.layerModified.connect(self._on_inspector_layer_modified)
        self.inspector.imageImportRequested.connect(self._on_image_import_requested)
        self.variables_panel.textureSelected.connect(self._on_texture_selected)
        self.variables_panel.outputTextureSelected.connect(self._on_output_texture_selected)

        self.chat.bind_document(
            self._chat_context, self.layer_tree.validate_yaml, self.text_editor.set_yaml_text,
            self.run_named_layer_action, custom_layer.write_project_script,
        )

        self.layer_tree.document_resized.connect(lambda *_: self.inspector.refresh())
        self.layer_tree.document_bg_changed.connect(lambda *_: self.inspector.refresh())
        self.layer_tree.output_preview_updated.connect(lambda *_: self.inspector.refresh())
        self.layer_tree.export_path_changed.connect(lambda p: self._update_export_button_text())
        self.layer_tree.variables_changed.connect(self._update_export_button_text)

        # VS Code-Style Bottom Status Bar
        self.status_bar = SlipStatusBar(self)
        self.setStatusBar(self.status_bar)

        self.undo_stack.indexChanged.connect(self._update_status_bar_last_action)
        self.status_bar.undoRequested.connect(self.undo_stack.undo)

        self.text_editor.parseStatusChanged.connect(self.status_bar.set_parse_status)
        self.status_bar.autoSyncToggled.connect(self.text_editor.set_auto_sync)
        self.text_editor.autoSyncChanged.connect(self.status_bar.set_auto_sync)
        self.status_bar.parseStatusClicked.connect(self.text_editor.reveal_problems_or_jump)

        self._default_state = self.saveState()
        saved_state = self.settings.value("window/state")
        saved_geometry = self.settings.value("window/geometry")
        if saved_geometry:
            self.restoreGeometry(saved_geometry)
        if saved_state:
            self.restoreState(saved_state, LAYOUT_STATE_VERSION)

    def _update_status_bar_last_action(self, index=0):
        if self.undo_stack.canUndo():
            self.status_bar.set_last_action(self.undo_stack.undoText(), can_undo=True)
        else:
            self.status_bar.set_last_action(None, can_undo=False)

    def _on_undo_clean_changed(self, is_clean: bool = True):
        try:
            self._update_window_title()
        except RuntimeError:
            pass

    def _update_window_title(self):
        try:
            doc_name = project_folder.project_name(self.current_project_path) if self.current_project_path else "(Unsaved)"
            self.setWindowTitle(f"[*] {doc_name} - SLIP {__version__}")  # like Blender: "* (Unsaved) - Blender 4.5.9"
            self.setWindowModified(not self.undo_stack.isClean())
            self._update_export_button_text()
        except RuntimeError:
            pass

    def _get_recent_files(self) -> list[str]:
        return list(preferences.editor().get("files.recent"))

    def _add_recent_file(self, file_path: str):
        if not file_path:
            return
        norm = os.path.abspath(file_path)
        recent = [p for p in self._get_recent_files() if os.path.abspath(p) != norm]
        recent.insert(0, norm)
        preferences.editor().set("files.recent", recent[:10])  # the menu follows editor().changed

    def _update_recent_menu(self):
        if not hasattr(self, "recent_menu"):
            return
        self.recent_menu.clear()
        recent = self._get_recent_files()
        existing = [p for p in recent if os.path.exists(p)]
        if existing:
            for p in existing:
                self.recent_menu.addAction(p, lambda path=p: self.open_project(path))
            self.recent_menu.addSeparator()
            self.recent_menu.addAction("Clear Recent Files", self._clear_recent_files)
        else:
            act = self.recent_menu.addAction("No Recent Files")
            act.setEnabled(False)

    def _clear_recent_files(self):
        preferences.editor().reset("files.recent")

    def new_project(self):
        """Create a fresh project starting with a default Output Texture as the active workspace."""
        if not self._maybe_save_changes():
            return
        default_out = OutputTexture(
            name="Output Texture",
            width=512,
            height=512,
            bg_color=None,
            export_path=None,
            layers=[],
            group="Outputs",
            is_canvas_established=True,
        )
        self.layer_tree.variable_groups = [
            {"name": "Outputs", "expanded": True},
            {"name": "Textures", "expanded": True},
        ]
        self.layer_tree.texture_variable_groups = {}
        self.layer_tree.fake_user_textures = set()
        self.layer_tree.output_textures = [default_out]
        self.layer_tree.set_active_output(default_out)
        self.inspector.set_output_texture(default_out)

        self._set_project_path(None)
        self.undo_stack.clear()
        self._last_undo_state = copy.deepcopy(self.layer_tree.to_dict())
        self.undo_stack.setClean()

        self._update_window_title()
        self.canvas.render_composite(immediate=True)
        self.canvas.recenter()
        self.canvas._has_initial_centered = True
        self.status_bar.set_last_action("New Project Created", can_undo=False)

    def open_project(self, file_path: str = None):
        """Open a project file (.slip, .yaml) or an image file."""
        if hasattr(self.canvas, "_empty_state"):
            self.canvas._empty_state.hide()

        if not file_path:
            if not self._maybe_save_changes():
                return
            path, _ = QFileDialog.getOpenFileName(
                self,
                "Open Project or Image",
                self.current_project_path or "",
                "All Supported (*.slip *.yaml *.yml *.png *.jpg *.jpeg *.webp);;SLIP Projects (*.slip *.yaml *.yml);;Image Files (*.png *.jpg *.jpeg *.webp);;All Files (*.*)"
            )
            if not path:
                return
        else:
            if not self._maybe_save_changes():
                return
            path = file_path

        if not os.path.isfile(path):
            QMessageBox.warning(self, "Open Error", f"File not found:\n{path}")
            return
        ext = os.path.splitext(path)[1].lower()
        act_name = f"Opening {os.path.basename(path)}..."
        self.status_bar.start_activity(act_name, total_steps=100)
        self.status_bar.update_activity(20, 100, f"Loading {os.path.basename(path)}...")
        try:
            if ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
                from slip.layers.import_layer import ImportLayer
                layer = ImportLayer.from_file(path)
                if layer:
                    norm_path = os.path.abspath(path)
                    w = layer.width if layer.width > 0 else 512
                    h = layer.height if layer.height > 0 else 512
                    out_tex = OutputTexture(
                        name="Output Texture",
                        width=w,
                        height=h,
                        bg_color=None,
                        export_path=None,
                        layers=[layer],
                        group="Textures",
                        is_canvas_established=True,
                    )
                    layer.changed.connect(lambda l=layer: self.layer_tree._on_node_changed(l))
                    self.layer_tree.variable_groups = [{"name": "Textures", "expanded": True}]
                    self.layer_tree.texture_variable_groups = {norm_path: "Textures"}
                    self.layer_tree.fake_user_textures = {norm_path}
                    self.layer_tree.output_textures = [out_tex]
                    self.layer_tree.set_active_output(out_tex)

                    self._set_project_path(None)
                    self.undo_stack.clear()
                    self._last_undo_state = copy.deepcopy(self.layer_tree.to_dict())
                    self.undo_stack.setClean()
                    self._add_recent_file(path)
                    self._update_window_title()

                    self.canvas.render_composite(immediate=True)
                    self.canvas.recenter()
                    self.canvas._has_initial_centered = True
                    self.status_bar.update_activity(100, 100, f"Opened {project_folder.project_name(path)}")
                    self.status_bar.set_last_action(f"Opened {project_folder.project_name(path)}", can_undo=False)
                    return
                else:
                    QMessageBox.warning(self, "Open Error", f"Failed to load image from:\n{path}")
                    return

            ok = ProjectIO.load_project(self.layer_tree, path)
            if ok:
                self._set_project_path(path)
                self.undo_stack.clear()
                self._last_undo_state = copy.deepcopy(self.layer_tree.to_dict())
                self.undo_stack.setClean()
                self._add_recent_file(path)
                self._update_window_title()
                self.canvas.render_composite(immediate=True)
                self.canvas.recenter()
                self.canvas._has_initial_centered = True
                self.status_bar.update_activity(100, 100, f"Opened {project_folder.project_name(path)}")
                self.status_bar.set_last_action(f"Opened {project_folder.project_name(path)}", can_undo=False)
            else:
                self._set_project_path(self.current_project_path, keep_transcript=True)  # still the open project
                QMessageBox.warning(self, "Open Error", f"Failed to load project from:\n{path}")
        finally:
            self.status_bar.finish_activity(act_name)

    def _set_project_path(self, path: str | None, keep_transcript: bool = False):
        """The open project file. Its folder holds custom layer scripts (layers/)
        and the chat history (chat_hist.yaml); `keep_transcript` carries the
        current conversation over (Save As) instead of loading the folder's."""
        self.current_project_path = path
        custom_layer.set_project_dir(os.path.dirname(os.path.abspath(path)) if path else None)
        self.chat.set_project(path, keep_transcript=keep_transcript)
        self.open_vscode_btn.setEnabled(bool(path))

    def save_project(self) -> bool:
        """Save to current project path, or delegate to save_as if untitled."""
        if not self.current_project_path:
            return self.save_project_as()
        return self._save_to(self.current_project_path, "Saved")

    def save_project_as(self) -> bool:
        """Ask for a project folder (or YAML file) and make it the open project."""
        path = self._ask_project_file("Save Project As", "")
        if not path:
            return False
        if not self._save_to(path, "Saved as"):
            return False
        self._set_project_path(path, keep_transcript=True)
        self._add_recent_file(path)
        self._update_window_title()
        return True

    def save_project_copy(self) -> bool:
        """Save a duplicate of the current document without changing the open project."""
        path = self._ask_project_file("Save Project Copy", "copy_")
        if not path:
            return False
        return self._save_to(path, "Saved copy to", mark_clean=False)

    def _ask_project_file(self, title: str, name_prefix: str) -> str | None:
        """Ask where to save. A project is a folder: 'Name' becomes Name/project.slip."""
        if self.current_project_path:
            current = project_folder.project_file_for(self.current_project_path)
            default = str(current.parent.parent / f"{name_prefix}{project_folder.project_name(current)}")
        else:
            default = f"{name_prefix}Untitled"
        path, selected_filter = QFileDialog.getSaveFileName(
            self, title, default, "SLIP Project Folder (*.slip);;YAML File (*.yaml *.yml)"
        )
        if not path:
            return None
        if "YAML" in selected_filter or os.path.splitext(path)[1].lower() in (".yaml", ".yml"):
            return path if os.path.splitext(path)[1] else path + ".yaml"
        project_file = project_folder.project_file_for(path)
        is_open_project = bool(self.current_project_path) and (
            os.path.abspath(project_file) == os.path.abspath(self.current_project_path)
        )
        if project_file.exists() and not is_open_project:
            answer = QMessageBox.question(
                self, title, f"{project_file.parent} already holds a project. Replace its project file?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return None
        return str(project_file)

    def _save_to(self, path: str, verb: str, mark_clean: bool = True) -> bool:
        name = project_folder.project_name(path)
        act_name = f"Saving {name}..."
        self.status_bar.start_activity(act_name)
        try:
            if not ProjectIO.save_project(self.layer_tree, path):
                QMessageBox.warning(self, "Save Error", f"Failed to save project to:\n{path}")
                return False
            if mark_clean:
                self.undo_stack.setClean()
                self._update_window_title()
            self.status_bar.set_last_action(f"{verb} {name}", can_undo=self.undo_stack.canUndo())
            return True
        finally:
            self.status_bar.finish_activity(act_name)

    def quick_export(self) -> bool:
        """Export every output texture with exports enabled, or prompt when none resolve."""
        targets = self.layer_tree.get_export_targets(self.current_project_path)
        if not targets:
            return self.export_image_as()
        ok = True
        for output_tex, path in targets:
            ok = self._do_export(path, output_tex) and ok
        return ok

    def export_image(self, fmt: str = "PNG") -> bool:
        """Export composite image, caching export path if not yet set."""
        return self.quick_export()

    def export_image_as(self) -> bool:
        """Prompt user for a destination path, cache it in project metadata, and export."""
        default_dir = os.path.dirname(self.current_project_path) if self.current_project_path else ""
        is_vector = isinstance(self.layer_tree.active_output, OutputVector)
        extension = OutputVector.EXPORT_EXTENSION if is_vector else OutputTexture.EXPORT_EXTENSION
        if self.layer_tree.export_path:
            default_path = self.layer_tree.export_path
        elif self.current_project_path:
            default_path = os.path.join(default_dir, f"{project_folder.project_name(self.current_project_path)}{extension}")
        else:
            default_path = f"output{extension}"

        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Composite Image As",
            default_path,
            "SVG Images (*.svg)" if is_vector else
            "PNG Images (*.png);;JPEG Images (*.jpg *.jpeg);;WebP Images (*.webp);;Windows Icons (*.ico);;All Files (*.*)"
        )
        if not path:
            return False

        self.layer_tree.set_export_path(path)
        self.commit_undo(f"Set Export Path ({os.path.basename(path)})")
        return self._do_export(path)

    def _do_export(self, path: str, output_tex=None) -> bool:
        output_tex = output_tex or self.layer_tree.active_output
        act_name = f"Exporting {os.path.basename(path)}..."
        self.status_bar.start_activity(act_name, total_steps=100)
        self.status_bar.update_activity(35, 100, "Rendering composite...")
        try:
            try:
                ok = ProjectIO.export_output(self.layer_tree, output_tex, path)
            except ValueError as error:  # a vector layer with no SVG form: say which
                QMessageBox.warning(self, "Export Error", str(error))
                return False
            if ok:
                self.status_bar.update_activity(100, 100, f"Exported {os.path.basename(path)}")
                bname = os.path.basename(path)
                self.status_bar.set_last_action(f"Exported {bname}", can_undo=self.undo_stack.canUndo())
                self._update_export_button_text()
                return True
            else:
                QMessageBox.warning(self, "Export Error", f"Failed to export image to:\n{path}")
                return False
        finally:
            self.status_bar.finish_activity(act_name)

    def _update_export_button_text(self):
        if not hasattr(self, "export_btn"):
            return
        targets = self.layer_tree.get_export_targets(self.current_project_path)
        if targets:
            first_path = targets[0][1]
            if len(targets) == 1:
                tip = f"Export composite to {first_path}"
                lbl = f"exporting to: {first_path}"
            else:
                folder = os.path.dirname(first_path)
                tip = f"Export {len(targets)} output textures to {folder}"
                lbl = f"exporting {len(targets)} outputs to: {folder}"
            self.export_btn.setText("Export")
        else:
            tip = "No exporting output textures (enable Exports in the inspector)\n(Right-click for Export As...)"
            lbl = "no exporting outputs"
        self.export_btn.setToolTip(tip)
        if hasattr(self, "export_path_lbl"):
            self.export_path_lbl.setText(lbl)
            self.export_path_lbl.setToolTip(lbl)

    def _open_export_folder(self):
        """Open the folder receiving exports in the OS file explorer."""
        targets = self.layer_tree.get_export_targets(self.current_project_path)
        if targets:
            folder = os.path.dirname(targets[0][1])
        elif self.current_project_path:
            folder = os.path.dirname(self.current_project_path)
        else:
            folder = os.getcwd()
        os.makedirs(folder, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def _show_export_context_menu(self, pos):
        menu = QMenu(self)
        menu.addAction(self.export_btn.text(), self.quick_export)
        menu.addAction("Export &As...", self.export_image_as)
        menu.exec(QCursor.pos())

    def _maybe_save_changes(self) -> bool:
        """Check for unsaved changes and prompt user. Returns True to proceed, False to abort."""
        if not self.undo_stack.isClean() and len(self.layer_tree.all_layers()) > 0:
            doc_name = project_folder.project_name(self.current_project_path) if self.current_project_path else "Untitled"
            res = QMessageBox.question(
                self,
                "Unsaved Changes",
                f"Save changes to '{doc_name}' before continuing?",
                QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
                QMessageBox.Save
            )
            if res == QMessageBox.Save:
                return self.save_project()
            elif res == QMessageBox.Cancel:
                return False
        return True

    def closeEvent(self, event):
        """Intercept window close to protect unsaved work and persist local layout."""
        if self._maybe_save_changes():
            self.chat.shutdown()
            self.settings.setValue("window/state", self.saveState(LAYOUT_STATE_VERSION))
            self.settings.setValue("window/geometry", self.saveGeometry())
            event.accept()
        else:
            event.ignore()

    def _on_tree_selection_changed(self, selected: list):
        primary = getattr(self.layer_tree, "primary_layer", None)
        self.inspector.set_layers(selected, primary=primary)

    def _on_texture_selected(self, file_path: str):
        textures = self.variables_panel.get_project_textures()
        info = next((t for t in textures if t.get("path") == file_path), None)
        if info:
            self.inspector.set_image(info)
            dock_insp = self.findChild(QDockWidget, "Dock_Inspector")
            if dock_insp:
                dock_insp.raise_()

    def _on_output_texture_selected(self, output_tex: OutputTexture):
        if output_tex:
            self.inspector.set_output_texture(output_tex)
            dock_insp = self.findChild(QDockWidget, "Dock_Inspector")
            if dock_insp:
                dock_insp.raise_()

    def _on_image_import_requested(self, file_path: str, options: dict):
        from slip.layers.import_layer import ImportLayer
        layer = ImportLayer.from_file(file_path)
        if layer:
            added = self.add_layer(layer)
            if added:
                self.layer_tree.set_selection([added], primary=added)
                self.inspector.set_layers([added], primary=added)

    def _on_inspector_layer_modified(self, layer):
        if hasattr(self, "canvas") and hasattr(self.canvas, "gizmo") and getattr(self.canvas.gizmo, "_active_mode", 0) != 0:
            return
        self.layer_hierarchy.refresh()
        if not self._is_restoring_undo:
            self._undo_debounce_timer.start(400)

    def commit_undo(self, description: str):
        if getattr(self, "_is_restoring_undo", False):
            return
        new_state = copy.deepcopy(self.layer_tree.to_dict())
        if new_state == self._last_undo_state:
            return  # nothing in the document changed (e.g. only pixels, which strokes undo themselves)
        cmd = DocumentSnapshotCommand(description, self._last_undo_state, new_state, self._restore_document_state)
        self.undo_stack.push(cmd)
        self._last_undo_state = copy.deepcopy(new_state)

    def _restore_document_state(self, state: dict):
        self._is_restoring_undo = True
        try:
            self.layer_tree.from_dict(state)
            self._last_undo_state = copy.deepcopy(state)
        finally:
            self._is_restoring_undo = False

    def _init_menus(self):
        mb = self.menuBar()

        # File
        self.file_menu = mb.addMenu("&File")
        self.act_new = self.file_menu.addAction("&New", self.new_project, "Ctrl+N")
        self.act_open = self.file_menu.addAction("&Open...", self.open_project, "Ctrl+O")
        self.recent_menu = self.file_menu.addMenu("Open &Recent")
        self._update_recent_menu()

        self.file_menu.addSeparator()
        self.act_save = self.file_menu.addAction("&Save", self.save_project, "Ctrl+S")
        self.act_save_as = self.file_menu.addAction("Save &As...", self.save_project_as, "Ctrl+Shift+S")
        self.act_save_copy = self.file_menu.addAction("Save &Copy...", self.save_project_copy)

        self.file_menu.addSeparator()
        self.import_menu = self.file_menu.addMenu("&Import")
        self.export_menu = self.file_menu.addMenu("&Export")
        self.act_export = self.export_menu.addAction("&Export Image", self.quick_export, "Ctrl+E")
        self.act_export_as = self.export_menu.addAction("Export &As...", self.export_image_as, "Ctrl+Shift+E")

        # Top-Right Corner Export Button in MenuBar
        self.export_btn = QPushButton("Export", self)
        self.export_btn.setCursor(Qt.PointingHandCursor)
        self.export_btn.setFocusPolicy(Qt.NoFocus)
        self.export_btn.setStyleSheet(BUTTON_STYLE + "\nQPushButton { margin-right: 8px; }")
        self.export_btn.clicked.connect(self.quick_export)
        self.export_btn.setContextMenuPolicy(Qt.CustomContextMenu)
        self.export_btn.customContextMenuRequested.connect(self._show_export_context_menu)

        self.open_export_folder_btn = QPushButton(self)
        self.open_export_folder_btn.setFixedSize(24, 24)
        self.open_export_folder_btn.setCursor(Qt.PointingHandCursor)
        self.open_export_folder_btn.setFocusPolicy(Qt.NoFocus)
        self.open_export_folder_btn.setIcon(get_icon("folder", COLOR_TEXT_MUTED, 14))
        self.open_export_folder_btn.setToolTip("Open exports folder in File Explorer")
        self.open_export_folder_btn.setStyleSheet(ICON_BUTTON_STYLE)
        self.open_export_folder_btn.clicked.connect(self._open_export_folder)

        self.open_vscode_btn = QPushButton(self)
        self.open_vscode_btn.setFixedSize(24, 24)
        self.open_vscode_btn.setCursor(Qt.PointingHandCursor)
        self.open_vscode_btn.setFocusPolicy(Qt.NoFocus)
        self.open_vscode_btn.setIcon(get_icon("code", COLOR_TEXT_MUTED, 14))
        self.open_vscode_btn.setToolTip("Open the project folder in VS Code (save the project first)")
        self.open_vscode_btn.setStyleSheet(ICON_BUTTON_STYLE)
        self.open_vscode_btn.setEnabled(False)
        self.open_vscode_btn.clicked.connect(lambda: self.open_in_vscode())

        corner_container = QWidget(self)
        corner_layout = QVBoxLayout(corner_container)
        corner_layout.setContentsMargins(0, 2, 8, 2)
        corner_layout.setSpacing(2)
        corner_layout.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        export_btn_row = QHBoxLayout()
        export_btn_row.setContentsMargins(0, 0, 0, 0)
        export_btn_row.setSpacing(4)
        export_btn_row.addWidget(self.open_vscode_btn)
        export_btn_row.addWidget(self.open_export_folder_btn)
        export_btn_row.addWidget(self.export_btn, 0, Qt.AlignRight)
        corner_layout.addLayout(export_btn_row)

        self.export_path_lbl = QLabel(self)
        self.export_path_lbl.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 10px; background: transparent;")
        self.export_path_lbl.setAlignment(Qt.AlignRight)
        corner_layout.addWidget(self.export_path_lbl, 0, Qt.AlignRight)

        mb.setCornerWidget(corner_container, Qt.TopRightCorner)
        self._update_export_button_text()

        # Edit (Global Undo, Redo, Cut, Copy, Paste)
        self.edit_menu = mb.addMenu("&Edit")
        self.act_undo = self.edit_menu.addAction("&Undo")
        self.act_undo.setShortcut(QKeySequence("Ctrl+Z"))
        self.act_undo.triggered.connect(self.undo_stack.undo)

        self.act_redo = self.edit_menu.addAction("&Redo")
        self.act_redo.setShortcuts([QKeySequence("Ctrl+Shift+Z"), QKeySequence("Ctrl+Y")])
        self.act_redo.triggered.connect(self.undo_stack.redo)

        self.undo_stack.canUndoChanged.connect(self.act_undo.setEnabled)
        self.undo_stack.canRedoChanged.connect(self.act_redo.setEnabled)
        self.act_undo.setEnabled(False)
        self.act_redo.setEnabled(False)

        self.edit_menu.addSeparator()
        self.act_cut = self.edit_menu.addAction("Cu&t", lambda: self.layer_hierarchy.cut_selection(), "Ctrl+X")
        self.act_copy = self.edit_menu.addAction("&Copy", lambda: self.layer_hierarchy.copy_selection(), "Ctrl+C")
        self.act_paste = self.edit_menu.addAction("&Paste", lambda: self.layer_hierarchy.paste(), "Ctrl+V")
        self.act_duplicate = self.edit_menu.addAction("&Duplicate", lambda: self.layer_hierarchy.duplicate_selection(), "Ctrl+D")

        # Add Layer popup action (Ctrl+Shift+A)
        self.act_add_layer = self.edit_menu.addAction("&Add Layer...", self._popup_add_layer_menu, "Ctrl+Shift+A")
        self.addAction(self.act_add_layer)
        self.edit_menu.addSeparator()
        self.edit_menu.addAction("Pre&ferences...", self._show_preferences, "Ctrl+,")

        # Dynamic layers (layers without menu metadata are not menu-creatable,
        # e.g. Render Texture layers, which are added via drag-drop or YAML)
        for cls in discover_layer_types():
            if not is_menu_creatable(cls):
                continue
            p_menu = self.import_menu if cls.MENU_PARENT == ("&File", "&Import") else self._resolve_menu(cls.MENU_PARENT)
            if p_menu:
                act = p_menu.addAction(cls.MENU_LABEL, lambda checked=False, c=cls: self.add_layer(c.create_layer(self)))
                if getattr(cls, "MENU_SHORTCUT", None):
                    act.setShortcut(cls.MENU_SHORTCUT)

        self.file_menu.addSeparator()
        self.file_menu.addAction("&Quit", self.close, "Ctrl+Q")

        self.view_menu = mb.addMenu("&View")
        self.view_menu.addAction("&Recenter", self.canvas.recenter, ".")
        self.view_menu.addSeparator()
        self.act_snap = self.view_menu.addAction("&Snap to Bounds & Guides")
        self.act_snap.setCheckable(True)
        self.act_snap.setChecked(True)
        self.act_snap.setShortcut(QKeySequence("Ctrl+Shift+;"))
        self.act_snap.toggled.connect(self._toggle_snapping)
        self.act_rulers = self.view_menu.addAction("&Rulers")
        self.act_rulers.setCheckable(True)
        self.act_rulers.setChecked(True)
        self.act_rulers.setShortcut(QKeySequence("Ctrl+R"))
        self.act_rulers.toggled.connect(self.canvas.set_rulers_visible)

        # Before/After comparison: bypass modes and presentation modes.
        self.view_menu.addSeparator()
        self.act_bypass_all = self.view_menu.addAction(
            "&Bypass All Edits (Raw Source)", self._toggle_bypass_all, "Ctrl+B"
        )
        self.act_bypass_all.setCheckable(True)
        self.act_bypass_active = self.view_menu.addAction(
            "Bypass &Active Layer", self._toggle_bypass_active, "Ctrl+Shift+B"
        )
        self.act_bypass_active.setCheckable(True)
        self.act_split = self.view_menu.addAction(
            "&Split Comparison", lambda: self._set_comparison_mode("split")
        )
        self.act_split.setCheckable(True)
        self.act_onion = self.view_menu.addAction(
            "&Onion Skin", lambda: self._set_comparison_mode("onion")
        )
        self.act_onion.setCheckable(True)

        preferences.editor().changed.connect(self._on_editor_preference_changed)

        self.win_menu = mb.addMenu("&Window")

        help_menu = mb.addMenu("&Help")
        act_reference = help_menu.addAction("Layer Reference", self._show_layer_reference)
        act_reference.setShortcut(QKeySequence("F1"))
        act_reference.setShortcutContext(Qt.ApplicationShortcut)
        help_menu.addAction("&About SLIP", self._show_about)

    def _show_about(self):
        QMessageBox.about(
            self, "About SLIP",
            f"<b>SLIP {__version__}</b><br>Scriptable Layered Image Processor<br><br>"
            "Open-source libraries and inspirations are listed in credits.md.",
        )

    def _toggle_snapping(self, checked: bool):
        if hasattr(self, "canvas") and hasattr(self.canvas, "snapping_engine"):
            self.canvas.snapping_engine.enabled = checked
            if not checked and hasattr(self.canvas, "snap_indicator"):
                self.canvas.snap_indicator.clear()

    def _toggle_bypass_all(self, checked: bool):
        self.canvas.set_bypass_all(checked)

    def _toggle_bypass_active(self, checked: bool):
        self.canvas.set_bypass_active(checked)

    def _set_comparison_mode(self, mode: str):
        """Toggle split/onion presentation; selecting the active one turns it off."""
        current = self.canvas.comparison_state.mode
        new_mode = "off" if current == mode else mode
        self.act_split.setChecked(new_mode == "split")
        self.act_onion.setChecked(new_mode == "onion")
        self.canvas.set_comparison_mode(new_mode)

    def _on_editor_preference_changed(self, key: str):
        if key == "files.recent":
            self._update_recent_menu()

    def _show_preferences(self):
        PreferencesWindow(self.layer_tree, self._commit_project_preference, self).exec()

    def _commit_project_preference(self, description: str):
        """A project preference changed: refresh views and record it on the document undo stack."""
        self.layer_tree.variables_changed.emit()
        self.canvas.request_render()
        self.commit_undo(description)

    def _popup_add_layer_menu(self):
        self.quick_add_palette.show_palette()

    def show_canvas_context_menu(self, global_pos):
        """Right-click menu on the canvas; actions that do not apply to the selection are greyed out."""
        hierarchy = self.layer_hierarchy
        has_selection = bool(self.layer_tree.selected_layers)

        menu = QMenu(self)
        menu.addAction("Add Layer...", self._popup_add_layer_menu).setShortcut(QKeySequence("Ctrl+Shift+A"))
        menu.addSeparator()

        act_cut = menu.addAction("Cut", hierarchy.cut_selection)
        act_cut.setShortcut(QKeySequence("Ctrl+X"))
        act_cut.setEnabled(has_selection)
        act_copy = menu.addAction("Copy", hierarchy.copy_selection)
        act_copy.setShortcut(QKeySequence("Ctrl+C"))
        act_copy.setEnabled(has_selection)
        act_paste = menu.addAction("Paste", hierarchy.paste)
        act_paste.setShortcut(QKeySequence("Ctrl+V"))
        act_paste.setEnabled(hierarchy.has_clipboard())
        act_duplicate = menu.addAction("Duplicate", hierarchy.duplicate_selection)
        act_duplicate.setShortcut(QKeySequence("Ctrl+D"))
        act_duplicate.setEnabled(has_selection)
        menu.addSeparator()

        act_delete = menu.addAction("Delete Layer", hierarchy.delete_layers)
        act_delete.setShortcut(QKeySequence("Del"))
        act_delete.setEnabled(has_selection)

        menu.exec(global_pos)

    def _resolve_menu(self, path_tuple) -> QMenu:
        curr = self.menuBar()
        for item in path_tuple:
            match = next((a.menu() for a in curr.actions() if a.menu() and a.menu().title() == item), None)
            curr = match or curr.addMenu(item)
        return curr

    def add_layer(self, layer):
        if layer and getattr(layer, "is_valid", True):
            should_reset_cam = (
                not self.canvas._has_initial_centered
                and getattr(layer, "width", 0) > 0
                and getattr(layer, "height", 0) > 0
            )
            colors = global_colors()
            layer.apply_global_colors(colors.color_1, colors.color_2)
            added = self.layer_tree.add_layer(layer)
            self.commit_undo(f"Add {added.name}")
            self.canvas.render_composite(immediate=True)
            if should_reset_cam:
                self.canvas.recenter()
                self.canvas._has_initial_centered = True
            return added
        return None

    def _init_docks(self):
        # 0. Variables (Left Tab Dock)
        self.variables_panel = VariablesPanel(self.layer_tree, self)
        self.texture_picker = self.variables_panel
        dock_variables = self._add_dock("Variables", "Dock_Variables", self.variables_panel, Qt.LeftDockWidgetArea, min_w=240)

        # Canvas, right of Variables. Closable; reopen it from the Window menu.
        # The canvas tools and their settings sit on top of the canvas, inside its dock.
        canvas_area = QWidget(self)
        canvas_column = QVBoxLayout(canvas_area)
        canvas_column.setContentsMargins(0, 0, 0, 0)
        canvas_column.setSpacing(0)
        self.tool_options = ToolOptionsBar(self.canvas.tools, canvas_area)
        canvas_column.addWidget(self.tool_options)
        canvas_column.addWidget(self.canvas, 1)
        self.dock_canvas = self._add_dock("Canvas", "Dock_Canvas", canvas_area, Qt.LeftDockWidgetArea)
        self.splitDockWidget(dock_variables, self.dock_canvas, Qt.Horizontal)

        # 1. Layer Hierarchy (Outliner)
        self.layer_hierarchy = LayerHierarchy(self, layer_tree=self.layer_tree)
        self.layer_viewer = self.layer_hierarchy
        dock_hierarchy = self._add_dock("Layer Hierarchy", "Dock_LayerHierarchy", self.layer_hierarchy, Qt.RightDockWidgetArea, min_w=240)

        # 2. Inspector (Layers, Output Textures & Images)
        self.inspector = Inspector(self)
        self.layer_inspector = self.inspector
        dock_inspector = self._add_dock("Inspector", "Dock_Inspector", self.inspector, Qt.RightDockWidgetArea, min_w=200)

        # 3. YAML Text Editor
        self.text_editor = LayerTextEditor(self.layer_tree, self)
        dock_text_editor = self._add_dock("Text Editor", "Dock_TextEditor", self.text_editor, Qt.RightDockWidgetArea, min_w=200)

        # Tabify Inspector and Text Editor together
        self.tabifyDockWidget(dock_inspector, dock_text_editor)
        dock_inspector.raise_()

        # 4. Console (Left Column, under Variables): live Python output, Blender-style.
        # Hidden by default; toggled from the Window menu.
        self.console = ConsolePanel()
        self.console.capture_streams()
        dock_console = self._add_dock("Console", "Dock_Console", self.console, Qt.LeftDockWidgetArea, min_w=240)
        self.splitDockWidget(dock_variables, dock_console, Qt.Vertical)
        self.resizeDocks([dock_console], [160], Qt.Vertical)
        dock_console.hide()

        # 5. Gemini chat (standalone slip.chat package), hidden until requested.
        self.chat = ChatPanel(self)
        # Docked directly below the Variables panel (left column), hidden by default.
        dock_chat = self._add_dock("Chat", "Dock_Chat", self.chat, Qt.LeftDockWidgetArea, min_w=240)
        self.splitDockWidget(dock_variables, dock_chat, Qt.Vertical)
        self.resizeDocks([dock_chat], [220], Qt.Vertical)
        dock_chat.hide()

        # 6. Layer Reference (generated from layer metadata); opens tabbed beside the Canvas.
        self.layer_reference = LayerReferencePanel(self)
        self.dock_layer_reference = self._add_dock(
            "Layer Reference", "Dock_LayerReference", self.layer_reference, Qt.LeftDockWidgetArea
        )
        self.dock_layer_reference.hide()

        self.resizeDocks(
            [dock_variables, self.dock_canvas, dock_hierarchy], [260, 760, 260], Qt.Horizontal
        )

        self.win_menu.addSeparator()
        self.win_menu.addAction("Reset Layout", lambda: self.restoreState(self._default_state))
        self._update_dock_titlebars()

    def _show_layer_reference(self):
        """F1: open the reference at what the user is looking at: in the YAML editor
        the layer entry under the cursor, elsewhere the primary selected layer,
        otherwise the base Layer page."""
        editor = self.text_editor.editor
        layer_type = None
        if editor.hasFocus():
            layer_type = layer_type_at_line(editor.toPlainText().splitlines(), editor.textCursor().blockNumber())
        primary = getattr(self.layer_tree, "primary_layer", None)
        self._open_layer_reference(type(primary) if primary is not None else None)
        if layer_type:
            self.layer_reference.show_layer_type(layer_type)

    def _open_layer_reference(self, layer_class=None):
        """Show and raise the Layer Reference dock, at `layer_class` when given. A closed
        reference reopens tabbed beside the Canvas (Qt does not keep hidden docks
        in tab groups across saved layouts, so this is done on open)."""
        if layer_class is not None:
            self.layer_reference.show_layer(layer_class)
        dock = self.dock_layer_reference
        if dock.isHidden() and not self.dock_canvas.isHidden() and not self.dock_canvas.isFloating():
            self.tabifyDockWidget(self.dock_canvas, dock)
        dock.show()
        self.dock_layer_reference.raise_()

    def run_layer_action(self, layer, action_name: str) -> str:
        """Run a layer's declared Action (inspector button or chat), record undo,
        refresh the canvas, inspector and YAML, and return the action's summary."""
        summary = run_layer_action(self.layer_tree, layer, action_name)
        label = next(action.label for action in layer.ACTIONS if action.name == action_name)
        self.commit_undo(f"{label} ({layer.name})")
        self.canvas.render_composite(immediate=True)
        self.inspector.set_layers(list(self.layer_tree.selected_layers) or [layer], primary=layer)
        self.text_editor._sync_from_backend()
        self.status_bar.showMessage(summary, 8000)
        return summary

    def run_named_layer_action(self, layer_name: str, action_name: str) -> str:
        """Chat entry point: the layer is named in the active output's YAML."""
        layer = next((l for l in self.layer_tree.all_layers() if l.name == layer_name), None)
        if layer is None:
            raise ValueError(f"No layer named '{layer_name}' in the active output.")
        return self.run_layer_action(layer, action_name)

    # ------------------------------------------------------------------
    # Custom layer scripts (buttons in their inspectors and the toolbar)
    # ------------------------------------------------------------------

    def open_in_vscode(self, file_path: str | None = None):
        """Open the project folder in VS Code, plus `file_path` when given."""
        folder = custom_layer.project_dir()
        if folder is None:
            QMessageBox.information(self, "Open in VS Code", "Save the project first; VS Code opens its folder.")
            return
        # Windows: ask for code.cmd; some Pythons' which("code") returns VS Code's
        # extensionless shell script, which Windows cannot launch.
        code_command = shutil.which("code.cmd" if sys.platform == "win32" else "code")
        if code_command is None:
            QMessageBox.warning(
                self, "Open in VS Code",
                "The 'code' command was not found. In VS Code, run "
                "\"Shell Command: Install 'code' command in PATH\", then try again.",
            )
            return
        subprocess.Popen([code_command, str(folder), *([file_path] if file_path else [])])

    def add_custom_layer(self, suffix: str):
        """A new custom layer from the Python (".py") or GLSL (".frag") template: the script
        goes in the project's layers/ folder, the layer on the stack, the file in VS Code."""
        try:
            ref = custom_layer.new_script_from_template(suffix)
        except ValueError as e:
            QMessageBox.information(self, "Custom Layer", str(e))
            return
        layer = custom_layer.layer_class_for_script(ref)(script=ref)
        if self.add_layer(layer) is not None:
            self.open_in_vscode(str(custom_layer.resolve_script(ref)))

    def open_custom_layer_in_vscode(self, layer):
        try:
            script_path = custom_layer.resolve_script(layer.script)
        except ValueError as e:
            QMessageBox.warning(self, "Open in VS Code", str(e))
            return
        self.open_in_vscode(str(script_path))

    def trust_custom_layer(self, layer):
        """The user read the script and allows this exact file to run."""
        custom_layer.trust_script(custom_layer.resolve_script(layer.script))
        self.reload_custom_layers(layer)
        self.status_bar.showMessage(f"Trusted {layer.script}", 6000)

    def reload_custom_layers(self, layer=None):
        """Re-read every script layer (after trusting or editing a script). The
        document is unchanged; layers whose script now resolves to another class
        are rebuilt, keeping their settings and the selection by name."""
        selected_names = [l.name for l in self.layer_tree.selected_layers]
        if not self.text_editor.set_yaml_text(self.layer_tree.to_yaml()):
            self.text_editor.reveal_problems_or_jump()
            return
        reselected = [l for l in self.layer_tree.all_layers() if l.name in selected_names]
        self.layer_tree.set_selection(reselected)
        self.canvas.render_composite(immediate=True)

    def set_custom_layer_in_library(self, layer, in_library: bool):
        """Point every layer using this script at the shared library copy (on) or the
        project's layers/ copy (off), copying the script there when it is missing."""
        old_ref = layer.script
        try:
            new_ref = (custom_layer.copy_to_library if in_library else custom_layer.copy_to_project)(old_ref)
        except ValueError as e:
            QMessageBox.warning(self, "Library", str(e))
            self.inspector.set_layer(layer)  # rebuild: puts the checkbox back
            return
        if new_ref == old_ref:
            return
        for each in self.layer_tree.all_project_layers():
            if getattr(each, "script", None) == old_ref:
                each.script = new_ref
        self.reload_custom_layers(layer)
        self.commit_undo(f"{'Use library' if in_library else 'Use project'} copy of {os.path.basename(old_ref)}")
        self.status_bar.showMessage(f"{old_ref} is now {new_ref}", 6000)

    def _chat_context(self) -> ChatContext:
        """Snapshot what the chat assistant sees: active output, its YAML, and preview."""
        out = self.layer_tree.active_output
        return ChatContext(
            output_name=out.name if out is not None else "",
            # The document itself, not the editor text: the editor skips backend
            # syncs while focused, and layer actions change the document directly.
            yaml_text=self.layer_tree.to_yaml(),
            image=getattr(self.canvas, "_last_composite_img", None),
            custom_layers=custom_layer.available_scripts_text(),
        )

    def showEvent(self, event):
        super().showEvent(event)
        self._update_dock_titlebars()

    def _update_dock_titlebars(self):
        if getattr(self, "_updating_docks", False):
            return
        self._updating_docks = True
        try:
            from PySide6.QtWidgets import QTabBar
            for tb in self.findChildren(QTabBar):
                if not getattr(tb, "_tearoff_filter_installed", False):
                    tb._tearoff_filter_installed = True
                    tb.installEventFilter(DockTabBarFilter(self))

            for dock in self.findChildren(QDockWidget):
                tab_title = getattr(dock, "_tab_titlebar", None)
                empty_title = getattr(dock, "_empty_titlebar", None)
                if not tab_title or not empty_title:
                    continue
                if dock.isFloating() or not [d for d in self.tabifiedDockWidgets(dock) if not d.isFloating() and not d.isHidden()]:
                    if dock.titleBarWidget() != tab_title:
                        dock.setTitleBarWidget(tab_title)
                elif dock.titleBarWidget() != empty_title:
                    dock.setTitleBarWidget(empty_title)
        finally:
            self._updating_docks = False

    def _on_dock_visibility_changed(self, _visible: bool):
        """Opening or closing a tab changes which docks need their own title bar."""
        self._update_dock_titlebars()

    def _add_dock(self, title: str, obj_name: str, widget, area: Qt.DockWidgetArea, min_w=0) -> QDockWidget:
        dock = QDockWidget(title, self)
        dock.setObjectName(obj_name)
        dock.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetClosable | QDockWidget.DockWidgetFloatable)
        if min_w:
            dock.setMinimumWidth(min_w)
        if isinstance(widget, QLabel):
            widget.setStyleSheet(f"color: {COLOR_HIGHLIGHT}; font-size: 12px; padding: 12px;")
        widget.setAttribute(Qt.WA_StyledBackground, True)
        dock.setWidget(widget)
        dock._tab_titlebar = SlipDockTitleBar(dock, self)
        dock._empty_titlebar = QWidget()
        dock.setTitleBarWidget(dock._tab_titlebar)
        dock.topLevelChanged.connect(lambda _: self._update_dock_titlebars())
        dock.visibilityChanged.connect(self._on_dock_visibility_changed)
        self.addDockWidget(area, dock)
        self.win_menu.addAction(dock.toggleViewAction())
        return dock

    def createPopupMenu(self):
        w = QApplication.widgetAt(QCursor.pos())
        while w and not isinstance(w, QDockWidget):
            w = w.parentWidget()
        return create_dock_context_menu(w, self) if w else super().createPopupMenu()
