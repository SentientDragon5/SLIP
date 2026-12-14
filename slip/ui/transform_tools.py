"""
SLIP Transform Tools: Select (the canvas's own tool, offered whatever is selected) and the
tools of every TransformLayer (Move, Rotate, Scale, Move Pivot).

Select (W) picks layers on the canvas: click one, Shift+click to add, Ctrl+click to
toggle, drag a box, click empty canvas to clear; with one layer selected it shows the
transform gizmo. Move (G), Rotate (R), Scale (S) and Move Pivot change the whole
selection: drag anywhere on the canvas, or press the key to transform by following
the mouse (click or Enter confirms, Esc or right-click cancels). A plain click
without dragging selects, as with Select.

All the math runs in document pixels; `SelectionTransform` maps each layer's change
back into the space it is placed in (the canvas, or the frame of its group).
"""

import math

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QGuiApplication, QPen, QPolygonF, QTransform
from PySide6.QtWidgets import QGraphicsItem, QGraphicsRectItem

from slip.ui.canvas_tools import CanvasTool
from slip.ui.theme import COLOR_HIGHLIGHT

DRAG_THRESHOLD_PIXELS = 4.0  # screen pixels the mouse moves before a press becomes a drag
ROTATION_STEP_DEGREES = 15.0  # Ctrl while rotating


# ---------------------------------------------------------------------------
# Which layers the canvas can pick
# ---------------------------------------------------------------------------

def transformable(layer) -> bool:
    from slip.layers.transform_layer import TransformLayer  # local: TransformLayer declares these tools

    return (isinstance(layer, TransformLayer) and layer.is_valid
            and getattr(type(layer), "SHOW_TRANSFORM_GIZMO", True))


def layer_outline(layer_tree, layer: "TransformLayer") -> QPolygonF:
    """The layer's content box on the document, in document pixels."""
    doc_w, doc_h = float(layer_tree.width), float(layer_tree.height)
    local_to_document = layer.local_to_parent(doc_w, doc_h) * layer_tree.parent_to_document(layer)
    return local_to_document.map(QPolygonF(layer.content_rect(doc_w, doc_h)))


def _shown(layer_tree, layer) -> bool:
    while layer is not None:
        if not layer.visible:
            return False
        layer = layer_tree.parent_group(layer)
    return True


def pickable_layers(layer_tree) -> list["TransformLayer"]:
    """Visible layers with a box on the canvas, top first. Groups are picked through their children."""
    from slip.layers.group_layer import GroupLayer  # local: see transformable

    return [layer for layer in layer_tree.all_layers()
            if transformable(layer) and not isinstance(layer, GroupLayer) and _shown(layer_tree, layer)]


def layer_at(layer_tree, doc_point: QPointF) -> "TransformLayer | None":
    """The top layer whose box holds the document point."""
    return next((layer for layer in pickable_layers(layer_tree)
                 if layer_outline(layer_tree, layer).containsPoint(doc_point, Qt.OddEvenFill)), None)


def layers_in(layer_tree, doc_rect: QRectF) -> list["TransformLayer"]:
    """Layers whose box touches the document rectangle, top first."""
    box = QPolygonF(doc_rect.normalized())
    return [layer for layer in pickable_layers(layer_tree)
            if not layer_outline(layer_tree, layer).intersected(box).isEmpty()]


# ---------------------------------------------------------------------------
# Transforming the selection
# ---------------------------------------------------------------------------

class _LayerStart:
    """One layer's transform when the change began."""

    def __init__(self, layer_tree, layer: "TransformLayer"):
        doc_w, doc_h = float(layer_tree.width), float(layer_tree.height)
        self.layer = layer
        self.parent_to_document = layer_tree.parent_to_document(layer)
        self.document_to_parent = self.parent_to_document.inverted()[0]
        self.position = (layer.x, layer.y)
        self.rotation = layer.rotation
        self.scale = (layer.scale_x, layer.scale_y)
        self.frame = layer.frame_size(doc_w, doc_h)
        self.pivot = list(layer.pivot)
        self.pivot_in_parent = layer.pivot_in_parent(doc_w, doc_h)
        self.pivot_in_document = self.parent_to_document.map(self.pivot_in_parent)
        self.local_to_parent = layer.local_to_parent(doc_w, doc_h)

    def place_pivot(self, doc_point: QPointF):
        """Move the layer so its pivot lands on the document point."""
        shift = self.document_to_parent.map(doc_point) - self.pivot_in_parent
        self.layer.set_position(round(self.position[0] + shift.x(), 2), round(self.position[1] + shift.y(), 2))


class SelectionTransform:
    """The selected layers as they were when a drag or G/R/S began, and the move, rotation,
    scale or pivot change applied to all of them from there. Several layers turn and
    scale around the middle of their pivots; one layer around its own pivot."""

    def __init__(self, layer_tree, layers):
        self.layer_tree = layer_tree
        self.starts = [_LayerStart(layer_tree, layer) for layer in layers if transformable(layer)]
        pivots = [start.pivot_in_document for start in self.starts]
        self.center = (sum(pivots, QPointF()) / len(pivots)) if pivots else QPointF()

    def __bool__(self):
        return bool(self.starts)

    def restore(self):
        for start in self.starts:
            layer = start.layer
            layer.pivot = list(start.pivot)
            layer.set_rotation(start.rotation)
            layer.resize_box(start.frame, start.scale, 1.0, 1.0)
            layer.set_position(*start.position)

    def move(self, offset: QPointF):
        for start in self.starts:
            start.place_pivot(start.pivot_in_document + offset)

    def rotate(self, degrees: float):
        turn = QTransform().translate(self.center.x(), self.center.y()).rotate(degrees).translate(-self.center.x(), -self.center.y())
        for start in self.starts:
            rotation = (start.rotation + degrees) % 360.0
            start.layer.set_rotation(round(rotation - 360.0 if rotation > 180.0 else rotation, 2))
            start.place_pivot(turn.map(start.pivot_in_document))

    def scale(self, factor: float):
        for start in self.starts:
            start.layer.resize_box(start.frame, start.scale, factor, factor)
            start.place_pivot(self.center + (start.pivot_in_document - self.center) * factor)

    def move_pivot(self, doc_point: QPointF):
        """Put every layer's pivot on the document point without moving its pixels."""
        doc_w, doc_h = float(self.layer_tree.width), float(self.layer_tree.height)
        for start in self.starts:
            frame_w, frame_h = start.frame
            if frame_w <= 0 or frame_h <= 0:
                continue
            frame_point = start.local_to_parent.inverted()[0].map(start.document_to_parent.map(doc_point))
            start.layer.pivot = [round(frame_point.x() / frame_w, 4), round(frame_point.y() / frame_h, 4)]
            start.layer.x, start.layer.y = start.position
            drift = start.document_to_parent.map(doc_point) - start.layer.pivot_in_parent(doc_w, doc_h)
            start.layer.set_position(round(start.layer.x + drift.x(), 2), round(start.layer.y + drift.y(), 2))


class TransformDrag:
    """One transform of the selection, following a document point from where it began.

    With a `canvas` it snaps like the gizmo does (its SnappingEngine and guide lines): a move
    snaps the selection's box (center and edges), a rotation snaps to the cardinal angles and
    15 degree steps, a scale snaps the box's edges. Ctrl turns move and scale snapping off,
    Alt turns rotation snapping off and Ctrl rotates in steps of 15 degrees."""

    LABELS = {"move": "Move", "rotate": "Rotate", "scale": "Scale", "pivot": "Move Pivot"}

    def __init__(self, layer_tree, kind: str, start_doc: QPointF, canvas=None):
        self.kind = kind
        self.start_doc = QPointF(start_doc)
        self.canvas = canvas
        self.transform = SelectionTransform(layer_tree, layer_tree.selected_layers)
        self.start_box = self._selection_box(layer_tree) if self.transform else QRectF()

    def _selection_box(self, layer_tree) -> QRectF:
        """The document-space box around the selected layers' outlines."""
        box = QRectF()
        for start in self.transform.starts:
            box = box.united(layer_outline(layer_tree, start.layer).boundingRect())
        return box

    def follow(self, doc_point: QPointF, modifiers=Qt.NoModifier):
        transform = self.transform
        guides = []
        if self.kind == "move":
            offset, guides = self._snapped_offset(doc_point - self.start_doc, modifiers)
            transform.move(offset)
        elif self.kind == "rotate":
            degrees = _angle(transform.center, doc_point) - _angle(transform.center, self.start_doc)
            transform.rotate(self._snapped_degrees(degrees, modifiers))
        elif self.kind == "scale":
            start_distance = QLineF(transform.center, self.start_doc).length()
            if start_distance >= 1.0:
                factor = max(0.01, QLineF(transform.center, doc_point).length() / start_distance)
                factor, guides = self._snapped_factor(factor, modifiers)
                transform.scale(factor)
        elif self.kind == "pivot":
            transform.move_pivot(doc_point)
        self._show_guides(guides)

    def _engine(self):
        return self.canvas.snapping_engine if self.canvas is not None else None

    def _scene_offset(self) -> QPointF:
        """Document pixels to scene coordinates (origin at the canvas center)."""
        tree = self.canvas.layer_tree
        return QPointF(-tree.width / 2.0, -tree.height / 2.0)

    def _show_guides(self, guides: list):
        if self.canvas is not None:
            self.canvas.snap_indicator.set_guides(guides)

    def _snapped_offset(self, offset: QPointF, modifiers):
        engine = self._engine()
        if engine is None or self.start_box.isEmpty():
            return offset, []
        center = self.start_box.center() + offset + self._scene_offset()
        snapped, guides = engine.snap_translation(
            center, self.start_box.width() / 2.0, self.start_box.height() / 2.0, self.canvas.layer_tree,
            [start.layer for start in self.transform.starts], view_scale=self.canvas.get_zoom_factor(),
            disabled=bool(modifiers & Qt.ControlModifier))
        return offset + snapped - center, guides

    def _snapped_degrees(self, degrees: float, modifiers) -> float:
        """One layer snaps its own rotation (like the gizmo); several snap the turn."""
        engine = self._engine()
        if engine is None or (modifiers & Qt.AltModifier and not modifiers & Qt.ControlModifier):
            return degrees
        starts = self.transform.starts
        base = starts[0].rotation if len(starts) == 1 else 0.0
        snapped, _ = engine.snap_rotation(base + degrees, step_deg=ROTATION_STEP_DEGREES,
                                          force_step=bool(modifiers & Qt.ControlModifier))
        return snapped - base

    def _snapped_factor(self, factor: float, modifiers):
        """The scale factor that puts the nearest box edge on a snap target, if one is close."""
        engine = self._engine()
        if engine is None or modifiers & Qt.ControlModifier or self.start_box.isEmpty():
            return factor, []
        center, box, shift = self.transform.center, self.start_box, self._scene_offset()
        edges = ((box.left(), center.x(), True), (box.right(), center.x(), True),
                 (box.top(), center.y(), False), (box.bottom(), center.y(), False))
        best = None
        for edge, middle, horizontal in edges:
            if abs(edge - middle) < 1e-6:
                continue
            moving = middle + (edge - middle) * factor
            axis_shift = shift.x() if horizontal else shift.y()
            snapped, guide = engine.snap_scale_edge(
                moving + axis_shift, horizontal, self.canvas.layer_tree,
                [start.layer for start in self.transform.starts], view_scale=self.canvas.get_zoom_factor())
            if guide is not None and (best is None or abs(snapped - axis_shift - moving) < best[0]):
                best = (abs(snapped - axis_shift - moving), (snapped - axis_shift - middle) / (edge - middle), guide)
        if best is None or best[1] < 0.01:
            return factor, []
        return best[1], [best[2]]

    def cancel(self):
        self.transform.restore()
        self._show_guides([])

    def finish(self):
        self._show_guides([])

    def label(self) -> str:
        layers = [start.layer for start in self.transform.starts]
        target = layers[0].name if len(layers) == 1 else f"{len(layers)} Layers"
        return f"{self.LABELS[self.kind]} {target}"


def _angle(center: QPointF, point: QPointF) -> float:
    return math.degrees(math.atan2(point.y() - center.y(), point.x() - center.x()))


# ---------------------------------------------------------------------------
# The tools
# ---------------------------------------------------------------------------

class SelectionTool(CanvasTool):
    """Click to select, drag on empty canvas (or with Shift / Ctrl) for a box. TRANSFORM
    names what dragging the selection does; Select moves it when the drag starts on it."""

    TRANSFORM = ""
    NEEDS_LAYER = False
    CURSOR = Qt.ArrowCursor

    def __init__(self, controller):
        super().__init__(controller)
        self._press_doc: QPointF | None = None
        self._press_modifiers = Qt.NoModifier
        self._dragged = False
        self._drag: TransformDrag | None = None
        self._band: QGraphicsRectItem | None = None
        self._band_doc_rect = QRectF()

    def follow_mouse(self, doc_point: QPointF):
        drag = TransformDrag(self.controller.canvas.layer_tree, self.TRANSFORM, doc_point, self.controller.canvas)
        return drag if drag.transform else None

    def press(self, layer, scene_pos, modifiers):
        canvas = self.controller.canvas
        self._press_doc = canvas.scene_to_document(scene_pos)
        self._press_modifiers = modifiers
        self._dragged = False
        self._drag = None
        tree = canvas.layer_tree
        if modifiers & (Qt.ShiftModifier | Qt.ControlModifier) or not tree.selected_layers:
            return  # a box, or a click
        kind = self.TRANSFORM
        if not kind and layer_at(tree, self._press_doc) in tree.selected_layers:
            kind = "move"
        if kind:
            self._drag = TransformDrag(tree, kind, self._press_doc, canvas)

    def move(self, layer, scene_pos, buttons, dragging):
        if not dragging or self._press_doc is None:
            return
        canvas = self.controller.canvas
        doc_point = canvas.scene_to_document(scene_pos)
        if not self._dragged:
            travelled = QLineF(self._press_doc, doc_point).length() * canvas.get_zoom_factor()
            if travelled < DRAG_THRESHOLD_PIXELS:
                return
            self._dragged = True
        if self._drag is not None and self._drag.transform:
            self._drag.follow(doc_point, QGuiApplication.keyboardModifiers())
            canvas.update_selection_overlays()
        elif self._drag is None:
            self._show_band(QRectF(self._press_doc, doc_point))

    def release(self, layer):
        canvas = self.controller.canvas
        tree = canvas.layer_tree
        if self._dragged and self._drag is not None:
            if self._drag.transform:
                self._drag.finish()
                self.controller.finish_transform(self._drag.label())
        elif self._dragged:
            self._select(layers_in(tree, self._band_doc_rect), self._press_modifiers)
        elif self._press_doc is not None:
            hit = layer_at(tree, self._press_doc)
            self._select([hit] if hit else [], self._press_modifiers)
        self._hide_band()
        self._press_doc, self._drag, self._dragged = None, None, False

    def _select(self, picked: list, modifiers):
        """Replace the selection, add to it (Shift) or toggle the picked layers (Ctrl)."""
        tree = self.controller.canvas.layer_tree
        selected = list(tree.selected_layers)
        if modifiers & Qt.ControlModifier:
            for layer in picked:
                if layer in selected:
                    selected.remove(layer)
                else:
                    selected.append(layer)
        elif modifiers & Qt.ShiftModifier:
            selected += [layer for layer in picked if layer not in selected]
        else:
            selected = list(picked)
        primary = picked[0] if picked and picked[0] in selected else (selected[0] if selected else None)
        if selected == tree.selected_layers and primary is tree.primary_layer:
            return
        self.controller.selecting_on_canvas = True
        try:
            tree.set_selection(selected, primary)
        finally:
            self.controller.selecting_on_canvas = False

    def _show_band(self, doc_rect: QRectF):
        canvas = self.controller.canvas
        if self._band is None:
            self._band = QGraphicsRectItem()
            self._band.setZValue(1001)
            pen = QPen(QColor(COLOR_HIGHLIGHT), 0, Qt.DashLine)
            pen.setCosmetic(True)
            self._band.setPen(pen)
            fill = QColor(COLOR_HIGHLIGHT)
            fill.setAlpha(40)
            self._band.setBrush(QBrush(fill))
            canvas.scene().addItem(self._band)
        self._band_doc_rect = doc_rect = doc_rect.normalized()
        self._band.setRect(doc_rect.translated(-canvas.layer_tree.width / 2.0, -canvas.layer_tree.height / 2.0))
        self._band.show()

    def _hide_band(self):
        if self._band is not None:
            self._band.hide()
        self._band_doc_rect = QRectF()


_SELECT_HINTS = (("LMB", "Select"), ("Shift+LMB", "Add"), ("Ctrl+LMB", "Toggle"))


class SelectTool(SelectionTool):
    NAME, LABEL, SHORTCUT = "select", "Select", "W"
    SHOWS_GIZMO = True
    HINTS = _SELECT_HINTS + (("LMB drag", "Box select, or move the selection"),)
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4.04 4.04 10.5 20l2.4-7.1 7.1-2.4z"/></svg>'

    def wants_press(self, scene_pos, modifiers) -> bool:
        """Presses on the gizmo's handles are the gizmo's."""
        gizmo = self.controller.canvas.gizmo
        return not (gizmo.isVisible() and gizmo.layer is not None
                    and gizmo._hit_test(gizmo.mapFromScene(scene_pos), modifiers) != gizmo.MODE_NONE
                    and not modifiers & (Qt.ShiftModifier | Qt.ControlModifier))


class MoveTool(SelectionTool):
    NAME, LABEL, SHORTCUT = "move", "Move", "G"
    TRANSFORM, MODAL = "move", True
    HINTS = (("LMB drag", "Move the selection"), ("Ctrl", "No snapping")) + _SELECT_HINTS
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="5 9 2 12 5 15"/><polyline points="9 5 12 2 15 5"/><polyline points="15 19 12 22 9 19"/><polyline points="19 9 22 12 19 15"/><line x1="2" y1="12" x2="22" y2="12"/><line x1="12" y1="2" x2="12" y2="22"/></svg>'


class RotateTool(SelectionTool):
    NAME, LABEL, SHORTCUT = "rotate", "Rotate", "R"
    TRANSFORM, MODAL = "rotate", True
    HINTS = (("LMB drag", "Rotate the selection"), ("Ctrl", "Steps of 15 deg"), ("Alt", "No snapping")) + _SELECT_HINTS
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-9-9c2.52 0 4.93 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/></svg>'


class ScaleTool(SelectionTool):
    NAME, LABEL, SHORTCUT = "scale", "Scale", "S"
    TRANSFORM, MODAL = "scale", True
    HINTS = (("LMB drag", "Scale the selection"), ("Ctrl", "No snapping")) + _SELECT_HINTS
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="15 3 21 3 21 9"/><polyline points="9 21 3 21 3 15"/><line x1="21" y1="3" x2="14" y2="10"/><line x1="3" y1="21" x2="10" y2="14"/></svg>'


class PivotTool(SelectionTool):
    NAME, LABEL = "pivot", "Move Pivot"
    TRANSFORM = "pivot"
    HINTS = (("LMB drag", "Move the pivot"),) + _SELECT_HINTS
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><line x1="12" y1="2" x2="12" y2="7"/><line x1="12" y1="17" x2="12" y2="22"/><line x1="2" y1="12" x2="7" y2="12"/><line x1="17" y1="12" x2="22" y2="12"/></svg>'


CANVAS_TOOLS = (SelectTool,)  # the canvas's own tool: it works on any layer
TRANSFORM_TOOLS = (MoveTool, RotateTool, ScaleTool, PivotTool)  # TransformLayer.CANVAS_TOOLS


# ---------------------------------------------------------------------------
# Selection outlines
# ---------------------------------------------------------------------------

class SelectionOutlineItem(QGraphicsItem):
    """Dashed boxes and pivot dots for the selected layers when the gizmo is not showing them."""

    def __init__(self, canvas):
        super().__init__()
        self.canvas = canvas
        self.setZValue(999)
        self._outlines: list[QPolygonF] = []
        self._pivots: list[QPointF] = []
        self._bounds = QRectF()

    def sync(self):
        tree = self.canvas.layer_tree
        self.prepareGeometryChange()
        self._outlines, self._pivots, self._bounds = [], [], QRectF()
        gizmo = self.canvas.gizmo
        if tree is not None and tree.active_output is not None and not (gizmo.isVisible() and gizmo.layer is not None):
            to_scene = QTransform.fromTranslate(-tree.width / 2.0, -tree.height / 2.0)
            transform = SelectionTransform(tree, [layer for layer in tree.selected_layers if _shown(tree, layer)])
            for start in transform.starts:
                outline = to_scene.map(layer_outline(tree, start.layer))
                self._outlines.append(outline)
                self._pivots.append(to_scene.map(start.pivot_in_document))
                self._bounds = self._bounds.united(outline.boundingRect())
        self._bounds = self._bounds.adjusted(-8, -8, 8, 8) if self._outlines else QRectF()
        self.update()

    def boundingRect(self) -> QRectF:
        return self._bounds

    def paint(self, painter, option, widget=None):
        painter.setRenderHint(painter.RenderHint.Antialiasing)
        pen = QPen(QColor(COLOR_HIGHLIGHT), 1.5, Qt.DashLine)
        pen.setCosmetic(True)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        for outline in self._outlines:
            painter.drawPolygon(outline)
        radius = 4.0 / max(0.001, self.canvas.get_zoom_factor())
        painter.setPen(QPen(QColor("#FFFFFF"), 0))
        painter.setBrush(QBrush(QColor(COLOR_HIGHLIGHT)))
        for pivot in self._pivots:
            painter.drawEllipse(pivot, radius, radius)
