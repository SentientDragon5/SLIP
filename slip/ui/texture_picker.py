"""
SLIP Texture Picker: Left Tab Dock for Project Textures.
Displays an interactive preview list of all textures and images used across the project,
with resolutions, file sizes, usage badges, quick search, and drag-and-drop import.
"""

import os
from PySide6.QtCore import Qt, Signal, QSize, QPoint, QRect, QUrl, QMimeData
from PySide6.QtGui import (
    QPixmap, QImage, QPainter, QColor, QFont, QCursor,
    QDrag, QPen, QBrush
)
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QScrollArea, QFrame, QMenu, QFileDialog,
    QApplication, QSizePolicy
)
from slip.layers.import_layer import ImportLayer
from slip.core.layer_tree import LayerTree
from slip.core.image_loader import ImageLoader
from slip.ui.icons import get_icon, get_pixmap
from slip.ui.theme import (
    COLOR_BG_DARK, COLOR_BG_PANEL, COLOR_BG_ELEVATED, COLOR_BG_INPUT,
    COLOR_BG_HOVER, COLOR_BORDER, COLOR_BORDER_LIGHT, COLOR_BORDER_FOCUS,
    COLOR_HIGHLIGHT, COLOR_SELECTION, COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY, COLOR_TEXT_MUTED, BUTTON_STYLE,
    BUTTON_PRIMARY_STYLE, ICON_BUTTON_STYLE
)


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


_THUMBNAIL_CACHE: dict[tuple[int, int], QPixmap] = {}


def render_thumbnail(image: QImage | None, size: int = 54) -> QPixmap:
    """Render a crisp rounded thumbnail with subtle transparency checkerboard and cacheKey memoization."""
    if image is not None and not image.isNull():
        ckey = (image.cacheKey(), size)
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
        c1, c2 = QColor("#1D1F26"), QColor("#242630")
        for x in range(1, size - 1, chk_size):
            for y in range(1, size - 1, chk_size):
                painter.fillRect(x, y, chk_size, chk_size, c1 if ((x // chk_size) + (y // chk_size)) % 2 == 0 else c2)

        # 3. Scaled image aspect fit
        scaled = image.scaled(size - 4, size - 4, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        target_x = (size - scaled.width()) // 2
        target_y = (size - scaled.height()) // 2
        painter.drawImage(target_x, target_y, scaled)
    else:
        # Placeholder icon
        icon_pix = get_pixmap("layer_image", COLOR_TEXT_MUTED, 24)
        target_x = (size - icon_pix.width()) // 2
        target_y = (size - icon_pix.height()) // 2
        painter.drawPixmap(target_x, target_y, icon_pix)

    # 4. Subtle outer border
    painter.setClipping(False)
    painter.setBrush(Qt.NoBrush)
    painter.setPen(QColor(COLOR_BORDER))
    painter.drawRoundedRect(0, 0, size - 1, size - 1, 4, 4)
    if image is not None and not image.isNull():
        _THUMBNAIL_CACHE[(image.cacheKey(), size)] = pix

    return pix


class TextureCardWidget(QFrame):
    """Rich interactive card widget representing a project texture."""

    selected = Signal(str)
    addRequested = Signal(str)
    fakeUserToggled = Signal(str, bool)

    def __init__(self, texture_info: dict, parent=None):
        super().__init__(parent)
        self.texture_info = texture_info
        self.file_path = texture_info["path"]
        self.is_selected = False
        self._drag_start_pos = None

        self.setFixedHeight(72)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self._update_style()

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(10)

        # 1. Thumbnail Image
        self.thumb_lbl = QLabel()
        self.thumb_lbl.setFixedSize(54, 54)
        layout.addWidget(self.thumb_lbl)

        # 2. Metadata Columns
        info_col = QVBoxLayout()
        info_col.setContentsMargins(0, 0, 0, 0)
        info_col.setSpacing(2)

        # Name row
        self.name_lbl = QLabel(texture_info.get("name", "Unnamed Texture"))
        self.name_lbl.setStyleSheet(f"color: {COLOR_TEXT_PRIMARY}; font-size: 11px; font-weight: 600;")
        info_col.addWidget(self.name_lbl)

        # Dimensions & Size row
        dim_str = f"{texture_info.get('width', 0)} × {texture_info.get('height', 0)}"
        size_str = texture_info.get("size_str", "")
        meta_text = f"{dim_str}  •  {size_str}" if size_str else dim_str
        self.meta_lbl = QLabel(meta_text)
        self.meta_lbl.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 10px;")
        info_col.addWidget(self.meta_lbl)

        # Instance Usage Badge & Blender-style Fake User Shield Toggle
        badge_layout = QHBoxLayout()
        badge_layout.setContentsMargins(0, 0, 0, 0)
        badge_layout.setSpacing(6)

        self.usage_lbl = QLabel()
        badge_layout.addWidget(self.usage_lbl)

        # Shield button for Blender Fake User
        self.shield_btn = QPushButton()
        self.shield_btn.setFixedSize(22, 20)
        self.shield_btn.setCursor(Qt.PointingHandCursor)
        self.shield_btn.clicked.connect(self._on_shield_clicked)
        badge_layout.addWidget(self.shield_btn)

        badge_layout.addStretch(1)
        info_col.addLayout(badge_layout)
        layout.addLayout(info_col, 1)

        self.update_content(texture_info)

    @property
    def has_fake_user(self) -> bool:
        return bool(self.texture_info.get("fake_user", False))

    def _update_shield_ui(self):
        is_fake = self.has_fake_user
        if is_fake:
            self.shield_btn.setIcon(get_icon("shield_filled", COLOR_HIGHLIGHT, 13))
            self.shield_btn.setToolTip("Fake User: Keep texture in project even with 0 instances (Enabled)")
            self.shield_btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: {COLOR_SELECTION};
                    border: 1px solid {COLOR_HIGHLIGHT};
                    border-radius: 3px;
                    padding: 0px;
                }}
                QPushButton:hover {{
                    background-color: #2F4A70;
                }}
            """)
        else:
            self.shield_btn.setIcon(get_icon("shield", COLOR_TEXT_MUTED, 13))
            self.shield_btn.setToolTip("Fake User: Click to keep texture in project even with 0 instances (Disabled)")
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

        # Render thumbnail
        img = info.get("image")
        self.thumb_lbl.setPixmap(render_thumbnail(img, 54))

    def set_selected(self, selected: bool):
        if self.is_selected != selected:
            self.is_selected = selected
            self._update_style()

    def _update_style(self):
        if self.is_selected:
            self.setStyleSheet(f"""
                QFrame {{
                    background-color: {COLOR_SELECTION};
                    border: 1px solid {COLOR_HIGHLIGHT};
                    border-radius: 4px;
                }}
            """)
        else:
            self.setStyleSheet(f"""
                QFrame {{
                    background-color: {COLOR_BG_PANEL};
                    border: 1px solid {COLOR_BORDER};
                    border-radius: 4px;
                }}
                QFrame:hover {{
                    background-color: {COLOR_BG_HOVER};
                    border-color: {COLOR_BORDER_LIGHT};
                }}
            """)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_start_pos = event.pos()
            self.selected.emit(self.file_path)
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.addRequested.emit(self.file_path)
        super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self, event):
        if not (event.buttons() & Qt.LeftButton) or not self._drag_start_pos:
            return
        if (event.pos() - self._drag_start_pos).manhattanLength() < QApplication.startDragDistance():
            return

        drag = QDrag(self)
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(self.file_path)])
        mime.setText(self.file_path)
        drag.setMimeData(mime)
        drag.setPixmap(self.thumb_lbl.pixmap())
        drag.exec(Qt.CopyAction)

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        act_add = menu.addAction("Add as New Layer", lambda: self.addRequested.emit(self.file_path))
        act_fake = menu.addAction("Fake User (Save Unused)", self._on_shield_clicked)
        act_fake.setCheckable(True)
        act_fake.setChecked(self.has_fake_user)
        menu.addSeparator()
        act_explorer = menu.addAction("Reveal in File Explorer", self._reveal_in_explorer)
        act_copy = menu.addAction("Copy File Path", lambda: QApplication.clipboard().setText(self.file_path))
        act_reload = menu.addAction("Reload Texture", self._reload_texture)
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


class TexturePicker(QWidget):
    """Project Texture Picker dock tab."""

    textureSelected = Signal(str)

    def __init__(self, layer_tree: LayerTree, parent=None):
        super().__init__(parent)
        self.layer_tree = layer_tree
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setAcceptDrops(True)

        self._cards: dict[str, TextureCardWidget] = {}
        self._selected_path: str | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        # 1. Top Header Bar: Search Filter & Import Button
        header = QWidget()
        hl = QHBoxLayout(header)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(6)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Filter textures...")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._filter_textures)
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
        hl.addWidget(self.search_edit, 1)

        self.import_btn = QPushButton("+ Import")
        self.import_btn.setToolTip("Import an image texture into the project")
        self.import_btn.setCursor(Qt.PointingHandCursor)
        self.import_btn.setStyleSheet(BUTTON_STYLE)
        self.import_btn.clicked.connect(self._import_texture_dialog)
        hl.addWidget(self.import_btn)

        layout.addWidget(header)

        # 2. Scroll Area containing Cards
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")

        self.container = QWidget()
        self.container.setStyleSheet("background: transparent;")
        self.card_layout = QVBoxLayout(self.container)
        self.card_layout.setContentsMargins(0, 0, 0, 0)
        self.card_layout.setSpacing(6)
        self.card_layout.addStretch(1)

        self.scroll.setWidget(self.container)
        layout.addWidget(self.scroll, 1)

        # 3. Empty State Display
        self.empty_widget = QWidget()
        el = QVBoxLayout(self.empty_widget)
        el.setContentsMargins(12, 40, 12, 40)
        el.setSpacing(8)
        el.setAlignment(Qt.AlignCenter)

        empty_icon = QLabel()
        empty_icon.setPixmap(get_pixmap("layer_image", COLOR_TEXT_MUTED, 32))
        empty_icon.setAlignment(Qt.AlignCenter)
        el.addWidget(empty_icon)

        empty_title = QLabel("No Textures in Project")
        empty_title.setAlignment(Qt.AlignCenter)
        empty_title.setStyleSheet(f"color: {COLOR_TEXT_PRIMARY}; font-size: 12px; font-weight: 600;")
        el.addWidget(empty_title)

        empty_subtitle = QLabel("Import an image or drop files here\nto use as textures.")
        empty_subtitle.setAlignment(Qt.AlignCenter)
        empty_subtitle.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 11px;")
        el.addWidget(empty_subtitle)

        empty_btn = QPushButton("Import Image...")
        empty_btn.setCursor(Qt.PointingHandCursor)
        empty_btn.setStyleSheet(BUTTON_STYLE)
        empty_btn.clicked.connect(self._import_texture_dialog)
        el.addWidget(empty_btn, 0, Qt.AlignCenter)

        layout.addWidget(self.empty_widget, 1)

        # Connections: only refresh on topology changes or fake user toggle, not every slider property tweak
        self.layer_tree.topology_changed.connect(self.refresh)
        self.layer_tree.fake_user_changed.connect(lambda *_: self.refresh())
        ImageLoader.instance().loading_finished.connect(self._on_loader_finished)

        self.refresh()

    def get_project_textures(self) -> list[dict]:
        """Inspect LayerTree and return list of unique image textures with metadata."""
        texture_map: dict[str, dict] = {}

        # 1. Collect textures from active layers in the document
        for l in self.layer_tree.all_layers():
            file_path = getattr(l, "file_path", None)
            if not file_path:
                continue

            norm_path = os.path.abspath(file_path)
            img = getattr(l, "image", None)
            w = getattr(l, "width", 0)
            h = getattr(l, "height", 0)
            is_fake = getattr(self.layer_tree, "has_fake_user", lambda p: False)(norm_path)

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
        """Re-scan project textures and rebuild card widgets."""
        textures = self.get_project_textures()
        has_textures = len(textures) > 0

        self.empty_widget.setVisible(not has_textures)
        self.scroll.setVisible(has_textures)

        if not has_textures:
            # Clear existing cards
            for card in self._cards.values():
                card.setParent(None)
                card.deleteLater()
            self._cards.clear()
            return

        current_paths = {t["path"] for t in textures}

        # Remove cards no longer in project
        for p in list(self._cards.keys()):
            if p not in current_paths:
                card = self._cards.pop(p)
                card.setParent(None)
                card.deleteLater()

        # Update or add cards
        for info in textures:
            path = info["path"]
            if path in self._cards:
                self._cards[path].update_content(info)
            else:
                card = TextureCardWidget(info, self.container)
                card.selected.connect(self._on_card_selected)
                card.addRequested.connect(self._on_card_add_requested)
                card.fakeUserToggled.connect(self._on_card_fake_user_toggled)
                self._cards[path] = card
                # Insert before stretch
                self.card_layout.insertWidget(self.card_layout.count() - 1, card)

        self._filter_textures(self.search_edit.text())

    def _on_card_fake_user_toggled(self, file_path: str, enabled: bool):
        """User toggled Blender-style Fake User shield for texture."""
        norm = os.path.abspath(file_path)
        self.layer_tree.set_fake_user(norm, enabled)
        main_win = self.window()
        if hasattr(main_win, "commit_undo"):
            action = "Enable" if enabled else "Disable"
            name = os.path.basename(norm)
            main_win.commit_undo(f"{action} Fake User ({name})")
        self.refresh()

    def _filter_textures(self, query: str):
        """Filter cards based on search query."""
        q = query.strip().lower()
        for path, card in self._cards.items():
            name = card.texture_info.get("name", "").lower()
            match = (not q) or (q in name) or (q in path.lower())
            card.setVisible(match)

    def _on_card_selected(self, path: str):
        """User clicked a texture card -> select in outliner and highlight card."""
        self._selected_path = path
        for p, card in self._cards.items():
            card.set_selected(p == path)

        # Select corresponding layers in layer_tree
        matching = [l for l in self.layer_tree.all_layers() if getattr(l, "file_path", None) and os.path.abspath(l.file_path) == path]
        if matching:
            self.layer_tree.set_selection(matching)
        self.textureSelected.emit(path)

    def _on_card_add_requested(self, path: str):
        """User double clicked or requested adding texture as a new layer."""
        if os.path.isfile(path):
            layer = ImportLayer.from_file(path)
            if layer:
                self.layer_tree.add_layer(layer)

    def _on_loader_finished(self, file_path: str, img: QImage):
        """Background image loader finished decoding an image -> refresh card preview."""
        norm = os.path.abspath(file_path)
        if norm in self._cards:
            self.refresh()

    def _import_texture_dialog(self):
        """Open file dialog to import an image into project."""
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Import Textures",
            "",
            "Image Files (*.png *.jpg *.jpeg);;All Files (*.*)"
        )
        for p in paths:
            if os.path.isfile(p):
                self.layer_tree.set_fake_user(p, True)
                layer = ImportLayer.from_file(p)
                if layer:
                    self.layer_tree.add_layer(layer)

    # -------------------------------------------------------------------------
    # Drag and Drop Support (Accepting images dragged from OS Explorer)
    # -------------------------------------------------------------------------

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile():
                    ext = os.path.splitext(url.toLocalFile())[1].lower()
                    if ext in (".png", ".jpg", ".jpeg"):
                        event.acceptProposedAction()
                        return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        event.acceptProposedAction()

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile():
                    path = url.toLocalFile()
                    ext = os.path.splitext(path)[1].lower()
                    if ext in (".png", ".jpg", ".jpeg") and os.path.isfile(path):
                        self.layer_tree.set_fake_user(path, True)
                        layer = ImportLayer.from_file(path)
                        if layer:
                            self.layer_tree.add_layer(layer)
            event.acceptProposedAction()
