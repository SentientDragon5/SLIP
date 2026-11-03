"""
SLIP Inspector: Unified Inspector panel for Layers, Output Textures, and Project Images.
Delegates layer-specific controls to layers, provides canvas/export controls for Output Textures,
and provides rich metadata and import options when an image texture variable is selected.
Supports single-layer and multi-layer selection with multi-editing of common parameters.
"""

import os
import copy
import subprocess
from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QImage, QPixmap, QColor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QComboBox, QCheckBox,
    QScrollArea, QFrame, QPushButton
)
from slip.layers.base_layer import BaseLayer, get_unique_layer_name
from slip.layers.transform_layer import TransformLayer
from slip.core.layer_tree import OutputTexture
from slip.ui.inspector_widgets import make_reset_btn, inspector_header, inspector_row
from slip.ui.field_editors.slider import Slider
from slip.ui.field_editors.spinbox import DraggableSpinBox
from slip.ui.icons import get_pixmap, get_layer_pixmap
from slip.ui.theme import (
    COLOR_BG_ELEVATED, COLOR_BG_INPUT,
    COLOR_BORDER, COLOR_HIGHLIGHT,
    COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY, COLOR_TEXT_MUTED,
    BUTTON_STYLE, BUTTON_PRIMARY_STYLE
)


class Inspector(QWidget):
    """Unified Inspector panel for active Layers, Output Textures, and selected Images."""

    layerModified = Signal(object)
    imageImportRequested = Signal(str, dict)  # (file_path, options)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self._current_layer: BaseLayer | None = None
        self._selected_layers: list[BaseLayer] = []
        self._current_image_info: dict | None = None
        self._current_output_tex: OutputTexture | None = None
        self._custom_widget: QWidget | None = None
        self._updating = False
        self._out_custom_bg = QColor("#FFFFFF")

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)

        # 0. Empty Placeholder
        self.placeholder = QLabel("Select a Layer or Variable to Inspect", self)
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

        self.content = QWidget(self.scroll_area)
        self.content.setStyleSheet("background: transparent;")
        self.c_layout = QVBoxLayout(self.content)
        self.c_layout.setContentsMargins(8, 8, 8, 8)
        self.c_layout.setSpacing(6)

        # -------------------------------------------------------------
        # 1. Header Pill (Icon + Name / Title)
        # -------------------------------------------------------------
        self.header_pill = QWidget(self.content)
        self.header_pill.setFixedHeight(28)
        self.header_pill.setStyleSheet(f"background-color: {COLOR_BG_ELEVATED}; border: 1px solid {COLOR_BORDER}; border-radius: 4px;")
        hl = QHBoxLayout(self.header_pill)
        hl.setContentsMargins(8, 2, 8, 2)
        hl.setSpacing(6)

        self.type_icon = QLabel(self.header_pill)
        self.type_icon.setFixedSize(14, 14)
        self.type_icon.setScaledContents(True)
        hl.addWidget(self.type_icon)

        self.name_edit = QLineEdit(self.header_pill)
        self.name_edit.setStyleSheet(f"background: transparent; border: none; font-weight: 600; color: {COLOR_TEXT_PRIMARY}; padding: 0px;")
        self.name_edit.textChanged.connect(self._on_name_changed)
        hl.addWidget(self.name_edit, 1)

        self.badge_lbl = QLabel(self.header_pill)
        self.badge_lbl.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 10px; font-weight: 500;")
        hl.addWidget(self.badge_lbl)

        self.c_layout.addWidget(self.header_pill)

        # -------------------------------------------------------------
        # 2. Layer-Specific Custom Container
        # -------------------------------------------------------------
        self.custom_container = QWidget(self.content)
        self.custom_layout = QVBoxLayout(self.custom_container)
        self.custom_layout.setContentsMargins(0, 0, 0, 0)
        self.custom_layout.setSpacing(4)
        self.c_layout.addWidget(self.custom_container)

        # -------------------------------------------------------------
        # 3. Universal Layer Appearance Section
        # -------------------------------------------------------------
        self.layer_appearance_widget = QWidget(self.content)
        al = QVBoxLayout(self.layer_appearance_widget)
        al.setContentsMargins(0, 0, 0, 0)
        al.setSpacing(4)

        al.addWidget(inspector_header("Appearance"))

        self.op_control = Slider(
            label="",
            min_val=0.0,
            max_val=100.0,
            default_val=100.0,
            step=1.0,
            decimals=0,
            suffix="%",
            corner_mode="all",
            height=24
        )
        self.op_slider = self.op_control
        self.op_spin = self.op_control
        self.op_reset = make_reset_btn(self._reset_op, "Reset Opacity")
        self.op_control.valueChanged.connect(self._on_op)
        al.addWidget(inspector_row("Opacity", self.op_control, self.op_reset))

        self.vis_check = QCheckBox("Visible")
        self.vis_check.setFixedHeight(24)
        self.vis_reset = make_reset_btn(self._reset_vis, "Reset Visibility")
        self.vis_check.toggled.connect(self._on_visibility)
        al.addWidget(inspector_row("Visibility", self.vis_check, self.vis_reset))

        self.blend_combo = QComboBox()
        self.blend_combo.setFixedHeight(24)
        self.blend_combo.addItems(["Normal", "Multiply", "Screen", "Overlay", "Darken", "Lighten"])
        self.blend_reset = make_reset_btn(self._reset_blend, "Reset Blend Mode")
        self.blend_combo.currentTextChanged.connect(self._on_blend_mode)
        al.addWidget(inspector_row("Blend Mode", self.blend_combo, self.blend_reset))

        self.c_layout.addWidget(self.layer_appearance_widget)

        # -------------------------------------------------------------
        # 4. Output Texture Inspector Section
        # -------------------------------------------------------------
        self.output_section_widget = QWidget(self.content)
        ol = QVBoxLayout(self.output_section_widget)
        ol.setContentsMargins(0, 0, 0, 0)
        ol.setSpacing(6)

        self.out_preview_box = QFrame()
        self.out_preview_box.setStyleSheet(f"background-color: {COLOR_BG_INPUT}; border: 1px solid {COLOR_BORDER}; border-radius: 4px; padding: 6px;")
        opbox_l = QHBoxLayout(self.out_preview_box)
        opbox_l.setContentsMargins(4, 4, 4, 4)
        opbox_l.setSpacing(10)

        self.out_thumb_lbl = QLabel()
        self.out_thumb_lbl.setFixedSize(64, 64)
        self.out_thumb_lbl.setScaledContents(True)
        self.out_thumb_lbl.setStyleSheet(f"background-color: #121316; border: 1px solid {COLOR_BORDER}; border-radius: 3px;")
        opbox_l.addWidget(self.out_thumb_lbl)

        out_meta_col = QVBoxLayout()
        out_meta_col.setContentsMargins(0, 0, 0, 0)
        out_meta_col.setSpacing(2)

        self.out_dim_lbl = QLabel("512 × 512 px")
        self.out_dim_lbl.setStyleSheet(f"color: {COLOR_TEXT_PRIMARY}; font-weight: 600; font-size: 11px;")
        out_meta_col.addWidget(self.out_dim_lbl)

        self.out_layers_lbl = QLabel("0 Layers")
        self.out_layers_lbl.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 10px;")
        out_meta_col.addWidget(self.out_layers_lbl)

        self.out_status_lbl = QLabel("Active Workspace")
        self.out_status_lbl.setStyleSheet(f"color: {COLOR_HIGHLIGHT}; font-size: 10px; font-weight: 600;")
        out_meta_col.addWidget(self.out_status_lbl)

        opbox_l.addLayout(out_meta_col, 1)
        ol.addWidget(self.out_preview_box)

        ol.addWidget(inspector_header("Canvas Dimensions"))

        self.out_w_spin = DraggableSpinBox()
        self.out_w_spin.setRange(1, 65536)
        self.out_w_spin.setValue(512)
        self.out_w_spin.setSuffix(" px")
        self.out_w_spin.valueChanged.connect(self._on_out_size_changed)
        ol.addWidget(inspector_row("Width", self.out_w_spin))

        self.out_h_spin = DraggableSpinBox()
        self.out_h_spin.setRange(1, 65536)
        self.out_h_spin.setValue(512)
        self.out_h_spin.setSuffix(" px")
        self.out_h_spin.valueChanged.connect(self._on_out_size_changed)
        ol.addWidget(inspector_row("Height", self.out_h_spin))

        ol.addWidget(inspector_header("Background"))

        self.out_trans_check = QCheckBox("Transparent", checked=True)
        self.out_trans_check.toggled.connect(self._on_out_trans_toggled)
        ol.addWidget(inspector_row("Mode", self.out_trans_check))

        self.out_color_btn = QPushButton(" #FFFFFF ")
        self.out_color_btn.setEnabled(False)
        self.out_color_btn.clicked.connect(self._pick_out_bg_color)
        self._update_out_color_btn()
        ol.addWidget(inspector_row("Color", self.out_color_btn))

        ol.addWidget(inspector_header("Output Export"))

        self.btn_export_output = QPushButton("Export Output Texture...")
        self.btn_export_output.setCursor(Qt.PointingHandCursor)
        self.btn_export_output.setStyleSheet(BUTTON_PRIMARY_STYLE)
        self.btn_export_output.clicked.connect(self._on_export_output_clicked)
        ol.addWidget(self.btn_export_output)

        self.c_layout.addWidget(self.output_section_widget)

        # -------------------------------------------------------------
        # 5. Image-Specific Inspector Section
        # -------------------------------------------------------------
        self.image_section_widget = QWidget(self.content)
        il = QVBoxLayout(self.image_section_widget)
        il.setContentsMargins(0, 0, 0, 0)
        il.setSpacing(6)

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

        il.addWidget(inspector_header("Image Source"))

        self.source_combo = QComboBox()
        self.source_combo.setFixedHeight(24)
        self.source_combo.addItems(["File Import", "Procedural Generator (Future)"])
        il.addWidget(inspector_row("Source", self.source_combo))

        il.addWidget(inspector_header("Layer Placement Options"))

        self.fit_combo = QComboBox()
        self.fit_combo.setFixedHeight(24)
        self.fit_combo.addItems(["Fit to Canvas", "Fill Canvas", "1:1 Original Size"])
        il.addWidget(inspector_row("Scale Mode", self.fit_combo))

        self.fake_user_cb = QCheckBox("Keep in Project (Fake User)")
        self.fake_user_cb.setToolTip("Prevent image variable from being removed when not used in any layer")
        self.fake_user_cb.toggled.connect(self._on_fake_user_toggled)
        il.addWidget(self.fake_user_cb)

        self.btn_add_layer = QPushButton("Create Image Layer")
        self.btn_add_layer.setCursor(Qt.PointingHandCursor)
        self.btn_add_layer.setStyleSheet(BUTTON_PRIMARY_STYLE)
        self.btn_add_layer.clicked.connect(self._on_create_image_layer)
        il.addWidget(self.btn_add_layer)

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
        self.custom_container.hide()
        self.layer_appearance_widget.hide()
        self.output_section_widget.hide()
        self.image_section_widget.hide()
        self.scroll_area.hide()
        self.setMinimumWidth(260)

    def sizeHint(self) -> QSize:
        return QSize(280, 440)

    def refresh(self):
        """Force re-sync of inspector controls from active layer or output texture."""
        if self._current_layer:
            self._updating = True
            try:
                op_pct = self._current_layer.opacity * 100.0
                self.op_control.setValue(op_pct)
                self.op_reset.setVisible(abs(op_pct - 100.0) > 0.01)
                self.vis_check.setChecked(self._current_layer.visible)
                self.blend_combo.setCurrentText(self._current_layer.blend_mode)
                self.name_edit.setText(self._current_layer.name)
            finally:
                self._updating = False
        elif self._current_output_tex:
            self.set_output_texture(self._current_output_tex)

    # -------------------------------------------------------------------------
    # Layer Mode & Multi-Selection Support
    # -------------------------------------------------------------------------
    def set_layer(self, layer: BaseLayer | None):
        """Display single layer (convenience wrapper for set_layers)."""
        self.set_layers([layer] if layer else [])

    def set_layers(self, layers: list[BaseLayer], primary: BaseLayer | None = None):
        """Display and multi-edit properties of one or more active layers."""
        if self._current_layer and hasattr(self._current_layer, "changed"):
            try:
                self._current_layer.changed.disconnect(self._on_layer_changed)
            except Exception:
                pass

        valid_layers = [l for l in layers if l is not None]
        if not valid_layers:
            if self._current_image_info or self._current_output_tex:
                return
            self._current_layer = None
            self._selected_layers = []
            self.scroll_area.hide()
            self.placeholder.show()
            self.placeholder.setText("Select a Layer or Variable to Inspect")
            self._clear_custom_widget()
            return

        self._selected_layers = valid_layers
        self._current_layer = primary if (primary and primary in valid_layers) else valid_layers[0]
        self._current_image_info = None
        self._current_output_tex = None

        self._updating = True
        self.setUpdatesEnabled(False)
        try:
            self.placeholder.hide()
            self.image_section_widget.hide()
            self.output_section_widget.hide()
            self.layer_appearance_widget.show()
            self.name_edit.setReadOnly(False)

            is_multi = len(valid_layers) > 1
            if is_multi:
                self.badge_lbl.setText(f"{len(valid_layers)} Layers")
                self.badge_lbl.setStyleSheet("color: #4C8BF5; font-size: 10px; font-weight: 700; background: #1B2940; padding: 2px 6px; border-radius: 3px; border: 1px solid #314C74;")
            else:
                self.badge_lbl.setText("Layer")
                self.badge_lbl.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 10px; font-weight: 500; background: transparent; border: none; padding: 0px;")

            self._current_layer.changed.connect(self._on_layer_changed)

            self.name_edit.setText(self._current_layer.name)
            self.type_icon.setPixmap(get_layer_pixmap(self._current_layer, COLOR_HIGHLIGHT, 16))

            self._clear_custom_widget()

            can_custom = True
            if is_multi:
                can_custom = (
                    all(isinstance(l, type(self._current_layer)) for l in valid_layers)
                    or all(isinstance(l, TransformLayer) for l in valid_layers)
                )

            if can_custom:
                custom = self._current_layer.create_inspector_widget(self.custom_container)
                if custom:
                    self._custom_widget = custom
                    self.custom_layout.addWidget(custom)
                    self.custom_container.show()
                else:
                    self.custom_container.hide()
            else:
                self.custom_container.hide()

            op_pct = self._current_layer.opacity * 100.0
            self.op_control.setValue(op_pct)
            self.op_reset.setVisible(abs(op_pct - 100.0) > 0.01)

            self.vis_check.setChecked(self._current_layer.visible)
            self.vis_reset.setVisible(not self._current_layer.visible)

            self.blend_combo.setCurrentText(self._current_layer.blend_mode)
            self.blend_reset.setVisible(self._current_layer.blend_mode != "Normal")

            self.scroll_area.show()
        finally:
            self._updating = False
            self.setUpdatesEnabled(True)

    # -------------------------------------------------------------------------
    # Output Texture Mode
    # -------------------------------------------------------------------------
    def set_output_texture(self, output_tex: OutputTexture | None):
        """Display canvas & export properties for a selected Output Texture."""
        if not output_tex:
            self._current_output_tex = None
            if not self._current_layer and not self._current_image_info:
                self.scroll_area.hide()
                self.placeholder.show()
            return

        if self._current_layer and hasattr(self._current_layer, "changed"):
            try:
                self._current_layer.changed.disconnect(self._on_layer_changed)
            except Exception:
                pass

        self._current_output_tex = output_tex
        self._current_layer = None
        self._selected_layers = []
        self._current_image_info = None
        self._updating = True
        self.setUpdatesEnabled(False)
        try:
            self.placeholder.hide()
            self.layer_appearance_widget.hide()
            self.image_section_widget.hide()
            self.custom_container.hide()
            self._clear_custom_widget()
            self.output_section_widget.show()

            self.name_edit.setText(output_tex.name)
            self.name_edit.setReadOnly(False)
            self.badge_lbl.setText("Output")
            self.badge_lbl.setStyleSheet(f"color: {COLOR_HIGHLIGHT}; font-size: 10px; font-weight: 700; background: transparent; border: none; padding: 0px;")
            self.type_icon.setPixmap(get_pixmap("output_texture", COLOR_HIGHLIGHT, 16))

            layer_count = len(output_tex.all_layers())
            self.out_dim_lbl.setText(f"{output_tex.width} × {output_tex.height} px")
            self.out_layers_lbl.setText(f"{layer_count} {'Layer' if layer_count == 1 else 'Layers'}")

            if output_tex.preview_image and not output_tex.preview_image.isNull():
                self.out_thumb_lbl.setPixmap(
                    QPixmap.fromImage(output_tex.preview_image.scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                )
            else:
                self.out_thumb_lbl.setPixmap(get_pixmap("output_texture", COLOR_TEXT_MUTED, 32))

            self.out_w_spin.setValue(output_tex.width)
            self.out_h_spin.setValue(output_tex.height)

            is_trans = (output_tex.bg_color is None)
            self.out_trans_check.setChecked(is_trans)
            self.out_color_btn.setEnabled(not is_trans)
            if not is_trans and output_tex.bg_color:
                self._out_custom_bg = output_tex.bg_color
                self._update_out_color_btn()

            self.scroll_area.show()
        finally:
            self._updating = False
            self.setUpdatesEnabled(True)

    def _on_out_size_changed(self):
        if self._updating or not self._current_output_tex:
            return
        w = self.out_w_spin.value()
        h = self.out_h_spin.value()
        self._current_output_tex.width = w
        self._current_output_tex.height = h
        self.out_dim_lbl.setText(f"{w} × {h} px")
        win = self.window()
        if hasattr(win, "layer_tree") and win.layer_tree.active_output is self._current_output_tex:
            win.layer_tree.document_resized.emit(w, h)
            win.layer_tree.variables_changed.emit()

    def _on_out_trans_toggled(self, is_trans: bool):
        self.out_color_btn.setEnabled(not is_trans)
        if self._updating or not self._current_output_tex:
            return
        new_bg = None if is_trans else self._out_custom_bg
        self._current_output_tex.bg_color = new_bg
        win = self.window()
        if hasattr(win, "layer_tree") and win.layer_tree.active_output is self._current_output_tex:
            win.layer_tree.document_bg_changed.emit(new_bg)
            win.layer_tree.variables_changed.emit()

    def _pick_out_bg_color(self):
        from slip.ui.field_editors import ColorPickerDialog
        dlg = ColorPickerDialog(self._out_custom_bg, self.out_color_btn.window())
        pos = self.out_color_btn.mapToGlobal(self.out_color_btn.rect().bottomLeft())
        dlg.move(pos)

        def on_changed(new_c):
            self._out_custom_bg = new_c.to_qcolor()
            self._update_out_color_btn()
            if not self._updating and self._current_output_tex:
                self._current_output_tex.bg_color = self._out_custom_bg
                win = self.window()
                if hasattr(win, "layer_tree") and win.layer_tree.active_output is self._current_output_tex:
                    win.layer_tree.document_bg_changed.emit(self._out_custom_bg)
                    win.layer_tree.variables_changed.emit()

        dlg.colorChanged.connect(on_changed)
        dlg.exec()

    def _update_out_color_btn(self):
        h = self._out_custom_bg.name().upper()
        lum = (self._out_custom_bg.red() * 299 + self._out_custom_bg.green() * 587 + self._out_custom_bg.blue() * 114) / 1000
        fg = "#000000" if lum > 128 else "#FFFFFF"
        self.out_color_btn.setText(f" {h} ")
        self.out_color_btn.setStyleSheet(
            f"QPushButton {{ background-color: {h}; color: {fg}; font-weight: 600; border: 1px solid #363A48; border-radius: 3px; padding: 4px; }} "
            f"QPushButton:disabled {{ background-color: #22242B; color: #555968; border: 1px solid #2B2E37; }}"
        )

    def _on_export_output_clicked(self):
        win = self.window()
        if hasattr(win, "export_image_as"):
            win.export_image_as()

    # -------------------------------------------------------------------------
    # Image Mode
    # -------------------------------------------------------------------------
    def set_image(self, info: dict | str | None):
        """Display details and import/procedural options for an image texture variable."""
        if isinstance(info, str):
            info = {"path": info, "name": os.path.basename(info)}

        if not info:
            if not self._current_layer and not self._current_output_tex:
                self.scroll_area.hide()
                self.placeholder.show()
            return

        self._current_image_info = info
        self._current_layer = None
        self._selected_layers = []
        self._current_output_tex = None
        self._updating = True
        self.setUpdatesEnabled(False)
        try:
            self.placeholder.hide()
            self.layer_appearance_widget.hide()
            self.output_section_widget.hide()
            self.custom_container.hide()
            self._clear_custom_widget()
            self.image_section_widget.show()

            name = info.get("name", "Unnamed Image")
            path = info.get("path", "")
            self.name_edit.setText(name)
            self.name_edit.setReadOnly(True)
            self.badge_lbl.setText("Texture")
            self.badge_lbl.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 10px; font-weight: 500; background: transparent; border: none; padding: 0px;")
            self.type_icon.setPixmap(get_pixmap("layer_image", COLOR_HIGHLIGHT, 16))

            w = info.get("width", 0)
            h = info.get("height", 0)
            ext = os.path.splitext(path)[1].upper().replace(".", "") or "IMG"
            size_str = info.get("size_str", "")

            self.img_dim_lbl.setText(f"{w} × {h} px" if (w and h) else "Dimensions: Pending")
            self.img_format_lbl.setText(f"Format: {ext} Image")
            self.img_size_lbl.setText(f"File Size: {size_str}" if size_str else path)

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

            is_fake = bool(info.get("fake_user", False))
            self.fake_user_cb.setChecked(is_fake)

            self.scroll_area.show()
        finally:
            self._updating = False
            self.setUpdatesEnabled(True)

    def _clear_custom_widget(self):
        if self._custom_widget:
            self.custom_layout.removeWidget(self._custom_widget)
            self._custom_widget.deleteLater()
            self._custom_widget = None

    def _on_layer_changed(self):
        if not self._updating and self._current_layer:
            if len(self._selected_layers) > 1:
                self._sync_common_properties_to_selection()
            self.layerModified.emit(self._current_layer)

    def _sync_common_properties_to_selection(self):
        """Propagate common parameters from primary layer across all selected layers."""
        if not self._current_layer or len(self._selected_layers) <= 1:
            return
        self._updating = True
        try:
            primary_props = self._current_layer._get_all_properties()
            for l in self._selected_layers:
                if l is self._current_layer:
                    continue
                target_props = set(l._get_all_properties())
                changed = False
                for p in primary_props:
                    if p in target_props:
                        val = getattr(self._current_layer, p, None)
                        cur_val = getattr(l, p, None)
                        if cur_val != val:
                            val_copy = copy.deepcopy(val) if (hasattr(val, "copy") or isinstance(val, (list, dict, set))) else val
                            setattr(l, p, val_copy)
                            changed = True
                if changed:
                    l.changed.emit()
                    self.layerModified.emit(l)
        finally:
            self._updating = False

    def _on_name_changed(self, text: str):
        if self._updating:
            return
        if self._current_layer:
            self._current_layer.name = text
            self.layerModified.emit(self._current_layer)
        elif self._current_output_tex and text.strip():
            win = self.window()
            if hasattr(win, "layer_tree"):
                existing = [o.name for o in win.layer_tree.output_textures if o is not self._current_output_tex]
                self._current_output_tex.name = get_unique_layer_name(text.strip(), existing)
                win.layer_tree.variables_changed.emit()
            else:
                self._current_output_tex.name = text.strip()

    def _on_op(self, val: float):
        self.op_reset.setVisible(abs(val - 100.0) > 0.01)
        if not self._updating and self._selected_layers:
            new_op = val / 100.0
            for l in self._selected_layers:
                l.set_opacity(new_op)
                self.layerModified.emit(l)

    def _reset_op(self):
        self.op_control.setValue(100.0)
        if self._selected_layers:
            for l in self._selected_layers:
                l.set_opacity(1.0)
                self.layerModified.emit(l)

    def _on_visibility(self, visible: bool):
        self.vis_reset.setVisible(not visible)
        if not self._updating and self._selected_layers:
            for l in self._selected_layers:
                l.set_visible(visible)
                self.layerModified.emit(l)

    def _reset_vis(self):
        self.vis_check.setChecked(True)
        if self._selected_layers:
            for l in self._selected_layers:
                l.set_visible(True)
                self.layerModified.emit(l)

    def _on_blend_mode(self, mode: str):
        self.blend_reset.setVisible(mode != "Normal")
        if not self._updating and self._selected_layers:
            for l in self._selected_layers:
                l.blend_mode = mode
                l.changed.emit()
                self.layerModified.emit(l)

    def _reset_blend(self):
        self.blend_combo.setCurrentText("Normal")
        if self._selected_layers:
            for l in self._selected_layers:
                l.blend_mode = "Normal"
                l.changed.emit()
                self.layerModified.emit(l)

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
            self.set_image(self._current_image_info)
            win = self.window()
            if hasattr(win, "variables_panel"):
                win.variables_panel.refresh()

    def _on_reveal_file(self):
        if not self._current_image_info:
            return
        path = self._current_image_info.get("path")
        if path and os.path.exists(path):
            if os.name == "nt":
                subprocess.Popen(f'explorer /select,"{os.path.normpath(path)}"')
            else:
                subprocess.Popen(["xdg-open", os.path.dirname(path)])
