"""
SLIP Polygon Layer: a freeform filled polygon edited by dragging its vertices.
"""


from PySide6.QtWidgets import QVBoxLayout, QWidget

from slip.layers.filled_shape_layer import FilledShapeLayer
from slip.layers.polygon_tool import PolygonTool
from slip.layers.properties import Prop
from slip.ui.field_editors import Vector2Edit
from slip.ui.inspector_widgets import inspector_header, inspector_row

MAX_POINTS = 64  # size of the shader's point array (shaders/polygon.frag)
MIN_POINTS = 3
DEFAULT_POINTS = [[0.5, 0.1], [0.9, 0.9], [0.1, 0.9]]


def validated_points(points) -> list[list[float]]:
    """`points` as a list of [x, y] floats; raises ValueError when it is not a polygon."""
    if not isinstance(points, list) or not all(
        isinstance(p, (list, tuple)) and len(p) == 2 and all(isinstance(v, (int, float)) for v in p) for p in points
    ):
        raise ValueError(f"points must be a list of [x, y] pairs, got {points!r}")
    if not MIN_POINTS <= len(points) <= MAX_POINTS:
        raise ValueError(f"points needs {MIN_POINTS} to {MAX_POINTS} vertices, got {len(points)}")
    return [[float(x), float(y)] for x, y in points]


class PolygonLayer(FilledShapeLayer):
    """A filled polygon through `points`, each a fraction of the frame ([0, 0] top left,
    [1, 1] bottom right), so resizing the frame scales the outline. Edges may cross:
    the even-odd rule decides what is inside. Edit the vertices on the canvas with the Edit Points tool.
    """

    LAYER_TYPE = "Polygon"
    ICON_NAME = "layer_polygon"
    ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round"><path d="M4 18L7 5l8 3 5-2-2 13z"/><circle cx="4" cy="18" r="1.5" fill="{color}"/><circle cx="7" cy="5" r="1.5" fill="{color}"/><circle cx="15" cy="8" r="1.5" fill="{color}"/><circle cx="20" cy="6" r="1.5" fill="{color}"/><circle cx="18" cy="19" r="1.5" fill="{color}"/></svg>'
    CLI_FLAG = "--add_polygon"
    MENU_PARENT = ("&Layer",)
    MENU_LABEL = "&Polygon Layer"
    MENU_SHORTCUT = None
    GENERATOR_SHADER = "polygon.frag"
    CANVAS_TOOLS = (PolygonTool,)
    PROPERTIES = (
        Prop("points", "list", DEFAULT_POINTS,
             f"Vertices as [x, y] fractions of the frame, in order ({MIN_POINTS} to {MAX_POINTS}). "
             "On the canvas, with the Edit Points tool: drag a vertex, click an edge to add one, Ctrl+click a vertex to remove it."),
    )

    def __init__(self, name: str = "Polygon"):
        super().__init__(name=name)
        self.points = [list(point) for point in DEFAULT_POINTS]

    def list_property_editor(self, spec: Prop, parent: QWidget) -> QWidget:
        """One X / Y row per vertex, in fractions of the frame; the canvas edits the same points."""
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(inspector_header(spec.display_label))
        edits: list[Vector2Edit] = []

        def build_rows():
            while layout.count() > 1:
                row = layout.takeAt(1).widget()
                row.setParent(None)
                row.deleteLater()
            edits.clear()
            for index, point in enumerate(self.points):
                edit = Vector2Edit(single_step=0.01, min_val=-10.0, max_val=10.0)
                edit.set_values(*point)
                edit.valueChanged.connect(lambda x, y, index=index: move_vertex(index, x, y))
                edits.append(edit)
                layout.addWidget(inspector_row(f"Vertex {index + 1}", edit, tooltip=spec.description))

        def move_vertex(index: int, x: float, y: float):
            self.points[index] = [x, y]
            self.mark_override(spec.name)
            self.changed.emit()

        def sync():
            if len(edits) != len(self.points):  # a vertex was added or removed on the canvas
                build_rows()
                return
            for edit, point in zip(edits, self.points):
                edit.blockSignals(True)
                edit.set_values(*point)
                edit.blockSignals(False)

        def disconnect_sync():
            try:
                self.changed.disconnect(sync)
            except (RuntimeError, TypeError):
                pass

        build_rows()
        self.changed.connect(sync)
        widget.destroyed.connect(disconnect_sync)
        return widget

    def update_from_dict(self, d: dict) -> bool:
        if "points" in d:
            d = {**d, "points": validated_points(d["points"])}
        return super().update_from_dict(d)

    def clone(self) -> "PolygonLayer":
        new_l = super().clone()
        new_l.points = [list(point) for point in self.points]
        return new_l

