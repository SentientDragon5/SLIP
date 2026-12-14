"""
SLIP Snapping Engine: Magnetic alignment and visual guidelines.
Supports center, edge, and corner snapping for translation, scale, and rotation
against canvas document bounds, other layer bounds, and composition guides.
"""

from dataclasses import dataclass
from collections.abc import Sequence

from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QPainter, QColor, QPen, QBrush
from PySide6.QtWidgets import QGraphicsItem
from slip.layers.base_layer import BaseLayer
from slip.layers.transform_layer import TransformLayer
from slip.layers.guides_layer import GuidesLayer


COLOR_SNAP_CYAN = "#00E5FF"


@dataclass
class SnapGuide:
    """A visual magnetic alignment guide line to be rendered on canvas."""
    orientation: str  # 'V' (vertical line at X) or 'H' (horizontal line at Y)
    pos: float        # Coordinate on the perpendicular axis (X if 'V', Y if 'H')
    start: float      # Start coordinate along the parallel axis
    end: float        # End coordinate along the parallel axis
    target_type: str  # 'canvas', 'layer', 'guide'
    label: str = ""   # e.g. "Center", "Edge", "Guide"


class SnapIndicatorItem(QGraphicsItem):
    """QGraphicsItem overlay rendering cyan magnetic snap guidelines across the scene."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setZValue(998)  # Just under the gizmo (1000)
        self.setVisible(False)
        self._guides: list[SnapGuide] = []
        self._bounds = QRectF(-100000, -100000, 200000, 200000)

    def boundingRect(self) -> QRectF:
        return self._bounds

    def set_guides(self, guides: list[SnapGuide]):
        self._guides = guides
        if guides:
            self.setVisible(True)
            self.update()
        else:
            self.clear()

    def clear(self):
        if self._guides or self.isVisible():
            self._guides = []
            self.setVisible(False)
            self.update()

    def paint(self, painter: QPainter, option, widget=None):
        if not self._guides:
            return

        painter.setRenderHint(QPainter.Antialiasing)

        # Electric Cyan styling
        line_color = QColor(COLOR_SNAP_CYAN)
        pen = QPen(line_color, 1.2, Qt.DashLine)
        pen.setCosmetic(True)
        painter.setPen(pen)

        marker_brush = QBrush(line_color)

        for g in self._guides:
            p1, p2 = QPointF(), QPointF()
            if g.orientation == "V":
                p1 = QPointF(g.pos, g.start)
                p2 = QPointF(g.pos, g.end)
            else:
                p1 = QPointF(g.start, g.pos)
                p2 = QPointF(g.end, g.pos)

            painter.drawLine(p1, p2)

            # Draw small diamond tick markers at start, mid, end
            painter.setBrush(marker_brush)
            mid = QPointF((p1.x() + p2.x()) / 2.0, (p1.y() + p2.y()) / 2.0)
            for pt in (p1, mid, p2):
                painter.drawRect(QRectF(pt.x() - 2.5, pt.y() - 2.5, 5.0, 5.0))


class SnappingEngine:
    """Core mathematical snapping engine for Translation, Scale, and Rotation."""

    SNAP_DISTANCE_PX = 9.0  # Screen pixel threshold
    ROTATION_SNAP_TOLERANCE_DEG = 3.5  # Magnetic degrees tolerance for angle snapping

    def __init__(self):
        self.enabled = True

    # -------------------------------------------------------------------------
    # Target Collection
    # -------------------------------------------------------------------------

    def collect_targets(
        self,
        layer_tree,
        moving_layers: Sequence[BaseLayer] = ()
    ) -> tuple[list[tuple[float, str, str]], list[tuple[float, str, str]]]:
        """Collect all horizontal (Y) and vertical (X) snap candidate lines, from everything
        but `moving_layers`.

        Returns:
            (v_targets, h_targets) where each item is (coord, target_type, label)
        """
        v_targets = []
        h_targets = []

        if not layer_tree:
            return v_targets, h_targets

        cw = float(layer_tree.width)
        ch = float(layer_tree.height)

        # 1. Canvas Bounds & Center
        if cw > 0 and ch > 0:
            hw, hh = cw / 2.0, ch / 2.0
            # Vertical targets (X coordinates)
            v_targets.append((0.0, "canvas", "Canvas Center"))
            v_targets.append((-hw, "canvas", "Canvas Left"))
            v_targets.append((hw, "canvas", "Canvas Right"))

            # Horizontal targets (Y coordinates)
            h_targets.append((0.0, "canvas", "Canvas Center"))
            h_targets.append((-hh, "canvas", "Canvas Top"))
            h_targets.append((hh, "canvas", "Canvas Bottom"))

        # 2. Other Visible Layers
        all_layers = layer_tree.all_layers() if hasattr(layer_tree, "all_layers") else []
        for l in all_layers:
            if l in moving_layers or not getattr(l, "visible", True):
                continue

            bounds = l.parent_rect(cw, ch) if isinstance(l, TransformLayer) else None
            if bounds is not None and bounds.width() > 0 and bounds.height() > 0:
                # Scene coordinates: origin at the canvas center.
                lx = bounds.center().x() - cw / 2.0
                ly = bounds.center().y() - ch / 2.0
                l_hw = bounds.width() / 2.0
                l_hh = bounds.height() / 2.0

                v_targets.append((lx, "layer", f"{l.name} Center"))
                v_targets.append((lx - l_hw, "layer", f"{l.name} Left"))
                v_targets.append((lx + l_hw, "layer", f"{l.name} Right"))

                h_targets.append((ly, "layer", f"{l.name} Center"))
                h_targets.append((ly - l_hh, "layer", f"{l.name} Top"))
                h_targets.append((ly + l_hh, "layer", f"{l.name} Bottom"))

            # 3. Composition Guides
            elif isinstance(l, GuidesLayer):
                if getattr(l, "show_rule_of_thirds", False) and cw > 0 and ch > 0:
                    v_targets.append((-cw / 6.0, "guide", "Rule of Thirds"))
                    v_targets.append((cw / 6.0, "guide", "Rule of Thirds"))
                    h_targets.append((-ch / 6.0, "guide", "Rule of Thirds"))
                    h_targets.append((ch / 6.0, "guide", "Rule of Thirds"))

                if getattr(l, "show_golden_ratio", False) and cw > 0 and ch > 0:
                    # Phi = 0.6180339887, offset from center = (phi - 0.5) * cw
                    phi_offset_x = (0.6180339887 - 0.5) * cw
                    phi_offset_y = (0.6180339887 - 0.5) * ch
                    v_targets.append((-phi_offset_x, "guide", "Golden Ratio"))
                    v_targets.append((phi_offset_x, "guide", "Golden Ratio"))
                    h_targets.append((-phi_offset_y, "guide", "Golden Ratio"))
                    h_targets.append((phi_offset_y, "guide", "Golden Ratio"))

        return v_targets, h_targets

    # -------------------------------------------------------------------------
    # Translation Snapping (Center, Edges, Corners)
    # -------------------------------------------------------------------------

    def snap_translation(
        self,
        candidate_pos: QPointF,
        half_w: float,
        half_h: float,
        layer_tree,
        moving_layers: Sequence[BaseLayer],
        view_scale: float = 1.0,
        disabled: bool = False
    ) -> tuple[QPointF, list[SnapGuide]]:
        """Snap a candidate position (center) by testing center and edges against targets."""
        if not self.enabled or disabled or not layer_tree:
            return candidate_pos, []

        threshold = self.SNAP_DISTANCE_PX / max(0.001, view_scale)
        v_targets, h_targets = self.collect_targets(layer_tree, moving_layers)

        cx, cy = candidate_pos.x(), candidate_pos.y()
        guides = []

        # Candidate X points: Center, Left, Right
        x_points = [
            (cx, "Center"),
            (cx - half_w, "Left"),
            (cx + half_w, "Right"),
        ]

        # Find closest X snap
        best_dx = None
        best_x_target = None
        min_dist_x = threshold

        for px, p_lbl in x_points:
            for tx, t_type, t_lbl in v_targets:
                dist = abs(tx - px)
                if dist < min_dist_x:
                    min_dist_x = dist
                    best_dx = tx - px
                    best_x_target = (tx, t_type, f"{t_lbl} -> {p_lbl}")

        snapped_x = cx
        if best_dx is not None:
            snapped_x = cx + best_dx
            tx, t_type, t_lbl = best_x_target
            # Compute vertical guide line span
            doc_h = float(layer_tree.height) if layer_tree.height > 0 else 2000.0
            span_start = min(-doc_h / 2.0, cy - half_h - 100.0)
            span_end = max(doc_h / 2.0, cy + half_h + 100.0)
            guides.append(SnapGuide(
                orientation="V",
                pos=tx,
                start=span_start,
                end=span_end,
                target_type=t_type,
                label=t_lbl
            ))

        # Candidate Y points: Center, Top, Bottom
        y_points = [
            (cy, "Center"),
            (cy - half_h, "Top"),
            (cy + half_h, "Bottom"),
        ]

        # Find closest Y snap
        best_dy = None
        best_y_target = None
        min_dist_y = threshold

        for py, p_lbl in y_points:
            for ty, t_type, t_lbl in h_targets:
                dist = abs(ty - py)
                if dist < min_dist_y:
                    min_dist_y = dist
                    best_dy = ty - py
                    best_y_target = (ty, t_type, f"{t_lbl} -> {p_lbl}")

        snapped_y = cy
        if best_dy is not None:
            snapped_y = cy + best_dy
            ty, t_type, t_lbl = best_y_target
            # Compute horizontal guide line span
            doc_w = float(layer_tree.width) if layer_tree.width > 0 else 2000.0
            span_start = min(-doc_w / 2.0, cx - half_w - 100.0)
            span_end = max(doc_w / 2.0, cx + half_w + 100.0)
            guides.append(SnapGuide(
                orientation="H",
                pos=ty,
                start=span_start,
                end=span_end,
                target_type=t_type,
                label=t_lbl
            ))

        return QPointF(snapped_x, snapped_y), guides

    # -------------------------------------------------------------------------
    # Scale Snapping (Moving Boundary Edges & Corners)
    # -------------------------------------------------------------------------

    def snap_scale_edge(
        self,
        edge_scene_coord: float,
        is_horizontal_axis: bool,  # True = X axis (Left/Right edge), False = Y axis (Top/Bottom edge)
        layer_tree,
        moving_layers: Sequence[BaseLayer],
        view_scale: float = 1.0,
        disabled: bool = False
    ) -> tuple[float, SnapGuide | None]:
        """Snap a moving bounding edge coordinate during interactive scaling."""
        if not self.enabled or disabled or not layer_tree:
            return edge_scene_coord, None

        threshold = self.SNAP_DISTANCE_PX / max(0.001, view_scale)
        v_targets, h_targets = self.collect_targets(layer_tree, moving_layers)
        targets = v_targets if is_horizontal_axis else h_targets

        best_delta = None
        best_target = None
        min_dist = threshold

        for t_pos, t_type, t_lbl in targets:
            dist = abs(t_pos - edge_scene_coord)
            if dist < min_dist:
                min_dist = dist
                best_delta = t_pos - edge_scene_coord
                best_target = (t_pos, t_type, t_lbl)

        if best_delta is not None:
            t_pos, t_type, t_lbl = best_target
            orient = "V" if is_horizontal_axis else "H"
            doc_dim = float(layer_tree.height if is_horizontal_axis else layer_tree.width) or 2000.0
            guide = SnapGuide(
                orientation=orient,
                pos=t_pos,
                start=-doc_dim / 2.0,
                end=doc_dim / 2.0,
                target_type=t_type,
                label=t_lbl
            )
            return t_pos, guide

        return edge_scene_coord, None

    # -------------------------------------------------------------------------
    # Rotation Snapping (Primary Angles & 15-degree Steps)
    # -------------------------------------------------------------------------

    def snap_rotation(
        self,
        raw_deg: float,
        step_deg: float = 15.0,
        force_step: bool = False
    ) -> tuple[float, bool]:
        """Snap rotation angle to cardinal 0, 90, 180, 270 or incremental steps.

        Returns:
            (snapped_degrees, is_snapped)
        """
        # Normalize to [-180, 180]
        deg = (raw_deg + 180.0) % 360.0 - 180.0

        if force_step:
            # When holding modifier or forced: direct rounding to step
            snapped = round(deg / step_deg) * step_deg
            return snapped, True

        # Cardinal primary angles have magnetic snap priority
        cardinals = (0.0, 90.0, -90.0, 180.0, -180.0, 45.0, -45.0, 135.0, -135.0)
        for card in cardinals:
            if abs(deg - card) <= self.ROTATION_SNAP_TOLERANCE_DEG:
                return card, True

        # Secondary 15-degree step magnetic snapping
        nearest_step = round(deg / step_deg) * step_deg
        if abs(deg - nearest_step) <= (self.ROTATION_SNAP_TOLERANCE_DEG * 0.75):
            return nearest_step, True

        return deg, False
