"""
SLIP Inspector: Unified Inspector panel for Layers, Output Textures, and Project Images.
Delegates layer-specific controls to layers, provides canvas/export controls for Output Textures,
and provides rich metadata and import options when an image texture variable is selected.
Supports single-layer and multi-layer selection with multi-editing of common parameters.
"""

import os
import copy
import subprocess
import sys
from PySide6.QtCore import Qt, Signal, QSize, QTimer, QUrl
from PySide6.QtGui import QImage, QPixmap, QColor, QDesktopServices
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QComboBox, QCheckBox,
    QScrollArea, QFrame, QPushButton
)
from slip.layers.blend import BLEND_MODES
from slip.layers.base_layer import BaseLayer
from slip.layers.transform_layer import TransformLayer
from slip.layers.reference import layer_description
from slip.core.output_texture import OutputTexture, OutputVector
from slip.core.texture_format import CHANNELS_OPTIONS, COLOR_SPACE_OPTIONS, export_file_format
from slip.core.export_settings import settings_for_format
from slip.core.project_io import IMAGE_FORMATS_BY_EXTENSION
from slip.ui.inspector_widgets import FieldBinding, make_reset_btn, inspector_header, inspector_property_rows, inspector_row
from slip.ui.field_editors.choice_box import ChoiceBox
from slip.ui.field_editors.slider import Slider
from slip.ui.field_editors.vector_edit import Vector2Edit
from slip.ui.icons import get_pixmap, get_layer_pixmap
from slip.ui.variables_panel import render_thumbnail
from slip.ui.theme import (
    COLOR_BG_ELEVATED, COLOR_BG_INPUT, COLOR_BORDER, COLOR_HIGHLIGHT,
    COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY, COLOR_TEXT_MUTED,
    COLOR_THUMB_BG, BUTTON_STYLE, BUTTON_PRIMARY_STYLE,
    COLOR_ACCENT_HOVER, COLOR_BORDER_LIGHT, COLOR_CAUTION, COLOR_HIGHLIGHT_MUTED,
)

BIT_DEPTH_LABELS = {"8-bit": 8, "16-bit": 16, "32-bit Float": 32}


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

        # Layer description (from the layer class docstring); F1 opens the full reference.
        self.description_lbl = QLabel(self.content)
        self.description_lbl.setWordWrap(True)
        self.description_lbl.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 10px; padding: 0px 2px;")
        self.description_lbl.setToolTip("Press F1 for this layer's full reference.")
        self.description_lbl.hide()
        self.c_layout.addWidget(self.description_lbl)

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
        self.op_control.userEdited.connect(lambda: self._mark_appearance("opacity"))
        al.addWidget(inspector_row("Opacity", self.op_control, self.op_reset))
        self.op_binding = FieldBinding(self.op_control, None, "opacity", to_editor=lambda opacity: opacity * 100.0)

        self.vis_check = QCheckBox("Visible")
        self.vis_check.setFixedHeight(24)
        self.vis_reset = make_reset_btn(self._reset_vis, "Reset Visibility")
        self.vis_check.toggled.connect(self._on_visibility)
        self.vis_check.clicked.connect(lambda: self._mark_appearance("visible"))
        al.addWidget(inspector_row("Visibility", self.vis_check, self.vis_reset))
        self.vis_binding = FieldBinding(self.vis_check, None, "visible")

        self.blend_combo = ChoiceBox(BLEND_MODES)
        self.blend_combo.setFixedHeight(24)
        self.blend_reset = make_reset_btn(self._reset_blend, "Reset Blend Mode")
        self.blend_combo.currentTextChanged.connect(self._on_blend_mode)
        self.blend_combo.userEdited.connect(lambda: self._mark_appearance("blend_mode"))
        al.addWidget(inspector_row("Blend Mode", self.blend_combo, self.blend_reset))
        self.blend_binding = FieldBinding(self.blend_combo, None, "blend_mode")
        self.appearance_bindings = (self.op_binding, self.vis_binding, self.blend_binding)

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
        self.out_thumb_lbl.setStyleSheet(f"background-color: {COLOR_THUMB_BG}; border: 1px solid {COLOR_BORDER}; border-radius: 3px;")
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

        # Standard Vector2Edit: W (red) stacked over H (green) with the aspect link.
        self.out_size_edit = Vector2Edit(
            suffix=" px", single_step=1.0, has_link=True,
            min_val=1.0, max_val=65536.0, x_label="W", y_label="H"
        )
        self.out_size_edit.set_values(512.0, 512.0)
        self.out_size_edit.valueChanged.connect(self._on_out_size_changed)
        self.out_size_edit.userEdited.connect(self._on_out_size_typed)
        self.out_size_reset = make_reset_btn(self._reset_out_size, "Reset Size to follow the layers")
        ol.addWidget(inspector_row("Size", self.out_size_edit, self.out_size_reset))

        ol.addWidget(inspector_header("Background"))

        self.out_trans_check = QCheckBox("Transparent", checked=True)
        self.out_trans_check.toggled.connect(self._on_out_trans_toggled)
        ol.addWidget(inspector_row("Mode", self.out_trans_check))

        self.out_color_btn = QPushButton(" #FFFFFF ")
        self.out_color_btn.setEnabled(False)
        self.out_color_btn.clicked.connect(self._pick_out_bg_color)
        self._update_out_color_btn()
        ol.addWidget(inspector_row("Color", self.out_color_btn))

        # Pixel format: an Output Vector (SVG) has none, so the box hides for it.
        self.out_format_box = QWidget()
        format_layout = QVBoxLayout(self.out_format_box)
        format_layout.setContentsMargins(0, 0, 0, 0)
        format_layout.setSpacing(6)
        format_layout.addWidget(inspector_header("Output Format"))

        self.out_format_effective_lbl = QLabel("Effective: RGBA 8-bit sRGB")
        self.out_format_effective_lbl.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 10px;")
        format_layout.addWidget(self.out_format_effective_lbl)

        self.out_channels_combo = QComboBox()
        self.out_channels_combo.setFixedHeight(24)
        self.out_channels_combo.addItems(CHANNELS_OPTIONS)
        self.out_channels_combo.textActivated.connect(self._on_out_channels_changed)
        self.out_channels_reset = make_reset_btn(
            lambda: self._reset_format_field("channels"), "Reset Channels"
        )
        format_layout.addWidget(inspector_row("Channels", self.out_channels_combo, self.out_channels_reset))

        self.out_bitdepth_combo = QComboBox()
        self.out_bitdepth_combo.setFixedHeight(24)
        self.out_bitdepth_combo.addItems(BIT_DEPTH_LABELS)
        self.out_bitdepth_combo.textActivated.connect(self._on_out_bitdepth_changed)
        self.out_bitdepth_reset = make_reset_btn(
            lambda: self._reset_format_field("bit_depth"), "Reset Bit Depth"
        )
        format_layout.addWidget(inspector_row("Bit Depth", self.out_bitdepth_combo, self.out_bitdepth_reset))

        self.out_colorspace_combo = QComboBox()
        self.out_colorspace_combo.setFixedHeight(24)
        self.out_colorspace_combo.addItems(COLOR_SPACE_OPTIONS)
        self.out_colorspace_combo.textActivated.connect(self._on_out_colorspace_changed)
        self.out_colorspace_reset = make_reset_btn(
            lambda: self._reset_format_field("color_space"), "Reset Color Space"
        )
        format_layout.addWidget(inspector_row("Color Space", self.out_colorspace_combo, self.out_colorspace_reset))

        self.out_format_warn = QLabel()
        self.out_format_warn.setPixmap(get_pixmap("warning", COLOR_CAUTION, 14))
        self.out_format_warn.setToolTip("Manual format overridden by the layer stack")
        self.out_format_warn.setFixedSize(16, 16)
        self.out_format_warn.hide()
        format_layout.addWidget(inspector_row("Override", self.out_format_warn))
        ol.addWidget(self.out_format_box)

        ol.addWidget(inspector_header("Output Export"))

        self.out_exports_check = QCheckBox("Exports", checked=True)
        self.out_exports_check.toggled.connect(self._on_out_exports_toggled)
        ol.addWidget(inspector_row("Exports", self.out_exports_check))

        self.out_export_path_edit = QLineEdit()
        self.out_export_path_edit.setPlaceholderText("Default: <output name>.png")
        self.out_export_path_edit.setClearButtonEnabled(True)
        self.out_export_path_edit.setFixedHeight(24)
        self.out_export_path_edit.editingFinished.connect(self._on_out_export_path_edited)
        ol.addWidget(inspector_row("Export Path", self.out_export_path_edit))

        # Compression rows for the format the export path writes (rebuilt when it changes).
        self.out_compression_box = QWidget()
        self.out_compression_layout = QVBoxLayout(self.out_compression_box)
        self.out_compression_layout.setContentsMargins(0, 0, 0, 0)
        self.out_compression_rows = None
        self._shown_export_settings: tuple[str, ...] = ()
        # A scrub edits a setting many times: one undo step once it settles.
        self._export_settings_commit = QTimer(self)
        self._export_settings_commit.setSingleShot(True)
        self._export_settings_commit.setInterval(400)
        self._export_settings_commit.timeout.connect(self._commit_export_settings)
        ol.addWidget(self.out_compression_box)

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
        self.img_thumb_lbl.setStyleSheet(f"background-color: {COLOR_THUMB_BG}; border: 1px solid {COLOR_BORDER}; border-radius: 3px;")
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

    def sizeHint(self) -> QSize:
        return QSize(280, 440)

    def refresh(self):
        """Force re-sync of inspector controls from active layer or output texture."""
        if self._current_layer:
            self._updating = True
            try:
                self.op_control.setValue(self._current_layer.opacity * 100.0)
                self.vis_check.setChecked(self._current_layer.visible)
                self.blend_combo.setCurrentText(self._current_layer.blend_mode)
                self._sync_appearance_resets()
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
            for binding in self.appearance_bindings:
                binding.set_layer(None)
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
            self.description_lbl.setText(layer_description(type(self._current_layer)))
            self.description_lbl.setVisible(not is_multi and bool(self.description_lbl.text()))
            if is_multi:
                self.badge_lbl.setText(f"{len(valid_layers)} Layers")
                self.badge_lbl.setStyleSheet(f"color: {COLOR_HIGHLIGHT}; font-size: 10px; font-weight: 700; background: {COLOR_HIGHLIGHT_MUTED}; padding: 2px 6px; border-radius: 3px; border: 1px solid {COLOR_ACCENT_HOVER};")
            else:
                self.badge_lbl.setText("Layer")
                self.badge_lbl.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 10px; font-weight: 500; background: transparent; border: none; padding: 0px;")

            self._current_layer.changed.connect(self._on_layer_changed)
            for binding in self.appearance_bindings:
                binding.set_layer(self._current_layer)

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

            self.op_control.setValue(self._current_layer.opacity * 100.0)
            self.vis_check.setChecked(self._current_layer.visible)
            self.blend_combo.setCurrentText(self._current_layer.blend_mode)
            self._sync_appearance_resets()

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
            self.description_lbl.hide()
            self.custom_container.hide()
            self._clear_custom_widget()
            self.output_section_widget.show()

            self.name_edit.setText(output_tex.name)
            self.name_edit.setReadOnly(False)
            self.badge_lbl.setText("Output")
            self.badge_lbl.setStyleSheet(f"color: {COLOR_HIGHLIGHT}; font-size: 10px; font-weight: 700; background: transparent; border: none; padding: 0px;")
            self.type_icon.setPixmap(get_pixmap(output_tex.ICON_NAME, COLOR_HIGHLIGHT, 16))

            layer_count = len(output_tex.all_layers())
            eff_w, eff_h = output_tex.get_effective_dimensions()
            crop_layer = output_tex.get_visible_crop()
            self.out_dim_lbl.setText(
                f"{eff_w} × {eff_h} px (cropped)" if crop_layer is not None else f"{eff_w} × {eff_h} px"
            )
            self.out_layers_lbl.setText(f"{layer_count} {'Layer' if layer_count == 1 else 'Layers'}")

            if output_tex.preview_image and not output_tex.preview_image.isNull():
                self.out_thumb_lbl.setPixmap(
                    render_thumbnail(output_tex.preview_image, 64, fallback_icon=output_tex.ICON_NAME)
                )
            else:
                self.out_thumb_lbl.setPixmap(get_pixmap(output_tex.ICON_NAME, COLOR_TEXT_MUTED, 32))

            if crop_layer is not None:
                # A visible Crop layer overrides the canvas dimensions: pin the fields.
                self.out_size_edit.set_values(float(eff_w), float(eff_h))
                self.out_size_edit.setEnabled(False)
                self.out_size_edit.setToolTip(
                    f"Overridden by Crop layer ({crop_layer.name})"
                )
                self.out_size_reset.setVisible(False)
            else:
                self.out_size_edit.set_values(float(output_tex.width), float(output_tex.height))
                self.out_size_edit.setEnabled(True)
                self.out_size_edit.setToolTip("")
                self.out_size_reset.setVisible(output_tex.dims_manual)

            is_trans = (output_tex.bg_color is None)
            self.out_trans_check.setChecked(is_trans)
            self.out_color_btn.setEnabled(not is_trans)
            if not is_trans and output_tex.bg_color:
                self._out_custom_bg = output_tex.bg_color
                self._update_out_color_btn()

            self.out_exports_check.setChecked(output_tex.exports)
            self.out_export_path_edit.setText(output_tex.export_path or "")
            self.out_export_path_edit.setPlaceholderText(f"Default: {output_tex.name}{output_tex.EXPORT_EXTENSION}")
            self.btn_export_output.setText(f"Export {output_tex.DEFAULT_NAME}...")
            self.out_format_box.setVisible(not isinstance(output_tex, OutputVector))
            self._rebuild_compression_rows()

            # Declared output format (manual) vs effective (stack-overridden)
            fmt = output_tex.texture_format
            effective = output_tex.get_effective_format()
            overridden = effective.channels != fmt.channels
            self.out_format_warn.setVisible(overridden)
            override_note = (
                "Overridden by grayscale layer stack (R)"
                if overridden else ""
            )
            self.out_format_warn.setToolTip(override_note or "Manual format")
            self.out_format_effective_lbl.setText(
                f"Effective: {effective.describe()}"
                + (" (stack override)" if overridden else "")
            )
            self.out_channels_combo.setCurrentText(fmt.channels)
            self.out_channels_combo.setEnabled(True)
            self.out_channels_combo.setToolTip(
                f"Default: {output_tex.get_default_format().describe()}. "
                "R requires a grayscale stack (Heightmap or Saturation 0)"
            )
            self.out_bitdepth_combo.setCurrentText(
                next(label for label, depth in BIT_DEPTH_LABELS.items() if depth == fmt.bit_depth)
            )
            self.out_bitdepth_combo.setToolTip(
                f"Default: {output_tex.get_default_format().bit_depth}-bit"
            )
            self.out_colorspace_combo.setCurrentText(fmt.color_space)
            self.out_colorspace_combo.setToolTip(
                f"Default: {output_tex.get_default_format().color_space}"
            )
            self.out_channels_reset.setVisible("channels" in output_tex.format_overrides)
            self.out_bitdepth_reset.setVisible("bit_depth" in output_tex.format_overrides)
            self.out_colorspace_reset.setVisible("color_space" in output_tex.format_overrides)

            self.scroll_area.show()
        finally:
            self._updating = False
            self.setUpdatesEnabled(True)

    def _on_out_size_changed(self):
        if self._updating or not self._current_output_tex:
            return
        w = int(round(self.out_size_edit.spin_x.value()))
        h = int(round(self.out_size_edit.spin_y.value()))
        self._current_output_tex.width = w
        self._current_output_tex.height = h
        # Manual edits pin the dimensions against live canvas auto-sizing.
        self._current_output_tex.dims_manual = True
        self.out_size_reset.setVisible(True)
        self.out_dim_lbl.setText(f"{w} × {h} px")
        win = self.window()
        if hasattr(win, "layer_tree") and win.layer_tree.active_output is self._current_output_tex:
            win.layer_tree.document_resized.emit(w, h)
            win.layer_tree.variables_changed.emit()

    def _on_out_size_typed(self, _axis: int):
        """Typing a size, even the one it already has, pins the canvas against auto-sizing."""
        out = self._current_output_tex
        if self._updating or not out:
            return
        out.dims_manual = True
        self.out_size_reset.setVisible(True)
        win = self.window()
        if hasattr(win, "commit_undo"):
            win.commit_undo(f"Set Canvas Size ({out.name})")

    def _reset_out_size(self):
        """Unpin the canvas size: it follows the layers again."""
        out = self._current_output_tex
        if self._updating or not out:
            return
        out.dims_manual = False
        self.out_size_reset.setVisible(False)
        win = self.window()
        layer_tree = getattr(win, "layer_tree", None)
        if layer_tree is not None and layer_tree.active_output is out:
            layer_tree.update_live_canvas_dimensions()
            self._updating = True
            try:
                self.out_size_edit.set_values(float(out.width), float(out.height))
            finally:
                self._updating = False
        if hasattr(win, "commit_undo"):
            win.commit_undo(f"Reset Canvas Size ({out.name})")

    def _on_out_channels_changed(self, text: str):
        """Channel constraint: R requires a grayscale stack; offer to add one (Y/N)."""
        if self._updating or not self._current_output_tex:
            return
        out = self._current_output_tex
        previous = out.texture_format.channels
        if text == "R" and not out.is_grayscale_stack():
            from PySide6.QtWidgets import QMessageBox

            answer = QMessageBox.question(
                self,
                "Add Grayscale Layer?",
                "R cannot be selected, image is not grayscale. Add a grayscale layer?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                # Revert combo to the previous channels (guard against re-entry)
                self._updating = True
                try:
                    self.out_channels_combo.setCurrentText(previous)
                finally:
                    self._updating = False
                return
            win = self.window()
            layer_tree = getattr(win, "layer_tree", None)
            if layer_tree is not None and layer_tree.active_output is out and hasattr(win, "add_layer"):
                from slip.layers.saturation_layer import SaturationLayer

                grayscale = SaturationLayer(saturation=0.0)
                win.add_layer(grayscale)  # full desaturation makes the stack grayscale
            else:
                # Cannot safely add a layer to a non-active output stack: revert.
                self._updating = True
                try:
                    self.out_channels_combo.setCurrentText(previous)
                finally:
                    self._updating = False
                return
        self._apply_out_format(channels=text)

    def _on_out_bitdepth_changed(self, text: str):
        if self._updating or not self._current_output_tex:
            return
        self._apply_out_format(bit_depth=BIT_DEPTH_LABELS[text])

    def _on_out_colorspace_changed(self, text: str):
        if self._updating or not self._current_output_tex:
            return
        self._apply_out_format(color_space=text)

    def _apply_out_format(self, channels: str | None = None, bit_depth: int | None = None, color_space: str | None = None):
        """Commit format overrides (relative to the LayerTree default) and refresh."""
        out = self._current_output_tex
        if channels is not None:
            out.set_format_override("channels", channels)
        if bit_depth is not None:
            out.set_format_override("bit_depth", bit_depth)
        if color_space is not None:
            out.set_format_override("color_space", color_space)
        self._sync_format_overrides_ui(out)

    def _reset_format_field(self, field: str):
        """Clear one override so the value falls back to the LayerTree default."""
        out = self._current_output_tex
        if self._updating or not out:
            return
        out.reset_format_override(field)
        self._sync_format_overrides_ui(out)
        self._commit_output_format_change(out)

    def _sync_format_overrides_ui(self, out: OutputTexture):
        fmt = out.texture_format
        effective = out.get_effective_format()
        overridden = effective.channels != fmt.channels
        self.out_format_warn.setVisible(overridden)
        self.out_format_warn.setToolTip(
            "Overridden by grayscale layer stack (R)" if overridden else "Manual format"
        )
        self.out_format_effective_lbl.setText(
            f"Effective: {effective.describe()}"
            + (" (stack override)" if overridden else "")
        )
        default = out.get_default_format()
        self._updating = True
        try:
            self.out_channels_combo.setCurrentText(fmt.channels)
            self.out_bitdepth_combo.setCurrentText(
                next(label for label, depth in BIT_DEPTH_LABELS.items() if depth == fmt.bit_depth)
            )
            self.out_colorspace_combo.setCurrentText(fmt.color_space)
        finally:
            self._updating = False
        self.out_channels_reset.setVisible("channels" in out.format_overrides)
        self.out_bitdepth_reset.setVisible("bit_depth" in out.format_overrides)
        self.out_colorspace_reset.setVisible("color_space" in out.format_overrides)
        self.out_channels_combo.setToolTip(f"Default: {default.describe()}.")
        out.preview_image = None
        self._commit_output_format_change(out)

    def _commit_output_format_change(self, out: OutputTexture):
        win = self.window()
        layer_tree = getattr(win, "layer_tree", None)
        if layer_tree is not None:
            layer_tree.variables_changed.emit()
        if hasattr(win, "commit_undo"):
            win.commit_undo(f"Set Format ({out.name})")

    def _on_out_exports_toggled(self, enabled: bool):
        if self._updating or not self._current_output_tex:
            return
        self._current_output_tex.exports = enabled
        self._commit_output_export_change("Set Exports")

    def _on_out_export_path_edited(self):
        if self._updating or not self._current_output_tex:
            return
        out = self._current_output_tex
        raw = self.out_export_path_edit.text().strip()
        if not raw:
            out.export_path = None
            self._commit_output_export_change("Clear Export Path")
            return
        # Relative paths resolve against the project file's directory.
        if not os.path.isabs(raw):
            project_path = getattr(self.window(), "current_project_path", None)
            base_dir = os.path.dirname(project_path) if project_path else os.getcwd()
            raw = os.path.join(base_dir, raw)
        out.export_path = os.path.abspath(raw)
        self._commit_output_export_change("Set Export Path")

    def _export_settings_shown(self, out) -> tuple:
        """The export settings of the format `out` writes (PNG without an export path)."""
        if out is None or isinstance(out, OutputVector):
            return ()
        extension = os.path.splitext(out.export_path or out.EXPORT_EXTENSION)[1].lower()
        save_format, _ = export_file_format(out.get_effective_format(), IMAGE_FORMATS_BY_EXTENSION.get(extension, "PNG"))
        return settings_for_format(save_format, out.export_settings())

    def _rebuild_compression_rows(self):
        out = self._current_output_tex
        if self.out_compression_rows is not None:
            self.out_compression_rows.hide()
            self.out_compression_rows.deleteLater()
            self.out_compression_rows = None
        settings = self._export_settings_shown(out)
        self._shown_export_settings = tuple(setting.name for setting in settings)
        self.out_compression_box.setVisible(bool(settings))
        if settings:
            self.out_compression_rows = inspector_property_rows(_ExportSettingsTarget(self, out), settings)
            self.out_compression_layout.addWidget(self.out_compression_rows)

    def _commit_export_settings(self):
        out = self._current_output_tex
        if out is None:
            return
        window = self.window()
        if hasattr(window, "commit_undo"):
            window.commit_undo(f"Set Export Settings ({out.name})")
        if tuple(setting.name for setting in self._export_settings_shown(out)) != self._shown_export_settings:
            self._rebuild_compression_rows()  # e.g. WebP Lossless hides Quality

    def _commit_output_export_change(self, description: str):
        """Sync observers and record an undoable change for output export settings."""
        out = self._current_output_tex
        win = self.window()
        layer_tree = getattr(win, "layer_tree", None)
        if layer_tree is not None:
            layer_tree.export_path_changed.emit(out.export_path)
        if hasattr(win, "commit_undo"):
            win.commit_undo(f"{description} ({out.name})")
        self._rebuild_compression_rows()  # the export path picks the format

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
            f"QPushButton {{ background-color: {h}; color: {fg}; font-weight: 600; border: 1px solid {COLOR_BORDER_LIGHT}; border-radius: 3px; padding: 4px; }} "
            f"QPushButton:disabled {{ background-color: {COLOR_BG_ELEVATED}; color: {COLOR_TEXT_MUTED}; border: 1px solid {COLOR_BORDER}; }}"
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
            self.description_lbl.hide()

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
            thumb_img = img if isinstance(img, QImage) and not img.isNull() else None
            if thumb_img is None and os.path.isfile(path):
                px = QPixmap(path)
                thumb_img = px.toImage() if not px.isNull() else None
            if thumb_img is None:
                self.img_thumb_lbl.setPixmap(get_pixmap("layer_image", COLOR_TEXT_MUTED, 32))
            else:
                self.img_thumb_lbl.setPixmap(render_thumbnail(thumb_img, 64, fallback_icon="layer_image"))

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
                # Fields the user edited on the primary are edited on every selected layer.
                edited = frozenset(key for key in self._current_layer.overridden_fields if l.override_key(key) == key)
                if not edited <= l.overridden_fields:
                    l.overridden_fields = l.overridden_fields | edited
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
                # Routes through rename_output to re-wire Render Texture references
                win.layer_tree.rename_output(self._current_output_tex, text)
                win.layer_tree.variables_changed.emit()
            else:
                self._current_output_tex.name = text.strip()

    def _sync_appearance_resets(self):
        """Each appearance reset arrow shows while the active layer overrides that field."""
        layer = self._current_layer
        for key, reset in (("opacity", self.op_reset), ("visible", self.vis_reset), ("blend_mode", self.blend_reset)):
            reset.setVisible(layer is not None and layer.is_overridden(key))

    def _mark_appearance(self, key: str):
        """The user edited an appearance field: an override on every selected layer, even at its default."""
        if self._updating:
            return
        for l in self._selected_layers:
            l.mark_override(key)
        self._sync_appearance_resets()

    def _clear_appearance(self, key: str):
        for l in self._selected_layers:
            l.clear_override(key)
            self.layerModified.emit(l)
        self._sync_appearance_resets()

    def _on_op(self, val: float):
        if not self._updating and self._selected_layers:
            new_op = val / 100.0
            for l in self._selected_layers:
                l.set_opacity(new_op)
                self.layerModified.emit(l)
        self._sync_appearance_resets()

    def _reset_op(self):
        self.op_control.setValue(100.0)
        for l in self._selected_layers:
            l.set_opacity(1.0)
        self._clear_appearance("opacity")

    def _on_visibility(self, visible: bool):
        if not self._updating and self._selected_layers:
            for l in self._selected_layers:
                l.set_visible(visible)
                self.layerModified.emit(l)
        self._sync_appearance_resets()

    def _reset_vis(self):
        self.vis_check.setChecked(True)
        for l in self._selected_layers:
            l.set_visible(True)
        self._clear_appearance("visible")

    def _on_blend_mode(self, mode: str):
        if not self._updating and self._selected_layers:
            for l in self._selected_layers:
                l.blend_mode = mode
                l.changed.emit()
                self.layerModified.emit(l)
        self._sync_appearance_resets()

    def _reset_blend(self):
        self.blend_combo.setCurrentText("Normal")
        for l in self._selected_layers:
            l.blend_mode = "Normal"
            l.changed.emit()
        self._clear_appearance("blend_mode")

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
            if sys.platform == "win32":  # opens the folder with the file selected
                subprocess.Popen(f'explorer /select,"{os.path.normpath(path)}"')
            elif sys.platform == "darwin":
                subprocess.Popen(["open", "-R", path])
            else:
                QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))


class _ExportSettingsTarget:
    """Lets inspector_property_rows edit an output's export settings (one undo step per edit)."""

    class _Changed:
        def __init__(self, inspector):
            self._inspector = inspector

        def emit(self):
            self._inspector._export_settings_commit.start()

    def __init__(self, inspector, output):
        object.__setattr__(self, "_output", output)
        object.__setattr__(self, "changed", _ExportSettingsTarget._Changed(inspector))

    def __getattr__(self, name):
        return self._output.export_settings()[name]

    def __setattr__(self, name, value):
        self._output.set_export_setting(name, value)

    def is_overridden(self, name: str) -> bool:
        return name in self._output.export_overrides

    def mark_override(self, name: str):
        if name not in self._output.export_overrides:
            self._output.set_export_setting(name, getattr(self, name))
            self.changed.emit()

    def clear_override(self, name: str):
        if name in self._output.export_overrides:
            self._output.reset_export_setting(name)
            self.changed.emit()
