"""
SLIP Guides Layer: Non-destructive Composition Guides as a Canvas Layer.
Supports Rule of Thirds, Golden Ratio, Golden Spiral, Diagonals, Harmonic Armature, and Center Cross.
Always renders on top of the image layer stack.
"""

from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QImage, QPainter, QColor, QPen, QPainterPath
from slip.layers.base_layer import BaseLayer
from slip.layers.properties import Prop


class GuidesLayer(BaseLayer):
    """Composition Guides layer rendering golden spirals, rule of thirds, diagonals, etc."""

    LAYER_TYPE = "guides"
    MENU_PARENT = ("&Layer",)
    MENU_LABEL = "&Composition Guides"
    # Normal layer rendering in stack order so composition guides apply at that point in the stack
    always_on_top = False

    PROPERTIES = (
        Prop("show_rule_of_thirds", "bool", True, "Draw the rule-of-thirds grid.",
             label="Thirds", check_text="Rule of Thirds", section="Composition Guides"),
        Prop("show_third_points", "bool", True, "Mark the four thirds focal points.",
             label="Points", check_text="Thirds Focal Points"),
        Prop("show_golden_ratio", "bool", False, "Draw the golden ratio (phi) grid.",
             label="Phi Grid", check_text="Golden Ratio (Phi Grid)"),
        Prop("show_golden_spiral", "bool", False, "Draw the golden (Fibonacci) spiral.",
             label="Spiral", check_text="Golden Spiral (Fibonacci)"),
        Prop("spiral_orientation", "choice", "Top-Left", "Corner the golden spiral starts from.",
             choices=("Top-Left", "Top-Right", "Bottom-Left", "Bottom-Right"), label="Spiral Origin"),
        Prop("show_center_cross", "bool", False, "Draw a cross through the center.",
             label="Center", check_text="Center Cross"),
        Prop("show_diagonals", "bool", False, "Draw the harmonic diagonals.",
             label="Diagonals", check_text="Harmonic Diagonals"),
        Prop("show_harmonic_armature", "bool", False, "Draw the harmonic armature.",
             label="Armature", check_text="Harmonic Armature"),
        Prop("guide_color", "color", "#4A9EFF", "Color of the guide lines.", label="Color", section="Guide Style"),
        Prop("line_style", "choice", "Solid", "Stroke style of the guide lines.", choices=("Solid", "Dashed", "Dotted")),
        Prop("line_width", "int", 1, "Guide line thickness in pixels.", min=1, max=10, step=1),
    )

    ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" width="16" height="16">
  <rect x="1.5" y="1.5" width="13" height="13" rx="1.5" fill="none" stroke="#4A9EFF" stroke-width="1.2"/>
  <line x1="5.8" y1="1.5" x2="5.8" y2="14.5" stroke="#4A9EFF" stroke-width="0.9" stroke-dasharray="1.5 1"/>
  <line x1="10.2" y1="1.5" x2="10.2" y2="14.5" stroke="#4A9EFF" stroke-width="0.9" stroke-dasharray="1.5 1"/>
  <line x1="1.5" y1="5.8" x2="14.5" y2="5.8" stroke="#4A9EFF" stroke-width="0.9" stroke-dasharray="1.5 1"/>
  <line x1="1.5" y1="10.2" x2="14.5" y2="10.2" stroke="#4A9EFF" stroke-width="0.9" stroke-dasharray="1.5 1"/>
</svg>"""

    def __init__(self, name="Guides", **kwargs):
        super().__init__(name=name)
        self.show_rule_of_thirds = kwargs.get("show_rule_of_thirds", True)
        self.show_third_points = kwargs.get("show_third_points", True)
        self.show_golden_ratio = kwargs.get("show_golden_ratio", False)
        self.show_golden_spiral = kwargs.get("show_golden_spiral", False)
        self.spiral_orientation = kwargs.get("spiral_orientation", "Top-Left")
        self.show_center_cross = kwargs.get("show_center_cross", False)
        self.show_diagonals = kwargs.get("show_diagonals", False)
        self.show_harmonic_armature = kwargs.get("show_harmonic_armature", False)
        self.guide_color = QColor(kwargs.get("guide_color", "#4A9EFF"))
        self.line_style = kwargs.get("line_style", "Solid")
        self.line_width = kwargs.get("line_width", 1)

    @classmethod
    def create_layer(cls, parent=None) -> "GuidesLayer":
        return cls()

    def parent_image(self, width: int, height: int) -> QImage:
        """The guides over a transparent image of the parent's size, their opacity included."""
        image = QImage(width, height, QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        self._draw_guides(image)
        return image

    def _draw_guides(self, target: QImage):
        """Draw the guidelines onto `target`, their opacity included."""
        w = target.width()
        h = target.height()
        if w <= 0 or h <= 0:
            return

        painter = QPainter(target)
        painter.setRenderHint(QPainter.Antialiasing)

        c = QColor(self.guide_color)
        c.setAlphaF(max(0.01, min(1.0, self.opacity)))

        qt_style = Qt.SolidLine
        if self.line_style == "Dashed":
            qt_style = Qt.DashLine
        elif self.line_style == "Dotted":
            qt_style = Qt.DotLine

        pen = QPen(c, float(self.line_width), qt_style)
        pen.setCosmetic(True)
        painter.setPen(pen)

        fw, fh = float(w), float(h)

        # 1. Rule of Thirds
        if self.show_rule_of_thirds:
            x1, x2 = fw / 3.0, 2.0 * fw / 3.0
            y1, y2 = fh / 3.0, 2.0 * fh / 3.0

            painter.drawLine(QPointF(x1, 0), QPointF(x1, fh))
            painter.drawLine(QPointF(x2, 0), QPointF(x2, fh))
            painter.drawLine(QPointF(0, y1), QPointF(fw, y1))
            painter.drawLine(QPointF(0, y2), QPointF(fw, y2))

            if self.show_third_points:
                pt_pen = QPen(c, float(self.line_width) + 0.5, Qt.SolidLine)
                pt_pen.setCosmetic(True)
                painter.setPen(pt_pen)
                r = 4.0
                for pt in [QPointF(x1, y1), QPointF(x2, y1), QPointF(x1, y2), QPointF(x2, y2)]:
                    painter.drawEllipse(pt, r, r)
                    painter.drawLine(QPointF(pt.x() - r - 2, pt.y()), QPointF(pt.x() + r + 2, pt.y()))
                    painter.drawLine(QPointF(pt.x(), pt.y() - r - 2), QPointF(pt.x(), pt.y() + r + 2))
                painter.setPen(pen)

        # 2. Golden Ratio (Phi Grid: 1 : 0.618 : 1 => ~0.382 and ~0.618)
        if self.show_golden_ratio:
            phi = 0.6180339887
            inv_phi = 1.0 - phi  # ~0.381966
            gx1, gx2 = inv_phi * fw, phi * fw
            gy1, gy2 = inv_phi * fh, phi * fh

            phi_pen = QPen(pen)
            phi_pen.setStyle(Qt.DashDotLine)
            painter.setPen(phi_pen)
            painter.drawLine(QPointF(gx1, 0), QPointF(gx1, fh))
            painter.drawLine(QPointF(gx2, 0), QPointF(gx2, fh))
            painter.drawLine(QPointF(0, gy1), QPointF(fw, gy1))
            painter.drawLine(QPointF(0, gy2), QPointF(fw, gy2))
            painter.setPen(pen)

        # 3. Center Cross
        if self.show_center_cross:
            cx, cy = fw / 2.0, fh / 2.0
            painter.drawLine(QPointF(cx, 0), QPointF(cx, fh))
            painter.drawLine(QPointF(0, cy), QPointF(fw, cy))

        # 4. Harmonic Diagonals
        if self.show_diagonals:
            painter.drawLine(QPointF(0, 0), QPointF(fw, fh))
            painter.drawLine(QPointF(0, fh), QPointF(fw, 0))

        # 5. Harmonic Armature (Breton Reciprocal Diagonals)
        if self.show_harmonic_armature:
            painter.drawLine(QPointF(0, 0), QPointF(fw, fh))
            painter.drawLine(QPointF(0, fh), QPointF(fw, 0))
            painter.drawLine(QPointF(fw / 2.0, 0), QPointF(0, fh / 2.0))
            painter.drawLine(QPointF(fw / 2.0, 0), QPointF(fw, fh / 2.0))
            painter.drawLine(QPointF(fw / 2.0, fh), QPointF(0, fh / 2.0))
            painter.drawLine(QPointF(fw / 2.0, fh), QPointF(fw, fh / 2.0))

        # 6. Golden Spiral (Fibonacci Logarithmic Spiral)
        if self.show_golden_spiral:
            spiral_pen = QPen(c, float(self.line_width) + 0.5, Qt.SolidLine)
            spiral_pen.setCosmetic(True)
            painter.setPen(spiral_pen)
            self._draw_spiral(painter, fw, fh)

        painter.end()

    def _draw_spiral(self, painter: QPainter, w: float, h: float):
        rx, ry, rw, rh = 0.0, 0.0, w, h
        ori = self.spiral_orientation
        flip_x = "Right" in ori
        flip_y = "Bottom" in ori

        path = QPainterPath()
        first = True

        for step in range(8):
            phi = 0.6180339887
            mod = step % 4
            if mod == 0:
                cut = rw * (1.0 - phi)
                sq_rect = QRectF(rx + rw - cut, ry, cut, cut) if flip_x else QRectF(rx, ry, cut, cut)
                rx = rx if flip_x else rx + cut
                rw -= cut
                start_ang, span_ang = (0, 90) if flip_x else (180, -90)
            elif mod == 1:
                cut = rh * (1.0 - phi)
                sq_rect = QRectF(rx, ry + rh - cut, rw, cut) if flip_y else QRectF(rx, ry, rw, cut)
                ry = ry if flip_y else ry + cut
                rh -= cut
                start_ang, span_ang = (270, 90) if flip_y else (90, -90)
            elif mod == 2:
                cut = rw * (1.0 - phi)
                sq_rect = QRectF(rx, ry, cut, rh) if flip_x else QRectF(rx + rw - cut, ry, cut, rh)
                rw -= cut
                start_ang, span_ang = (180, 90) if flip_x else (0, -90)
            else:
                cut = rh * (1.0 - phi)
                sq_rect = QRectF(rx, ry, rw, cut) if flip_y else QRectF(rx, ry + rh - cut, rw, cut)
                rh -= cut
                start_ang, span_ang = (90, 90) if flip_y else (270, -90)

            arc_rect = QRectF(sq_rect.x(), sq_rect.y(), sq_rect.width() * 2, sq_rect.height() * 2)
            if first:
                path.arcMoveTo(arc_rect, start_ang)
                first = False
            path.arcTo(arc_rect, start_ang, span_ang)

        painter.drawPath(path)
