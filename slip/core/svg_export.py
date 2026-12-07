"""
SLIP SVG export: an Output Vector as an SVG document.

Each shape renders through the GPU exactly as on the canvas, alone and white;
its coverage is traced where it crosses one half (the shape's edge: marching
squares, with edge points interpolated between pixels) and simplified into one
path. So whatever the shaders draw (bevels, stars, an SDF group's smooth joins)
exports as it looks, with no second copy of the shape math in Python.

Groups become <g> with their opacity. A layer with no vector form (an image,
an adjustment, noise, a blend mode other than Normal, a feathered or bordered
shape) is an error naming it.
"""

import os
from collections import defaultdict
from xml.sax.saxutils import quoteattr

import numpy as np
from PySide6.QtGui import QColor

from slip.core.gpu_engine import gui_thread_renderer
from slip.core.render_spec import RenderSpec
from slip.layers.filled_shape_layer import FilledShapeLayer
from slip.layers.group_layer import GroupLayer
from slip.layers.sdf_group_layer import SdfGroupLayer

EDGE_COVERAGE = 0.5  # coverage at a shape's edge: the antialiasing ramp is centered on it
SIMPLIFY_TOLERANCE = 0.1  # pixels a simplified outline may stray from the traced one


def write_svg(layer_tree, output, path: str):
    """Export `output` (an OutputVector) to the SVG file `path`."""
    svg = output_svg(layer_tree, output)
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as svg_file:
        svg_file.write(svg)


def output_svg(layer_tree, output) -> str:
    """The SVG document of `output`: its background and its layers, bottom first."""
    width, height = int(output.width), int(output.height)
    elements = []
    if output.bg_color is not None:
        elements.append(f'<rect width="{width}" height="{height}"{_fill(output.bg_color)}/>')
    elements += _layer_elements(layer_tree, output, output.layers, [])
    body = "\n".join(f"  {element}" for element in elements)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}">\n{body}\n</svg>\n')


def _layer_elements(layer_tree, output, layers, ancestors: list) -> list[str]:
    """SVG elements of `layers` (top first, as stored) in drawing order: bottom first."""
    elements = []
    for layer in reversed(layers):
        if not layer.visible or layer.opacity <= 0.0:
            continue
        if layer.blend_mode != "Normal":
            raise ValueError(f"Layer '{layer.name}' uses the {layer.blend_mode} blend mode: "
                             "an Output Vector draws Normal layers only.")
        if isinstance(layer, (FilledShapeLayer, SdfGroupLayer)):
            path = _shape_path(layer_tree, output, [*ancestors, layer])
            if path:
                elements.append(path)
        elif isinstance(layer, GroupLayer):
            children = _layer_elements(layer_tree, output, layer.layers, [*ancestors, layer])
            opacity = f' opacity="{_number(layer.opacity)}"' if layer.opacity < 1.0 else ""
            elements.append(f"<g id={quoteattr(layer.name)}{opacity}>" + "".join(children) + "</g>")
        else:
            raise ValueError(f"Layer '{layer.name}' ({layer.LAYER_TYPE}) has no vector form: an Output Vector "
                             "holds Rect, Shape, Polygon, SDF Group and Group layers.")
    return elements


def _shape_path(layer_tree, output, chain: list) -> str:
    """The <path> of the shape chain[-1] (inside the groups chain[:-1]); '' when it covers nothing."""
    shape = chain[-1]
    if shape.feather > 0.0 or shape.border_width > 0.0:
        raise ValueError(f"Layer '{shape.name}' has a feather or border, which have no vector form yet: "
                         "set them to 0 in an Output Vector.")
    spec = RenderSpec.from_layers(_isolated(output.layers, chain), output.width, output.height,
                                  outputs=layer_tree.output_textures, owner_output=output.name)
    outlines = [simplify_outline(outline) for outline in trace_outlines(gui_thread_renderer().render_coverage(spec))]
    data = " ".join("M" + " L".join(f"{_number(x)} {_number(y)}" for x, y in outline) + " Z"
                    for outline in outlines if len(outline) >= 3)
    if not data:
        return ""
    opacity = f' opacity="{_number(shape.opacity)}"' if shape.opacity < 1.0 else ""
    return f'<path id={quoteattr(shape.name)}{_fill(shape.color)}{opacity} fill-rule="evenodd" d="{data}"/>'


def _isolated(layers, chain: list) -> list:
    """Clones of `layers` that draw only chain[-1], inside the groups chain[:-1]: white and opaque,
    so the render's alpha is its coverage."""
    clones = []
    for layer in layers:
        clone = layer.clone()
        if layer is chain[0]:
            clone.opacity, clone.blend_mode = 1.0, "Normal"
            if len(chain) == 1:
                clone.color = QColor("#FFFFFF")
            else:
                clone.layers = _isolated(layer.layers, chain[1:])
        else:
            clone.visible = False
        clones.append(clone)
    return clones


def _fill(color: QColor) -> str:
    alpha = f' fill-opacity="{_number(color.alphaF())}"' if color.alpha() < 255 else ""
    return f' fill="{color.name().upper()}"{alpha}'


def _number(value: float) -> str:
    return f"{round(float(value), 2):g}"


# ----------------------------------------------------------------------
# Tracing: marching squares over the coverage, then Ramer-Douglas-Peucker
# ----------------------------------------------------------------------

# Cell corners: 1 top left, 2 top right, 4 bottom right, 8 bottom left (set: inside).
# Each case lists the cell edges its outline segments join; T, R, B, L are the cell's sides.
_SEGMENTS = {
    1: (("L", "T"),), 2: (("T", "R"),), 3: (("L", "R"),), 4: (("R", "B"),), 6: (("T", "B"),),
    7: (("L", "B"),), 8: (("B", "L"),), 9: (("T", "B"),), 11: (("R", "B"),), 12: (("L", "R"),),
    13: (("T", "R"),), 14: (("L", "T"),),
}
# The two saddles depend on the cell's center: inside joins the two inside corners.
_SADDLES = {
    5: ((("T", "R"), ("B", "L")), (("L", "T"), ("R", "B"))),
    10: ((("L", "T"), ("R", "B")), (("T", "R"), ("B", "L"))),
}


def trace_outlines(coverage: np.ndarray, level: float = EDGE_COVERAGE) -> list[list[tuple[float, float]]]:
    """The closed outlines where `coverage` (rows top first) crosses `level`, in pixel coordinates
    (pixel centers at +0.5). Outlines touching the border close along it."""
    grid = np.pad(np.asarray(coverage, dtype=np.float64), 1)  # zeros around: every outline closes
    inside = grid > level
    cases = (inside[:-1, :-1] * 1 | inside[:-1, 1:] * 2 | inside[1:, 1:] * 4 | inside[1:, :-1] * 8)
    rows, cols = np.nonzero((cases != 0) & (cases != 15))

    neighbors = defaultdict(list)  # cell edge -> the edges its outline continues to
    for row, col in zip(rows.tolist(), cols.tolist()):
        case = int(cases[row, col])
        if case in _SADDLES:
            center = grid[row:row + 2, col:col + 2].mean() > level
            segments = _SADDLES[case][0 if center else 1]
        else:
            segments = _SEGMENTS[case]
        sides = {"T": ("h", row, col), "B": ("h", row + 1, col), "L": ("v", row, col), "R": ("v", row, col + 1)}
        for start, end in segments:
            neighbors[sides[start]].append(sides[end])
            neighbors[sides[end]].append(sides[start])

    outlines, visited = [], set()
    for start in neighbors:
        if start in visited:
            continue
        outline, previous, current = [], None, start
        while True:
            visited.add(current)
            outline.append(_edge_point(grid, current, level))
            first, second = neighbors[current]
            following = second if first == previous else first
            previous, current = current, following
            if current == start:
                break
        outlines.append(outline)
    return outlines


def _edge_point(grid: np.ndarray, edge: tuple, level: float) -> tuple[float, float]:
    """Where `level` crosses a cell edge, interpolated between its two samples, in pixel coordinates."""
    direction, row, col = edge
    low = grid[row, col]
    high = grid[row, col + 1] if direction == "h" else grid[row + 1, col]
    fraction = (level - low) / (high - low)
    # Padding moved every sample one cell right and down; a pixel's center is at +0.5.
    if direction == "h":
        return col + fraction - 0.5, row - 0.5
    return col - 0.5, row + fraction - 0.5


def simplify_outline(outline: list[tuple[float, float]], tolerance: float = SIMPLIFY_TOLERANCE):
    """Fewer points for a closed outline, none moving it more than `tolerance` pixels."""
    if len(outline) < 4:
        return outline
    points = np.asarray(outline)
    farthest = int(np.argmax(((points - points[0]) ** 2).sum(axis=1)))  # split the loop into two chains
    first = _simplify_chain(points[:farthest + 1], tolerance)
    second = _simplify_chain(np.vstack([points[farthest:], points[:1]]), tolerance)
    return [tuple(point) for point in np.vstack([first[:-1], second[:-1]])]


def _simplify_chain(chain: np.ndarray, tolerance: float) -> np.ndarray:
    """Ramer-Douglas-Peucker on an open chain; keeps both ends."""
    keep = np.zeros(len(chain), dtype=bool)
    keep[0] = keep[-1] = True
    pending = [(0, len(chain) - 1)]
    while pending:
        start, end = pending.pop()
        if end - start < 2:
            continue
        a, b = chain[start], chain[end]
        between = chain[start + 1:end]
        direction = b - a
        length = float(np.hypot(*direction))
        if length < 1e-12:
            distances = np.hypot(*(between - a).T)
        else:
            distances = np.abs(direction[0] * (between[:, 1] - a[1]) - direction[1] * (between[:, 0] - a[0])) / length
        index = int(np.argmax(distances))
        if distances[index] > tolerance:
            middle = start + 1 + index
            keep[middle] = True
            pending += [(start, middle), (middle, end)]
    return chain[keep]
