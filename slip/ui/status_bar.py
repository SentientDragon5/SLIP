"""
SLIP Status Bar: VS Code-Style Bottom Bar.
Features:
- Context hints at the far left: what the mouse and modifier keys do here
- Blender-style Last Action indicator on the left (e.g. Undo: Add Exposure)
- Background operation loading progress bar in the center (image loads, processing)
- YAML Code Parse Status (YAML: Valid / YAML: N Errors) with click-to-navigate
- Auto Code Sync toggle box (checked: live sync / unchecked: wait until Apply)
"""

import os
from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QLabel, QPushButton, QProgressBar, QStatusBar, QCheckBox, QApplication
)
from slip.core.image_loader import ImageLoader
from slip.ui.context_hints import ContextHintBar
from slip.ui.theme import (
    STATUS_BAR_STYLE, PROGRESS_BAR_STYLE, PARSE_WARNING_BUTTON_STYLE, COLOR_BG_PANEL,
    COLOR_BG_INPUT, COLOR_BORDER, COLOR_HIGHLIGHT, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY,
    COLOR_TEXT_MUTED
)


class SlipStatusBar(QStatusBar):
    """VS Code-style bottom status bar widget."""

    autoSyncToggled = Signal(bool)
    parseStatusClicked = Signal()
    undoRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(26)
        self.setSizeGripEnabled(False)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setObjectName("SlipStatusBar")

        self.setStyleSheet(STATUS_BAR_STYLE)

        # 0. Far left: what the mouse and modifier keys do here (slip/ui/context_hints.py)
        self.hint_bar = ContextHintBar(self)
        self.addWidget(self.hint_bar)

        # 1. Left Section: Blender-style Last Action / Undo Info
        self.last_action_btn = QPushButton("Ready", self)
        self.last_action_btn.setCursor(Qt.PointingHandCursor)
        self.last_action_btn.setToolTip("Last completed operation. Click to undo (Ctrl+Z).")
        self.last_action_btn.clicked.connect(self.undoRequested.emit)
        self.last_action_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent;
                border: none;
                color: {COLOR_TEXT_SECONDARY};
                font-size: 11px;
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
                font-weight: 500;
                padding: 2px 6px;
                text-align: left;
            }}
            QPushButton:hover {{
                color: {COLOR_HIGHLIGHT};
                background-color: {COLOR_BG_PANEL};
                border-radius: 3px;
            }}
        """)
        self.addWidget(self.last_action_btn)

        # 2. Right Section: YAML Parse Status Warning (Only visible when invalid)
        self.parse_status_btn = QPushButton("YAML: Error", self)
        self.parse_status_btn.setCursor(Qt.PointingHandCursor)
        self.parse_status_btn.setToolTip("YAML parsing and validation error. Click to jump to Problems.")
        self.parse_status_btn.clicked.connect(self.parseStatusClicked.emit)
        self.parse_status_btn.setStyleSheet(PARSE_WARNING_BUTTON_STYLE)
        self.parse_status_btn.hide()
        self.addPermanentWidget(self.parse_status_btn)

        # 3. Right Section: the OpenGL renderer frames are drawn with
        self.renderer_lbl = QLabel("", self)
        self.renderer_lbl.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 11px; margin-right: 6px;")
        self.renderer_lbl.setToolTip("OpenGL renderer. (software) means Mesa llvmpipe on the CPU; see Preferences > Renderer.")
        self.renderer_lbl.hide()
        self.addPermanentWidget(self.renderer_lbl)

        # 4. Right Section: Auto Code Sync Toggle Box
        self.auto_sync_enabled = True
        self.auto_sync_check = QCheckBox("Auto Sync", self)
        self.auto_sync_check.setChecked(True)
        self.auto_sync_check.setCursor(Qt.PointingHandCursor)
        self.auto_sync_check.setToolTip("Auto Code Sync. Checked: automatically applies edits. Unchecked: wait for Apply.")
        self.auto_sync_check.setStyleSheet(f"""
            QCheckBox {{
                color: {COLOR_TEXT_PRIMARY};
                font-size: 11px;
                font-weight: 500;
                spacing: 6px;
                margin-right: 6px;
            }}
            QCheckBox:hover {{
                color: #FFFFFF;
            }}
            QCheckBox::indicator {{
                width: 13px;
                height: 13px;
                border-radius: 3px;
                border: 1px solid {COLOR_BORDER};
                background-color: {COLOR_BG_INPUT};
            }}
            QCheckBox::indicator:hover {{
                border-color: {COLOR_HIGHLIGHT};
            }}
            QCheckBox::indicator:checked {{
                background-color: {COLOR_HIGHLIGHT};
                border-color: {COLOR_HIGHLIGHT};
            }}
        """)
        self.auto_sync_check.toggled.connect(self._on_auto_sync_toggled)
        self.addPermanentWidget(self.auto_sync_check)

        # 5. Far Bottom-Right Corner: Background Operation Progress Bar & Process Label
        self.progress_container = QWidget(self)
        prog_layout = QHBoxLayout(self.progress_container)
        prog_layout.setContentsMargins(6, 0, 4, 0)
        prog_layout.setSpacing(6)
        prog_layout.setSizeConstraint(QHBoxLayout.SetFixedSize)

        self.progress_lbl = QLabel("", self.progress_container)
        self.progress_lbl.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 11px;")
        prog_layout.addWidget(self.progress_lbl)

        self.progress_bar = QProgressBar(self.progress_container)
        self.progress_bar.setFixedSize(110, 8)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setStyleSheet(PROGRESS_BAR_STYLE)
        prog_layout.addWidget(self.progress_bar)
        self.progress_container.hide()
        self.addPermanentWidget(self.progress_container)

        self._active_tasks: dict[str, tuple[int, int]] = {}
        SlipStatusBar._instance = self

        # Wire up ImageLoader background signals
        loader = ImageLoader.instance()
        loader.loading_started.connect(self._on_loading_started)
        loader.loading_finished.connect(self._on_loading_finished)
        loader.loading_failed.connect(self._on_loading_failed)
        loader.active_jobs_changed.connect(self._on_active_jobs_changed)

    # -------------------------------------------------------------------------
    # Public Slots & Update Helpers
    # -------------------------------------------------------------------------

    def set_last_action(self, action_text: str | None, can_undo: bool = True):
        """Update Blender-style last action label."""
        if action_text and can_undo:
            clean_name = action_text.replace("&", "")
            self.last_action_btn.setText(f"Undo: {clean_name}")
            self.last_action_btn.setStyleSheet(f"""
                QPushButton {{
                    background: transparent;
                    border: none;
                    color: {COLOR_TEXT_PRIMARY};
                    font-size: 11px;
                    font-weight: 600;
                    padding: 2px 6px;
                }}
                QPushButton:hover {{
                    color: {COLOR_HIGHLIGHT};
                    background-color: {COLOR_BG_PANEL};
                    border-radius: 3px;
                }}
            """)
        else:
            self.last_action_btn.setText("Ready")
            self.last_action_btn.setStyleSheet(f"""
                QPushButton {{
                    background: transparent;
                    border: none;
                    color: {COLOR_TEXT_MUTED};
                    font-size: 11px;
                    padding: 2px 6px;
                }}
            """)

    def set_parse_status(self, is_valid: bool, error_count: int = 0):
        """Update parse status indicator pill button. Hidden when YAML is valid; shown only on errors."""
        if is_valid or error_count <= 0:
            self.parse_status_btn.hide()
        else:
            err_str = "Error" if error_count == 1 else "Errors"
            self.parse_status_btn.setText(f"YAML: {error_count} {err_str}")
            self.parse_status_btn.setStyleSheet(PARSE_WARNING_BUTTON_STYLE)
            self.parse_status_btn.show()

    def set_auto_sync(self, enabled: bool):
        """Programmatically set auto sync state."""
        self.auto_sync_enabled = bool(enabled)
        self.auto_sync_check.blockSignals(True)
        self.auto_sync_check.setChecked(bool(enabled))
        self.auto_sync_check.blockSignals(False)

    def _on_auto_sync_toggled(self, checked: bool):
        """User toggled check box."""
        self.auto_sync_enabled = checked
        self.autoSyncToggled.emit(checked)

    # -------------------------------------------------------------------------
    # Generic Bottom-Right Corner Activity API
    # -------------------------------------------------------------------------

    _instance = None

    @classmethod
    def instance(cls) -> "SlipStatusBar | None":
        return cls._instance

    @classmethod
    def set_renderer(cls, name: str):
        """Name the renderer for good, e.g. "Renderer: Mesa llvmpipe (software)"."""
        if cls._instance:
            cls._instance.renderer_lbl.setText(f"Renderer: {name}")
            cls._instance.renderer_lbl.show()

    @classmethod
    def start_activity(cls, process_name: str, total_steps: int = 0):
        """Generic API: start background or long-running activity in bottom-right corner."""
        if cls._instance:
            cls._instance.set_progress_activity(process_name, step=0, total_steps=total_steps, is_active=True)

    @classmethod
    def update_activity(cls, step: int, total_steps: int = 0, process_name: str | None = None):
        """Generic API: update activity progress in bottom-right corner."""
        if cls._instance:
            cls._instance.set_progress_activity(process_name, step=step, total_steps=total_steps, is_active=True)

    @classmethod
    def finish_activity(cls, process_name: str = ""):
        """Generic API: complete activity and hide bottom-right loading bar."""
        if cls._instance:
            cls._instance.set_progress_activity(process_name, is_active=False)

    def set_progress_activity(self, process_name: str | None = None, step: int = 0, total_steps: int = 0, is_active: bool = True):
        """Update the progress bar and task label in the bottom-right corner."""
        if not is_active:
            if process_name:
                # Remove exact match or any prefix match (e.g. Loading foo... vs Loading foo)
                prefix = process_name.rstrip(".").rstrip()
                matched = [k for k in self._active_tasks if k == process_name or k.startswith(prefix)]
                if matched:
                    for k in matched:
                        self._active_tasks.pop(k, None)
                elif process_name in self._active_tasks:
                    del self._active_tasks[process_name]
                elif len(self._active_tasks) == 1:
                    self._active_tasks.clear()
            else:
                self._active_tasks.clear()

            if not self._active_tasks:
                if self.progress_bar.maximum() > 0:
                    self.progress_bar.setValue(self.progress_bar.maximum())
                QTimer.singleShot(250, lambda: self.progress_container.hide() if not self._active_tasks else None)
            else:
                last_name, (s, t) = list(self._active_tasks.items())[-1]
                self._display_task(last_name, s, t)

            app = QApplication.instance()
            if app:
                app.processEvents()
            return

        name = process_name or "Processing..."
        self._active_tasks[name] = (step, total_steps)
        self._display_task(name, step, total_steps)

    def _display_task(self, name: str, step: int, total_steps: int):
        self.progress_lbl.setText(name)
        if total_steps > 0:
            self.progress_bar.setRange(0, total_steps)
            self.progress_bar.setValue(step)
        else:
            self.progress_bar.setRange(0, 0)
        self.progress_container.show()
        app = QApplication.instance()
        if app:
            app.processEvents()

    # -------------------------------------------------------------------------
    # Background Loader Handlers
    # -------------------------------------------------------------------------

    def _on_loading_started(self, file_path: str):
        fname = os.path.basename(file_path)
        self.set_progress_activity(f"Loading {fname}...", step=0, total_steps=0, is_active=True)

    def _on_loading_finished(self, file_path: str, img):
        fname = os.path.basename(file_path)
        self.set_progress_activity(f"Loading {fname}...", is_active=False)

    def _on_loading_failed(self, file_path: str, err: str):
        fname = os.path.basename(file_path)
        self.set_progress_activity(f"Loading {fname}...", is_active=False)

    def _on_active_jobs_changed(self, active_count: int):
        if active_count <= 0 and not self._active_tasks:
            self.progress_container.hide()
