import os
import sys
from PySide6.QtCore import Qt, QRectF, QPointF, QTimer
from PySide6.QtGui import QColor, QCursor, QPixmap, QImage, QBrush, QPainter, QPen
from PySide6.QtWidgets import (
    QGraphicsView, QGraphicsScene, QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton
)
from slip.core.layer_tree import LayerTree
from slip.core.gpu_engine import NODE_CACHE_BUDGET_BYTES
from slip.core.render_thread import RenderThread
from slip.core.render_spec import RenderSpec
from slip.ui.snapping import SnappingEngine, SnapIndicatorItem
from slip.ui.gizmo import TransformGizmoItem
from slip.ui.transform_tools import CANVAS_TOOLS, SelectionOutlineItem
from slip.ui.context_hints import show_hints
from slip.ui.canvas_tools import CanvasToolController
from slip.ui.crop_overlay import CropOverlayItem
from slip.ui.horizon_overlay import HorizonOverlayItem
from slip.ui.comparison import ComparisonState, ComparisonItem, comparison_layers
from slip.ui.theme import (
    COLOR_HIGHLIGHT, COLOR_HIGHLIGHT_HOVER, COLOR_BG_DARK, COLOR_BG_PANEL, COLOR_BORDER, COLOR_BORDER_LIGHT,
    COLOR_TEXT_MUTED, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY,
)
from slip.ui.status_bar import SlipStatusBar
from slip.ui.ruler import CanvasRuler, RULER_THICKNESS


# The welcome screen's example projects (examples/<folder>); slip.spec copies them beside the exe.
EXAMPLE_PROJECTS = (("Cliff Example", "cliff"), ("Icon Example", "icon"))


def examples_dir() -> str:
    """examples/ beside the app (slip.exe, slip, or SLIP.app on macOS), or in the repository
    when running from source."""
    if getattr(sys, "frozen", False):
        app_dir = os.path.dirname(sys.executable)
        if sys.platform == "darwin":  # sys.executable is SLIP.app/Contents/MacOS/slip
            app_dir = os.path.dirname(os.path.dirname(os.path.dirname(app_dir)))
        return os.path.join(app_dir, "examples")
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "examples"))



_CHECKER_BRUSHES: dict[int, QBrush] = {}


def checker_brush(tile_size: int) -> QBrush:
    """Aseprite-style checkerboard brush, cached per tile size."""
    if tile_size not in _CHECKER_BRUSHES:
        tile = QPixmap(tile_size * 2, tile_size * 2)
        painter = QPainter(tile)
        light, dark = QColor("#2A2D36"), QColor("#1E2028")
        painter.fillRect(0, 0, tile_size, tile_size, light)
        painter.fillRect(tile_size, tile_size, tile_size, tile_size, light)
        painter.fillRect(tile_size, 0, tile_size, tile_size, dark)
        painter.fillRect(0, tile_size, tile_size, tile_size, dark)
        painter.end()
        _CHECKER_BRUSHES[tile_size] = QBrush(tile)
    return _CHECKER_BRUSHES[tile_size]


def background_brush(width: int, height: int, bg_color: QColor | None) -> QBrush:
    """The canvas background: a solid color, or a checkerboard scaled to the canvas."""
    if bg_color is not None:
        return QBrush(bg_color)
    min_dim = min(width, height) if (width > 0 and height > 0) else 32
    return checker_brush(4 if min_dim <= 32 else (8 if min_dim <= 256 else 16))


class CanvasEmptyOverlay(QWidget):
    """VS Code-style welcome menu shown when there is no currently selected output texture."""

    def __init__(self, parent_canvas: "CanvasView"):
        super().__init__(parent_canvas.viewport())
        self.canvas = parent_canvas
        self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        self.setStyleSheet("background: transparent;")

        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        layout.setSpacing(12)

        title = QLabel("SLIP")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet(f"font-size: 32px; font-weight: 700; color: {COLOR_TEXT_PRIMARY}; letter-spacing: 2px;")
        layout.addWidget(title)

        subtitle = QLabel("Scriptable Layered Image Processor")
        subtitle.setAlignment(Qt.AlignCenter)
        subtitle.setStyleSheet(f"font-size: 13px; color: {COLOR_TEXT_SECONDARY}; margin-bottom: 12px;")
        layout.addWidget(subtitle)

        actions_box = QWidget()
        actions_box.setMinimumWidth(540)
        actions_box.setStyleSheet(
            f"background-color: {COLOR_BG_PANEL}; border: 1px solid {COLOR_BORDER}; border-radius: 8px;"
        )
        box_layout = QVBoxLayout(actions_box)
        box_layout.setContentsMargins(22, 20, 22, 20)
        box_layout.setSpacing(10)

        btn_style = (
            f"QPushButton {{ background: transparent; color: {COLOR_HIGHLIGHT}; text-align: left; font-size: 13px; border: none; font-weight: 500; padding: 2px 0px; }} "
            f"QPushButton:hover {{ color: {COLOR_HIGHLIGHT_HOVER}; text-decoration: underline; }}"
        )

        btn_new = QPushButton("Start a New Project  [Ctrl+N]")
        btn_new.setCursor(Qt.PointingHandCursor)
        btn_new.setStyleSheet(btn_style)
        btn_new.clicked.connect(self._on_new_project)
        box_layout.addWidget(btn_new)

        btn_open = QPushButton("Open a Project or Image  [Ctrl+O]")
        btn_open.setCursor(Qt.PointingHandCursor)
        btn_open.setStyleSheet(btn_style)
        btn_open.clicked.connect(self._on_open_project)
        box_layout.addWidget(btn_open)

        # Recent Projects Container (VS Code Style)
        self.recent_box = QWidget()
        self.recent_box.setStyleSheet("background: transparent; border: none; margin-top: 4px; margin-bottom: 4px;")
        self.recent_layout = QVBoxLayout(self.recent_box)
        self.recent_layout.setContentsMargins(0, 0, 0, 0)
        self.recent_layout.setSpacing(4)
        box_layout.addWidget(self.recent_box)

        examples_row = QHBoxLayout()
        examples_row.setSpacing(14)
        examples_label = QLabel("or open an example:")
        examples_label.setStyleSheet(f"font-size: 13px; color: {COLOR_TEXT_SECONDARY}; border: none;")
        examples_row.addWidget(examples_label)
        for label, folder in EXAMPLE_PROJECTS:
            btn_example = QPushButton(label)
            btn_example.setCursor(Qt.PointingHandCursor)
            btn_example.setStyleSheet(btn_style)
            btn_example.clicked.connect(lambda checked=False, folder=folder: self._on_open_example(folder))
            examples_row.addWidget(btn_example)
        examples_row.addStretch(1)
        box_layout.addLayout(examples_row)

        hint_drop = QLabel("or drag and drop an image / project anywhere")
        hint_drop.setAlignment(Qt.AlignCenter)
        hint_drop.setStyleSheet(f"font-size: 11px; color: {COLOR_TEXT_MUTED}; margin-top: 6px;")
        box_layout.addWidget(hint_drop)

        layout.addWidget(actions_box, alignment=Qt.AlignCenter)

    def update_recent_projects(self):
        """Populate recent projects list under Open Project, matching VS Code style."""
        if not hasattr(self, "recent_box"):
            return

        # Clear existing items
        while self.recent_layout.count():
            child = self.recent_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        main_win = self.canvas.window()
        recent_files = main_win._get_recent_files() if hasattr(main_win, "_get_recent_files") else []
        existing = [p for p in recent_files if os.path.exists(p)][:5]

        if not existing:
            self.recent_box.hide()
            return

        self.recent_box.show()
        header = QLabel("RECENT")
        header.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 10px; font-weight: 700; letter-spacing: 0.5px; margin-top: 2px;")
        self.recent_layout.addWidget(header)

        for path in existing:
            btn = QPushButton(path)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setToolTip(path)
            btn.setStyleSheet(f"""
                QPushButton {{
                    background: transparent;
                    color: {COLOR_HIGHLIGHT};
                    font-size: 12px;
                    font-weight: 500;
                    border: none;
                    text-align: left;
                    padding: 2px 0px;
                }}
                QPushButton:hover {{
                    color: {COLOR_HIGHLIGHT_HOVER};
                    text-decoration: underline;
                }}
            """)
            btn.clicked.connect(lambda checked=False, p=path: self._open_recent(p))
            self.recent_layout.addWidget(btn)

    def _open_recent(self, path: str):
        self.hide()
        main_win = self.canvas.window()
        if hasattr(main_win, "open_project"):
            main_win.open_project(path)

    def _on_new_project(self):
        self.hide()
        main_win = self.canvas.window()
        if hasattr(main_win, "new_project"):
            main_win.new_project()

    def _on_open_project(self):
        self.hide()
        main_win = self.canvas.window()
        if hasattr(main_win, "open_project"):
            main_win.open_project()

    def _on_open_example(self, folder: str):
        project_path = os.path.join(examples_dir(), folder, "project.slip")
        if not os.path.isfile(project_path):
            raise FileNotFoundError(f"Example project not found: {project_path}")
        self.hide()
        self.canvas.window().open_project(project_path)


class CanvasView(QGraphicsView):
    """Central multi-layer canvas viewport for image processing."""

    def __init__(self, parent=None, layer_tree: LayerTree | None = None):
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.scene().setSceneRect(-50000, -50000, 100000, 100000)
        self.setTransformationAnchor(QGraphicsView.AnchorViewCenter)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self.setObjectName("CentralWorkspace")
        self.setBackgroundBrush(QBrush(QColor(COLOR_BG_DARK)))
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setAcceptDrops(True)
        # Large-document repaint hygiene: BoundingRectViewportUpdate avoids the
        # scroll bit-blit stale-strip artifacts of MinimalViewportUpdate; the
        # optimization flag skips AA setup during scroll-driven repaints.
        # Painter state is saved per item: skipping that broke the crop overlay.
        self.setViewportUpdateMode(QGraphicsView.BoundingRectViewportUpdate)
        self.setOptimizationFlag(QGraphicsView.DontAdjustForAntialiasing, True)

        self.layer_tree = layer_tree
        self._composite_item = None
        self._bg_rect_item = None
        self._doc_rect = None
        self.canvas_width = 0
        self.canvas_height = 0
        self.bg_color = None  # None = transparent

        self._is_panning = False
        self._pan_start = QPointF()
        self._has_initial_centered = False

        # Snapping Engine & Visual Magnetic Guidelines (Electric Cyan)
        self.snapping_engine = SnappingEngine()
        self.snap_indicator = SnapIndicatorItem()
        self.scene().addItem(self.snap_indicator)

        # On-Canvas Interactive Transform Gizmo (Godot-Style)
        self.crop_overlay = CropOverlayItem(self)
        self.scene().addItem(self.crop_overlay)

        self.horizon_overlay = HorizonOverlayItem(self)
        self.scene().addItem(self.horizon_overlay)

        # Before/After comparison (bypass modes + split/onion presentation).
        self.comparison_state = ComparisonState()
        self.comparison_item = ComparisonItem()
        self.scene().addItem(self.comparison_item)
        self._comparison_thread = None
        self._comparison_request_id = 0

        self.gizmo = TransformGizmoItem(self)
        self.scene().addItem(self.gizmo)

        self.selection_outline = SelectionOutlineItem(self)
        self.scene().addItem(self.selection_outline)

        # The canvas's own tools, the selected layer's (its CANVAS_TOOLS), and the input routed to them.
        self.tools = CanvasToolController(self, CANVAS_TOOLS)
        self.setMouseTracking(True)

        # Decoupled Asynchronous Compositing Pipeline (persistent render thread)
        self._render_thread = RenderThread(cache_budget_bytes=NODE_CACHE_BUDGET_BYTES)
        self._render_thread.render_done.connect(self._on_thread_render_done)
        self._render_thread.render_failed.connect(self._on_thread_render_failed)
        self._render_thread.gpu_notice.connect(self._on_gpu_notice)
        self._render_thread.renderer_named.connect(self._on_renderer_named)
        self._render_thread.start()
        app_instance = QApplication.instance()
        if app_instance is not None:
            app_instance.aboutToQuit.connect(self._shutdown_render_thread)
        self._render_request_id = 0
        self._last_rendered_id = 0
        # ~30 FPS throttling during drag
        self._throttle_timer = QTimer(self)
        self._throttle_timer.setSingleShot(True)
        self._throttle_timer.timeout.connect(self._post_render_request)
        self._throttle_interval_ms = 33

        self.horizontal_ruler = CanvasRuler(self, Qt.Horizontal)
        self.vertical_ruler = CanvasRuler(self, Qt.Vertical)
        self.set_rulers_visible(True)

        # Welcome Menu / VS Code-Style Start Overlay
        self._empty_state = CanvasEmptyOverlay(self)

        if layer_tree:
            self.bind_layer_tree(layer_tree)

    def set_rulers_visible(self, visible: bool):
        self._rulers_visible = visible
        margin = RULER_THICKNESS if visible else 0
        self.setViewportMargins(margin, margin, 0, 0)
        self._place_rulers()

    def _place_rulers(self):
        viewport = self.viewport().geometry()
        show = self._rulers_visible and bool(self.layer_tree and self.layer_tree.active_output is not None)
        self.horizontal_ruler.setGeometry(viewport.x(), viewport.y() - RULER_THICKNESS, viewport.width(), RULER_THICKNESS)
        self.vertical_ruler.setGeometry(viewport.x() - RULER_THICKNESS, viewport.y(), RULER_THICKNESS, viewport.height())
        self.horizontal_ruler.setVisible(show)
        self.vertical_ruler.setVisible(show)

    def drawForeground(self, painter, rect):
        # Every viewport repaint (pan, zoom, rotate, resize) keeps the rulers in step.
        super().drawForeground(painter, rect)
        self.horizontal_ruler.update()
        self.vertical_ruler.update()

    def scene_to_document(self, scene_pos: QPointF) -> QPointF:
        """Scene coordinates (origin at the canvas center) -> document pixels."""
        return scene_pos + QPointF(self.layer_tree.width / 2.0, self.layer_tree.height / 2.0)

    def cursor_scene_pos(self) -> QPointF:
        return self.mapToScene(self.viewport().mapFromGlobal(QCursor.pos()))

    def update_selection_overlays(self):
        """The gizmo and the selection outlines follow the selected layers."""
        if self.gizmo.layer is not None:
            self.gizmo.update_geometry()
        self.selection_outline.sync()

    def get_zoom_factor(self) -> float:
        """Get the current viewport scale factor for zoom-adaptive thresholds."""
        return max(0.001, abs(self.transform().m11()))

    def bind_layer_tree(self, layer_tree: LayerTree):
        """Bind canvas viewport directly to backend LayerTree model."""
        self.layer_tree = layer_tree
        self.canvas_width = layer_tree.width
        self.canvas_height = layer_tree.height
        self.bg_color = layer_tree.bg_color

        layer_tree.topology_changed.connect(self._on_tree_changed)
        layer_tree.node_modified.connect(self._on_node_changed)
        layer_tree.document_resized.connect(self._on_doc_resized)
        layer_tree.document_bg_changed.connect(self._on_doc_bg_changed)
        layer_tree.selection_changed.connect(self._on_selection_changed)
        layer_tree.active_output_changed.connect(self._on_active_output_changed)
        layer_tree.fake_user_changed.connect(lambda *_: self._update_empty_state())
        layer_tree.export_path_changed.connect(lambda *_: self._update_empty_state())
        if layer_tree.active_output is not None and layer_tree.width > 0 and layer_tree.height > 0:
            self.set_canvas_size(layer_tree.width, layer_tree.height, recenter=True)
        if hasattr(self, "crop_overlay"):
            self._update_canvas_overlays()
        self.render_composite(immediate=True)

    def _update_canvas_overlays(self):
        """Refresh all guide/boundary overlays together (crop window and horizon)."""
        if hasattr(self, "crop_overlay"):
            self.crop_overlay.update_overlay()
        if hasattr(self, "horizon_overlay"):
            self.horizon_overlay.update_overlay()

    def _on_active_output_changed(self, active_output):
        """Switch canvas view to the newly selected OutputTexture, or show Welcome Screen if None."""
        if active_output is None:
            self.gizmo.set_target_layer(None)
            self.tools.refresh()
            self.snap_indicator.clear()
            self._update_empty_state()
            return

        self.bg_color = active_output.bg_color
        self.set_canvas_size(active_output.width, active_output.height, recenter=True)
        self._update_canvas_overlays()
        self._update_empty_state()

    def _on_selection_changed(self, selected: list):
        target = selected[0] if len(selected) == 1 else None  # several: outlines, no gizmo
        if hasattr(self, "snap_indicator"):
            self.snap_indicator.clear()
        self.gizmo.set_target_layer(target)
        self.tools.refresh()
        if hasattr(self, "crop_overlay"):
            self._update_canvas_overlays()

    def _on_tree_changed(self):
        # Tree hierarchy changes (add, remove, reorder)
        if self.layer_tree and self.layer_tree.active_output is not None:
            if self.canvas_width != self.layer_tree.width or self.canvas_height != self.layer_tree.height:
                self.set_canvas_size(self.layer_tree.width, self.layer_tree.height, recenter=not self._has_initial_centered)
        self.render_composite(immediate=True)
        if self.isVisible():
            self._update_empty_state()
        if self.gizmo.layer and self.layer_tree:
            if self.gizmo.layer not in self.layer_tree.all_layers():
                self.gizmo.set_target_layer(None)
            else:
                self.gizmo.update_geometry()
        self.selection_outline.sync()

    def _on_node_changed(self, node=None):
        if self.gizmo.layer and (node is None or node == self.gizmo.layer):
            self.gizmo.update_geometry()
        self.selection_outline.sync()
        if hasattr(self, "crop_overlay"):
            self._update_canvas_overlays()

        self.request_render(delay_ms=self._throttle_interval_ms)

    def _on_doc_resized(self, w: int, h: int):
        should_recenter = not self._has_initial_centered
        self.set_canvas_size(w, h, recenter=should_recenter)
        self._update_canvas_overlays()

    def _on_doc_bg_changed(self, color: QColor | None):
        self.set_canvas_bg(color)

    def set_canvas_size(self, width: int, height: int, recenter: bool = False):
        """Set the canvas document dimensions."""
        if width <= 0 or height <= 0:
            return
        self.canvas_width = width
        self.canvas_height = height
        self._doc_rect = QRectF(-width / 2.0, -height / 2.0, width, height)

        bg_brush = background_brush(width, height, self.bg_color)
        if self._bg_rect_item is None:
            self._bg_rect_item = self.scene().addRect(
                self._doc_rect,
                QPen(QColor(COLOR_BORDER_LIGHT), 1),
                bg_brush
            )
            self._bg_rect_item.setZValue(-1000)
        else:
            self._bg_rect_item.setRect(self._doc_rect)
            self._bg_rect_item.setBrush(bg_brush)

        self.render_composite(immediate=True)
        if recenter:
            self.recenter()
            self._has_initial_centered = True

    def set_canvas_bg(self, color: QColor | None):
        """Set the canvas background color (None for transparent checkerboard)."""
        self.bg_color = color
        if self._bg_rect_item is not None and self.canvas_width > 0 and self.canvas_height > 0:
            self._bg_rect_item.setBrush(background_brush(self.canvas_width, self.canvas_height, color))

    def request_render(self, delay_ms: int | None = None):
        """Schedule an asynchronous composite render decoupled from UI/Gizmo interactions."""
        if delay_ms is None:
            delay_ms = self._throttle_interval_ms

        if delay_ms <= 0:
            if self._throttle_timer.isActive():
                self._throttle_timer.stop()
            self._post_render_request()
        else:
            if not self._throttle_timer.isActive():
                self._throttle_timer.start(delay_ms)

    def _post_render_request(self):
        """Build an immutable snapshot of the document and submit it to the render thread."""
        if self.canvas_width <= 0 or self.canvas_height <= 0:
            return
        if self.layer_tree and self.layer_tree.active_output is None:
            return

        root_layers = self.layer_tree.root_layers if self.layer_tree else []
        self._render_request_id += 1
        self._render_thread.submit(
            self._build_composite_spec(root_layers), self._render_request_id
        )
        if self._comparison_active():
            self._submit_comparison_request(root_layers)

    def _build_composite_spec(self, layers) -> RenderSpec:
        active_output = self.layer_tree.active_output if self.layer_tree else None
        return RenderSpec.from_layers(
            layers,
            self.canvas_width,
            self.canvas_height,
            self.bg_color,
            format=active_output.get_effective_format() if active_output is not None else None,
            outputs=self.layer_tree.output_textures if self.layer_tree else None,
            owner_output=active_output.name if active_output is not None else None,
        )

    def _comparison_active(self) -> bool:
        state = self.comparison_state
        return state.mode != "off" or state.bypass_all or state.bypass_active

    def _ensure_comparison_thread(self):
        if self._comparison_thread is None:

            self._comparison_thread = RenderThread()
            self._comparison_thread.render_done.connect(self._on_comparison_done)
            self._comparison_thread.render_failed.connect(self._on_comparison_failed)
            self._comparison_thread.start()

    def _submit_comparison_request(self, root_layers):
        self._ensure_comparison_thread()
        primary = self.gizmo.layer if getattr(self.gizmo, "layer", None) else None
        layers = comparison_layers(root_layers, self.comparison_state, primary)
        self._comparison_request_id += 1
        self._comparison_thread.submit(
            self._build_composite_spec(layers), self._comparison_request_id
        )

    def _on_comparison_done(self, image: QImage, seq: int):
        if seq >= self._comparison_request_id and not image.isNull():
            full = getattr(self, "_last_composite_img", None)
            if full is None or full.isNull():
                full = QImage()
            self.comparison_item.set_images(full, image)

    def _on_comparison_failed(self, message: str, seq: int):
        print(f"[SLIP] Comparison render failed: {message}", file=sys.stderr)

    # ------------------------------------------------------------------
    # Before/After comparison controls
    # ------------------------------------------------------------------

    def set_bypass_all(self, enabled: bool):
        self.comparison_state.bypass_all = bool(enabled)
        self._refresh_comparison()

    def set_bypass_active(self, enabled: bool):
        self.comparison_state.bypass_active = bool(enabled)
        self._refresh_comparison()

    def set_comparison_mode(self, mode: str):
        self.comparison_state.mode = mode if mode in ("off", "split", "onion") else "off"
        self._refresh_comparison()

    def _refresh_comparison(self):
        self.comparison_item.set_state(self.comparison_state)
        self.render_composite(immediate=True)

    def _present_composite(self, comp: QImage, req_id: int, tag: str):
        """Apply a completed composite to the canvas.

        Single presentation path shared by synchronous and asynchronous renders,
        guarded by request-id ordering so a stale frame can never overwrite a
        newer one.
        """
        if req_id >= self._last_rendered_id and not comp.isNull():
            self._last_rendered_id = req_id
            self._last_composite_img = comp.copy()
            if hasattr(self, "comparison_item"):
                self.comparison_item.set_images(comp, self.comparison_item.compare_image())
            if hasattr(self, "crop_overlay"):
                self._update_canvas_overlays()
            if self.layer_tree and self.layer_tree.active_output is not None:
                self.layer_tree.active_output.preview_image = comp.copy()
                self.layer_tree.output_preview_updated.emit(self.layer_tree.active_output)
            pixmap = QPixmap.fromImage(comp)
            if self._composite_item is None:
                self._composite_item = self.scene().addPixmap(pixmap)
                self._composite_item.setTransformationMode(Qt.FastTransformation)
                self._composite_item.setZValue(0)
            else:
                self._composite_item.setPixmap(pixmap)

            self._composite_item.setPos(-self.canvas_width / 2.0, -self.canvas_height / 2.0)
            self._update_empty_state()

    def _on_thread_render_done(self, comp: QImage, seq: int):
        """Handle completed render from the render thread."""
        self._present_composite(comp, seq, "async")

    def _on_thread_render_failed(self, message: str, seq: int):
        """Fail fast: surface render failures instead of silently freezing the pipeline.

        The render thread keeps running after a failure and newer requests still
        render, so the preview can never be left stale by an error. The stale
        last-good frame remains on screen until a newer result arrives.
        """
        first_line = message.splitlines()[0] if message else "unknown error"
        print(f"[SLIP] Async render failed: {message}", file=sys.stderr)

        task = f"Render failed: {first_line}"
        SlipStatusBar.start_activity(task)
        QTimer.singleShot(6000, lambda: SlipStatusBar.finish_activity(task))

    def _on_renderer_named(self, name: str):
        print(f"[SLIP] Renderer: {name}", file=sys.stderr)
        SlipStatusBar.set_renderer(name)

    def _on_gpu_notice(self, message: str):
        """Surface informational GPU status (activation adapter, routing hints)."""
        self._show_gpu_status(message)

    def _show_gpu_status(self, message: str):
        print(f"[SLIP] {message}", file=sys.stderr)
        SlipStatusBar.start_activity(message)
        QTimer.singleShot(6000, lambda: SlipStatusBar.finish_activity(message))

    def _shutdown_render_thread(self):
        """Stop the render thread cleanly at application shutdown."""
        for attr in ("_render_thread", "_comparison_thread"):
            thread = getattr(self, attr, None)
            if thread is not None:
                thread.stop()
                thread.wait(2000)
                setattr(self, attr, None)

    def render_composite(self, immediate: bool = False):
        """Re-composite all visible layers via the persistent render thread.

        immediate=True bypasses the drag throttle and posts straight away; the
        result still arrives through _on_thread_render_done, so there is exactly
        one presentation path.
        """
        if self._throttle_timer.isActive():
            self._throttle_timer.stop()

        if self.layer_tree and self.layer_tree.active_output is None:
            self._update_empty_state()
            return

        if immediate:
            self._post_render_request()
        else:
            self.request_render()

    def _update_empty_state(self):
        has_output = bool(self.layer_tree and self.layer_tree.active_output is not None)
        if self._bg_rect_item is not None:
            self._bg_rect_item.setVisible(has_output)
        if self._composite_item is not None:
            self._composite_item.setVisible(has_output)
        self._place_rulers()
        if hasattr(self, "_empty_state"):
            if has_output:
                self._empty_state.hide()
            elif self.isVisible():
                self._empty_state.update_recent_projects()
                self._empty_state.show()
                self._empty_state.setGeometry(self.viewport().rect())

    def recenter(self):
        """Reset rotation, zoom, and frame document in the viewport center."""
        self.resetTransform()
        self.centerOn(0, 0)
        if self._doc_rect and self.viewport().width() > 10 and self.viewport().height() > 10:
            self.fitInView(self._doc_rect.adjusted(-40, -40, 40, 40), Qt.KeepAspectRatio)

    def showEvent(self, event):
        super().showEvent(event)
        self._update_empty_state()
        if not self._has_initial_centered and self._doc_rect and self.canvas_width > 0 and self.canvas_height > 0:
            self.recenter()
            self._has_initial_centered = True

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._place_rulers()
        self._update_empty_state()
        if not self._has_initial_centered and self._doc_rect and self.canvas_width > 0 and self.canvas_height > 0:
            self.recenter()
            self._has_initial_centered = True

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() or event.mimeData().hasText():
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls() or event.mimeData().hasText():
            event.acceptProposedAction()
            return
        super().dragMoveEvent(event)

    def dropEvent(self, event):
        paths = []
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile():
                    paths.append(url.toLocalFile())
        elif event.mimeData().hasText():
            t = event.mimeData().text().strip()
            if os.path.isfile(t):
                paths.append(t)

        added_any = False
        if paths and self.layer_tree:
            main_win = self.window()
            from slip.layers.import_layer import ImportLayer
            for p in paths:
                ext = os.path.splitext(p)[1].lower()
                if ext in (".slip", ".yaml", ".yml") and os.path.isfile(p):
                    if hasattr(main_win, "open_project"):
                        main_win.open_project(p)
                        added_any = True
                        break
                elif ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp") and os.path.isfile(p):
                    layer = ImportLayer.from_file(p)
                    if layer:
                        if hasattr(main_win, "add_layer"):
                            main_win.add_layer(layer)
                        else:
                            self.layer_tree.add_layer(layer)
                        added_any = True
        if added_any:
            event.acceptProposedAction()
            return
        super().dropEvent(event)

    def enterEvent(self, event):
        self.tools.show_hints()
        super().enterEvent(event)

    def leaveEvent(self, event):
        show_hints(())
        self.tools.leave()
        super().leaveEvent(event)

    def keyPressEvent(self, event):
        # Tool shortcuts work only while the canvas has focus (typing elsewhere is unaffected).
        if not event.modifiers() & ~Qt.KeypadModifier and self.tools.key(event.key()):
            event.accept()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MiddleButton:
            self._is_panning = True
            self._pan_start = event.position().toPoint()
            self.setCursor(Qt.ClosedHandCursor)
            event.accept()
            return
        if self.tools.button(event.button()):
            event.accept()
            return
        if event.button() == Qt.LeftButton and self.tools.press(self.mapToScene(event.position().toPoint()), event.modifiers()):
            self.setFocus()
            event.accept()
            return
        super().mousePressEvent(event)

    def contextMenuEvent(self, event):
        self.window().show_canvas_context_menu(event.globalPos())
        event.accept()

    def mouseMoveEvent(self, event):
        if self._is_panning:
            delta = event.position().toPoint() - self._pan_start
            self._pan_start = event.position().toPoint()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - delta.y())
            event.accept()
            return
        if self.tools.move(self.mapToScene(event.position().toPoint()), event.buttons()):
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MiddleButton:
            self._is_panning = False
            self.setCursor(Qt.ArrowCursor)
            event.accept()
            return
        if event.button() == Qt.LeftButton and self.tools.release():
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if delta == 0:
            return

        if event.modifiers() & Qt.AltModifier:
            self.rotate(5.0 if delta > 0 else -5.0)
        else:
            factor = 1.2 if delta > 0 else 1.0 / 1.2
            self.scale(factor, factor)
