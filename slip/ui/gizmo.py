"""
SLIP Transform Gizmo: Godot-inspired interactive 2D transform widget.
Provides on-canvas interactive translation, scaling, and rotation handles
for TransformLayer instances, fully synchronized with the Inspector and YAML Text Editor.
"""

import math
from PySide6.QtCore import Qt, QRectF, QPointF, QLineF
from PySide6.QtGui import (
    QTransform, QPainter, QColor, QPen, QBrush, QPolygonF,
    QPainterPath, QCursor
)
from PySide6.QtWidgets import QGraphicsItem
from slip.layers.transform_layer import TransformLayer
from slip.ui.context_hints import CANVAS_HINTS, show_hints
from slip.ui.theme import COLOR_HIGHLIGHT


_NO_SNAP = ("Ctrl", "No snapping")
_MOVE_PIVOT = ("Alt+LMB", "Move pivot")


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
    MODE_PIVOT = 13
    # Vertex editing, for layers with a VERTEX_PROPERTY (e.g. PolygonLayer.points)
    MODE_VERTEX = 14        # drag the vertex under the mouse
    MODE_VERTEX_ADD = 15    # Shift+click an edge: insert a vertex there and drag it
    MODE_VERTEX_REMOVE = 16  # Ctrl+click a vertex: delete it
    MODE_EDGE = 17          # hovering an edge: moves like the box, Shift adds a vertex
    VERTEX_GRAB_RADIUS = 6.0

    # Status-bar hints for the part of the gizmo under the mouse (or being dragged).
    _SCALE_CORNER_HINTS = (("LMB", "Scale, keeping aspect"), ("Alt", "From center"), _NO_SNAP)
    _SCALE_EDGE_HINTS = (("LMB", "Scale"), ("Shift", "Keep aspect"), ("Alt", "From center"), _NO_SNAP)
    HINTS = {
        MODE_MOVE_FREE: (("LMB", "Move"), _MOVE_PIVOT, _NO_SNAP),
        MODE_MOVE_X: (("LMB", "Move along X"), _MOVE_PIVOT, _NO_SNAP),
        MODE_MOVE_Y: (("LMB", "Move along Y"), _MOVE_PIVOT, _NO_SNAP),
        MODE_SCALE_NW: _SCALE_CORNER_HINTS,
        MODE_SCALE_NE: _SCALE_CORNER_HINTS,
        MODE_SCALE_SE: _SCALE_CORNER_HINTS,
        MODE_SCALE_SW: _SCALE_CORNER_HINTS,
        MODE_SCALE_N: _SCALE_EDGE_HINTS,
        MODE_SCALE_S: _SCALE_EDGE_HINTS,
        MODE_SCALE_E: _SCALE_EDGE_HINTS,
        MODE_SCALE_W: _SCALE_EDGE_HINTS,
        MODE_ROTATE: (("LMB", "Rotate"), ("Ctrl", "Steps of 15 deg"), ("Alt", "No snapping")),
        MODE_PIVOT: (_MOVE_PIVOT, ("LMB", "Move")),
        MODE_VERTEX: (("LMB", "Move vertex"), ("Ctrl+LMB", "Remove vertex")),
        MODE_VERTEX_ADD: (("Shift+LMB", "Add vertex"),),
        MODE_VERTEX_REMOVE: (("Ctrl+LMB", "Remove vertex"),),
        MODE_EDGE: (("LMB", "Move"), ("Shift+LMB", "Add vertex"), _MOVE_PIVOT),
    }

    def __init__(self, canvas_view, parent=None):
        super().__init__(parent)
        self.canvas_view = canvas_view
        self.layer: TransformLayer | None = None
        self.setZValue(1000)  # Always on top of layers and document
        self.setAcceptHoverEvents(True)
        self.setVisible(False)
        self._suspended = False  # hidden while a paint tool works on the layer

        # Interaction state
        self._active_mode = self.MODE_NONE
        # Interaction math runs in the layer's parent space (document pixels, or the
        # frame of its group); this maps that space to the scene.
        self._parent_to_scene = QTransform()
        self._drag_start = QPointF()
        self._initial_pos = (0.0, 0.0)
        self._initial_scale = (1.0, 1.0)
        self._initial_rotation = 0.0
        self._initial_bounds = QRectF()
        self._initial_frame = (0.0, 0.0)
        self._initial_pivot = QPointF()
        self._initial_local_to_doc = QTransform()
        self._initial_mouse_angle = 0.0
        self._has_moved = False
        self._vertex_index = -1  # vertex (or edge start) the last hit test found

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
            self.setVisible(self._shown())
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
        doc_w, doc_h = self._doc_size()
        self._parent_to_scene = (
            self.canvas_view.layer_tree.parent_to_document(self.layer)
            * QTransform.fromTranslate(-doc_w / 2.0, -doc_h / 2.0)  # scene origin = canvas center
        )
        pivot = self.layer.pivot_in_parent(doc_w, doc_h)
        placement = QTransform()
        placement.rotate(self.layer.rotation)
        self.setTransform(placement * QTransform.fromTranslate(pivot.x(), pivot.y()) * self._parent_to_scene)
        self.setVisible(self._shown())
        self.update()

    def _shown(self) -> bool:
        return bool(self.layer and self.layer.visible and not self._suspended)

    def set_suspended(self, suspended: bool):
        """Hide the gizmo while another canvas tool (painting) owns the mouse."""
        self._suspended = suspended
        self.setVisible(self._shown())

    # -------------------------------------------------------------------------
    # Coordinate and Geometry Helpers
    # -------------------------------------------------------------------------

    def _doc_size(self) -> tuple[float, float]:
        tree = getattr(self.canvas_view, "layer_tree", None)
        return (float(tree.width), float(tree.height)) if tree is not None else (0.0, 0.0)

    def _to_parent(self, scene_pos: QPointF) -> QPointF:
        return self._parent_to_scene.inverted()[0].map(scene_pos)

    def _snaps(self) -> bool:
        """Snapping targets are in document space: snap only when the parent space
        is the document itself (not inside a rotated or scaled group)."""
        return (hasattr(self.canvas_view, "snapping_engine")
                and not self._parent_to_scene.isRotating() and not self._parent_to_scene.isScaling())

    def _get_local_bounds(self) -> QRectF:
        """The layer's scaled content box around its pivot (the gizmo origin), unrotated."""
        if not self.layer:
            return QRectF()
        doc_w, doc_h = self._doc_size()
        return self.layer.scale_about_pivot(doc_w, doc_h).mapRect(self.layer.content_rect(doc_w, doc_h))

    def _vertex_points(self) -> list[QPointF]:
        """The layer's vertices in gizmo coordinates (empty for layers without vertices)."""
        property_name = getattr(type(self.layer), "VERTEX_PROPERTY", "") if self.layer else ""
        if not property_name:
            return []
        doc_w, doc_h = self._doc_size()
        frame_w, frame_h = self.layer.frame_size(doc_w, doc_h)
        to_gizmo = self.layer.scale_about_pivot(doc_w, doc_h)
        return [to_gizmo.map(QPointF(x * frame_w, y * frame_h)) for x, y in getattr(self.layer, property_name)]

    def _set_vertices(self, points: list[list[float]]):
        setattr(self.layer, type(self.layer).VERTEX_PROPERTY, points)
        self.prepareGeometryChange()
        self.layer.changed.emit()

    def _vertex_fraction(self, parent_point: QPointF) -> list[float]:
        """A parent-space point as a fraction of the layer frame (what vertices store)."""
        doc_w, doc_h = self._doc_size()
        frame_w, frame_h = self.layer.frame_size(doc_w, doc_h)
        frame_point = self._initial_local_to_doc.inverted()[0].map(parent_point)
        return [round(frame_point.x() / frame_w, 4), round(frame_point.y() / frame_h, 4)]

    def boundingRect(self) -> QRectF:
        """Bounding rect enclosing bounding box, scale handles, rotation knob, and axes."""
        bounds = self._get_local_bounds().united(QPolygonF(self._vertex_points()).boundingRect())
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
        return QPointF(b.center().x(), b.top() - self._stem_length)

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
        painter.drawLine(QPointF(rot_pos.x(), b.top()), rot_pos)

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

        # Vertices (polygon layers): outline and round handles
        vertices = self._vertex_points()
        if vertices:
            painter.setPen(QPen(QColor(COLOR_HIGHLIGHT), 1.2))
            painter.setBrush(Qt.NoBrush)
            painter.drawPolygon(QPolygonF(vertices))
            painter.setPen(QPen(QColor(COLOR_HIGHLIGHT), 1.5))
            painter.setBrush(QBrush(QColor("#FFFFFF")))
            for vertex in vertices:
                painter.drawEllipse(vertex, 4.0, 4.0)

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

        # Pivot handle: rotation and scale turn around it; drag it to move the pivot
        painter.setPen(QPen(QColor("#FFFFFF"), 1.5))
        painter.setBrush(QBrush(QColor(COLOR_HIGHLIGHT)))
        painter.drawEllipse(QPointF(0, 0), 4.5, 4.5)

    # -------------------------------------------------------------------------
    # Hit Testing
    # -------------------------------------------------------------------------

    def _hit_test(self, local_pos: QPointF, modifiers=Qt.NoModifier) -> int:
        """Determine what part of the gizmo was clicked or hovered. Alt turns a
        move (anywhere in the box, or on the pivot handle) into moving the pivot;
        a plain click always moves the layer."""
        # 1. Rotation knob
        rot_pos = self._get_rotation_knob_pos()
        if (local_pos - rot_pos).manhattanLength() <= 8.0:
            return self.MODE_ROTATE

        alt = bool(modifiers & Qt.AltModifier)
        # Vertices and edges (polygon layers) win over the box handles they may sit on.
        vertices = self._vertex_points()
        for index, vertex in enumerate(vertices):
            if QLineF(vertex, local_pos).length() <= self.VERTEX_GRAB_RADIUS:
                self._vertex_index = index
                return self.MODE_VERTEX_REMOVE if modifiers & Qt.ControlModifier else self.MODE_VERTEX
        for index, vertex in enumerate(vertices):
            if _distance_to_segment(local_pos, vertex, vertices[(index + 1) % len(vertices)]) <= self.VERTEX_GRAB_RADIUS:
                self._vertex_index = index
                if modifiers & Qt.ShiftModifier:
                    return self.MODE_VERTEX_ADD
                if not alt:
                    return self.MODE_EDGE

        # 2. Pivot handle (before the scale handles, which crowd it on small layers)
        if QRectF(-6, -6, 12, 12).contains(local_pos):
            return self.MODE_PIVOT if alt else self.MODE_MOVE_FREE

        # 3. Scale handles (Alt scales from the center)
        handles = self._get_scale_handles()
        for mode, r in handles.items():
            if r.adjusted(-3, -3, 3, 3).contains(local_pos):
                return mode

        if alt and self._get_local_bounds().contains(local_pos):
            return self.MODE_PIVOT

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
        mode = self._hit_test(event.pos(), event.modifiers())
        self._update_cursor(mode)
        show_hints(self.HINTS.get(mode, CANVAS_HINTS))
        super().hoverMoveEvent(event)

    def hoverLeaveEvent(self, event):
        show_hints(CANVAS_HINTS)
        super().hoverLeaveEvent(event)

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
        elif mode in (self.MODE_ROTATE, self.MODE_PIVOT, self.MODE_VERTEX, self.MODE_VERTEX_ADD, self.MODE_VERTEX_REMOVE):
            self.setCursor(Qt.PointingHandCursor)
        else:
            self.setCursor(Qt.ArrowCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.layer:
            self._active_mode = self._hit_test(event.pos(), event.modifiers())
            if self._active_mode != self.MODE_NONE:
                self._drag_start = self._to_parent(event.scenePos())
                self._initial_pos = (self.layer.x, self.layer.y)
                self._initial_scale = (self.layer.scale_x, self.layer.scale_y)
                self._initial_rotation = self.layer.rotation
                self._initial_bounds = self._get_local_bounds()
                self._initial_frame = self.layer.frame_size(*self._doc_size())
                self._initial_pivot = self.layer.pivot_in_parent(*self._doc_size())
                self._initial_local_to_doc = self.layer.local_to_parent(*self._doc_size())

                # Angle around the pivot for rotation
                dx = self._drag_start.x() - self._initial_pivot.x()
                dy = self._drag_start.y() - self._initial_pivot.y()
                self._initial_mouse_angle = math.degrees(math.atan2(dy, dx))
                self._has_moved = False
                self._start_vertex_edit()
                event.accept()
                return
        super().mousePressEvent(event)

    def _start_vertex_edit(self):
        """Add and remove happen on press; an edge press without Shift moves the layer."""
        if self._active_mode == self.MODE_EDGE:
            self._active_mode = self.MODE_MOVE_FREE
            return
        property_name = getattr(type(self.layer), "VERTEX_PROPERTY", "")
        if self._active_mode == self.MODE_VERTEX_ADD:
            points = [list(point) for point in getattr(self.layer, property_name)]
            self._vertex_index += 1
            points.insert(self._vertex_index, self._vertex_fraction(self._drag_start))
            self._set_vertices(points)
            self._active_mode, self._has_moved = self.MODE_VERTEX, True
        elif self._active_mode == self.MODE_VERTEX_REMOVE:
            points = [list(point) for point in getattr(self.layer, property_name)]
            if len(points) > 3:  # removed on press; the release commits it
                del points[self._vertex_index]
                self._set_vertices(points)
                self._has_moved = True

    def mouseMoveEvent(self, event):
        if self._active_mode == self.MODE_NONE or not self.layer:
            super().mouseMoveEvent(event)
            return
        if self._active_mode == self.MODE_VERTEX_REMOVE:
            return  # the press already removed it

        cur = self._to_parent(event.scenePos())
        delta = cur - self._drag_start
        self._has_moved = True

        if self._active_mode in (self.MODE_MOVE_FREE, self.MODE_MOVE_X, self.MODE_MOVE_Y):
            rot_rad = math.radians(self.layer.rotation)
            if self._active_mode == self.MODE_MOVE_FREE:
                offset = QPointF(delta)
            else:
                axis = (QPointF(math.cos(rot_rad), math.sin(rot_rad)) if self._active_mode == self.MODE_MOVE_X
                        else QPointF(-math.sin(rot_rad), math.cos(rot_rad)))
                offset = axis * (delta.x() * axis.x() + delta.y() * axis.y())

            # Snap the content box (its center and edges), not the pivot.
            box = self._initial_bounds
            center0 = self._initial_pivot + box.center()
            target = center0 + offset
            unrotated = abs(self.layer.rotation) < 1e-2
            if self._snaps() and (self._active_mode == self.MODE_MOVE_FREE or unrotated):
                view_scale = self.canvas_view.get_zoom_factor() if hasattr(self.canvas_view, "get_zoom_factor") else 1.0
                snapped_scene, guides = self.canvas_view.snapping_engine.snap_translation(
                    self._parent_to_scene.map(target), abs(box.width()) / 2.0, abs(box.height()) / 2.0,
                    self.canvas_view.layer_tree, self.layer,
                    view_scale=view_scale,
                    disabled=bool(event.modifiers() & Qt.ControlModifier),
                )
                snapped = self._to_parent(snapped_scene)
                if self._active_mode == self.MODE_MOVE_X:
                    target.setX(snapped.x())
                    guides = [g for g in guides if g.orientation == "V"]
                elif self._active_mode == self.MODE_MOVE_Y:
                    target.setY(snapped.y())
                    guides = [g for g in guides if g.orientation == "H"]
                else:
                    target = snapped
                if hasattr(self.canvas_view, "snap_indicator"):
                    self.canvas_view.snap_indicator.set_guides(guides)
            offset = target - center0
            self.layer.set_position(round(self._initial_pos[0] + offset.x(), 1), round(self._initial_pos[1] + offset.y(), 1))

        elif self._active_mode == self.MODE_VERTEX:
            points = [list(point) for point in getattr(self.layer, type(self.layer).VERTEX_PROPERTY)]
            points[self._vertex_index] = self._vertex_fraction(cur)
            self._set_vertices(points)

        elif self._active_mode == self.MODE_PIVOT:
            # Move the pivot under the mouse without moving the image.
            doc_w, doc_h = self._doc_size()
            frame_w, frame_h = self.layer.frame_size(doc_w, doc_h)
            if frame_w > 0 and frame_h > 0:
                frame_point = self._initial_local_to_doc.inverted()[0].map(cur)
                self.layer.pivot = [round(frame_point.x() / frame_w, 4), round(frame_point.y() / frame_h, 4)]
                self.layer.x, self.layer.y = self._initial_pos
                drift = cur - self.layer.pivot_in_parent(doc_w, doc_h)
                self.layer.set_position(round(self.layer.x + drift.x(), 2), round(self.layer.y + drift.y(), 2))

        elif self._active_mode == self.MODE_ROTATE:
            dx = cur.x() - self._initial_pivot.x()
            dy = cur.y() - self._initial_pivot.y()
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

            box = self._initial_bounds
            w0, h0 = box.width(), box.height()

            # Transform delta into layer's initial unrotated coordinate frame
            rot_rad = math.radians(self._initial_rotation)
            cos_r, sin_r = math.cos(rot_rad), math.sin(rot_rad)
            local_dx = delta.x() * cos_r + delta.y() * sin_r
            local_dy = -delta.x() * sin_r + delta.y() * cos_r

            scale_from_center = bool(event.modifiers() & Qt.AltModifier)
            is_corner = (sign_x != 0.0 and sign_y != 0.0)
            preserve_aspect = is_corner or bool(event.modifiers() & Qt.ShiftModifier)
            # The point that stays put, in gizmo coordinates (pivot at the origin).
            fixed = QPointF(
                box.center().x() if scale_from_center or sign_x == 0.0 else (box.left() if sign_x > 0 else box.right()),
                box.center().y() if scale_from_center or sign_y == 0.0 else (box.top() if sign_y > 0 else box.bottom()),
            )
            span_factor = 2.0 if scale_from_center else 1.0

            new_w = max(2.0, w0 + span_factor * sign_x * local_dx) if sign_x != 0.0 else w0
            new_h = max(2.0, h0 + span_factor * sign_y * local_dy) if sign_y != 0.0 else h0
            if preserve_aspect and w0 > 0 and h0 > 0:
                scale_factor = max(new_w / w0, new_h / h0)
                new_w = max(2.0, w0 * scale_factor)
                new_h = max(2.0, h0 * scale_factor)

            scale_guides = []
            view_scale = self.canvas_view.get_zoom_factor() if hasattr(self.canvas_view, "get_zoom_factor") else 1.0
            bypass_snap = bool(event.modifiers() & Qt.ControlModifier)
            # Snap the moving edge to targets if unrotated
            if abs(self.layer.rotation) < 1e-2 and self._snaps() and not bypass_snap:
                fixed_scene = self._parent_to_scene.map(self._initial_pivot + fixed)
                snapped_w, snapped_h = new_w, new_h
                had_snap_x, had_snap_y = False, False

                if sign_x != 0.0:
                    moving_x = fixed_scene.x() + sign_x * new_w / span_factor
                    snapped_x, gx = self.canvas_view.snapping_engine.snap_scale_edge(
                        moving_x, is_horizontal_axis=True, layer_tree=self.canvas_view.layer_tree,
                        active_layer=self.layer, view_scale=view_scale
                    )
                    if gx:
                        snapped_w = max(2.0, abs(snapped_x - fixed_scene.x()) * span_factor)
                        scale_guides.append(gx)
                        had_snap_x = True

                if sign_y != 0.0:
                    moving_y = fixed_scene.y() + sign_y * new_h / span_factor
                    snapped_y, gy = self.canvas_view.snapping_engine.snap_scale_edge(
                        moving_y, is_horizontal_axis=False, layer_tree=self.canvas_view.layer_tree,
                        active_layer=self.layer, view_scale=view_scale
                    )
                    if gy:
                        snapped_h = max(2.0, abs(snapped_y - fixed_scene.y()) * span_factor)
                        scale_guides.append(gy)
                        had_snap_y = True

                if preserve_aspect and w0 > 0 and h0 > 0:
                    if had_snap_x:
                        new_w = snapped_w
                        new_h = max(2.0, new_w * (h0 / w0))
                    elif had_snap_y:
                        new_h = snapped_h
                        new_w = max(2.0, new_h * (w0 / h0))
                else:
                    if had_snap_x:
                        new_w = snapped_w
                    if had_snap_y:
                        new_h = snapped_h

            if w0 > 0 and h0 > 0:
                factor_x, factor_y = self._resize(new_w / w0, new_h / h0)
                # The box grows around the pivot, so the fixed point would move from
                # `fixed` to `fixed * factor`; shift the position to put it back.
                shift_x = fixed.x() * (1.0 - factor_x)
                shift_y = fixed.y() * (1.0 - factor_y)
                self.layer.set_position(
                    round(self._initial_pos[0] + shift_x * cos_r - shift_y * sin_r, 1),
                    round(self._initial_pos[1] + shift_x * sin_r + shift_y * cos_r, 1),
                )

            if hasattr(self.canvas_view, "snap_indicator"):
                self.canvas_view.snap_indicator.set_guides(scale_guides)

        self.update_geometry()
        if hasattr(self.canvas_view, "crop_overlay"):
            self.canvas_view.crop_overlay.update_overlay()
        event.accept()

    def _resize(self, factor_x: float, factor_y: float) -> tuple[float, float]:
        """Grow the layer's box by the factors: its frame (width / height, so content stays
        sharp) when the layer owns it, else its scale. An axis stretched between anchors
        has no frame size of its own, so there scale multiplies the span. Returns the
        factors applied (frames are whole pixels)."""
        layer = self.layer
        init_sx, init_sy = self._initial_scale
        if not layer.FRAME_RESIZABLE:
            layer.set_scale(round(init_sx * factor_x, 3), round(init_sy * factor_y, 3))
            return factor_x, factor_y
        frame_w, frame_h = self._initial_frame
        stretched_x = layer.anchor_min[0] != layer.anchor_max[0]
        stretched_y = layer.anchor_min[1] != layer.anchor_max[1]
        new_frame_w = frame_w if stretched_x else max(1, round(frame_w * factor_x))
        new_frame_h = frame_h if stretched_y else max(1, round(frame_h * factor_y))
        layer.resize_frame(new_frame_w, new_frame_h)
        layer.set_scale(round(init_sx * factor_x, 3) if stretched_x else init_sx,
                        round(init_sy * factor_y, 3) if stretched_y else init_sy)
        return (factor_x if stretched_x else new_frame_w / frame_w,
                factor_y if stretched_y else new_frame_h / frame_h)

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

            mode = self._hit_test(event.pos(), event.modifiers())
            self._update_cursor(mode)
            show_hints(self.HINTS.get(mode, CANVAS_HINTS))
            event.accept()
            return
        super().mouseReleaseEvent(event)


def _distance_to_segment(point: QPointF, start: QPointF, end: QPointF) -> float:
    edge = end - start
    length_squared = QPointF.dotProduct(edge, edge)
    along = 0.0 if length_squared <= 0.0 else max(0.0, min(1.0, QPointF.dotProduct(point - start, edge) / length_squared))
    return QLineF(point, start + edge * along).length()
