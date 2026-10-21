"""
SLIP Guides Overlay: On-Canvas Composition Guides Renderer.
Renders Rule of Thirds, Golden Ratio (Phi Grid), Golden Spiral (Fibonacci),
Center Cross, and Harmonic Diagonals directly on the canvas viewport.
"""

import math
from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QPainter, QColor, QPen, QBrush, QPainterPath
from PySide6.QtWidgets import QGraphicsItem
from slip.ui.theme import COLOR_HIGHLIGHT


class GuidesOverlayItem(QGraphicsItem):
    """QGraphicsItem rendering non-destructive compositional guidelines within the canvas document bounds."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setZValue(900)  # On top of composite layers, below interactive transform gizmo
        self.setAcceptHoverEvents(False)

        # Settings
        self.enabled = True
        self.show_rule_of_thirds = True
        self.show_third_points = True
        self.show_golden_ratio = False
        self.show_golden_spiral = False
        self.spiral_orientation = "Top-Left"  # "Top-Left", "Top-Right", "Bottom-Left", "Bottom-Right"
        self.show_center_cross = False
        self.show_diagonals = False

        # Appearance
        self.color = QColor(COLOR_HIGHLIGHT)
        self.opacity_val = 0.65
        self.line_style = Qt.DashLine  # Qt.SolidLine or Qt.DashLine
        self.line_width = 1.0

        # Document geometry
        self.doc_width = 0
        self.doc_height = 0

    def set_document_size(self, w: int, h: int):
        """Update document bounds and redraw."""
        if self.doc_width != w or self.doc_height != h:
            self.prepareGeometryChange()
            self.doc_width = w
            self.doc_height = h
            self.update()

    def boundingRect(self) -> QRectF:
        if self.doc_width <= 0 or self.doc_height <= 0:
            return QRectF()
        w, h = float(self.doc_width), float(self.doc_height)
        return QRectF(-w / 2.0 - 2, -h / 2.0 - 2, w + 4, h + 4)

    def paint(self, painter: QPainter, option, widget=None):
        if not self.enabled or self.doc_width <= 0 or self.doc_height <= 0:
            return

        w = float(self.doc_width)
        h = float(self.doc_height)
        left = -w / 2.0
        top = -h / 2.0
        right = w / 2.0
        bottom = h / 2.0

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)

        # Pen setup with opacity
        c = QColor(self.color)
        c.setAlphaF(max(0.05, min(1.0, self.opacity_val)))
        pen = QPen(c, self.line_width, self.line_style)
        pen.setCosmetic(True)  # Crisp 1px line at all zoom levels
        painter.setPen(pen)

        # 1. Rule of Thirds
        if self.show_rule_of_thirds:
            x1 = left + w / 3.0
            x2 = left + 2.0 * w / 3.0
            y1 = top + h / 3.0
            y2 = top + 2.0 * h / 3.0

            # Grid lines
            painter.drawLine(QPointF(x1, top), QPointF(x1, bottom))
            painter.drawLine(QPointF(x2, top), QPointF(x2, bottom))
            painter.drawLine(QPointF(left, y1), QPointF(right, y1))
            painter.drawLine(QPointF(left, y2), QPointF(right, y2))

            # Focal Intersection Points ("Power Points")
            if self.show_third_points:
                pts = [QPointF(x1, y1), QPointF(x2, y1), QPointF(x1, y2), QPointF(x2, y2)]
                pt_pen = QPen(c, 1.5, Qt.SolidLine)
                pt_pen.setCosmetic(True)
                painter.setPen(pt_pen)
                r = 4.0
                for pt in pts:
                    painter.drawEllipse(pt, r, r)
                    # Crosshair tick marks
                    painter.drawLine(QPointF(pt.x() - r - 2, pt.y()), QPointF(pt.x() + r + 2, pt.y()))
                    painter.drawLine(QPointF(pt.x(), pt.y() - r - 2), QPointF(pt.x(), pt.y() + r + 2))
                painter.setPen(pen)

        # 2. Golden Ratio / Phi Grid (1 : 0.618 : 1)
        if self.show_golden_ratio:
            phi = 0.61803398875
            phi_inv = 1.0 - phi  # ~0.381966

            gx1 = left + w * phi_inv
            gx2 = left + w * phi
            gy1 = top + h * phi_inv
            gy2 = top + h * phi

            phi_pen = QPen(c, self.line_width, Qt.DashDotLine)
            phi_pen.setCosmetic(True)
            painter.setPen(phi_pen)

            painter.drawLine(QPointF(gx1, top), QPointF(gx1, bottom))
            painter.drawLine(QPointF(gx2, top), QPointF(gx2, bottom))
            painter.drawLine(QPointF(left, gy1), QPointF(right, gy1))
            painter.drawLine(QPointF(left, gy2), QPointF(right, gy2))
            painter.setPen(pen)

        # 3. Center Crosshair (Horizontal & Vertical Axes)
        if self.show_center_cross:
            cross_pen = QPen(c, self.line_width, Qt.DashLine)
            cross_pen.setCosmetic(True)
            painter.setPen(cross_pen)
            painter.drawLine(QPointF(0, top), QPointF(0, bottom))
            painter.drawLine(QPointF(left, 0), QPointF(right, 0))
            painter.drawEllipse(QPointF(0, 0), 6.0, 6.0)
            painter.setPen(pen)

        # 4. Harmonic Diagonals
        if self.show_diagonals:
            diag_pen = QPen(c, self.line_width, Qt.DotLine)
            diag_pen.setCosmetic(True)
            painter.setPen(diag_pen)
            # Corner-to-corner
            painter.drawLine(QPointF(left, top), QPointF(right, bottom))
            painter.drawLine(QPointF(right, top), QPointF(left, bottom))
            # Harmonic perpendicular lines from corners
            aspect = w / h if h > 0 else 1.0
            painter.setPen(pen)

        # 5. Golden Spiral (Fibonacci)
        if self.show_golden_spiral:
            spiral_pen = QPen(c, 1.5, Qt.SolidLine)
            spiral_pen.setCosmetic(True)
            painter.setPen(spiral_pen)
            self._draw_golden_spiral(painter, left, top, w, h)

        painter.restore()

    def _draw_golden_spiral(self, painter: QPainter, x: float, y: float, w: float, h: float):
        """Draw iterative logarithmic Fibonacci Golden Spiral arcs and subdivisions."""
        phi = 0.61803398875
        curr_x, curr_y, curr_w, curr_h = x, y, w, h

        path = QPainterPath()
        first_point = True

        # Direction cycle: Right, Down, Left, Up based on orientation
        orientations = {
            "Top-Left": 0,
            "Top-Right": 1,
            "Bottom-Right": 2,
            "Bottom-Left": 3,
        }
        step = orientations.get(self.spiral_orientation, 0)

        # Draw 7 recursive golden rectangles and circular arcs
        for i in range(7):
            if curr_w < 4.0 or curr_h < 4.0:
                break

            mode = (step + i) % 4
            if mode == 0:  # Cut square from left, curve from bottom-left to top-right
                sq = min(curr_h, curr_w * phi)
                rect_arc = QRectF(curr_x, curr_y, sq * 2, sq * 2)
                start_angle = 180.0
                curr_x += sq
                curr_w -= sq
            elif mode == 1:  # Cut square from top
                sq = min(curr_w, curr_h * phi)
                rect_arc = QRectF(curr_x + curr_w - sq * 2, curr_y, sq * 2, sq * 2)
                start_angle = 90.0
                curr_y += sq
                curr_h -= sq
            elif mode == 2:  # Cut square from right
                sq = min(curr_h, curr_w * phi)
                rect_arc = QRectF(curr_x + curr_w - sq * 2, curr_y + curr_h - sq * 2, sq * 2, sq * 2)
                start_angle = 0.0
                curr_w -= sq
            else:  # Cut square from bottom
                sq = min(curr_w, curr_h * phi)
                rect_arc = QRectF(curr_x, curr_y + curr_h - sq * 2, sq * 2, sq * 2)
                start_angle = 270.0
                curr_h -= sq

            if first_point:
                path.arcMoveTo(rect_arc, start_angle)
                first_point = False
            path.arcTo(rect_arc, start_angle, -90.0)

        painter.drawPath(path)
