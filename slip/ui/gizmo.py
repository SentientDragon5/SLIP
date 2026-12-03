"""
SLIP Transform Gizmo: Godot-inspired interactive 2D transform widget.
Provides on-canvas interactive translation, scaling, and rotation handles
for TransformLayer instances, fully synchronized with the Inspector and YAML Text Editor.
"""

import math
from PySide6.QtCore import Qt, QRectF, QPointF, QLineF
from PySide6.QtGui import (
    QPainter, QColor, QPen, QBrush, QPolygonF,
    QPainterPath, QCursor
)
from PySide6.QtWidgets import QGraphicsItem
from slip.layers.transform_layer import TransformLayer
from slip.ui.theme import COLOR_HIGHLIGHT


class TransformGizmoItem(QGraphicsItem):
    """Interactive 2D Transform Gizmo with Godot-style translation axes, scale handles, and rotation knob."""

    # Interaction modes
    MODE_NONE = 0
    MODE_MOVE_FREE = 1
    MODE_MOVE_X = 2
    MODE_MOVE_Y = 3
    MODE_SCALE_NW = 4
    MODE_SCALE_NE = 5
    MODE_SCALE_SE = 6
    MODE_SCALE_SW = 7
    MODE_SCALE_N = 8
    MODE_SCALE_S = 9
    MODE_SCALE_E = 10
    MODE_SCALE_W = 11
    MODE_ROTATE = 12

    def __init__(self, canvas_view, parent=None):
        super().__init__(parent)
        self.canvas_view = canvas_view
        self.layer: TransformLayer | None = None
        self.setZValue(1000)  # Always on top of layers and document
        self.setAcceptHoverEvents(True)
        self.setVisible(False)

        # Interaction state
        self._active_mode = self.MODE_NONE
        self._drag_start_scene = QPointF()
        self._initial_pos = (0.0, 0.0)
        self._initial_scale = (1.0, 1.0)
        self._initial_rotation = 0.0
        self._initial_mouse_angle = 0.0
        self._has_moved = False

        # Visual styling
        self._handle_size = 9.0  # Screen pixels approx
        self._stem_length = 32.0
        self._axis_length = 42.0

    def set_target_layer(self, layer):
        """Bind gizmo to the specified active layer, or hide if not a TransformLayer."""
        if self.layer == layer:
            self.update_geometry()
            return

        self.layer = (
            layer if isinstance(layer, TransformLayer) and layer.is_valid
            and getattr(type(layer), "SHOW_TRANSFORM_GIZMO", True) else None
        )
        if self.layer:
            self.setVisible(self.layer.visible)
            self.update_geometry()
        else:
            self.setVisible(False)
        self.update()

    def update_geometry(self):
        """Sync gizmo position and rotation with the target layer."""
        if not self.layer:
            self.setVisible(False)
            return

        self.prepareGeometryChange()
        self.setPos(self.layer.x, self.layer.y)
        self.setRotation(self.layer.rotation)
        self.setVisible(self.layer.visible)
        self.update()

    # -------------------------------------------------------------------------
    # Coordinate and Geometry Helpers
    # -------------------------------------------------------------------------

    def _get_local_bounds(self) -> QRectF:
        """Get the scaled local bounding rectangle of the target layer."""
        if not self.layer:
            return QRectF()
        w = float(self.layer.width) * float(self.layer.scale_x)
        h = float(self.layer.height) * float(self.layer.scale_y)
        return QRectF(-w / 2.0, -h / 2.0, w, h)

    def boundingRect(self) -> QRectF:
        """Bounding rect enclosing bounding box, scale handles, rotation knob, and axes."""
        bounds = self._get_local_bounds()
        margin = max(self._axis_length, self._stem_length + 20.0) + 20.0
        return bounds.adjusted(-margin, -margin, margin, margin)

    def _get_scale_handles(self) -> dict[int, QRectF]:
        """Return rectangles for all 8 scale handles in local coordinates."""
        b = self._get_local_bounds()
        hs = self._handle_size
        hh = hs / 2.0
        return {
            self.MODE_SCALE_NW: QRectF(b.left() - hh, b.top() - hh, hs, hs),
            self.MODE_SCALE_NE: QRectF(b.right() - hh, b.top() - hh, hs, hs),
            self.MODE_SCALE_SE: QRectF(b.right() - hh, b.bottom() - hh, hs, hs),
            self.MODE_SCALE_SW: QRectF(b.left() - hh, b.bottom() - hh, hs, hs),
            self.MODE_SCALE_N: QRectF(b.center().x() - hh, b.top() - hh, hs, hs),
            self.MODE_SCALE_S: QRectF(b.center().x() - hh, b.bottom() - hh, hs, hs),
            self.MODE_SCALE_E: QRectF(b.right() - hh, b.center().y() - hh, hs, hs),
            self.MODE_SCALE_W: QRectF(b.left() - hh, b.center().y() - hh, hs, hs),
        }

    def _get_rotation_knob_pos(self) -> QPointF:
        """Local position of the rotation knob above top-center."""
        b = self._get_local_bounds()
        return QPointF(0, b.top() - self._stem_length)

    # -------------------------------------------------------------------------
    # Rendering
    # -------------------------------------------------------------------------

    def paint(self, painter: QPainter, option, widget=None):
        if not self.layer or not self.layer.visible:
            return

        painter.setRenderHint(QPainter.Antialiasing)
        b = self._get_local_bounds()

        # 1. Bounding Box
        box_pen = QPen(QColor(COLOR_HIGHLIGHT), 1.5, Qt.DashLine)
        painter.setPen(box_pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(b)

        # 2. Rotation Stem and Knob
        rot_pos = self._get_rotation_knob_pos()
        stem_pen = QPen(QColor(COLOR_HIGHLIGHT), 1.2, Qt.SolidLine)
        painter.setPen(stem_pen)
        painter.drawLine(QPointF(0, b.top()), rot_pos)

        # Rotation Knob Circle
        knob_radius = 5.0
        painter.setPen(QPen(QColor("#EDEFF4"), 1.5))
        painter.setBrush(QBrush(QColor(COLOR_HIGHLIGHT)))
        painter.drawEllipse(rot_pos, knob_radius, knob_radius)

        # 3. 8 Scale Handles
        handles = self._get_scale_handles()
        painter.setPen(QPen(QColor(COLOR_HIGHLIGHT), 1.5))
        painter.setBrush(QBrush(QColor("#FFFFFF")))
        for mode, r in handles.items():
            painter.drawRect(r)

        # 4. Godot-Style Center Origin Axes (X: Red, Y: Green)
        axis_len = self._axis_length
        arrow_size = 7.0

        # X Axis (Red #E06C75)
        x_col = QColor("#E06C75")
        painter.setPen(QPen(x_col, 2.5, Qt.SolidLine, Qt.RoundCap))
        painter.drawLine(QPointF(0, 0), QPointF(axis_len, 0))
        # X Arrow Tip
        x_tip = QPolygonF([
            QPointF(axis_len, 0),
            QPointF(axis_len - arrow_size, -arrow_size * 0.6),
            QPointF(axis_len - arrow_size, arrow_size * 0.6)
        ])
        painter.setBrush(QBrush(x_col))
        painter.setPen(Qt.NoPen)
        painter.drawPolygon(x_tip)

        # Y Axis (Green #98C379)
        y_col = QColor("#98C379")
        painter.setPen(QPen(y_col, 2.5, Qt.SolidLine, Qt.RoundCap))
        painter.drawLine(QPointF(0, 0), QPointF(0, axis_len))
        # Y Arrow Tip
        y_tip = QPolygonF([
            QPointF(0, axis_len),
            QPointF(-arrow_size * 0.6, axis_len - arrow_size),
            QPointF(arrow_size * 0.6, axis_len - arrow_size)
        ])
        painter.setBrush(QBrush(y_col))
        painter.setPen(Qt.NoPen)
        painter.drawPolygon(y_tip)

        # Center Origin Box (Studio Blue)
        c_box = QRectF(-4, -4, 8, 8)
        painter.setPen(QPen(QColor("#FFFFFF"), 1.5))
        painter.setBrush(QBrush(QColor(COLOR_HIGHLIGHT)))
        painter.drawRect(c_box)

    # -------------------------------------------------------------------------
    # Hit Testing
    # -------------------------------------------------------------------------

    def _hit_test(self, local_pos: QPointF) -> int:
        """Determine what part of the gizmo was clicked or hovered."""
        # 1. Rotation knob
        rot_pos = self._get_rotation_knob_pos()
        if (local_pos - rot_pos).manhattanLength() <= 8.0:
            return self.MODE_ROTATE

        # 2. Scale handles
        handles = self._get_scale_handles()
        for mode, r in handles.items():
            if r.adjusted(-3, -3, 3, 3).contains(local_pos):
                return mode

        # 3. Center Origin Box
        if QRectF(-6, -6, 12, 12).contains(local_pos):
            return self.MODE_MOVE_FREE

        # 4. X Axis Arrow
        x_rect = QRectF(0, -6, self._axis_length + 6, 12)
        if x_rect.contains(local_pos):
            return self.MODE_MOVE_X

        # 5. Y Axis Arrow
        y_rect = QRectF(-6, 0, 12, self._axis_length + 6)
        if y_rect.contains(local_pos):
            return self.MODE_MOVE_Y

        # 6. Inside Bounding Box
        b = self._get_local_bounds()
        if b.contains(local_pos):
            return self.MODE_MOVE_FREE

        return self.MODE_NONE

    # -------------------------------------------------------------------------
    # Mouse & Interactive Manipulation Events
    # -------------------------------------------------------------------------

    def hoverMoveEvent(self, event):
        mode = self._hit_test(event.pos())
        self._update_cursor(mode)
        super().hoverMoveEvent(event)

    def _update_cursor(self, mode: int):
        if mode in (self.MODE_MOVE_FREE, self.MODE_MOVE_X, self.MODE_MOVE_Y):
            self.setCursor(Qt.SizeAllCursor)
        elif mode in (self.MODE_SCALE_NW, self.MODE_SCALE_SE):
            self.setCursor(Qt.SizeFDiagCursor)
        elif mode in (self.MODE_SCALE_NE, self.MODE_SCALE_SW):
            self.setCursor(Qt.SizeBDiagCursor)
        elif mode in (self.MODE_SCALE_N, self.MODE_SCALE_S):
            self.setCursor(Qt.SizeVerCursor)
        elif mode in (self.MODE_SCALE_E, self.MODE_SCALE_W):
            self.setCursor(Qt.SizeHorCursor)
        elif mode == self.MODE_ROTATE:
            self.setCursor(Qt.PointingHandCursor)
        else:
            self.setCursor(Qt.ArrowCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.layer:
            self._active_mode = self._hit_test(event.pos())
            if self._active_mode != self.MODE_NONE:
                self._drag_start_scene = event.scenePos()
                self._initial_pos = (self.layer.x, self.layer.y)
                self._initial_scale = (self.layer.scale_x, self.layer.scale_y)
                self._initial_rotation = self.layer.rotation

                # Angle from layer center for rotation
                center_scene = self.scenePos()
                dx = event.scenePos().x() - center_scene.x()
                dy = event.scenePos().y() - center_scene.y()
                self._initial_mouse_angle = math.degrees(math.atan2(dy, dx))
                self._has_moved = False
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._active_mode == self.MODE_NONE or not self.layer:
            super().mouseMoveEvent(event)
            return

        cur_scene = event.scenePos()
        delta_scene = cur_scene - self._drag_start_scene
        self._has_moved = True

        if self._active_mode == self.MODE_MOVE_FREE:
            # Free move in scene coordinates
            nx = self._initial_pos[0] + delta_scene.x()
            ny = self._initial_pos[1] + delta_scene.y()

            # Magnetic Snapping (Center, Edges, Corners)
            b = self._get_local_bounds()
            half_w = abs(b.width()) / 2.0
            half_h = abs(b.height()) / 2.0
            view_scale = self.canvas_view.get_zoom_factor() if hasattr(self.canvas_view, "get_zoom_factor") else 1.0
            bypass_snap = bool(event.modifiers() & Qt.ControlModifier)

            if hasattr(self.canvas_view, "snapping_engine"):
                snapped_pos, guides = self.canvas_view.snapping_engine.snap_translation(
                    QPointF(nx, ny), half_w, half_h,
                    self.canvas_view.layer_tree, self.layer,
                    view_scale=view_scale,
                    disabled=bypass_snap
                )
                nx, ny = snapped_pos.x(), snapped_pos.y()
                if hasattr(self.canvas_view, "snap_indicator"):
                    self.canvas_view.snap_indicator.set_guides(guides)

            self.layer.set_position(round(nx, 1), round(ny, 1))

        elif self._active_mode == self.MODE_MOVE_X:
            # Constrained move along local X axis
            rot_rad = math.radians(self.layer.rotation)
            unit_x = QPointF(math.cos(rot_rad), math.sin(rot_rad))
            dot = delta_scene.x() * unit_x.x() + delta_scene.y() * unit_x.y()
            nx = self._initial_pos[0] + dot * unit_x.x()
            ny = self._initial_pos[1] + dot * unit_x.y()

            b = self._get_local_bounds()
            half_w = abs(b.width()) / 2.0
            half_h = abs(b.height()) / 2.0
            view_scale = self.canvas_view.get_zoom_factor() if hasattr(self.canvas_view, "get_zoom_factor") else 1.0
            bypass_snap = bool(event.modifiers() & Qt.ControlModifier)

            if hasattr(self.canvas_view, "snapping_engine") and abs(self.layer.rotation) < 1e-2:
                snapped_pos, guides = self.canvas_view.snapping_engine.snap_translation(
                    QPointF(nx, ny), half_w, half_h,
                    self.canvas_view.layer_tree, self.layer,
                    view_scale=view_scale,
                    disabled=bypass_snap
                )
                nx = snapped_pos.x()
                v_guides = [g for g in guides if g.orientation == "V"]
                if hasattr(self.canvas_view, "snap_indicator"):
                    self.canvas_view.snap_indicator.set_guides(v_guides)

            self.layer.set_position(round(nx, 1), round(ny, 1))

        elif self._active_mode == self.MODE_MOVE_Y:
            # Constrained move along local Y axis
            rot_rad = math.radians(self.layer.rotation)
            unit_y = QPointF(-math.sin(rot_rad), math.cos(rot_rad))
            dot = delta_scene.x() * unit_y.x() + delta_scene.y() * unit_y.y()
            nx = self._initial_pos[0] + dot * unit_y.x()
            ny = self._initial_pos[1] + dot * unit_y.y()

            b = self._get_local_bounds()
            half_w = abs(b.width()) / 2.0
            half_h = abs(b.height()) / 2.0
            view_scale = self.canvas_view.get_zoom_factor() if hasattr(self.canvas_view, "get_zoom_factor") else 1.0
            bypass_snap = bool(event.modifiers() & Qt.ControlModifier)

            if hasattr(self.canvas_view, "snapping_engine") and abs(self.layer.rotation) < 1e-2:
                snapped_pos, guides = self.canvas_view.snapping_engine.snap_translation(
                    QPointF(nx, ny), half_w, half_h,
                    self.canvas_view.layer_tree, self.layer,
                    view_scale=view_scale,
                    disabled=bypass_snap
                )
                ny = snapped_pos.y()
                h_guides = [g for g in guides if g.orientation == "H"]
                if hasattr(self.canvas_view, "snap_indicator"):
                    self.canvas_view.snap_indicator.set_guides(h_guides)

            self.layer.set_position(round(nx, 1), round(ny, 1))

        elif self._active_mode == self.MODE_ROTATE:
            # Angle relative to layer center
            center_scene = self.scenePos()
            dx = cur_scene.x() - center_scene.x()
            dy = cur_scene.y() - center_scene.y()
            current_mouse_angle = math.degrees(math.atan2(dy, dx))
            angle_delta = current_mouse_angle - self._initial_mouse_angle

            raw_rot = (self._initial_rotation + angle_delta) % 360.0
            if raw_rot > 180.0:
                raw_rot -= 360.0

            bypass_snap = bool(event.modifiers() & Qt.AltModifier)
            force_step = bool(event.modifiers() & Qt.ControlModifier)

            if hasattr(self.canvas_view, "snapping_engine") and not bypass_snap:
                new_rot, is_snapped = self.canvas_view.snapping_engine.snap_rotation(
                    raw_rot, step_deg=15.0, force_step=force_step
                )
            else:
                new_rot = raw_rot

            self.layer.set_rotation(round(new_rot, 1))

        elif self._active_mode in (
            self.MODE_SCALE_NW, self.MODE_SCALE_NE, self.MODE_SCALE_SE, self.MODE_SCALE_SW,
            self.MODE_SCALE_N, self.MODE_SCALE_S, self.MODE_SCALE_E, self.MODE_SCALE_W
        ):
            # Godot-style scaling:
            # - Default: Opposite handle/corner is anchored (stationary in scene space).
            # - Alt held: Scale symmetrically from center.
            # - Corners or Shift: Proportional scaling preserving aspect ratio.
            handle_dirs = {
                self.MODE_SCALE_NW: (-1.0, -1.0),
                self.MODE_SCALE_NE: (1.0, -1.0),
                self.MODE_SCALE_SE: (1.0, 1.0),
                self.MODE_SCALE_SW: (-1.0, 1.0),
                self.MODE_SCALE_N:  (0.0, -1.0),
                self.MODE_SCALE_S:  (0.0, 1.0),
                self.MODE_SCALE_W:  (-1.0, 0.0),
                self.MODE_SCALE_E:  (1.0, 0.0),
            }
            sign_x, sign_y = handle_dirs.get(self._active_mode, (0.0, 0.0))

            base_w = float(self.layer.width) if self.layer.width > 0 else 100.0
            base_h = float(self.layer.height) if self.layer.height > 0 else 100.0
            init_sx, init_sy = self._initial_scale
            w0 = base_w * init_sx
            h0 = base_h * init_sy

            # Transform delta_scene into layer's initial unrotated coordinate frame
            rot_rad = math.radians(self._initial_rotation)
            cos_r, sin_r = math.cos(rot_rad), math.sin(rot_rad)
            local_dx = delta_scene.x() * cos_r + delta_scene.y() * sin_r
            local_dy = -delta_scene.x() * sin_r + delta_scene.y() * cos_r

            scale_from_center = bool(event.modifiers() & Qt.AltModifier)
            is_corner = (sign_x != 0.0 and sign_y != 0.0)
            preserve_aspect = is_corner or bool(event.modifiers() & Qt.ShiftModifier)

            scale_guides = []
            view_scale = self.canvas_view.get_zoom_factor() if hasattr(self.canvas_view, "get_zoom_factor") else 1.0
            bypass_snap = bool(event.modifiers() & Qt.ControlModifier)

            if scale_from_center:
                # Symmetrical scale from center (Godot Alt behavior)
                new_w = max(2.0, w0 + 2.0 * sign_x * local_dx) if sign_x != 0.0 else w0
                new_h = max(2.0, h0 + 2.0 * sign_y * local_dy) if sign_y != 0.0 else h0
                if preserve_aspect and w0 > 0 and h0 > 0:
                    scale_factor = max(new_w / w0, new_h / h0)
                    new_w = max(2.0, w0 * scale_factor)
                    new_h = max(2.0, h0 * scale_factor)

                # Snap moving edge to targets if unrotated
                if abs(self.layer.rotation) < 1e-2 and hasattr(self.canvas_view, "snapping_engine") and not bypass_snap:
                    cx, cy = self.layer.x, self.layer.y
                    snapped_w, snapped_h = new_w, new_h
                    had_snap_x, had_snap_y = False, False

                    if sign_x != 0.0:
                        moving_x = cx + sign_x * (new_w / 2.0)
                        snapped_x, gx = self.canvas_view.snapping_engine.snap_scale_edge(
                            moving_x, is_horizontal_axis=True, layer_tree=self.canvas_view.layer_tree,
                            active_layer=self.layer, view_scale=view_scale
                        )
                        if gx:
                            snapped_w = max(2.0, abs(snapped_x - cx) * 2.0)
                            scale_guides.append(gx)
                            had_snap_x = True

                    if sign_y != 0.0:
                        moving_y = cy + sign_y * (new_h / 2.0)
                        snapped_y, gy = self.canvas_view.snapping_engine.snap_scale_edge(
                            moving_y, is_horizontal_axis=False, layer_tree=self.canvas_view.layer_tree,
                            active_layer=self.layer, view_scale=view_scale
                        )
                        if gy:
                            snapped_h = max(2.0, abs(snapped_y - cy) * 2.0)
                            scale_guides.append(gy)
                            had_snap_y = True

                    if preserve_aspect and w0 > 0 and h0 > 0:
                        if had_snap_x and not had_snap_y:
                            new_w = snapped_w
                            new_h = max(2.0, new_w * (h0 / w0))
                        elif had_snap_y and not had_snap_x:
                            new_h = snapped_h
                            new_w = max(2.0, new_h * (w0 / h0))
                        elif had_snap_x and had_snap_y:
                            new_w = snapped_w
                            new_h = max(2.0, new_w * (h0 / w0))
                    else:
                        if had_snap_x:
                            new_w = snapped_w
                        if had_snap_y:
                            new_h = snapped_h

                new_sx = new_w / base_w
                new_sy = new_h / base_h
                self.layer.set_scale(round(new_sx, 3), round(new_sy, 3))
            else:
                # Godot default: Opposite handle/corner is anchored and does NOT move
                p_handle0 = (sign_x * w0 / 2.0, sign_y * h0 / 2.0)
                p_anchor0 = (-sign_x * w0 / 2.0, -sign_y * h0 / 2.0)

                p_handle_new_x = p_handle0[0] + local_dx
                p_handle_new_y = p_handle0[1] + local_dy

                new_w = max(2.0, (p_handle_new_x - p_anchor0[0]) * sign_x) if sign_x != 0.0 else w0
                new_h = max(2.0, (p_handle_new_y - p_anchor0[1]) * sign_y) if sign_y != 0.0 else h0

                if preserve_aspect and w0 > 0 and h0 > 0:
                    scale_factor = max(new_w / w0, new_h / h0)
                    new_w = max(2.0, w0 * scale_factor)
                    new_h = max(2.0, h0 * scale_factor)

                cl_x = p_anchor0[0] + sign_x * (new_w / 2.0) if sign_x != 0.0 else 0.0
                cl_y = p_anchor0[1] + sign_y * (new_h / 2.0) if sign_y != 0.0 else 0.0

                new_scene_x = self._initial_pos[0] + (cl_x * cos_r - cl_y * sin_r)
                new_scene_y = self._initial_pos[1] + (cl_x * sin_r + cl_y * cos_r)

                # Snap moving edge to targets if unrotated
                if abs(self.layer.rotation) < 1e-2 and hasattr(self.canvas_view, "snapping_engine") and not bypass_snap:
                    anchor_scene_x = self._initial_pos[0] + (p_anchor0[0] * cos_r - p_anchor0[1] * sin_r)
                    anchor_scene_y = self._initial_pos[1] + (p_anchor0[0] * sin_r + p_anchor0[1] * cos_r)
                    snapped_w, snapped_h = new_w, new_h
                    had_snap_x, had_snap_y = False, False

                    if sign_x != 0.0:
                        moving_x = anchor_scene_x + sign_x * new_w
                        snapped_x, gx = self.canvas_view.snapping_engine.snap_scale_edge(
                            moving_x, is_horizontal_axis=True, layer_tree=self.canvas_view.layer_tree,
                            active_layer=self.layer, view_scale=view_scale
                        )
                        if gx:
                            snapped_w = max(2.0, abs(snapped_x - anchor_scene_x))
                            scale_guides.append(gx)
                            had_snap_x = True

                    if sign_y != 0.0:
                        moving_y = anchor_scene_y + sign_y * new_h
                        snapped_y, gy = self.canvas_view.snapping_engine.snap_scale_edge(
                            moving_y, is_horizontal_axis=False, layer_tree=self.canvas_view.layer_tree,
                            active_layer=self.layer, view_scale=view_scale
                        )
                        if gy:
                            snapped_h = max(2.0, abs(snapped_y - anchor_scene_y))
                            scale_guides.append(gy)
                            had_snap_y = True

                    if preserve_aspect and w0 > 0 and h0 > 0:
                        if had_snap_x and not had_snap_y:
                            new_w = snapped_w
                            new_h = max(2.0, new_w * (h0 / w0))
                        elif had_snap_y and not had_snap_x:
                            new_h = snapped_h
                            new_w = max(2.0, new_h * (w0 / h0))
                        elif had_snap_x and had_snap_y:
                            new_w = snapped_w
                            new_h = max(2.0, new_w * (h0 / w0))
                    else:
                        if had_snap_x:
                            new_w = snapped_w
                        if had_snap_y:
                            new_h = snapped_h

                    if had_snap_x or had_snap_y:
                        new_scene_x = anchor_scene_x + sign_x * (new_w / 2.0)
                        new_scene_y = anchor_scene_y + sign_y * (new_h / 2.0)

                new_sx = new_w / base_w
                new_sy = new_h / base_h

                self.layer.set_position(round(new_scene_x, 1), round(new_scene_y, 1))
                self.layer.set_scale(round(new_sx, 3), round(new_sy, 3))

            if hasattr(self.canvas_view, "snap_indicator"):
                self.canvas_view.snap_indicator.set_guides(scale_guides)

        self.update_geometry()
        if hasattr(self.canvas_view, "crop_overlay"):
            self.canvas_view.crop_overlay.update_overlay()
        event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._active_mode != self.MODE_NONE:
            mode = self._active_mode
            self._active_mode = self.MODE_NONE

            # Clear magnetic guidelines
            if hasattr(self.canvas_view, "snap_indicator"):
                self.canvas_view.snap_indicator.clear()

            # Commit undo snapshot, finalize render, and update inspector on done
            if self._has_moved and self.layer:
                self.layer.changed.emit()
                if hasattr(self.canvas_view, "render_composite"):
                    self.canvas_view.render_composite(immediate=True)
                main_win = self.canvas_view.window()
                if hasattr(main_win, "commit_undo"):
                    main_win.commit_undo(f"Transform {self.layer.name}")
                if hasattr(main_win, "inspector"):
                    main_win.inspector.refresh()

            self._update_cursor(self._hit_test(event.pos()))
            event.accept()
            return
        super().mouseReleaseEvent(event)
