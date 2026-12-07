"""
SLIP Variables Panel: Shader-Editor Style Blackboard for Project Variables & Output Textures.
Displays foldable variable groups (defaulting to "Textures"), Output Textures (layer trees),
and imported 2D Textures with live previews, search filtering, and drag-and-drop organization.
"""

import os
import copy
from PySide6.QtCore import Qt, Signal, QTimer, QUrl, QMimeData
from PySide6.QtGui import QPixmap, QImage, QPainter, QColor, QDrag
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QScrollArea, QFrame, QMenu, QFileDialog,
    QApplication, QInputDialog, QCheckBox, QMessageBox
)
from slip.layers.import_layer import ImportLayer
from slip.core.layer_tree import LayerTree
from slip.core.output_texture import OutputTexture, OutputVector
from slip.core.image_loader import ImageLoader
from slip.core.render_spec import RenderSpec
from slip.core.render_thread import RenderThread
from slip.core.variables import VARIABLE_GROUP, VARIABLE_KINDS, ProjectVariable
from slip.layers.text_layer import TEXT_STYLE_PROPERTIES, style_field_value, with_style_field
from slip.ui.field_editors import ColorPickerBox, DraggableDoubleSpinBox, DraggableSpinBox
from slip.ui.inspector_widgets import inspector_property_rows
from slip.ui.icons import get_icon, get_pixmap
from slip.ui.theme import (
    COLOR_ACCENT_HOVER, COLOR_BG_DARK, COLOR_BG_PANEL, COLOR_BG_ELEVATED,
    COLOR_BG_INPUT, COLOR_BG_HOVER, COLOR_BORDER, COLOR_BORDER_LIGHT,
    COLOR_BORDER_FOCUS, COLOR_CHECKER_A, COLOR_CHECKER_B, COLOR_HIGHLIGHT,
    COLOR_SELECTION, COLOR_SELECTION_ALT, COLOR_TEXT_INVERSE,
    COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY, COLOR_TEXT_MUTED,
    BUTTON_STYLE, ICON_BUTTON_STYLE
)

MIME_VARIABLE_ITEM = "application/x-slip-variable-item"


def format_file_size(num_bytes: int) -> str:
    """Format byte size into human readable string (KB, MB, GB)."""
    if num_bytes < 1024:
        return f"{num_bytes} B"
    elif num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    elif num_bytes < 1024 * 1024 * 1024:
        return f"{num_bytes / (1024 * 1024):.1f} MB"
    else:
        return f"{num_bytes / (1024 * 1024 * 1024):.2f} GB"


_THUMBNAIL_CACHE: dict[tuple[int, int, str], QPixmap] = {}


def render_thumbnail(image: QImage | None, size: int = 54, fallback_icon: str = "layer_image") -> QPixmap:
    """Render a crisp rounded thumbnail with subtle transparency checkerboard and cacheKey memoization."""
    if image is not None and not image.isNull():
        ckey = (image.cacheKey(), size, fallback_icon)
        if ckey in _THUMBNAIL_CACHE:
            return _THUMBNAIL_CACHE[ckey]

    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)

    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing)

    # 1. Base dark background
    painter.setBrush(QColor(COLOR_BG_INPUT))
    painter.setPen(QColor(COLOR_BORDER))
    painter.drawRoundedRect(0, 0, size - 1, size - 1, 4, 4)

    if image and not image.isNull():
        # 2. Subtle checkerboard for transparent areas
        chk_size = 6
        painter.setClipRect(1, 1, size - 2, size - 2)
        c1, c2 = QColor(COLOR_CHECKER_A), QColor(COLOR_CHECKER_B)
        for x in range(1, size - 1, chk_size):
            for y in range(1, size - 1, chk_size):
                painter.fillRect(x, y, chk_size, chk_size, c1 if ((x // chk_size) + (y // chk_size)) % 2 == 0 else c2)

        # 3. Scaled image aspect fit
        scaled = image.scaled(size - 4, size - 4, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        target_x = (size - scaled.width()) // 2
        target_y = (size - scaled.height()) // 2
        painter.drawImage(target_x, target_y, scaled)
    else:
        # Placeholder vector icon
        icon_pix = get_pixmap(fallback_icon, COLOR_TEXT_MUTED, 22)
        target_x = (size - icon_pix.width()) // 2
        target_y = (size - icon_pix.height()) // 2
        painter.drawPixmap(target_x, target_y, icon_pix)

    # 4. Subtle outer border
    painter.setClipping(False)
    painter.setBrush(Qt.NoBrush)
    painter.setPen(QColor(COLOR_BORDER))
    painter.drawRoundedRect(0, 0, size - 1, size - 1, 4, 4)
    painter.end()

    if image is not None and not image.isNull():
        _THUMBNAIL_CACHE[(image.cacheKey(), size, fallback_icon)] = pix

    return pix


class VariableCardBase(QFrame):
    """Shared frame, thumbnail, selection, and drag plumbing for variable cards.

    Subclasses build their own metadata rows and implement `_update_style`,
    `_emit_selected`, and `_drag_mime_data` (plus optional `_drag_drop_actions`).
    """

    def __init__(self, height: int, parent=None):
        super().__init__(parent)
        self.is_selected = False
        self._drag_start_pos = None
        self._dragging = False
        self.setFixedHeight(height)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_StyledBackground, True)

    def _init_thumbnail(self, layout: QHBoxLayout):
        self.thumb_lbl = QLabel(self)
        self.thumb_lbl.setFixedSize(54, 54)
        layout.addWidget(self.thumb_lbl)

    def _init_metadata_column(self, layout: QHBoxLayout) -> QVBoxLayout:
        info_col = QVBoxLayout()
        info_col.setContentsMargins(0, 0, 0, 0)
        info_col.setSpacing(2)
        layout.addLayout(info_col, 1)
        return info_col

    def set_selected(self, selected: bool):
        if self.is_selected != selected:
            self.is_selected = selected
            self._update_style()

    def _apply_card_style(self, selected: bool, selected_bg: str, class_name: str):
        """Apply the shared card style for a selected or idle state."""
        if selected:
            self.setStyleSheet(f"""
                {class_name} {{
                    background-color: {selected_bg};
                    border: 1px solid {COLOR_HIGHLIGHT};
                    border-radius: 4px;
                }}
            """)
        else:
            self.setStyleSheet(f"""
                {class_name} {{
                    background-color: {COLOR_BG_PANEL};
                    border: 1px solid {COLOR_BORDER};
                    border-radius: 4px;
                }}
                {class_name}:hover {{
                    background-color: {COLOR_BG_HOVER};
                    border-color: {COLOR_BORDER_LIGHT};
                }}
            """)

    def _update_style(self):
        raise NotImplementedError

    def _emit_selected(self):
        raise NotImplementedError

    def _drag_mime_data(self) -> QMimeData:
        raise NotImplementedError

    def _drag_drop_actions(self):
        return Qt.MoveAction

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_start_pos = event.position().toPoint()
            self._dragging = False
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if not (event.buttons() & Qt.LeftButton) or not self._drag_start_pos:
            return
        if (event.position().toPoint() - self._drag_start_pos).manhattanLength() < QApplication.startDragDistance():
            return
        self._dragging = True
        drag = QDrag(self)
        drag.setMimeData(self._drag_mime_data())
        if self.thumb_lbl.pixmap():
            drag.setPixmap(self.thumb_lbl.pixmap())
        drag.exec(self._drag_drop_actions())

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._drag_start_pos is not None:
            # Only a press+release inside the card selects it. Dragging the card
            # as a prefab (or releasing outside) must not change the view.
            if not self._dragging and self.rect().contains(event.position().toPoint()):
                self._emit_selected()
            self._drag_start_pos = None
            self._dragging = False
        super().mouseReleaseEvent(event)

    def _add_move_to_group_menu(self, menu: QMenu, payload, current_group: str | None):
        lt = self.layer_tree
        if lt and len(lt.variable_groups) > 1:
            grp_menu = menu.addMenu("Move to Group")
            for g in lt.variable_groups:
                gname = g["name"]
                act = grp_menu.addAction(
                    gname,
                    lambda checked=False, target=gname: self.moveToGroupRequested.emit(payload, target),
                )
                act.setCheckable(True)
                act.setChecked(current_group == gname)


class OutputTextureCardWidget(VariableCardBase):
    """Interactive card widget representing an Output Texture (a composite layer tree workspace)."""

    selected = Signal(object)
    openRequested = Signal(object)
    addAsLayerRequested = Signal(object)
    deleteRequested = Signal(object)
    duplicateRequested = Signal(object)
    renameRequested = Signal(object, str)
    moveToGroupRequested = Signal(object, str)
    exportRequested = Signal(object)

    def __init__(self, output_tex: OutputTexture, is_active: bool, layer_tree: LayerTree, parent=None):
        super().__init__(86, parent)
        self.output_tex = output_tex
        self.is_active = is_active
        self.layer_tree = layer_tree
        self.is_selected = is_active

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(10)

        # 1. Thumbnail Preview
        self._init_thumbnail(layout)

        # 2. Metadata Column
        info_col = self._init_metadata_column(layout)

        # Top row: Name + Delete button
        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(4)

        self.name_lbl = QLabel(output_tex.name, self)
        self.name_lbl.setStyleSheet(f"color: {COLOR_TEXT_PRIMARY}; font-size: 11px; font-weight: 700; border: none; background: transparent;")
        top_row.addWidget(self.name_lbl, 1)

        self.add_layer_btn = QPushButton(self)
        self.add_layer_btn.setFixedSize(18, 18)
        self.add_layer_btn.setCursor(Qt.PointingHandCursor)
        self.add_layer_btn.setIcon(get_icon("plus", COLOR_TEXT_MUTED, 12))
        self.add_layer_btn.setToolTip("Add Output Texture as a Layer (prefab instance)")
        self.add_layer_btn.setStyleSheet(ICON_BUTTON_STYLE)
        self.add_layer_btn.clicked.connect(lambda: self.addAsLayerRequested.emit(self.output_tex))
        top_row.addWidget(self.add_layer_btn)

        self.del_btn = QPushButton(self)
        self.del_btn.setFixedSize(18, 18)
        self.del_btn.setCursor(Qt.PointingHandCursor)
        self.del_btn.setIcon(get_icon("trash", COLOR_TEXT_MUTED, 12))
        self.del_btn.setToolTip("Delete Output Texture")
        self.del_btn.setStyleSheet(ICON_BUTTON_STYLE)
        self.del_btn.clicked.connect(lambda: self.deleteRequested.emit(self.output_tex))
        top_row.addWidget(self.del_btn)

        info_col.addLayout(top_row)

        # Middle row: Dimensions & Layer count
        self.meta_lbl = QLabel(self)
        self.meta_lbl.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 10px; border: none; background: transparent;")
        info_col.addWidget(self.meta_lbl)

        # Export destination line (hidden when this output does not export)
        self.path_lbl = QLabel(self)
        self.path_lbl.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 9px; border: none; background: transparent;")
        self.path_lbl.hide()
        info_col.addWidget(self.path_lbl)

        # Bottom row: Output Type Badge & Active View Indicator
        badge_row = QHBoxLayout()
        badge_row.setContentsMargins(0, 0, 0, 0)
        badge_row.setSpacing(6)

        self.type_badge = QLabel("OUTPUT", self)
        self.type_badge.setStyleSheet(f"""
            background-color: {COLOR_BG_DARK};
            color: {COLOR_HIGHLIGHT};
            font-size: 9px;
            font-weight: 700;
            padding: 1px 6px;
            border-radius: 3px;
            border: 1px solid {COLOR_BORDER};
        """)
        badge_row.addWidget(self.type_badge)

        self.view_badge = QLabel(self)
        badge_row.addWidget(self.view_badge)
        badge_row.addStretch(1)

        info_col.addLayout(badge_row)

        self.update_content(output_tex, is_active)

    def update_content(self, output_tex: OutputTexture, is_active: bool):
        self.output_tex = output_tex
        self.is_active = is_active
        self.name_lbl.setText(output_tex.name)

        layer_count = len(output_tex.all_layers())
        layer_word = "layer" if layer_count == 1 else "layers"
        crop_layer = output_tex.get_visible_crop()
        eff_w, eff_h = output_tex.get_effective_dimensions()
        if crop_layer is not None:
            self.meta_lbl.setText(f"{eff_w} × {eff_h}  •  {layer_count} {layer_word}  •  cropped")
        else:
            self.meta_lbl.setText(f"{output_tex.width} × {output_tex.height}  •  {layer_count} {layer_word}")

        export_path = self._export_destination(output_tex)
        if export_path:
            metrics = self.path_lbl.fontMetrics()
            self.path_lbl.setText(metrics.elidedText(export_path, Qt.ElideMiddle, 148))
            self.path_lbl.setToolTip(export_path)
            self.path_lbl.show()
        else:
            self.path_lbl.hide()

        if is_active:
            self.view_badge.setText("IN VIEW")
            self.view_badge.setStyleSheet(f"""
                background-color: {COLOR_SELECTION};
                color: {COLOR_TEXT_INVERSE};
                font-size: 9px;
                font-weight: 700;
                padding: 1px 6px;
                border-radius: 3px;
                border: 1px solid {COLOR_HIGHLIGHT};
            """)
            self.view_badge.show()
        else:
            self.view_badge.hide()

        # Previews are composited asynchronously by the panel's own RenderThread;
        # this only presents the cached result (when one has arrived).
        preview = output_tex.preview_image

        # Card previews reflect what an export produces: crop the full-frame
        # composite when a visible Crop layer overrides the output window.
        if crop_layer is not None and preview is not None and not preview.isNull():
            preview = crop_layer.apply_crop(preview)

        self.thumb_lbl.setPixmap(render_thumbnail(preview, 54, fallback_icon=output_tex.ICON_NAME))
        self._update_style()

    def _export_destination(self, output_tex: OutputTexture) -> str | None:
        """Resolved export file path for this card's output, or None when not exporting."""
        for out, path in self.layer_tree.get_export_targets(self._find_project_path()):
            if out is output_tex:
                return path
        return None

    def _find_project_path(self) -> str | None:
        """Walk up to the main window for the current project path (None while unparented)."""
        widget = self.parentWidget()
        while widget is not None:
            if hasattr(widget, "current_project_path"):
                return widget.current_project_path
            widget = widget.parentWidget()
        return getattr(self.window(), "current_project_path", None)

    def _update_style(self):
        bg = COLOR_SELECTION if self.is_selected else COLOR_SELECTION_ALT
        self._apply_card_style(
            self.is_active or self.is_selected, bg, "OutputTextureCardWidget"
        )

    def _emit_selected(self):
        self.selected.emit(self.output_tex)

    def _drag_mime_data(self) -> QMimeData:
        mime = QMimeData()
        mime.setData(MIME_VARIABLE_ITEM, f"output:{self.output_tex.name}".encode("utf-8"))
        return mime

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.openRequested.emit(self.output_tex)
        super().mouseDoubleClickEvent(event)

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        menu.addAction("View Output Texture", lambda: self.openRequested.emit(self.output_tex))
        menu.addAction("Add as Layer (Prefab)", lambda: self.addAsLayerRequested.emit(self.output_tex))
        menu.addAction("Rename Output Texture...", self._prompt_rename)
        menu.addAction("Duplicate Output Texture", lambda: self.duplicateRequested.emit(self.output_tex))
        menu.addAction("Export Output Texture...", lambda: self.exportRequested.emit(self.output_tex))

        self._add_move_to_group_menu(menu, self.output_tex, self.output_tex.group)

        menu.addSeparator()
        menu.addAction("Delete Output Texture", lambda: self.deleteRequested.emit(self.output_tex))
        menu.exec(event.globalPos())

    def _prompt_rename(self):
        new_name, ok = QInputDialog.getText(self, "Rename Output Texture", "Output Texture Name:", text=self.output_tex.name)
        if ok and new_name.strip():
            self.renameRequested.emit(self.output_tex, new_name.strip())


class TextureCardWidget(VariableCardBase):
    """Rich interactive card widget representing an imported 2D Texture variable."""

    selected = Signal(str)
    addRequested = Signal(str)
    fakeUserToggled = Signal(str, bool)
    moveToGroupRequested = Signal(str, str)
    deleteRequested = Signal(str)

    def __init__(self, texture_info: dict, layer_tree: LayerTree, parent=None):
        super().__init__(72, parent)
        self.texture_info = texture_info
        self.file_path = texture_info["path"]
        self.layer_tree = layer_tree
        self._update_style()

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(10)

        # 1. Thumbnail Image
        self._init_thumbnail(layout)

        # 2. Metadata Columns
        info_col = self._init_metadata_column(layout)

        # Name row
        self.name_lbl = QLabel(texture_info.get("name", "Unnamed Texture"), self)
        self.name_lbl.setStyleSheet(f"color: {COLOR_TEXT_PRIMARY}; font-size: 11px; font-weight: 600; border: none; background: transparent;")
        info_col.addWidget(self.name_lbl)

        # Dimensions & Size row
        dim_str = f"{texture_info.get('width', 0)} × {texture_info.get('height', 0)}"
        size_str = texture_info.get("size_str", "")
        meta_text = f"{dim_str}  •  {size_str}" if size_str else dim_str
        self.meta_lbl = QLabel(meta_text, self)
        self.meta_lbl.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 10px; border: none; background: transparent;")
        info_col.addWidget(self.meta_lbl)

        # Instance Usage Badge & Fake User Shield Toggle
        badge_layout = QHBoxLayout()
        badge_layout.setContentsMargins(0, 0, 0, 0)
        badge_layout.setSpacing(6)

        self.usage_lbl = QLabel(self)
        badge_layout.addWidget(self.usage_lbl)

        self.shield_btn = QPushButton(self)
        self.shield_btn.setFixedSize(22, 20)
        self.shield_btn.setCursor(Qt.PointingHandCursor)
        self.shield_btn.clicked.connect(self._on_shield_clicked)
        badge_layout.addWidget(self.shield_btn)

        badge_layout.addStretch(1)
        info_col.addLayout(badge_layout)

        self.update_content(texture_info)

    @property
    def has_fake_user(self) -> bool:
        return bool(self.texture_info.get("fake_user", False))

    def _update_shield_ui(self):
        is_fake = self.has_fake_user
        if is_fake:
            self.shield_btn.setIcon(get_icon("shield_filled", COLOR_HIGHLIGHT, 13))
            self.shield_btn.setToolTip("Fake User: Keep texture variable in project even with 0 layer instances (Enabled)")
            self.shield_btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: {COLOR_SELECTION};
                    border: 1px solid {COLOR_HIGHLIGHT};
                    border-radius: 3px;
                    padding: 0px;
                }}
                QPushButton:hover {{
                    background-color: {COLOR_ACCENT_HOVER};
                }}
            """)
        else:
            self.shield_btn.setIcon(get_icon("shield", COLOR_TEXT_MUTED, 13))
            self.shield_btn.setToolTip("Fake User: Click to keep texture variable in project even with 0 instances (Disabled)")
            self.shield_btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: transparent;
                    border: 1px solid transparent;
                    border-radius: 3px;
                    padding: 0px;
                }}
                QPushButton:hover {{
                    background-color: {COLOR_BG_HOVER};
                    border: 1px solid {COLOR_BORDER};
                }}
            """)

    def _on_shield_clicked(self):
        new_state = not self.has_fake_user
        self.fakeUserToggled.emit(self.file_path, new_state)

    def update_content(self, info: dict):
        self.texture_info = info
        self.file_path = info["path"]
        self.name_lbl.setText(info.get("name", "Unnamed"))

        dim_str = f"{info.get('width', 0)} × {info.get('height', 0)}"
        size_str = info.get("size_str", "")
        self.meta_lbl.setText(f"{dim_str}  •  {size_str}" if size_str else dim_str)

        instance_count = len(info.get("layers", []))
        self.usage_lbl.setText(f"{instance_count} {'instance' if instance_count == 1 else 'instances'}")
        badge_color = COLOR_HIGHLIGHT if instance_count > 0 else COLOR_TEXT_MUTED
        self.usage_lbl.setStyleSheet(f"""
            background-color: {COLOR_BG_DARK};
            color: {badge_color};
            font-size: 9px;
            font-weight: 600;
            padding: 1px 6px;
            border-radius: 3px;
            border: 1px solid {COLOR_BORDER};
        """)

        self._update_shield_ui()

        img = info.get("image")
        self.thumb_lbl.setPixmap(render_thumbnail(img, 54, fallback_icon="layer_image"))

    def _update_style(self):
        self._apply_card_style(self.is_selected, COLOR_SELECTION, "TextureCardWidget")

    def _emit_selected(self):
        self.selected.emit(self.file_path)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.addRequested.emit(self.file_path)
        super().mouseDoubleClickEvent(event)

    def _drag_mime_data(self) -> QMimeData:
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(self.file_path)])
        mime.setText(self.file_path)
        mime.setData(MIME_VARIABLE_ITEM, f"texture:{self.file_path}".encode("utf-8"))
        return mime

    def _drag_drop_actions(self):
        return Qt.CopyAction | Qt.MoveAction

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        menu.addAction("Add as New Layer", lambda: self.addRequested.emit(self.file_path))
        act_fake = menu.addAction("Fake User (Save Unused)", self._on_shield_clicked)
        act_fake.setCheckable(True)
        act_fake.setChecked(self.has_fake_user)

        self._add_move_to_group_menu(
            menu, self.file_path, self.layer_tree.get_texture_group(self.file_path)
        )

        menu.addSeparator()
        menu.addAction("Reveal in File Explorer", self._reveal_in_explorer)
        menu.addAction("Copy File Path", lambda: QApplication.clipboard().setText(self.file_path))
        menu.addAction("Reload Texture", self._reload_texture)
        menu.addSeparator()
        menu.addAction(get_icon("trash", COLOR_TEXT_PRIMARY, 14), "Delete Texture...",
                       lambda: self.deleteRequested.emit(self.file_path))
        menu.exec(event.globalPos())

    def _reveal_in_explorer(self):
        if os.path.exists(self.file_path):
            folder = os.path.dirname(self.file_path)
            try:
                os.startfile(folder)
            except Exception as e:
                print(f"[SLIP] Reveal in explorer error: {e}")

    def _reload_texture(self):
        norm = os.path.abspath(self.file_path)
        ImageLoader.instance()._cache.pop(norm, None)
        ImageLoader.instance().load_async(norm)


class _StyleTarget:
    """Lets inspector_property_rows edit the fields of a Text Style variable."""

    class _NoSignal:
        def emit(self):
            pass

    changed = _NoSignal()  # each set already updates the variable and its layers

    def __init__(self, row: "ValueVariableRow"):
        object.__setattr__(self, "_row", row)

    def __getattr__(self, name):
        return style_field_value(self._row.variable.value, name)

    def __setattr__(self, name, value):
        self._row._set_value(with_style_field(self._row.variable.value, name, value))

    # A style overrides the fields it writes (the rest take the field's default).
    def is_overridden(self, name: str) -> bool:
        return name in self._row.variable.value

    def mark_override(self, name: str):
        if name not in self._row.variable.value:
            setattr(self, name, getattr(self, name))

    def clear_override(self, name: str):
        style = self._row.variable.value
        if name in style:
            self._row._set_value({key: value for key, value in style.items() if key != name})


class ValueVariableRow(QFrame):
    """One Float / Int / Bool / Color / Text Style variable: its type, editable name and value
    (a style's fields fold out under the row). Fields bind to it by typing `$name`."""

    def __init__(self, variable: ProjectVariable, layer_tree: LayerTree, commit_undo, parent=None):
        super().__init__(parent)
        self.variable, self.layer_tree, self.commit_undo = variable, layer_tree, commit_undo
        self.setObjectName("ValueVariableRow")
        self.setStyleSheet(f"#ValueVariableRow {{ background: {COLOR_BG_ELEVATED}; border: 1px solid {COLOR_BORDER}; border-radius: 4px; }}")
        rows = QVBoxLayout(self)
        rows.setContentsMargins(6, 2, 6, 2)
        rows.setSpacing(4)
        layout = QHBoxLayout()
        layout.setSpacing(6)
        rows.addLayout(layout)

        kind_label = QLabel(VARIABLE_KINDS[variable.kind])
        kind_label.setMinimumWidth(34)
        kind_label.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 10px;")
        layout.addWidget(kind_label)
        self.name_edit = QLineEdit(variable.name)
        self.name_edit.setToolTip("Fields reference this variable as $name")
        self.name_edit.editingFinished.connect(self._rename)
        layout.addWidget(self.name_edit, 1)
        self.value_editor = self._make_value_editor()
        self.value_editor.setFixedWidth(96)
        layout.addWidget(self.value_editor)
        if variable.kind == "text_style":
            self.style_editor = inspector_property_rows(_StyleTarget(self), TEXT_STYLE_PROPERTIES, self)
            self.style_editor.hide()
            self.value_editor.toggled.connect(self.style_editor.setVisible)
            rows.addWidget(self.style_editor)
        usages = len(layer_tree.bound_fields(variable.name))
        self.setToolTip(f"${variable.name}: bound to {usages} field{'s' if usages != 1 else ''}")

        # One undo step per edit, not per scrub tick
        self._undo_timer = QTimer(self)
        self._undo_timer.setSingleShot(True)
        self._undo_timer.timeout.connect(lambda: self.commit_undo(f"Set ${self.variable.name}"))

    def _make_value_editor(self) -> QWidget:
        kind, value = self.variable.kind, self.variable.value
        if kind == "text_style":
            editor = QPushButton("Edit Style")
            editor.setCheckable(True)
            editor.setToolTip("Show the style's fields; text layers using it take them as their defaults")
        elif kind == "color":
            editor = ColorPickerBox(QColor(value))
            editor.colorChanged.connect(lambda color: self._set_value(color.to_qcolor().name(QColor.HexArgb)))
        elif kind == "bool":
            editor = QCheckBox()
            editor.setChecked(bool(value))
            editor.toggled.connect(self._set_value)
        else:
            editor = DraggableSpinBox() if kind == "int" else DraggableDoubleSpinBox()
            editor.setRange(-1e9, 1e9)
            if kind == "float":
                editor.setDecimals(3)
                editor.setSingleStep(0.05)
            editor.setValue(value)
            editor.valueChanged.connect(self._set_value)
        return editor

    def _set_value(self, value):
        if self.variable.kind == "color":  # '#AARRGGBB' from Qt -> '#RRGGBBAA'
            color = QColor(value)
            value = color.name().upper() if color.alpha() == 255 else f"{color.name().upper()}{color.alpha():02X}"
        self.layer_tree.set_variable_value(self.variable.name, value)
        self._undo_timer.start(400)

    def _rename(self):
        old_name = self.variable.name
        new_name = self.layer_tree.rename_variable(old_name, self.name_edit.text())
        self.name_edit.setText(new_name)
        if new_name != old_name:
            self.commit_undo(f"Rename ${old_name} -> ${new_name}")

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        groups = [g["name"] for g in self.layer_tree.variable_groups]
        if len(groups) > 1:
            move_menu = menu.addMenu("Move to Group")
            for group_name in groups:
                action = move_menu.addAction(group_name, lambda g=group_name: self._move_to_group(g))
                action.setCheckable(True)
                action.setChecked(group_name == self.variable.group)
        menu.addAction("Delete Variable", self._delete)
        menu.exec(event.globalPos())

    def _move_to_group(self, group_name: str):
        self.variable.group = group_name
        self.layer_tree.variables_changed.emit()
        self.commit_undo(f"Move ${self.variable.name} to {group_name}")

    def _delete(self):
        name = self.variable.name
        self.layer_tree.remove_variable(name)
        self.commit_undo(f"Delete ${name}")


class VariableGroupWidget(QFrame):
    """Shader-editor style foldable group container for project variables."""

    foldToggled = Signal(str, bool)
    renameRequested = Signal(str, str)
    deleteRequested = Signal(str)
    itemDroppedIntoGroup = Signal(str, str)  # (payload, target_group_name)
    addTextureRequested = Signal(str)
    addOutputRequested = Signal(str, object)  # group name, output class
    addVariableRequested = Signal(str, str)  # (kind, group)

    def __init__(self, group_name: str, expanded: bool = True, parent=None):
        super().__init__(parent)
        self.group_name = group_name
        self.is_expanded = bool(expanded)
        self.setAcceptDrops(True)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet("VariableGroupWidget { background: transparent; border: none; }")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 2)
        layout.setSpacing(4)

        # 1. Group Header Bar
        self.header = QFrame(self)
        self.header.setFixedHeight(26)
        self.header.setCursor(Qt.PointingHandCursor)
        self.header.setStyleSheet(f"""
            QFrame {{
                background-color: {COLOR_BG_ELEVATED};
                border: 1px solid {COLOR_BORDER};
                border-radius: 4px;
            }}
            QFrame:hover {{
                background-color: {COLOR_BG_HOVER};
                border-color: {COLOR_BORDER_LIGHT};
            }}
        """)
        hl = QHBoxLayout(self.header)
        hl.setContentsMargins(6, 0, 6, 0)
        hl.setSpacing(6)

        self.chevron_btn = QPushButton(self.header)
        self.chevron_btn.setFixedSize(16, 16)
        self.chevron_btn.setCursor(Qt.PointingHandCursor)
        self.chevron_btn.setStyleSheet("background: transparent; border: none; padding: 0px;")
        self.chevron_btn.clicked.connect(self.toggle_expanded)
        hl.addWidget(self.chevron_btn)

        self.folder_icon = QLabel(self.header)
        self.folder_icon.setFixedSize(14, 14)
        self.folder_icon.setPixmap(get_pixmap("layer_group", COLOR_HIGHLIGHT, 14))
        self.folder_icon.setStyleSheet("background: transparent; border: none;")
        hl.addWidget(self.folder_icon)

        self.title_lbl = QLabel(group_name, self.header)
        self.title_lbl.setStyleSheet(f"color: {COLOR_TEXT_PRIMARY}; font-size: 11px; font-weight: 600; background: transparent; border: none;")
        hl.addWidget(self.title_lbl, 1)

        self.count_lbl = QLabel("0", self.header)
        self.count_lbl.setStyleSheet(f"""
            background-color: {COLOR_BG_DARK};
            color: {COLOR_TEXT_SECONDARY};
            font-size: 9px;
            font-weight: 600;
            padding: 1px 6px;
            border-radius: 3px;
            border: 1px solid {COLOR_BORDER};
        """)
        hl.addWidget(self.count_lbl)

        self.header.mousePressEvent = self._on_header_mouse_press
        self.header.mouseDoubleClickEvent = self._on_header_double_click
        layout.addWidget(self.header)

        # 2. Cards Body Container
        self.body = QWidget(self)
        self.body.setStyleSheet("background: transparent;")
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(6, 2, 0, 2)
        self.body_layout.setSpacing(6)

        self.empty_lbl = QLabel("Empty group — drop or add variables here", self.body)
        self.empty_lbl.setAlignment(Qt.AlignCenter)
        self.empty_lbl.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 10px; padding: 8px; border: 1px dashed {COLOR_BORDER}; border-radius: 4px;")
        self.body_layout.addWidget(self.empty_lbl)

        layout.addWidget(self.body)
        self._update_fold_ui()

    def add_card(self, card: QWidget):
        self.empty_lbl.hide()
        self.body_layout.addWidget(card)

    def finalize_cards(self, count: int):
        self.count_lbl.setText(str(count))
        self.empty_lbl.setVisible(count == 0)

    def toggle_expanded(self):
        self.is_expanded = not self.is_expanded
        self._update_fold_ui()
        self.foldToggled.emit(self.group_name, self.is_expanded)

    def _update_fold_ui(self):
        icon_name = "chevron_down" if self.is_expanded else "chevron_right"
        self.chevron_btn.setIcon(get_icon(icon_name, COLOR_TEXT_SECONDARY, 12))
        self.body.setVisible(self.is_expanded)

    def _on_header_mouse_press(self, event):
        if event.button() == Qt.LeftButton:
            self.toggle_expanded()

    def _on_header_double_click(self, event):
        if event.button() == Qt.LeftButton and self.group_name != "Textures":
            self._prompt_rename()

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        menu.addAction("Add Texture to Group...", lambda: self.addTextureRequested.emit(self.group_name))
        menu.addAction("Add Output Texture to Group", lambda: self.addOutputRequested.emit(self.group_name, OutputTexture))
        menu.addAction("Add Output Vector to Group", lambda: self.addOutputRequested.emit(self.group_name, OutputVector))
        add_variable = menu.addMenu("Add Variable to Group")
        for kind, label in VARIABLE_KINDS.items():
            add_variable.addAction(label, lambda kind=kind: self.addVariableRequested.emit(kind, self.group_name))
        if self.group_name != "Textures":
            menu.addSeparator()
            menu.addAction("Rename Group...", self._prompt_rename)
            menu.addAction("Delete Group", lambda: self.deleteRequested.emit(self.group_name))
        menu.exec(event.globalPos())

    def _prompt_rename(self):
        new_name, ok = QInputDialog.getText(self, "Rename Variable Group", "Group Name:", text=self.group_name)
        if ok and new_name.strip():
            self.renameRequested.emit(self.group_name, new_name.strip())

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(MIME_VARIABLE_ITEM):
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat(MIME_VARIABLE_ITEM):
            event.acceptProposedAction()
            return
        super().dragMoveEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasFormat(MIME_VARIABLE_ITEM):
            payload = bytes(event.mimeData().data(MIME_VARIABLE_ITEM)).decode("utf-8")
            self.itemDroppedIntoGroup.emit(payload, self.group_name)
            event.acceptProposedAction()
            return
        super().dropEvent(event)


class VariablesPanel(QWidget):
    """Shader-editor style Variables dock tab managing Output Textures, Texture Variables, and Foldable Groups."""

    textureSelected = Signal(str)
    outputTextureSelected = Signal(object)

    def __init__(self, layer_tree: LayerTree, parent=None):
        super().__init__(parent)
        self.layer_tree = layer_tree
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setAcceptDrops(True)

        self._selected_path: str | None = None
        self._selected_output: OutputTexture | None = None
        self._output_cards: list[OutputTextureCardWidget] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        # 1. Top Toolbar: Add Variable Dropdown + Add Foldable Group + Filter Search
        top_bar = QWidget()
        tl = QHBoxLayout(top_bar)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(6)

        # Add Variable Dropdown Button (Shader Editor style)
        self.add_var_btn = QPushButton("Add Variable")
        self.add_var_btn.setIcon(get_icon("plus", COLOR_HIGHLIGHT, 13))
        self.add_var_btn.setToolTip("Add a new variable or foldable group to the project")
        self.add_var_btn.setCursor(Qt.PointingHandCursor)
        self.add_var_btn.setStyleSheet(BUTTON_STYLE)

        self.add_var_menu = QMenu(self)
        self.add_var_menu.addAction(
            get_icon("layer_image", COLOR_HIGHLIGHT, 14),
            "Texture (Import Image...)",
            lambda: self._import_texture_dialog("Textures"),
        )
        for output_class in (OutputTexture, OutputVector):
            self.add_var_menu.addAction(
                get_icon(output_class.ICON_NAME, COLOR_HIGHLIGHT, 14),
                f"{output_class.DEFAULT_NAME} (Layer Tree)",
                lambda output_class=output_class: self._add_output_texture("Textures", output_class),
            )
        for kind, label in VARIABLE_KINDS.items():
            self.add_var_menu.addAction(
                f"{label} Variable", lambda kind=kind: self._add_value_variable(kind, VARIABLE_GROUP)
            )
        self.add_var_menu.addSeparator()
        self.add_var_menu.addAction(
            get_icon("folder_plus", COLOR_TEXT_PRIMARY, 14),
            "Foldable Group",
            self._add_foldable_group,
        )
        self.add_var_btn.setMenu(self.add_var_menu)
        tl.addWidget(self.add_var_btn)

        # Dedicated Add Foldable Group Button
        self.add_group_btn = QPushButton("Group")
        self.add_group_btn.setIcon(get_icon("folder_plus", COLOR_TEXT_PRIMARY, 13))
        self.add_group_btn.setToolTip("Add a new foldable variable group")
        self.add_group_btn.setCursor(Qt.PointingHandCursor)
        self.add_group_btn.setStyleSheet(BUTTON_STYLE)
        self.add_group_btn.clicked.connect(self._add_foldable_group)
        tl.addWidget(self.add_group_btn)

        layout.addWidget(top_bar)

        # 2. Filter / Search Input Row
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Filter variables...")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._on_search_changed)
        self.search_edit.setStyleSheet(f"""
            QLineEdit {{
                background-color: {COLOR_BG_INPUT};
                border: 1px solid {COLOR_BORDER};
                border-radius: 3px;
                padding: 4px 8px;
                color: {COLOR_TEXT_PRIMARY};
                font-size: 11px;
            }}
            QLineEdit:focus {{
                border-color: {COLOR_BORDER_FOCUS};
            }}
        """)
        layout.addWidget(self.search_edit)

        # 3. Scroll Area containing Foldable Groups
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")

        self.container = QWidget()
        self.container.setStyleSheet("background: transparent;")
        self.groups_layout = QVBoxLayout(self.container)
        self.groups_layout.setContentsMargins(0, 0, 0, 0)
        self.groups_layout.setSpacing(8)
        self.groups_layout.addStretch(1)

        self.scroll.setWidget(self.container)
        layout.addWidget(self.scroll, 1)

        # Connect signals
        self.layer_tree.topology_changed.connect(self.refresh)
        self.layer_tree.variables_changed.connect(self.refresh)
        self.layer_tree.active_output_changed.connect(lambda *_: self.refresh())
        self.layer_tree.fake_user_changed.connect(lambda *_: self.refresh())
        self.layer_tree.output_preview_updated.connect(self._on_output_preview_updated)
        ImageLoader.instance().loading_finished.connect(self._on_loader_finished)

        # GPU-backed preview compositor: keeps synchronous rendering off the GUI
        # thread when the panel rebuilds its cards.
        self._preview_thread = RenderThread(self)
        self._preview_thread.render_done.connect(self._on_preview_done)
        self._preview_thread.render_failed.connect(self._on_preview_failed)
        self._preview_thread.start()
        self._preview_requests: dict[int, OutputTexture] = {}
        self._preview_requested: set[int] = set()
        self._preview_seq = 0
        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self._preview_thread.stop)

        self.refresh()

    def closeEvent(self, event):
        self._preview_thread.stop()
        self._preview_thread.wait(2000)
        super().closeEvent(event)

    def _request_preview(self, output_tex: OutputTexture):
        """Queue an async composite for an output whose thumbnail is not ready."""
        preview = output_tex.preview_image
        if preview is not None and not preview.isNull():
            return
        key = id(output_tex)
        if key in self._preview_requested or not output_tex.layers:
            return
        if output_tex.width <= 0 or output_tex.height <= 0:
            return
        spec = RenderSpec.from_layers(
            output_tex.layers,
            output_tex.width,
            output_tex.height,
            output_tex.bg_color,
            format=output_tex.get_effective_format(),
            outputs=self.layer_tree.output_textures if self.layer_tree else None,
            owner_output=output_tex.name,
        )
        self._preview_seq += 1
        self._preview_requests[self._preview_seq] = output_tex
        self._preview_requested.add(key)
        self._preview_thread.submit(spec, self._preview_seq)

    def _on_preview_done(self, image: QImage, seq: int):
        output_tex = self._preview_requests.pop(seq, None)
        if output_tex is None:
            return
        self._preview_requested.discard(id(output_tex))
        output_tex.preview_image = image
        for card in self._output_cards:
            if card.output_tex is output_tex:
                card.update_content(
                    output_tex, is_active=(output_tex is self.layer_tree.active_output)
                )

    def _on_preview_failed(self, message: str, seq: int):
        output_tex = self._preview_requests.pop(seq, None)
        if output_tex is not None:
            self._preview_requested.discard(id(output_tex))
        print(f"[SLIP] Preview render failed: {message.splitlines()[0]}")

    def get_project_textures(self) -> list[dict]:
        """Inspect LayerTree across all Output Textures and return list of unique image textures with metadata."""
        texture_map: dict[str, dict] = {}

        # 1. Collect textures from all layers across all output textures in the project
        all_layers = (
            self.layer_tree.all_project_layers()
            if hasattr(self.layer_tree, "all_project_layers")
            else self.layer_tree.all_layers()
        )
        for l in all_layers:
            file_path = getattr(l, "file_path", None)
            if not file_path:
                continue

            norm_path = os.path.abspath(file_path)
            img = getattr(l, "image", None)
            w = getattr(l, "width", 0)
            h = getattr(l, "height", 0)
            is_fake = self.layer_tree.has_fake_user(norm_path)
            group_name = self.layer_tree.get_texture_group(norm_path)

            if norm_path not in texture_map:
                size_str = ""
                if os.path.isfile(norm_path):
                    try:
                        size_str = format_file_size(os.path.getsize(norm_path))
                    except OSError:
                        pass

                texture_map[norm_path] = {
                    "path": norm_path,
                    "name": os.path.basename(norm_path),
                    "layers": [l],
                    "width": w,
                    "height": h,
                    "size_str": size_str,
                    "image": img if (img and not img.isNull()) else None,
                    "fake_user": is_fake,
                    "group": group_name,
                }
            else:
                texture_map[norm_path]["layers"].append(l)
                if img and not img.isNull():
                    texture_map[norm_path]["image"] = img
                    texture_map[norm_path]["width"] = w
                    texture_map[norm_path]["height"] = h

        # 2. Check textures with Fake User that currently have 0 layer instances
        fake_paths = getattr(self.layer_tree, "fake_user_textures", set())
        for fake_path in fake_paths:
            norm_path = os.path.abspath(fake_path)
            group_name = self.layer_tree.get_texture_group(norm_path)
            if norm_path not in texture_map and os.path.isfile(norm_path):
                size_str = ""
                try:
                    size_str = format_file_size(os.path.getsize(norm_path))
                except OSError:
                    pass

                cached_img = ImageLoader.instance().get_cached(norm_path)
                w, h = (cached_img.width(), cached_img.height()) if cached_img and not cached_img.isNull() else (0, 0)
                if w == 0:
                    from PySide6.QtGui import QImageReader
                    reader = QImageReader(norm_path)
                    s = reader.size()
                    if s.isValid():
                        w, h = s.width(), s.height()

                texture_map[norm_path] = {
                    "path": norm_path,
                    "name": os.path.basename(norm_path),
                    "layers": [],
                    "width": w,
                    "height": h,
                    "size_str": size_str,
                    "image": cached_img if (cached_img and not cached_img.isNull()) else None,
                    "fake_user": True,
                    "group": group_name,
                }
            elif norm_path in texture_map:
                texture_map[norm_path]["fake_user"] = True

        # 3. If texture image is still missing, check cache or queue load
        for norm, data in texture_map.items():
            if data["image"] is None and os.path.isfile(norm):
                cached = ImageLoader.instance().get_cached(norm)
                if cached is not None and not cached.isNull():
                    data["image"] = cached
                    if data["width"] <= 0:
                        data["width"] = cached.width()
                        data["height"] = cached.height()
                else:
                    ImageLoader.instance().load_async(norm)

        return list(texture_map.values())

    def refresh(self):
        """Rebuild foldable variable groups, output texture cards, and imported texture cards."""
        self.container.setUpdatesEnabled(False)
        try:
            self._output_cards.clear()
            # Clear existing group widgets (except trailing stretch)
            while self.groups_layout.count() > 1:
                item = self.groups_layout.takeAt(0)
                w = item.widget()
                if w is not None:
                    w.hide()
                    w.setParent(None)
                    w.deleteLater()

            self.layer_tree.ensure_variable_group("Textures")
            textures = self.get_project_textures()
            outputs = list(self.layer_tree.output_textures)
            query = self.search_edit.text().strip().lower()

            for grp_info in self.layer_tree.variable_groups:
                gname = grp_info["name"]
                expanded = grp_info.get("expanded", True)
                grp_widget = VariableGroupWidget(gname, expanded=expanded)
                grp_widget.foldToggled.connect(self._on_group_fold_toggled)
                grp_widget.renameRequested.connect(self._on_group_rename_requested)
                grp_widget.deleteRequested.connect(self._on_group_delete_requested)
                grp_widget.itemDroppedIntoGroup.connect(self._on_item_dropped_into_group)
                grp_widget.addTextureRequested.connect(self._import_texture_dialog)
                grp_widget.addOutputRequested.connect(self._add_output_texture)
                grp_widget.addVariableRequested.connect(self._add_value_variable)

                card_count = 0

                # 1. Output Textures in this group
                for out_tex in outputs:
                    out_grp = out_tex.group if any(g["name"] == out_tex.group for g in self.layer_tree.variable_groups) else "Textures"
                    if out_grp != gname:
                        continue
                    if query and (query not in out_tex.name.lower()) and (query not in "output texture"):
                        continue

                    is_active = (out_tex is self.layer_tree.active_output)
                    out_card = OutputTextureCardWidget(out_tex, is_active=is_active, layer_tree=self.layer_tree)
                    out_card.set_selected(self._selected_output is out_tex or (self._selected_output is None and self._selected_path is None and is_active))
                    out_card.selected.connect(self._on_output_card_selected)
                    out_card.openRequested.connect(self._on_output_open_requested)
                    out_card.addAsLayerRequested.connect(self._on_output_add_as_layer)
                    out_card.deleteRequested.connect(self._on_output_delete_requested)
                    out_card.duplicateRequested.connect(self._on_output_duplicate_requested)
                    out_card.renameRequested.connect(self._on_output_rename_requested)
                    out_card.moveToGroupRequested.connect(self._on_output_move_to_group)
                    out_card.exportRequested.connect(self._on_output_export_requested)
                    self._output_cards.append(out_card)
                    grp_widget.add_card(out_card)
                    # Re-resolve now that the card is parented: the path label
                    # needs the project path, unavailable during construction.
                    out_card.update_content(out_tex, is_active)
                    self._request_preview(out_tex)
                    card_count += 1

                # 2. Imported 2D Texture Variables in this group
                for tex_info in textures:
                    if tex_info.get("group", "Textures") != gname:
                        continue
                    tname = tex_info.get("name", "").lower()
                    tpath = tex_info.get("path", "").lower()
                    if query and (query not in tname) and (query not in tpath):
                        continue

                    tex_card = TextureCardWidget(tex_info, layer_tree=self.layer_tree)
                    tex_card.set_selected(self._selected_path == tex_info["path"])
                    tex_card.selected.connect(self._on_texture_card_selected)
                    tex_card.addRequested.connect(self._on_texture_add_requested)
                    tex_card.fakeUserToggled.connect(self._on_texture_fake_user_toggled)
                    tex_card.moveToGroupRequested.connect(self._on_texture_move_to_group)
                    tex_card.deleteRequested.connect(self._on_texture_delete_requested)
                    grp_widget.add_card(tex_card)
                    card_count += 1

                # 3. Value variables (Float / Int / Bool / Color) in this group
                for variable in self.layer_tree.variables:
                    variable_group = variable.group if any(g["name"] == variable.group for g in self.layer_tree.variable_groups) else "Textures"
                    if variable_group != gname or (query and query not in variable.name.lower()):
                        continue
                    grp_widget.add_card(ValueVariableRow(variable, self.layer_tree, self._commit_undo))
                    card_count += 1

                grp_widget.finalize_cards(card_count)
                self.groups_layout.insertWidget(self.groups_layout.count() - 1, grp_widget)
        finally:
            self.container.setUpdatesEnabled(True)

    # -------------------------------------------------------------------------
    # Group & Variable Actions
    # -------------------------------------------------------------------------

    def _on_search_changed(self, _text: str):
        self.refresh()

    def _add_value_variable(self, kind: str, group_name: str):
        variable = self.layer_tree.add_variable(kind, group_name)
        self._commit_undo(f"Add Variable (${variable.name})")

    def _add_foldable_group(self):
        new_name = self.layer_tree.add_variable_group("New Group")
        self._commit_undo(f"Add Variable Group ({new_name})")

    def _on_group_fold_toggled(self, group_name: str, expanded: bool):
        self.layer_tree.set_variable_group_expanded(group_name, expanded)

    def _on_group_rename_requested(self, old_name: str, new_name: str):
        updated = self.layer_tree.rename_variable_group(old_name, new_name)
        if updated != old_name:
            self._commit_undo(f"Rename Group ({old_name} -> {updated})")

    def _on_group_delete_requested(self, group_name: str):
        self.layer_tree.remove_variable_group(group_name)
        self._commit_undo(f"Delete Group ({group_name})")

    def _on_item_dropped_into_group(self, payload: str, target_group: str):
        if payload.startswith("output:"):
            out_name = payload[len("output:"):]
            out_tex = next((o for o in self.layer_tree.output_textures if o.name == out_name), None)
            if out_tex and out_tex.group != target_group:
                self._on_output_move_to_group(out_tex, target_group)
        elif payload.startswith("texture:"):
            path = payload[len("texture:"):]
            self._on_texture_move_to_group(path, target_group)

    # -------------------------------------------------------------------------
    # Output Texture Handlers
    # -------------------------------------------------------------------------

    def _add_output_texture(self, group_name: str = "Outputs", output_class: type[OutputTexture] = OutputTexture):
        out = self.layer_tree.add_output_texture(
            width=512,
            height=512,
            group=group_name or "Outputs",
            select=True,
            output_class=output_class,
        )
        self._selected_output = out
        self._selected_path = None
        self._commit_undo(f"Add {out.name}")
        self.outputTextureSelected.emit(out)

    def _on_output_card_selected(self, output_tex: OutputTexture):
        """Single click selects/inspects; it must not switch the canvas view."""
        self._selected_output = output_tex
        self._selected_path = None
        for card in self._output_cards:
            card.set_selected(card.output_tex is output_tex)
        self.outputTextureSelected.emit(output_tex)

    def _on_output_open_requested(self, output_tex: OutputTexture):
        """Double click (or the View action) opens the output in the canvas."""
        self._selected_output = output_tex
        self._selected_path = None
        if self.layer_tree.active_output is not output_tex:
            self.layer_tree.set_active_output(output_tex)
        else:
            self.refresh()
        self.outputTextureSelected.emit(output_tex)

    def _on_output_add_as_layer(self, output_tex: OutputTexture):
        """Instance an output texture as a live prefab layer in the active output."""
        from slip.layers.output_texture_layer import OutputTextureLayer

        layer = OutputTextureLayer(output_name=output_tex.name)
        main_win = self.window()
        if hasattr(main_win, "add_layer"):
            main_win.add_layer(layer)
        else:
            self.layer_tree.add_layer(layer)

    def _on_output_delete_requested(self, output_tex: OutputTexture):
        name = output_tex.name
        if self._selected_output is output_tex:
            self._selected_output = None
        self.layer_tree.remove_output_texture(output_tex)
        self._commit_undo(f"Delete {name}")

    def _on_output_duplicate_requested(self, output_tex: OutputTexture):
        cloned_layers = [l.clone() for l in output_tex.layers]
        dup = self.layer_tree.add_output_texture(
            name=f"{output_tex.name} Copy",
            width=output_tex.width,
            height=output_tex.height,
            bg_color=copy.deepcopy(output_tex.bg_color) if output_tex.bg_color else None,
            group=output_tex.group,
            select=True,
            output_class=type(output_tex),
        )
        for l in cloned_layers:
            l.changed.connect(lambda layer=l: self.layer_tree._on_node_changed(layer))
        dup.layers = cloned_layers
        self.layer_tree.topology_changed.emit()
        self._commit_undo(f"Duplicate {output_tex.name}")
        self.outputTextureSelected.emit(dup)

    def _on_output_rename_requested(self, output_tex: OutputTexture, new_name: str):
        # Routes through rename_output to re-wire Render Texture layer references
        self.layer_tree.rename_output(output_tex, new_name)
        self.layer_tree.variables_changed.emit()
        self.layer_tree.topology_changed.emit()
        self._commit_undo(f"Rename Output Texture ({output_tex.name})")
        self.outputTextureSelected.emit(output_tex)

    def _on_output_move_to_group(self, output_tex: OutputTexture, group_name: str):
        output_tex.group = group_name
        self.layer_tree.variables_changed.emit()
        self._commit_undo(f"Move {output_tex.name} to {group_name}")

    def _on_output_export_requested(self, output_tex: OutputTexture):
        if self.layer_tree.active_output is not output_tex:
            self.layer_tree.set_active_output(output_tex)
        main_win = self.window()
        if hasattr(main_win, "export_image_as"):
            main_win.export_image_as()

    # -------------------------------------------------------------------------
    # Imported Texture Variable Handlers
    # -------------------------------------------------------------------------

    def _on_texture_card_selected(self, path: str):
        self._selected_path = path
        self._selected_output = None
        self.refresh()

        matching = [
            l for l in self.layer_tree.all_layers()
            if getattr(l, "file_path", None) and os.path.abspath(l.file_path) == path
        ]
        if matching:
            self.layer_tree.set_selection(matching)
        self.textureSelected.emit(path)

    def _on_texture_add_requested(self, path: str):
        if os.path.isfile(path):
            layer = ImportLayer.from_file(path)
            if layer:
                main_win = self.window()
                if hasattr(main_win, "add_layer"):
                    main_win.add_layer(layer)
                else:
                    self.layer_tree.add_layer(layer)

    def _on_texture_fake_user_toggled(self, file_path: str, enabled: bool):
        norm = os.path.abspath(file_path)
        self.layer_tree.set_fake_user(norm, enabled)
        action = "Enable" if enabled else "Disable"
        name = os.path.basename(norm)
        self._commit_undo(f"{action} Fake User ({name})")

    def _on_texture_delete_requested(self, file_path: str):
        """Ask first, then take the texture and every layer drawing it out of the project."""
        name = os.path.basename(file_path)
        users = self.layer_tree.texture_users(file_path)
        layers_note = (f"{len(users)} {'layer uses' if len(users) == 1 else 'layers use'} it and will be deleted too.\n\n"
                       if users else "")
        answer = QMessageBox.question(
            self, "Delete Texture",
            f"Delete {name} from the project?\n\n{layers_note}"
            "The file stays on disk, and Undo brings the texture back.",
            QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel,
        )
        if answer != QMessageBox.Yes:
            return
        if self._selected_path == os.path.abspath(file_path):
            self._selected_path = None
        self.layer_tree.remove_texture(file_path)
        self._commit_undo(f"Delete Texture ({name})")

    def _on_texture_move_to_group(self, file_path: str, group_name: str):
        self.layer_tree.set_texture_group(file_path, group_name)
        name = os.path.basename(file_path)
        self._commit_undo(f"Move {name} to {group_name}")

    def _on_output_preview_updated(self, output_tex: OutputTexture):
        """Update thumbnail on matching OutputTextureCardWidget when composite finishes rendering."""
        for card in self._output_cards:
            if card.output_tex is output_tex:
                card.update_content(output_tex, is_active=(output_tex is self.layer_tree.active_output))

    def _on_loader_finished(self, file_path: str, img: QImage):
        self.refresh()

    def _import_texture_dialog(self, group_name: str = "Textures"):
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Import Texture Variables",
            "",
            "Image Files (*.png *.jpg *.jpeg *.webp *.bmp);;All Files (*.*)"
        )
        self.add_texture_variables([p for p in paths if os.path.isfile(p)], group_name or "Textures")

    def add_texture_variables(self, paths: list[str], group_name: str = "Textures"):
        """Register image files as texture variables. The project's first image also
        becomes the content of an output texture sized to it."""
        last_norm = None
        for path in paths:
            norm = os.path.abspath(path)
            if not self._place_first_image(norm) and self.layer_tree.active_output is None:
                self.layer_tree.ensure_active_output(is_canvas_established=True)
            self.layer_tree.set_texture_group(norm, group_name)
            self.layer_tree.set_fake_user(norm, True)
            ImageLoader.instance().load_async(norm)
            last_norm = norm
            self._commit_undo(f"Add Texture Variable ({os.path.basename(norm)})")
        if last_norm:
            self._selected_path = last_norm
            self._selected_output = None
            self.refresh()
            self.textureSelected.emit(last_norm)

    def _place_first_image(self, path: str) -> bool:
        """When the project has no images and no layers yet, put `path` into an output
        texture (the empty active one, or a new one) sized to the image."""
        output = self.layer_tree.active_output
        if self.layer_tree.texture_variable_groups or (output is not None and output.layers):
            return False
        layer = ImportLayer.from_file(path)
        if layer is None:
            return False
        self.layer_tree.add_layer(layer)
        self.layer_tree.set_canvas_size(layer.width, layer.height)
        return True

    def _commit_undo(self, description: str):
        main_win = self.window()
        if hasattr(main_win, "commit_undo"):
            main_win.commit_undo(description)

    # -------------------------------------------------------------------------
    # Drag and Drop Support (Accepting images dragged from OS Explorer)
    # -------------------------------------------------------------------------

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile():
                    ext = os.path.splitext(url.toLocalFile())[1].lower()
                    if ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
                        event.acceptProposedAction()
                        return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        event.acceptProposedAction()

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            self.add_texture_variables([
                url.toLocalFile() for url in event.mimeData().urls()
                if url.isLocalFile()
                and os.path.splitext(url.toLocalFile())[1].lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp")
                and os.path.isfile(url.toLocalFile())
            ])
            event.acceptProposedAction()

