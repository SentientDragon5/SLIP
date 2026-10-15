"""
SLIP Layer Inspector: Modular Inspector delegating layer-specific controls to layers.
"""

from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QSlider, QComboBox, QCheckBox,
    QScrollArea, QFrame
)
from slip.layers.base_layer import BaseLayer
from slip.ui.inspector_widgets import make_reset_btn, inspector_header, inspector_row
from slip.ui.icons import get_pixmap
from slip.ui.theme import (
    COLOR_BG_ELEVATED, COLOR_BORDER, COLOR_HIGHLIGHT,
    COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY, COLOR_TEXT_MUTED
)


class LayerInspector(QWidget):
    """Inspector panel displaying and editing properties of the active layer."""
    layerModified = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self._current_layer: BaseLayer | None = None
        self._custom_widget: QWidget | None = None
        self._updating = False

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)

        self.placeholder = QLabel("No Layer Selected", self)
        self.placeholder.setAlignment(Qt.AlignCenter)
        self.placeholder.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 11px; padding: 24px;")
        main_layout.addWidget(self.placeholder)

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

        # 1. Header Pill (Name + Icon)
        header = QWidget()
        header.setFixedHeight(28)
        header.setStyleSheet(f"background-color: {COLOR_BG_ELEVATED}; border: 1px solid {COLOR_BORDER}; border-radius: 4px;")
        hl = QHBoxLayout(header)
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
        self.c_layout.addWidget(header)

        # 2. Dynamic Layer-Specific Section Container
        self.custom_container = QWidget()
        self.custom_layout = QVBoxLayout(self.custom_container)
        self.custom_layout.setContentsMargins(0, 0, 0, 0)
        self.custom_layout.setSpacing(4)
        self.c_layout.addWidget(self.custom_container)

        # 3. Universal Appearance Section
        self.c_layout.addWidget(inspector_header("Appearance"))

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
        self.c_layout.addWidget(inspector_row("Opacity", op_w, self.op_reset))

        self.vis_check = QCheckBox("Visible")
        self.vis_check.setFixedHeight(24)
        self.vis_reset = make_reset_btn(lambda: self.vis_check.setChecked(True), "Reset Visibility")
        self.vis_check.toggled.connect(self._on_visibility)
        self.c_layout.addWidget(inspector_row("Visibility", self.vis_check, self.vis_reset))

        self.blend_combo = QComboBox()
        self.blend_combo.setFixedHeight(24)
        self.blend_combo.addItems(["Normal", "Multiply", "Screen", "Overlay", "Darken", "Lighten"])
        self.blend_reset = make_reset_btn(lambda: self.blend_combo.setCurrentText("Normal"), "Reset Blend Mode")
        self.blend_combo.currentTextChanged.connect(self._on_blend_mode)
        self.c_layout.addWidget(inspector_row("Blend Mode", self.blend_combo, self.blend_reset))

        self.c_layout.addStretch()
        self.scroll_area.setWidget(self.content)
        main_layout.addWidget(self.scroll_area)
        self.scroll_area.hide()
        self.setMinimumWidth(260)

    def sizeHint(self) -> QSize:
        return QSize(280, 440)

    def set_layer(self, layer: BaseLayer | None):
        if self._current_layer and hasattr(self._current_layer, "changed"):
            try:
                self._current_layer.changed.disconnect(self._on_layer_changed)
            except Exception:
                pass

        self._current_layer = layer
        if not layer:
            self.scroll_area.hide()
            self.placeholder.show()
            self._clear_custom_widget()
            return

        self._updating = True
        self.placeholder.hide()

        # Connect layer changed signal
        layer.changed.connect(self._on_layer_changed)

        # Header Pill
        self.name_edit.setText(layer.name)
        icon_name = getattr(layer, "ICON_NAME", "layer_image")
        self.type_icon.setPixmap(get_pixmap(icon_name, COLOR_HIGHLIGHT, 16))

        # Dynamic Layer-Specific Inspector Widget
        self._clear_custom_widget()
        custom = layer.create_inspector_widget(self.custom_container)
        if custom:
            self._custom_widget = custom
            self.custom_layout.addWidget(custom)
            self.custom_container.show()
        else:
            self.custom_container.hide()

        # Appearance Section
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
