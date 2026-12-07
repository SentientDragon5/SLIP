"""Output Vector: its YAML type, export target, and SVG export traced from the GPU render."""

import numpy as np
import pytest
from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

from slip.core.gpu_engine import gui_thread_renderer
from slip.core.layer_tree import LayerTree
from slip.core.output_texture import OutputTexture, OutputVector
from slip.core.render_spec import RenderSpec
from slip.core.svg_export import output_svg, simplify_outline, trace_outlines
from slip.layers.exposure_layer import ExposureLayer

VECTOR_YAML = """\
Outputs:
  - name: Icon
    type: output_vector
    width: 64
    height: 64
    layers:
      - name: Blob
        type: sdf_group
        smoothness: 6.0
        color: '#3366CC'
        layers:
          - name: Bar
            type: rect
            size: [40, 10]
            rotation: 30.0
          - name: Dot
            type: shape
            position: [10, -10]
            size: [20, 20]
      - name: Corner
        type: rect
        position: [-20, 20]
        size: [12, 12]
        bevel: 4
"""


def _vector_tree() -> tuple[LayerTree, OutputVector]:
    tree = LayerTree()
    ok, errors = tree.apply_yaml(VECTOR_YAML)
    assert ok, errors
    return tree, tree.output_textures[0]


def _alpha(image: QImage) -> np.ndarray:
    image = image.convertToFormat(QImage.Format_ARGB32_Premultiplied)
    pixels = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine() // 4, 4)
    return pixels[:, :image.width(), 3].astype(float) / 255.0


def test_output_vector_yaml_round_trip(qapp):
    tree, output = _vector_tree()
    assert type(output) is OutputVector
    assert output.to_dict()["type"] == "output_vector"
    assert "type: output_vector" in tree.to_yaml()


def test_changing_the_output_type_in_yaml_makes_the_other_kind(qapp):
    tree, _output = _vector_tree()
    ok, errors = tree.apply_yaml(VECTOR_YAML.replace("output_vector", "output_texture"))
    assert ok, errors
    assert type(tree.output_textures[0]) is OutputTexture


def test_vector_output_exports_svg_by_default(qapp):
    tree = LayerTree()
    tree.add_output_texture(output_class=OutputVector)
    [(output, path)] = tree.get_export_targets()
    assert output.name == "Output Vector" and path.endswith(".svg")


def test_vector_output_has_no_pixel_format(qapp):
    with pytest.raises(ValueError, match="no pixel format"):
        OutputVector().set_format_override("bit_depth", 16)


def test_traced_disk_is_one_round_outline():
    yy, xx = np.mgrid[0:40, 0:40] + 0.5
    coverage = np.clip(0.5 - (np.hypot(xx - 20, yy - 20) - 12), 0.0, 1.0)
    [outline] = trace_outlines(coverage)
    radii = np.hypot(*(np.asarray(outline) - 20).T)
    assert np.abs(radii - 12).max() < 0.1
    simplified = simplify_outline(outline)
    assert len(simplified) < len(outline)
    assert np.abs(np.hypot(*(np.asarray(simplified) - 20).T) - 12).max() < 0.2


def test_svg_matches_the_gpu_render(qapp):
    tree, output = _vector_tree()
    svg = output_svg(tree, output)
    assert svg.count("<path") == 2 and 'fill="#3366CC"' in svg

    spec = RenderSpec.from_layers(output.layers, 64, 64, outputs=tree.output_textures, owner_output=output.name)
    gpu_alpha = _alpha(gui_thread_renderer().render(spec))
    svg_image = QImage(64, 64, QImage.Format_ARGB32_Premultiplied)
    svg_image.fill(Qt.transparent)
    painter = QPainter(svg_image)
    painter.setRenderHint(QPainter.Antialiasing)
    QSvgRenderer(QByteArray(svg.encode("utf-8"))).render(painter)
    painter.end()
    difference = np.abs(gpu_alpha - _alpha(svg_image))
    assert difference.mean() < 0.01 and difference.max() < 0.5


def test_layer_without_vector_form_is_an_error_naming_it(qapp):
    tree, output = _vector_tree()
    output.layers.insert(0, ExposureLayer(name="Brighten"))
    with pytest.raises(ValueError, match="'Brighten'"):
        output_svg(tree, output)
