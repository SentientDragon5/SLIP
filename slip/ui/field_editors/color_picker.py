"""
SLIP Blender-Style Color Picker: Compact, professional HSV Color Wheel dialog.
Features:
- Anti-aliased circular HSV color wheel disc with crosshair handle.
- Value/Brightness slider supporting HDR values (> 1.0).
- Alpha slider with transparency checkerboard background.
- Screen Eyedropper tool with live crosshair magnifier.
- Hex code display with alpha (#RRGGBBAA).
- Copy / Paste support (Hex or Color(r, g, b, a) for HDR).
- Seamless YAML serialization and parsing compatibility.
"""

import math
import re
from PySide6.QtCore import Qt, Signal, QPointF, QRectF, QPoint, QEvent
from PySide6.QtGui import (
    QColor, QPainter, QPainterPath, QPen, QBrush, QPixmap, QImage,
    QCursor, QGuiApplication, QClipboard, QFont, QLinearGradient
)
from PySide6.QtWidgets import (
    QWidget, QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QLineEdit, QDoubleSpinBox, QApplication, QFrame,
    QButtonGroup, QMenu
)
from slip.ui.theme import (
    COLOR_BG_PANEL, COLOR_BG_INPUT, COLOR_BG_ELEVATED, COLOR_BG_HOVER,
    COLOR_BORDER, COLOR_BORDER_LIGHT, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY,
    COLOR_TEXT_MUTED, COLOR_HIGHLIGHT, BUTTON_STYLE
)
from slip.ui.icons import get_pixmap


# -----------------------------------------------------------------------------
# Color Data Model Supporting LDR and HDR
# -----------------------------------------------------------------------------

class Color:
    """Rich Color representation supporting LDR (0..1) and HDR (> 1.0) values."""

    def __init__(self, r: float = 0.0, g: float = 0.0, b: float = 0.0, a: float = 1.0):
        self.r = float(r)
        self.g = float(g)
        self.b = float(b)
        self.a = max(0.0, min(1.0, float(a)))

    @property
    def is_hdr(self) -> bool:
        return self.r > 1.0 or self.g > 1.0 or self.b > 1.0

    def redF(self) -> float:
        return self.r

    def greenF(self) -> float:
        return self.g

    def blueF(self) -> float:
        return self.b

    def alphaF(self) -> float:
        return self.a

    def red(self) -> int:
        return int(round(max(0.0, min(1.0, self.r)) * 255.0))

    def green(self) -> int:
        return int(round(max(0.0, min(1.0, self.g)) * 255.0))

    def blue(self) -> int:
        return int(round(max(0.0, min(1.0, self.b)) * 255.0))

    def alpha(self) -> int:
        return int(round(self.a * 255.0))

    def to_qcolor(self) -> QColor:
        """Clamp RGB to [0, 1] and return standard QColor."""
        cr = max(0.0, min(1.0, self.r))
        cg = max(0.0, min(1.0, self.g))
        cb = max(0.0, min(1.0, self.b))
        return QColor.fromRgbF(cr, cg, cb, self.a)

    def to_hex(self, with_alpha: bool = True, include_alpha: bool | None = None) -> str:
        """Hex string representation: #RRGGBBAA or #RRGGBB."""
        if include_alpha is not None:
            with_alpha = include_alpha
        r_i = self.red()
        g_i = self.green()
        b_i = self.blue()
        if with_alpha or self.a < 0.999:
            a_i = self.alpha()
            return f"#{r_i:02X}{g_i:02X}{b_i:02X}{a_i:02X}"
        return f"#{r_i:02X}{g_i:02X}{b_i:02X}"

    def name(self) -> str:
        """Serialization string representation: #RRGGBBAA or Color(r, g, b, a)."""
        if self.is_hdr:
            return f"Color({self.r:.3g}, {self.g:.3g}, {self.b:.3g}, {self.a:.3g})"
        return self.to_hex(with_alpha=self.a < 0.999)

    def copy_string(self) -> str:
        """String to copy to clipboard per user requirement."""
        if self.is_hdr:
            return f"Color({self.r:.3g}, {self.g:.3g}, {self.b:.3g}, {self.a:.3g})"
        return self.to_hex(with_alpha=True)

    def __repr__(self) -> str:
        return f"Color(r={self.r:.3f}, g={self.g:.3f}, b={self.b:.3f}, a={self.a:.3f})"

    def __eq__(self, other) -> bool:
        if isinstance(other, Color):
            return (abs(self.r - other.r) < 1e-4 and abs(self.g - other.g) < 1e-4 and
                    abs(self.b - other.b) < 1e-4 and abs(self.a - other.a) < 1e-4)
        if isinstance(other, QColor):
            return self.to_qcolor() == other
        return False

    @classmethod
    def from_any(cls, val) -> "Color":
        """Parse color from Color, QColor, hex string, HDR string, or list/tuple."""
        if isinstance(val, Color):
            return Color(val.r, val.g, val.b, val.a)
        if isinstance(val, QColor):
            return Color(val.redF(), val.greenF(), val.blueF(), val.alphaF())
        if isinstance(val, (list, tuple)) and len(val) >= 3:
            r = float(val[0])
            g = float(val[1])
            b = float(val[2])
            a = float(val[3]) if len(val) >= 4 else 1.0
            return Color(r, g, b, a)
        if isinstance(val, str):
            s = val.strip()
            # Match Color(1.0, 1.2, 1.2, 0.8)
            hdr_match = re.match(r"Color\s*\(\s*([0-9.\-]+)\s*,\s*([0-9.\-]+)\s*,\s*([0-9.\-]+)(?:\s*,\s*([0-9.\-]+))?\s*\)", s, re.IGNORECASE)
            if hdr_match:
                r = float(hdr_match.group(1))
                g = float(hdr_match.group(2))
                b = float(hdr_match.group(3))
                a = float(hdr_match.group(4)) if hdr_match.group(4) is not None else 1.0
                return Color(r, g, b, a)

            # Match 8-digit hex #RRGGBBAA
            if s.startswith("#") and len(s) == 9:
                try:
                    r = int(s[1:3], 16) / 255.0
                    g = int(s[3:5], 16) / 255.0
                    b = int(s[5:7], 16) / 255.0
                    a = int(s[7:9], 16) / 255.0
                    return Color(r, g, b, a)
                except ValueError:
                    pass

            # Match 6-digit hex #RRGGBB
            if s.startswith("#") and len(s) == 7:
                try:
                    r = int(s[1:3], 16) / 255.0
                    g = int(s[3:5], 16) / 255.0
                    b = int(s[5:7], 16) / 255.0
                    return Color(r, g, b, 1.0)
                except ValueError:
                    pass

            # Fallback to standard QColor
            qc = QColor(s)
            if qc.isValid():
                return Color(qc.redF(), qc.greenF(), qc.blueF(), qc.alphaF())

        return Color(1.0, 1.0, 1.0, 1.0)


# -----------------------------------------------------------------------------
# HSV Conversion Helpers
# -----------------------------------------------------------------------------

def rgb_to_hsv(r: float, g: float, b: float) -> tuple[float, float, float]:
    """Convert RGB (where max can be > 1.0 for HDR) to (Hue [0..360], Saturation [0..1], Value [0..inf])."""
    max_c = max(r, g, b)
    min_c = min(r, g, b)
    v = max_c

    if max_c <= 1e-6:
        return 0.0, 0.0, 0.0

    norm_max = max(1e-6, max_c)
    nr = r / norm_max
    ng = g / norm_max
    nb = b / norm_max
    norm_min = min(nr, ng, nb)
    delta = 1.0 - norm_min

    s = delta
    if s <= 1e-6:
        return 0.0, 0.0, v

    if abs(nr - 1.0) < 1e-6:
        h = (ng - nb) / delta
    elif abs(ng - 1.0) < 1e-6:
        h = 2.0 + (nb - nr) / delta
    else:
        h = 4.0 + (nr - ng) / delta

    h = (h * 60.0) % 360.0
    return h, s, v


def hsv_to_rgb(h: float, s: float, v: float) -> tuple[float, float, float]:
    """Convert (H [0..360], S [0..1], V [0..inf]) to (R, G, B)."""
    h = h % 360.0
    c = s
    x = c * (1.0 - abs((h / 60.0) % 2.0 - 1.0))
    m = 1.0 - c

    if 0.0 <= h < 60.0:
        r1, g1, b1 = c, x, 0.0
    elif 60.0 <= h < 120.0:
        r1, g1, b1 = x, c, 0.0
    elif 120.0 <= h < 180.0:
        r1, g1, b1 = 0.0, c, x
    elif 180.0 <= h < 240.0:
        r1, g1, b1 = 0.0, x, c
    elif 240.0 <= h < 300.0:
        r1, g1, b1 = x, 0.0, c
    else:
        r1, g1, b1 = c, 0.0, x

    r = (r1 + m) * v
    g = (g1 + m) * v
    b = (b1 + m) * v
    return r, g, b


def rgb_to_hsl(r: float, g: float, b: float) -> tuple[float, float, float]:
    """Convert (R, G, B [0..1]) to (H [0..360], S [0..1], L [0..1])."""
    max_c = max(r, g, b)
    min_c = min(r, g, b)
    l = (max_c + min_c) / 2.0
    if max_c == min_c:
        h = s = 0.0
    else:
        d = max_c - min_c
        s = d / (2.0 - max_c - min_c) if l > 0.5 else d / (max_c + min_c)
        if max_c == r:
            h = (g - b) / d + (6.0 if g < b else 0.0)
        elif max_c == g:
            h = (b - r) / d + 2.0
        else:
            h = (r - g) / d + 4.0
        h *= 60.0
    return h % 360.0, s, l


def hsl_to_rgb(h: float, s: float, l: float) -> tuple[float, float, float]:
    """Convert (H [0..360], S [0..1], L [0..1]) to (R, G, B [0..1])."""
    h_norm = (h % 360.0) / 360.0
    if s <= 1e-6:
        return l, l, l

    def hue_to_rgb(p, q, t):
        if t < 0.0: t += 1.0
        if t > 1.0: t -= 1.0
        if t < 1.0 / 6.0: return p + (q - p) * 6.0 * t
        if t < 1.0 / 2.0: return q
        if t < 2.0 / 3.0: return p + (q - p) * (2.0 / 3.0 - t) * 6.0
        return p

    q = l * (1.0 + s) if l < 0.5 else l + s - l * s
    p = 2.0 * l - q
    r = hue_to_rgb(p, q, h_norm + 1.0 / 3.0)
    g = hue_to_rgb(p, q, h_norm)
    b = hue_to_rgb(p, q, h_norm - 1.0 / 3.0)
    return r, g, b


# -----------------------------------------------------------------------------
# Vertical Value Slider Bar (Beside Wheel)
# -----------------------------------------------------------------------------

class ValueBarWidget(QWidget):
    """Vertical Value/Lightness gradient slider bar positioned beside the color wheel."""
    valueChanged = Signal(float)

    def __init__(self, height: int = 140, width: int = 12, parent=None):
        super().__init__(parent)
        self.bar_width = width
        self.bar_height = height
        self.setFixedSize(width, height)
        self.value = 0.5
        self.hue = 0.0
        self.sat = 0.0
        self.mode = "HSL"
        self._is_dragging = False

    def set_val(self, val: float, h: float = 0.0, s: float = 0.0, mode: str = "HSL"):
        self.value = max(0.0, val)
        self.hue = h
        self.sat = s
        self.mode = mode
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        rect = QRectF(1, 1, self.bar_width - 2, self.bar_height - 2)
        grad = QLinearGradient(0, 1, 0, self.bar_height - 2)
        if self.mode == "HSL":
            grad.setColorAt(0.0, QColor("#FFFFFF"))
            mid_r, mid_g, mid_b = hsl_to_rgb(self.hue, self.sat, 0.5)
            grad.setColorAt(0.5, QColor(int(mid_r * 255), int(mid_g * 255), int(mid_b * 255)))
            grad.setColorAt(1.0, QColor("#000000"))
        else:
            top_r, top_g, top_b = hsv_to_rgb(self.hue, self.sat, 1.0)
            grad.setColorAt(0.0, QColor(int(top_r * 255), int(top_g * 255), int(top_b * 255)))
            grad.setColorAt(1.0, QColor("#000000"))

        path = QPainterPath()
        path.addRoundedRect(rect, 3, 3)
        p.fillPath(path, grad)
        p.strokePath(path, QPen(QColor("#1A1A1A"), 1.0))

        clamped_v = min(1.0, max(0.0, self.value))
        hy = (self.bar_height - 8) * (1.0 - clamped_v) + 4
        hx = self.bar_width / 2.0

        p.setPen(QPen(QColor("#000000"), 1.0))
        p.setBrush(QBrush(QColor("#FFFFFF")))
        p.drawEllipse(QPointF(hx, hy), 3.5, 3.5)
        p.end()

    def _update_from_pos(self, y: float):
        fraction = 1.0 - max(0.0, min(1.0, (y - 4) / max(1, self.bar_height - 8)))
        self.value = fraction
        self.update()
        self.valueChanged.emit(self.value)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._is_dragging = True
            pos = event.position() if hasattr(event, "position") else event.pos()
            self._update_from_pos(pos.y())
            event.accept()

    def mouseMoveEvent(self, event):
        if self._is_dragging:
            pos = event.position() if hasattr(event, "position") else event.pos()
            self._update_from_pos(pos.y())
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._is_dragging = False
            event.accept()


# -----------------------------------------------------------------------------
# Slider Import from Field Editors
# -----------------------------------------------------------------------------

from slip.ui.field_editors.slider import Slider


# -----------------------------------------------------------------------------
# Anti-Aliased Interactive Color Wheel
# -----------------------------------------------------------------------------

class ColorWheelWidget(QWidget):
    """Circular HSV Color Wheel disc."""

    colorChanged = Signal(float, float)  # hue (0..360), sat (0..1)

    def __init__(self, size: int = 140, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.wheel_size = size
        self.hue = 0.0
        self.sat = 0.0
        self.val = 1.0
        self._is_dragging = False

        self._wheel_pixmap = None
        self._rebuild_wheel_pixmap()

    def _rebuild_wheel_pixmap(self):
        sz = self.wheel_size
        img = QImage(sz, sz, QImage.Format_ARGB32_Premultiplied)
        img.fill(Qt.transparent)

        radius = sz / 2.0
        center = radius

        for y in range(sz):
            for x in range(sz):
                dx = x - center
                dy = y - center
                dist = math.sqrt(dx * dx + dy * dy)
                if dist <= radius:
                    angle = (math.atan2(-dx, dy) * 180.0 / math.pi) % 360.0
                    sat = dist / radius
                    r, g, b = hsv_to_rgb(angle, sat, 1.0)
                    alpha = 255
                    if dist > radius - 1.0:
                        alpha = int(round(255.0 * max(0.0, radius - dist)))
                    img.setPixelColor(x, y, QColor(int(r * 255), int(g * 255), int(b * 255), alpha))

        self._wheel_pixmap = QPixmap.fromImage(img)

    def set_hsv(self, h: float, s: float, v: float = 1.0):
        self.hue = h % 360.0
        self.sat = max(0.0, min(1.0, s))
        self.val = v
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        if self._wheel_pixmap:
            painter.drawPixmap(0, 0, self._wheel_pixmap)

        radius = self.wheel_size / 2.0
        center = radius

        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor("#1A1A1A"), 1.0))
        painter.drawEllipse(QPointF(center, center), radius - 0.5, radius - 0.5)

        rad_angle = math.radians(self.hue)
        dist = self.sat * (radius - 1.0)
        hx = center - dist * math.sin(rad_angle)
        hy = center + dist * math.cos(rad_angle)

        handle_pos = QPointF(hx, hy)
        painter.setPen(QPen(QColor("#000000"), 1.0))
        painter.setBrush(QBrush(QColor("#FFFFFF")))
        painter.drawEllipse(handle_pos, 3.5, 3.5)
        painter.end()

    def _update_from_pos(self, pos: QPointF):
        radius = self.wheel_size / 2.0
        dx = pos.x() - radius
        dy = pos.y() - radius
        dist = math.sqrt(dx * dx + dy * dy)
        sat = min(1.0, dist / radius)
        angle = (math.atan2(-dx, dy) * 180.0 / math.pi) % 360.0
        self.hue = angle
        self.sat = sat
        self.update()
        self.colorChanged.emit(self.hue, self.sat)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._is_dragging = True
            self._update_from_pos(event.position() if hasattr(event, "position") else event.pos())
            event.accept()

    def mouseMoveEvent(self, event):
        if self._is_dragging:
            self._update_from_pos(event.position() if hasattr(event, "position") else event.pos())
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._is_dragging = False
            event.accept()


# -----------------------------------------------------------------------------
# Eyedropper Screen Grabber Overlay
# -----------------------------------------------------------------------------

class EyedropperOverlay(QWidget):
    """Full-screen interactive overlay capturing exact screen pixels."""

    colorPicked = Signal(Color)

    def __init__(self, parent=None):
        super().__init__(parent, Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setCursor(Qt.CrossCursor)
        self.setMouseTracking(True)
        self._screen_pixmap = None
        self._current_pos = QPoint(0, 0)

    def grab_and_show(self):
        screen = QGuiApplication.primaryScreen()
        if screen:
            self._screen_pixmap = screen.grabWindow(0)
            self.setGeometry(screen.geometry())
        self.showFullScreen()
        self.grabMouse()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        pos = self._current_pos
        lx = pos.x() + 20
        ly = pos.y() + 20

        if lx + 90 > self.width():
            lx = pos.x() - 100
        if ly + 90 > self.height():
            ly = pos.y() - 100

        sample_color = QColor("#000000")
        if self._screen_pixmap:
            img = self._screen_pixmap.toImage()
            if 0 <= pos.x() < img.width() and 0 <= pos.y() < img.height():
                sample_color = img.pixelColor(pos.x(), pos.y())

        loupe_rect = QRectF(lx, ly, 80, 80)
        path = QPainterPath()
        path.addRoundedRect(loupe_rect, 40, 40)

        painter.setBrush(sample_color)
        painter.setPen(QPen(QColor("#FFFFFF"), 2.0))
        painter.drawPath(path)

        badge_rect = QRectF(lx - 10, ly + 86, 100, 18)
        painter.setBrush(QColor("#1A1C23"))
        painter.setPen(QPen(QColor(COLOR_BORDER), 1.0))
        painter.drawRoundedRect(badge_rect, 4, 4)

        painter.setPen(QColor("#FFFFFF"))
        painter.setFont(QApplication.font())
        painter.drawText(badge_rect, Qt.AlignCenter, sample_color.name().upper())
        painter.end()

    def mouseMoveEvent(self, event):
        self._current_pos = event.globalPosition().toPoint() if hasattr(event, "globalPosition") else event.globalPos()
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            pos = event.globalPosition().toPoint() if hasattr(event, "globalPosition") else event.globalPos()
            sample_color = QColor("#000000")
            if self._screen_pixmap:
                img = self._screen_pixmap.toImage()
                if 0 <= pos.x() < img.width() and 0 <= pos.y() < img.height():
                    sample_color = img.pixelColor(pos.x(), pos.y())
            self.releaseMouse()
            self.close()
            self.colorPicked.emit(Color.from_any(sample_color))
            event.accept()
        elif event.button() == Qt.RightButton:
            self.releaseMouse()
            self.close()
            event.accept()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.releaseMouse()
            self.close()
            event.accept()


# -----------------------------------------------------------------------------
# Color Picker Dialog
# -----------------------------------------------------------------------------

class ColorPickerDialog(QDialog):
    """Compact HSV/HSL/RGB Color Picker Popup."""

    colorChanged = Signal(Color)

    def __init__(self, initial_color=None, parent=None):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet("""
            QDialog {
                background-color: #282828;
                border: 1px solid #1C1C1C;
                border-radius: 5px;
            }
        """)
        self.setFixedWidth(190)

        # Internal state
        self.current_color = Color.from_any(initial_color or Color(1.0, 1.0, 1.0, 1.0))
        self.hue, self.sat_hsv, self.val = rgb_to_hsv(self.current_color.r, self.current_color.g, self.current_color.b)
        h_hsl, self.sat_hsl, self.lit = rgb_to_hsl(self.current_color.r, self.current_color.g, self.current_color.b)
        self.alpha = self.current_color.a
        self.mode = "HSL"  # Default to HSL like Blender
        self._updating = False

        self._build_ui()
        self._set_mode("HSL")
        self._sync_ui()

    def _build_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(8, 8, 8, 8)
        main_layout.setSpacing(6)

        # 1. Top Section: Wheel + Vertical Value Gradient Bar
        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(6)
        top_row.setAlignment(Qt.AlignCenter)

        self.wheel = ColorWheelWidget(size=140, parent=self)
        self.wheel.colorChanged.connect(self._on_wheel_changed)
        top_row.addWidget(self.wheel)

        self.val_bar = ValueBarWidget(height=140, width=12, parent=self)
        self.val_bar.valueChanged.connect(self._on_val_bar_changed)
        top_row.addWidget(self.val_bar)
        main_layout.addLayout(top_row)

        # 2. Middle Section: Segmented Mode Selector [ RGB | HSL | Hex ]
        seg_layout = QHBoxLayout()
        seg_layout.setContentsMargins(0, 0, 0, 0)
        seg_layout.setSpacing(0)

        self.btn_rgb = QPushButton("RGB", self)
        self.btn_hsl = QPushButton("HSL", self)
        self.btn_hex = QPushButton("Hex", self)

        for btn in (self.btn_rgb, self.btn_hsl, self.btn_hex):
            btn.setFixedHeight(20)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFocusPolicy(Qt.NoFocus)

        self.btn_rgb.clicked.connect(lambda: self._set_mode("RGB"))
        self.btn_hsl.clicked.connect(lambda: self._set_mode("HSL"))
        self.btn_hex.clicked.connect(lambda: self._set_mode("Hex"))

        seg_layout.addWidget(self.btn_rgb, 1)
        seg_layout.addWidget(self.btn_hsl, 1)
        seg_layout.addWidget(self.btn_hex, 1)
        main_layout.addLayout(seg_layout)

        # 3. Bottom Section: Sliders + Eyedropper Button
        bottom_row = QHBoxLayout()
        bottom_row.setContentsMargins(0, 0, 0, 0)
        bottom_row.setSpacing(4)

        # Left: Sliders stack container
        self.sliders_container = QWidget(self)
        self.sliders_layout = QVBoxLayout(self.sliders_container)
        self.sliders_layout.setContentsMargins(0, 0, 0, 0)
        self.sliders_layout.setSpacing(1)

        # HSL sliders (stacked, top slider has rounded top corners)
        self.sl_h = Slider("H", 0.0, 1.0, 0.0, corner_mode="top", parent=self.sliders_container)
        self.sl_s = Slider("S", 0.0, 1.0, 0.0, corner_mode="none", parent=self.sliders_container)
        self.sl_l = Slider("L", 0.0, 1.0, 0.5, corner_mode="none", parent=self.sliders_container)

        # RGB sliders (stacked, top slider has rounded top corners)
        self.sl_r = Slider("R", 0.0, 10.0, 1.0, corner_mode="top", parent=self.sliders_container)
        self.sl_g = Slider("G", 0.0, 10.0, 1.0, corner_mode="none", parent=self.sliders_container)
        self.sl_b = Slider("B", 0.0, 10.0, 1.0, corner_mode="none", parent=self.sliders_container)

        # Hex line edit
        self.hex_edit = QLineEdit(self.sliders_container)
        self.hex_edit.setFixedHeight(18)
        self.hex_edit.setPlaceholderText("#RRGGBBAA")
        self.hex_edit.setStyleSheet("""
            QLineEdit {
                background-color: #545454;
                color: #FFFFFF;
                border: 1px solid #383838;
                border-top-left-radius: 3px;
                border-top-right-radius: 3px;
                border-bottom-left-radius: 0px;
                border-bottom-right-radius: 0px;
                padding: 1px 4px;
                font-size: 11px;
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            }
            QLineEdit:focus {
                border-color: #4772B3;
            }
        """)
        self.hex_edit.textEdited.connect(self._on_hex_edited)

        # Shared Alpha slider (always on bottom with rounded bottom corners)
        self.sl_a = Slider("A", 0.0, 1.0, 1.0, corner_mode="bottom", parent=self.sliders_container)

        # Connect slider signals
        self.sl_h.valueChanged.connect(self._on_hsl_changed)
        self.sl_s.valueChanged.connect(self._on_hsl_changed)
        self.sl_l.valueChanged.connect(self._on_hsl_changed)

        self.sl_r.valueChanged.connect(self._on_rgb_changed)
        self.sl_g.valueChanged.connect(self._on_rgb_changed)
        self.sl_b.valueChanged.connect(self._on_rgb_changed)

        self.sl_a.valueChanged.connect(self._on_alpha_changed)

        bottom_row.addWidget(self.sliders_container, 1)

        # Right: Pipette / Eyedropper Button
        eyedrop_col = QVBoxLayout()
        eyedrop_col.setContentsMargins(0, 0, 0, 0)
        eyedrop_col.setSpacing(0)

        self.btn_eyedropper = QPushButton(self)
        self.btn_eyedropper.setFixedSize(22, 37)
        self.btn_eyedropper.setCursor(Qt.PointingHandCursor)
        self.btn_eyedropper.setToolTip("Sample screen color (Eyedropper)\nShortcut: E")
        self.btn_eyedropper.setStyleSheet("""
            QPushButton {
                background-color: #545454;
                border: 1px solid #383838;
                border-radius: 3px;
                padding: 2px;
            }
            QPushButton:hover {
                background-color: #5E5E5E;
                border-color: #4772B3;
            }
            QPushButton:pressed {
                background-color: #3E3E3E;
            }
        """)
        pipette_pix = QPixmap(18, 18)
        pipette_pix.fill(Qt.transparent)
        pp = QPainter(pipette_pix)
        pp.setRenderHint(QPainter.Antialiasing)
        pp.setPen(QPen(QColor("#FFFFFF"), 1.3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))

        pp.drawLine(QPointF(11.5, 5.5), QPointF(6.5, 10.5))
        pp.drawLine(QPointF(13.0, 7.0), QPointF(8.0, 12.0))
        pp.drawLine(QPointF(11.5, 5.5), QPointF(13.5, 3.5))
        pp.drawLine(QPointF(13.0, 7.0), QPointF(15.0, 5.0))
        pp.drawLine(QPointF(13.5, 3.5), QPointF(15.0, 5.0))
        pp.drawLine(QPointF(6.5, 10.5), QPointF(4.0, 14.0))
        pp.drawLine(QPointF(8.0, 12.0), QPointF(4.0, 14.0))
        pp.end()
        self.btn_eyedropper.setIcon(pipette_pix)
        self.btn_eyedropper.clicked.connect(self._start_eyedropper)

        eyedrop_col.addWidget(self.btn_eyedropper, 0, Qt.AlignTop)
        eyedrop_col.addStretch(1)
        bottom_row.addLayout(eyedrop_col)

        main_layout.addLayout(bottom_row)

    def _set_mode(self, mode: str):
        self.mode = mode
        base_style = """
            QPushButton {
                font-size: 11px;
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
                border: 1px solid #383838;
            }
        """
        def get_btn_style(is_active, position):
            bg = "#4772B3" if is_active else "#545454"
            col = "#FFFFFF" if is_active else "#D0D0D0"
            radius_style = ""
            if position == "left":
                radius_style = "border-top-left-radius: 3px; border-bottom-left-radius: 3px; border-right: none;"
            elif position == "right":
                radius_style = "border-top-right-radius: 3px; border-bottom-right-radius: 3px; border-left: none;"
            else:
                radius_style = "border-radius: 0; border-left: none; border-right: none;"
            return base_style + f"""
                QPushButton {{
                    background-color: {bg};
                    color: {col};
                    font-weight: {'600' if is_active else 'normal'};
                    {radius_style}
                }}
                QPushButton:hover {{
                    background-color: {'#527DC2' if is_active else '#5E5E5E'};
                }}
            """

        self.btn_rgb.setStyleSheet(get_btn_style(mode == "RGB", "left"))
        self.btn_hsl.setStyleSheet(get_btn_style(mode == "HSL", "mid"))
        self.btn_hex.setStyleSheet(get_btn_style(mode == "Hex", "right"))

        while self.sliders_layout.count() > 0:
            item = self.sliders_layout.takeAt(0)
            w = item.widget()
            if w:
                w.hide()

        if self.mode == "HSL":
            self.sliders_layout.addWidget(self.sl_h)
            self.sliders_layout.addWidget(self.sl_s)
            self.sliders_layout.addWidget(self.sl_l)
            self.sliders_layout.addWidget(self.sl_a)
            self.sl_h.show()
            self.sl_s.show()
            self.sl_l.show()
            self.sl_a.show()
        elif self.mode == "RGB":
            self.sliders_layout.addWidget(self.sl_r)
            self.sliders_layout.addWidget(self.sl_g)
            self.sliders_layout.addWidget(self.sl_b)
            self.sliders_layout.addWidget(self.sl_a)
            self.sl_r.show()
            self.sl_g.show()
            self.sl_b.show()
            self.sl_a.show()
        else:  # Hex
            self.sliders_layout.addWidget(self.hex_edit)
            self.sliders_layout.addWidget(self.sl_a)
            self.hex_edit.show()
            self.sl_a.show()

        self._sync_ui()

    def _sync_ui(self):
        if self._updating:
            return
        self._updating = True
        try:
            sat_wheel = self.sat_hsl if self.mode == "HSL" else self.sat_hsv
            self.wheel.set_hsv(self.hue, sat_wheel, min(1.0, self.val))
            if self.mode == "HSL":
                self.val_bar.set_val(self.lit, self.hue, self.sat_hsl, mode="HSL")
            else:
                self.val_bar.set_val(self.val, self.hue, self.sat_hsv, mode="HSV")

            self.sl_h.setValue(self.hue / 360.0)
            self.sl_s.setValue(self.sat_hsl)
            self.sl_l.setValue(self.lit)

            self.sl_r.setValue(self.current_color.r)
            self.sl_g.setValue(self.current_color.g)
            self.sl_b.setValue(self.current_color.b)

            self.sl_a.setValue(self.alpha)
            if not self.hex_edit.hasFocus():
                self.hex_edit.setText(self.current_color.to_hex(with_alpha=True))
        finally:
            self._updating = False

    def _on_wheel_changed(self, h: float, s: float):
        if self._updating:
            return
        self.hue = h
        if self.mode == "HSL":
            self.sat_hsl = s
            r, g, b = hsl_to_rgb(self.hue, self.sat_hsl, self.lit)
            self.current_color = Color(r, g, b, self.alpha)
            _, self.sat_hsv, self.val = rgb_to_hsv(r, g, b)
        else:
            self.sat_hsv = s
            r, g, b = hsv_to_rgb(self.hue, self.sat_hsv, self.val)
            self.current_color = Color(r, g, b, self.alpha)
            _, self.sat_hsl, self.lit = rgb_to_hsl(r, g, b)
        self._sync_ui()
        self.colorChanged.emit(self.current_color)

    def _on_val_bar_changed(self, v: float):
        if self._updating:
            return
        if self.mode == "HSL":
            self.lit = v
            r, g, b = hsl_to_rgb(self.hue, self.sat_hsl, self.lit)
            self.current_color = Color(r, g, b, self.alpha)
            _, self.sat_hsv, self.val = rgb_to_hsv(r, g, b)
        else:
            self.val = v
            r, g, b = hsv_to_rgb(self.hue, self.sat_hsv, self.val)
            self.current_color = Color(r, g, b, self.alpha)
            _, self.sat_hsl, self.lit = rgb_to_hsl(r, g, b)
        self._sync_ui()
        self.colorChanged.emit(self.current_color)

    def _on_hsl_changed(self):
        if self._updating:
            return
        self.hue = (self.sl_h.value * 360.0) % 360.0
        self.sat_hsl = self.sl_s.value
        self.lit = self.sl_l.value
        r, g, b = hsl_to_rgb(self.hue, self.sat_hsl, self.lit)
        self.current_color = Color(r, g, b, self.alpha)
        _, self.sat_hsv, self.val = rgb_to_hsv(r, g, b)
        self._sync_ui()
        self.colorChanged.emit(self.current_color)

    def _on_rgb_changed(self):
        if self._updating:
            return
        r = self.sl_r.value
        g = self.sl_g.value
        b = self.sl_b.value
        self.current_color = Color(r, g, b, self.alpha)
        self.hue, self.sat_hsv, self.val = rgb_to_hsv(r, g, b)
        _, self.sat_hsl, self.lit = rgb_to_hsl(r, g, b)
        self._sync_ui()
        self.colorChanged.emit(self.current_color)

    def _on_alpha_changed(self, a: float):
        if self._updating:
            return
        self.alpha = a
        self.current_color.a = a
        self._sync_ui()
        self.colorChanged.emit(self.current_color)

    def _on_hex_edited(self, text: str):
        if self._updating:
            return
        parsed = Color.from_any(text)
        self.current_color = parsed
        self.hue, self.sat_hsv, self.val = rgb_to_hsv(parsed.r, parsed.g, parsed.b)
        _, self.sat_hsl, self.lit = rgb_to_hsl(parsed.r, parsed.g, parsed.b)
        self.alpha = parsed.a
        self._sync_ui()
        self.colorChanged.emit(self.current_color)

    def _copy_color(self):
        text = self.current_color.copy_string()
        cb = QApplication.clipboard()
        if cb:
            cb.setText(text)

    def _paste_color(self):
        cb = QApplication.clipboard()
        if cb:
            txt = cb.text().strip()
            parsed = Color.from_any(txt)
            self.current_color = parsed
            self.hue, self.sat_hsv, self.val = rgb_to_hsv(parsed.r, parsed.g, parsed.b)
            _, self.sat_hsl, self.lit = rgb_to_hsl(parsed.r, parsed.g, parsed.b)
            self.alpha = parsed.a
            self._sync_ui()
            self.colorChanged.emit(self.current_color)

    def _start_eyedropper(self):
        self.hide()
        overlay = EyedropperOverlay()
        def on_picked(col: Color):
            self.current_color = col
            self.hue, self.sat_hsv, self.val = rgb_to_hsv(col.r, col.g, col.b)
            _, self.sat_hsl, self.lit = rgb_to_hsl(col.r, col.g, col.b)
            self.alpha = col.a
            self._sync_ui()
            self.colorChanged.emit(self.current_color)
            self.show()

        overlay.colorPicked.connect(on_picked)
        overlay.grab_and_show()

    def keyPressEvent(self, event):
        if event.modifiers() & Qt.ControlModifier:
            if event.key() == Qt.Key_C:
                self._copy_color()
                event.accept()
                return
            elif event.key() == Qt.Key_V:
                self._paste_color()
                event.accept()
                return
        if event.key() == Qt.Key_E:
            self._start_eyedropper()
            event.accept()
            return
        if event.key() == Qt.Key_Escape:
            self.close()
            event.accept()
            return
        super().keyPressEvent(event)

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu {
                background-color: #282828;
                color: #FFFFFF;
                border: 1px solid #1C1C1C;
                border-radius: 4px;
                padding: 4px;
            }
            QMenu::item:selected {
                background-color: #4772B3;
            }
        """)
        act_copy = menu.addAction("Copy Color (Ctrl+C)")
        act_paste = menu.addAction("Paste Color (Ctrl+V)")
        act_eyedrop = menu.addAction("Eyedropper (E)")
        action = menu.exec(event.globalPos())
        if action == act_copy:
            self._copy_color()
        elif action == act_paste:
            self._paste_color()
        elif action == act_eyedrop:
            self._start_eyedropper()
