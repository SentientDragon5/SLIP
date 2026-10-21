"""
SLIP Inspector: Unified Inspector panel for Layers and Project Images.
Delegates layer-specific controls to layers, and provides rich metadata, import options,
and procedural generator controls when an image is selected.
"""

import os
import subprocess
from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QSlider, QComboBox, QCheckBox,
    QScrollArea, QFrame, QPushButton, QFileDialog
)
from slip.layers.base_layer import BaseLayer
from slip.layers.import_layer import ImportLayer
from slip.ui.inspector_widgets import make_reset_btn, inspector_header, inspector_row
from slip.ui.icons import get_icon, get_pixmap, get_layer_pixmap
from slip.ui.theme import (
    COLOR_BG_DARK, COLOR_BG_PANEL, COLOR_BG_ELEVATED, COLOR_BG_INPUT,
    COLOR_BORDER, COLOR_BORDER_FOCUS, COLOR_HIGHLIGHT, COLOR_SELECTION,
    COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY, COLOR_TEXT_MUTED,
    BUTTON_STYLE, BUTTON_PRIMARY_STYLE, ICON_BUTTON_STYLE
)


class Inspector(QWidget):
    """Unified Inspector panel for active Layers and selected Images."""

    layerModified = Signal(object)
    imageImportRequested = Signal(str, dict)  # (file_path, options)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self._current_layer: BaseLayer | None = None
        self._current_image_info: dict | None = None
        self._custom_widget: QWidget | None = None
        self._updating = False

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)

        # 0. Empty Placeholder
        self.placeholder = QLabel("Select a Layer or Image to Inspect", self)
        self.placeholder.setAlignment(Qt.AlignCenter)
        self.placeholder.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 11px; padding: 24px;")
        main_layout.addWidget(self.placeholder)

        # Scroll Area
        self.scroll_area = QScrollArea(self)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll_area.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.scroll_area.viewport().setStyleSheet("background: transparent; border: none;")

        self.content = QWidget()
        self.content.setStyleSheet("background: transparent;")
        self.c_layout = QVBoxLayout(self.content)
        self.c_layout.setContentsMargins(8, 8, 8, 8)
        self.c_layout.setSpacing(6)

        # -------------------------------------------------------------
        # 1. Header Pill (Icon + Name / Title)
        # -------------------------------------------------------------
        self.header_pill = QWidget()
        self.header_pill.setFixedHeight(28)
        self.header_pill.setStyleSheet(f"background-color: {COLOR_BG_ELEVATED}; border: 1px solid {COLOR_BORDER}; border-radius: 4px;")
        hl = QHBoxLayout(self.header_pill)
        hl.setContentsMargins(8, 2, 8, 2)
        hl.setSpacing(6)

        self.type_icon = QLabel()
        self.type_icon.setFixedSize(14, 14)
        self.type_icon.setScaledContents(True)
        hl.addWidget(self.type_icon)

        self.name_edit = QLineEdit()
        self.name_edit.setStyleSheet(f"background: transparent; border: none; font-weight: 600; color: {COLOR_TEXT_PRIMARY}; padding: 0px;")
        self.name_edit.textChanged.connect(self._on_name_changed)
        hl.addWidget(self.name_edit, 1)

        self.badge_lbl = QLabel()
        self.badge_lbl.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 10px; font-weight: 500;")
        hl.addWidget(self.badge_lbl)

        self.c_layout.addWidget(self.header_pill)

        # -------------------------------------------------------------
        # 2. Layer-Specific Custom Container
        # -------------------------------------------------------------
        self.custom_container = QWidget()
        self.custom_layout = QVBoxLayout(self.custom_container)
        self.custom_layout.setContentsMargins(0, 0, 0, 0)
        self.custom_layout.setSpacing(4)
        self.c_layout.addWidget(self.custom_container)

        # -------------------------------------------------------------
        # 3. Universal Layer Appearance Section
        # -------------------------------------------------------------
        self.layer_appearance_widget = QWidget()
        al = QVBoxLayout(self.layer_appearance_widget)
        al.setContentsMargins(0, 0, 0, 0)
        al.setSpacing(4)

        al.addWidget(inspector_header("Appearance"))

        op_w = QWidget()
        op_w.setFixedHeight(24)
        opl = QHBoxLayout(op_w)
        opl.setContentsMargins(0, 0, 0, 0)
        opl.setSpacing(6)
        self.op_slider = QSlider(Qt.Horizontal)
        self.op_slider.setRange(0, 100)
        self.op_lbl = QLabel("100%")
        self.op_lbl.setStyleSheet(f"color: {COLOR_HIGHLIGHT}; font-weight: 600; min-width: 35px;")
        self.op_reset = make_reset_btn(lambda: self.op_slider.setValue(100), "Reset Opacity")
        self.op_slider.valueChanged.connect(self._on_op)
        opl.addWidget(self.op_slider)
        opl.addWidget(self.op_lbl)
        al.addWidget(inspector_row("Opacity", op_w, self.op_reset))

        self.vis_check = QCheckBox("Visible")
        self.vis_check.setFixedHeight(24)
        self.vis_reset = make_reset_btn(lambda: self.vis_check.setChecked(True), "Reset Visibility")
        self.vis_check.toggled.connect(self._on_visibility)
        al.addWidget(inspector_row("Visibility", self.vis_check, self.vis_reset))

        self.blend_combo = QComboBox()
        self.blend_combo.setFixedHeight(24)
        self.blend_combo.addItems(["Normal", "Multiply", "Screen", "Overlay", "Darken", "Lighten"])
        self.blend_reset = make_reset_btn(lambda: self.blend_combo.setCurrentText("Normal"), "Reset Blend Mode")
        self.blend_combo.currentTextChanged.connect(self._on_blend_mode)
        al.addWidget(inspector_row("Blend Mode", self.blend_combo, self.blend_reset))

        self.c_layout.addWidget(self.layer_appearance_widget)

        # -------------------------------------------------------------
        # 4. Image-Specific Inspector Section
        # -------------------------------------------------------------
        self.image_section_widget = QWidget()
        il = QVBoxLayout(self.image_section_widget)
        il.setContentsMargins(0, 0, 0, 0)
        il.setSpacing(6)

        # Image preview box
        self.img_preview_box = QFrame()
        self.img_preview_box.setStyleSheet(f"background-color: {COLOR_BG_INPUT}; border: 1px solid {COLOR_BORDER}; border-radius: 4px; padding: 6px;")
        pbox_l = QHBoxLayout(self.img_preview_box)
        pbox_l.setContentsMargins(4, 4, 4, 4)
        pbox_l.setSpacing(10)

        self.img_thumb_lbl = QLabel()
        self.img_thumb_lbl.setFixedSize(64, 64)
        self.img_thumb_lbl.setScaledContents(True)
        self.img_thumb_lbl.setStyleSheet(f"background-color: #121316; border: 1px solid {COLOR_BORDER}; border-radius: 3px;")
        pbox_l.addWidget(self.img_thumb_lbl)

        meta_col = QVBoxLayout()
        meta_col.setContentsMargins(0, 0, 0, 0)
        meta_col.setSpacing(2)

        self.img_dim_lbl = QLabel("0 × 0 px")
        self.img_dim_lbl.setStyleSheet(f"color: {COLOR_TEXT_PRIMARY}; font-weight: 600; font-size: 11px;")
        meta_col.addWidget(self.img_dim_lbl)

        self.img_format_lbl = QLabel("Format: PNG")
        self.img_format_lbl.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 10px;")
        meta_col.addWidget(self.img_format_lbl)

        self.img_size_lbl = QLabel("Size: 0 KB")
        self.img_size_lbl.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 10px;")
        meta_col.addWidget(self.img_size_lbl)

        pbox_l.addLayout(meta_col, 1)
        il.addWidget(self.img_preview_box)

        # Image Source & Generator Section
        il.addWidget(inspector_header("Image Source"))

        self.source_combo = QComboBox()
        self.source_combo.setFixedHeight(24)
        self.source_combo.addItems(["File Import", "Procedural Generator (Future)"])
        il.addWidget(inspector_row("Source", self.source_combo))

        # Import & Placement Options Section
        il.addWidget(inspector_header("Layer Placement Options"))

        self.fit_combo = QComboBox()
        self.fit_combo.setFixedHeight(24)
        self.fit_combo.addItems(["Fit to Canvas", "Fill Canvas", "1:1 Original Size"])
        il.addWidget(inspector_row("Scale Mode", self.fit_combo))

        # Fake user checkbox
        self.fake_user_cb = QCheckBox("Keep in Project (Fake User)")
        self.fake_user_cb.setToolTip("Prevent image from being purged when not used in any layer")
        self.fake_user_cb.toggled.connect(self._on_fake_user_toggled)
        il.addWidget(self.fake_user_cb)

        # Add as Layer Button
        self.btn_add_layer = QPushButton("Create Image Layer")
        self.btn_add_layer.setCursor(Qt.PointingHandCursor)
        self.btn_add_layer.setStyleSheet(BUTTON_PRIMARY_STYLE)
        self.btn_add_layer.clicked.connect(self._on_create_image_layer)
        il.addWidget(self.btn_add_layer)

        # Reload & Show in folder actions
        action_row = QHBoxLayout()
        action_row.setContentsMargins(0, 0, 0, 0)
        action_row.setSpacing(6)

        self.btn_reload = QPushButton("Reload")
        self.btn_reload.setStyleSheet(BUTTON_STYLE)
        self.btn_reload.setCursor(Qt.PointingHandCursor)
        self.btn_reload.clicked.connect(self._on_reload_image)
        action_row.addWidget(self.btn_reload)

        self.btn_reveal = QPushButton("Reveal File")
        self.btn_reveal.setStyleSheet(BUTTON_STYLE)
        self.btn_reveal.setCursor(Qt.PointingHandCursor)
        self.btn_reveal.clicked.connect(self._on_reveal_file)
        action_row.addWidget(self.btn_reveal)

        il.addLayout(action_row)

        self.c_layout.addWidget(self.image_section_widget)

        self.c_layout.addStretch()
        self.scroll_area.setWidget(self.content)
        main_layout.addWidget(self.scroll_area)
        self.scroll_area.hide()
        self.setMinimumWidth(260)

    def sizeHint(self) -> QSize:
        return QSize(280, 440)

    def refresh(self):
        """Force re-sync of inspector controls from active layer."""
        if self._current_layer:
            self._current_layer.changed.emit()
            self._updating = True
            try:
                op_pct = int(self._current_layer.opacity * 100)
                self.op_slider.setValue(op_pct)
                self.op_lbl.setText(f"{op_pct}%")
                self.vis_check.setChecked(self._current_layer.visible)
                self.blend_combo.setCurrentText(self._current_layer.blend_mode)
                self.name_edit.setText(self._current_layer.name)
            finally:
                self._updating = False

    # -------------------------------------------------------------------------
    # Layer Mode
    # -------------------------------------------------------------------------
    def set_layer(self, layer: BaseLayer | None):
        """Display and edit properties of the active Layer."""
        if self._current_layer and hasattr(self._current_layer, "changed"):
            try:
                self._current_layer.changed.disconnect(self._on_layer_changed)
            except Exception:
                pass

        if not layer:
            if self._current_image_info:
                return
            self._current_layer = None
            self.scroll_area.hide()
            self.placeholder.show()
            self.placeholder.setText("Select a Layer or Image to Inspect")
            self._clear_custom_widget()
            return

        self._current_layer = layer
        self._current_image_info = None

        self._updating = True
        self.placeholder.hide()
        self.image_section_widget.hide()
        self.layer_appearance_widget.show()
        self.name_edit.setReadOnly(False)
        self.badge_lbl.setText("Layer")

        layer.changed.connect(self._on_layer_changed)

        # Header Pill
        self.name_edit.setText(layer.name)
        self.type_icon.setPixmap(get_layer_pixmap(layer, COLOR_HIGHLIGHT, 16))

        # Dynamic Layer-Specific Widget
        self._clear_custom_widget()
        custom = layer.create_inspector_widget(self.custom_container)
        if custom:
            self._custom_widget = custom
            self.custom_layout.addWidget(custom)
            self.custom_container.show()
        else:
            self.custom_container.hide()

        # Appearance
        op_pct = int(layer.opacity * 100)
        self.op_slider.setValue(op_pct)
        self.op_lbl.setText(f"{op_pct}%")
        self.op_reset.setVisible(op_pct != 100)

        self.vis_check.setChecked(layer.visible)
        self.vis_reset.setVisible(not layer.visible)

        self.blend_combo.setCurrentText(layer.blend_mode)
        self.blend_reset.setVisible(layer.blend_mode != "Normal")

        self._updating = False
        self.scroll_area.show()

    # -------------------------------------------------------------------------
    # Image Mode
    # -------------------------------------------------------------------------
    def set_image(self, info: dict | str | None):
        """Display details and import/procedural options for an image texture."""
        if isinstance(info, str):
            info = {"path": info, "name": os.path.basename(info)}

        if not info:
            if not self._current_layer:
                self.scroll_area.hide()
                self.placeholder.show()
            return

        self._current_image_info = info
        self._current_layer = None
        self._updating = True

        self.placeholder.hide()
        self.layer_appearance_widget.hide()
        self.custom_container.hide()
        self._clear_custom_widget()
        self.image_section_widget.show()

        name = info.get("name", "Unnamed Image")
        path = info.get("path", "")
        self.name_edit.setText(name)
        self.name_edit.setReadOnly(True)
        self.badge_lbl.setText("Image")
        self.type_icon.setPixmap(get_pixmap("layer_image", COLOR_HIGHLIGHT, 16))

        # Dimensions & Size
        w = info.get("width", 0)
        h = info.get("height", 0)
        ext = os.path.splitext(path)[1].upper().replace(".", "") or "IMG"
        size_str = info.get("size_str", "")

        self.img_dim_lbl.setText(f"{w} × {h} px" if (w and h) else "Dimensions: Pending")
        self.img_format_lbl.setText(f"Format: {ext} Image")
        self.img_size_lbl.setText(f"File Size: {size_str}" if size_str else path)

        # Thumbnail
        img = info.get("image", None)
        if isinstance(img, QImage) and not img.isNull():
            self.img_thumb_lbl.setPixmap(QPixmap.fromImage(img.scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation)))
        elif os.path.isfile(path):
            px = QPixmap(path)
            if not px.isNull():
                self.img_thumb_lbl.setPixmap(px.scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            else:
                self.img_thumb_lbl.setPixmap(get_pixmap("layer_image", COLOR_TEXT_MUTED, 32))
        else:
            self.img_thumb_lbl.setPixmap(get_pixmap("layer_image", COLOR_TEXT_MUTED, 32))

        # Fake user
        is_fake = bool(info.get("fake_user", False))
        self.fake_user_cb.setChecked(is_fake)

        self._updating = False
        self.scroll_area.show()

    def _clear_custom_widget(self):
        if self._custom_widget:
            self.custom_layout.removeWidget(self._custom_widget)
            self._custom_widget.deleteLater()
            self._custom_widget = None

    def _on_layer_changed(self):
        if not self._updating and self._current_layer:
            self.layerModified.emit(self._current_layer)

    def _on_name_changed(self, text: str):
        if not self._updating and self._current_layer:
            self._current_layer.name = text
            self.layerModified.emit(self._current_layer)

    def _on_op(self, val: int):
        self.op_lbl.setText(f"{val}%")
        self.op_reset.setVisible(val != 100)
        if not self._updating and self._current_layer:
            self._current_layer.set_opacity(val / 100.0)

    def _on_visibility(self, visible: bool):
        self.vis_reset.setVisible(not visible)
        if not self._updating and self._current_layer:
            self._current_layer.set_visible(visible)

    def _on_blend_mode(self, mode: str):
        self.blend_reset.setVisible(mode != "Normal")
        if not self._updating and self._current_layer:
            self._current_layer.blend_mode = mode
            self._current_layer.changed.emit()

    def _on_create_image_layer(self):
        if not self._current_image_info:
            return
        path = self._current_image_info.get("path")
        if not path or not os.path.isfile(path):
            return
        options = {
            "scale_mode": self.fit_combo.currentText(),
        }
        self.imageImportRequested.emit(path, options)

    def _on_fake_user_toggled(self, checked: bool):
        if self._updating or not self._current_image_info:
            return
        path = self._current_image_info.get("path")
        win = self.window()
        if hasattr(win, "layer_tree") and path:
            norm = os.path.abspath(path)
            win.layer_tree.set_fake_user(norm, checked)

    def _on_reload_image(self):
        if not self._current_image_info:
            return
        path = self._current_image_info.get("path")
        if path and os.path.isfile(path):
            # Refresh info and notify
            self.set_image(self._current_image_info)
            win = self.window()
            if hasattr(win, "texture_picker"):
                win.texture_picker.refresh()

    def _on_reveal_file(self):
        if not self._current_image_info:
            return
        path = self._current_image_info.get("path")
        if path and os.path.exists(path):
            if os.name == "nt":
                subprocess.Popen(f'explorer /select,"{os.path.normpath(path)}"')
            else:
                subprocess.Popen(["xdg-open", os.path.dirname(path)])


# Backwards compatibility alias
LayerInspector = Inspector
