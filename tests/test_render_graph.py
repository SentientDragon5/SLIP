"""Render graph: what the compiler builds from a layer stack, and the order nodes run in."""

import pytest

from helpers import RED, make_solid_image
from slip.core.render_graph import Node, compile_spec, execution_order
from slip.core.render_spec import RenderSpec
from slip.layers.exposure_layer import ExposureLayer
from slip.layers.import_layer import ImportLayer
from slip.layers.rect_layer import RectLayer


def _image_layer(size=8) -> ImportLayer:
    return ImportLayer(image=make_solid_image(size, size, RED))


def _kinds(node: Node) -> str:
    """A node tree written out, e.g. place(empty, raster)."""
    if not node.inputs:
        return node.kind
    return f"{node.kind}({', '.join(_kinds(upstream) for upstream in node.inputs)})"


def test_a_stack_compiles_bottom_to_top_into_a_chain(qapp):
    exposure = ExposureLayer()
    root = compile_spec(RenderSpec.from_layers([exposure, _image_layer()], 16, 16))  # index 0 is foremost
    assert _kinds(root) == "filter(place(empty, raster))"
    assert root.view.LAYER_TYPE == exposure.LAYER_TYPE
    assert root.size == (16, 16)
    assert root.inputs[0].inputs[1].size == (8, 8)  # raster content keeps the image's own size


def test_hidden_and_transparent_layers_add_no_nodes(qapp):
    hidden, transparent = _image_layer(), _image_layer()
    hidden.visible = False
    transparent.opacity = 0.0
    assert _kinds(compile_spec(RenderSpec.from_layers([hidden, transparent], 16, 16))) == "empty"


def test_a_generator_is_content_in_parent_space(qapp):
    root = compile_spec(RenderSpec.from_layers([RectLayer()], 16, 12))
    assert _kinds(root) == "place(empty, generator)"
    assert root.inputs[1].size == (16, 12)


def test_a_render_texture_places_the_graph_of_its_output(qapp):
    from slip.core.layer_tree import LayerTree
    from slip.core.output_texture import OutputTexture
    from slip.layers.output_texture_layer import OutputTextureLayer

    tree = LayerTree()
    target = OutputTexture(name="Target", layers=[_image_layer()])
    tree.output_textures.append(target)
    reference = OutputTextureLayer(output_name="Target")
    tree.add_layer(reference)
    target.width, target.height = 6, 4
    root = compile_spec(RenderSpec.from_layers([reference], 16, 16, outputs=tree.output_textures))
    assert _kinds(root) == "place(empty, place(empty, raster))"
    assert root.inputs[1].size == (6, 4)


def test_inputs_run_first_and_a_shared_node_runs_once():
    shared = Node("empty", (4, 4))
    left = Node("filter", (4, 4), (shared,))
    root = Node("place", (4, 4), (left, shared))
    order = execution_order(root)
    assert order == [shared, left, root]


def test_unknown_node_kinds_are_refused():
    with pytest.raises(ValueError, match="Unknown node kind"):
        Node("blur", (4, 4))


def test_render_targets_are_reused_across_frames(qapp):
    from slip.core.gpu_engine import GpuRenderer

    gpu = GpuRenderer()
    try:
        spec = RenderSpec.from_layers([ExposureLayer(), RectLayer(), _image_layer()], 32, 32)
        gpu.render(spec)
        targets_after_first_frame = len(gpu._target_fbos)
        for _ in range(3):
            gpu.render(spec)
        assert len(gpu._target_fbos) == targets_after_first_frame
        assert targets_after_first_frame <= 3  # a chain needs only the texture below and the one being drawn
    finally:
        gpu.release()
