"""
SLIP GPU Parity Tests: GPU vs CPU golden comparisons and fallback behavior.

Skips automatically when no usable ModernGL context exists (headless/CI without
GL drivers). The GpuRenderer is created and used on the test thread only.
"""

import numpy as np
import pytest
from PySide6.QtGui import QImage

from helpers import BLUE, GREEN, RED, image_array, make_gradient_image, make_solid_image
from slip.layers.blend import BLEND_MODES as ALL_BLEND_MODES
from slip.core.render_spec import RenderSpec
from slip.core.renderer import SlipRenderer
from slip.core.render_thread import RenderThread
from slip.layers.exposure_layer import ExposureLayer
from slip.layers.import_layer import ImportLayer
from slip.layers.saturation_layer import SaturationLayer


def make_import_layer(bgra, size=12, **transform) -> ImportLayer:
    layer = ImportLayer(image=make_solid_image(size, size, bgra))
    for key, value in transform.items():
        setattr(layer, key, value)
    return layer


def _gpu_available() -> bool:
    try:
        from slip.core.gpu_engine import GpuRenderer
        gpu = GpuRenderer()
        gpu.release()
        return True
    except Exception:
        return False


requires_gpu = pytest.mark.skipif(not _gpu_available(), reason="no usable ModernGL context")


# --- Golden parity ------------------------------------------------------

@requires_gpu
def test_exposure_gpu_matches_cpu_exactly():
    """LUT-texture exposure must be bit-exact against the CPU LUT path."""
    cases = [
        dict(exposure=1.3, offset=0.05, gamma=0.8, opacity=1.0),
        dict(exposure=-0.7, offset=-0.2, gamma=2.2, opacity=1.0),
        dict(exposure=0.4, offset=0.0, gamma=1.0, opacity=0.55),
        dict(exposure=2.0, offset=0.1, gamma=0.5, opacity=0.2),
    ]
    for props in cases:
        exposure = ExposureLayer(
            exposure=props["exposure"], offset=props["offset"], gamma=props["gamma"]
        )
        exposure.opacity = props["opacity"]
        raster = ImportLayer(image=make_gradient_image(48, 40))

        cpu = SlipRenderer.render(RenderSpec.from_layers([exposure, raster], 48, 40))
        gpu = GpuRenderer_render(RenderSpec.from_layers([exposure, raster], 48, 40))

        np.testing.assert_array_equal(image_array(cpu), image_array(gpu), err_msg=str(props))


def GpuRenderer_render(spec):
    from slip.core.gpu_engine import GpuRenderer
    gpu = GpuRenderer()
    try:
        return gpu.render(spec)
    finally:
        gpu.release()


@requires_gpu
def test_identity_quad_composite_matches_cpu_exactly():
    """Untransformed raster layers (Normal blend, opacity 1) composite bit-exact."""
    raster_a = make_import_layer(RED, size=20, x=-4.0)
    raster_b = make_import_layer(BLUE, size=20, x=4.0)
    spec_layers = [raster_a, raster_b]

    cpu = SlipRenderer.render(RenderSpec.from_layers(spec_layers, 32, 32))
    gpu = GpuRenderer_render(RenderSpec.from_layers(spec_layers, 32, 32))

    np.testing.assert_array_equal(image_array(cpu), image_array(gpu))


@requires_gpu
def test_transformed_quad_composite_within_tolerance():
    """Transformed raster layers may differ by <= 2 counts/channel from Qt's
    integer bilinear pipeline (documented tolerance, see history.md, Phase 2)."""
    raster = make_import_layer(GREEN, size=16, x=3.0, scale_x=1.3, scale_y=0.7, rotation=15.0)
    raster.opacity = 0.8

    cpu = SlipRenderer.render(RenderSpec.from_layers([raster], 48, 48))
    gpu = GpuRenderer_render(RenderSpec.from_layers([raster], 48, 48))

    diff = np.abs(image_array(cpu).astype(int) - image_array(gpu).astype(int))
    assert diff.max() <= 2, f"max channel diff {diff.max()}"


@requires_gpu
def test_readback_preserves_orientation_and_alpha():
    """Top/bottom orientation must survive the GL y-flip roundtrip."""
    top = make_import_layer(RED, size=32)
    top.y = -8.0
    bottom = make_import_layer(BLUE, size=32)
    bottom.y = 8.0

    gpu_arr = image_array(GpuRenderer_render(RenderSpec.from_layers([top, bottom], 32, 32)))

    assert (gpu_arr[4, 16] == RED).all()   # top of the document is red
    assert (gpu_arr[27, 16] == BLUE).all()  # bottom of the document is blue


@requires_gpu
def test_straight_alpha_source_premultiplies_correctly():
    """A straight-alpha ARGB32 source must composite identically to the CPU path."""
    img = make_gradient_image(24, 24)
    straight = img.convertToFormat(QImage.Format_ARGB32)  # straight alpha
    layer = ImportLayer(image=straight)
    layer.opacity = 0.6

    cpu = SlipRenderer.render(RenderSpec.from_layers([layer], 24, 24))
    gpu = GpuRenderer_render(RenderSpec.from_layers([layer], 24, 24))

    diff = np.abs(image_array(cpu).astype(int) - image_array(gpu).astype(int))
    assert diff.max() <= 2, f"max channel diff {diff.max()}"


# --- Fallback behavior --------------------------------------------------

@requires_gpu
def test_unsupported_layer_raises_for_the_frame():
    """All-or-nothing rule: a layer without a shader port rejects the GPU frame."""
    from slip.core.gpu_engine import UnsupportedLayerError
    from slip.layers.group_layer import GroupLayer

    group = GroupLayer(name="group")
    with pytest.raises(UnsupportedLayerError):
        GpuRenderer_render(RenderSpec.from_layers([group], 16, 16))


# --- Phase 3: golden parity for every ported adjustment layer -------------

@pytest.fixture(scope="module")
def gpu_render():
    """One shared GpuRenderer for the whole module (stateless across renders)."""
    from slip.core.gpu_engine import GpuRenderer
    gpu = GpuRenderer()
    try:
        yield gpu.render
    finally:
        gpu.release()


def assert_gpu_cpu_parity(layers, size, gpu_render, tol=1, msg=None):
    spec = RenderSpec.from_layers(layers, size[0], size[1])
    cpu = image_array(SlipRenderer.render(spec))
    gpu = image_array(gpu_render(spec))
    diff = np.abs(cpu.astype(int) - gpu.astype(int)).max()
    assert diff <= tol, f"{msg or ''} max channel diff {diff}"


def gradient_raster(w=48, h=40):
    return ImportLayer(image=make_gradient_image(w, h))


@requires_gpu
def test_brightness_contrast_gpu_matches_cpu(gpu_render):
    from slip.layers.brightness_contrast_layer import BrightnessContrastLayer

    cases = [
        dict(brightness=0.6, contrast=0.4, opacity=1.0),
        dict(brightness=-0.5, contrast=-0.6, opacity=0.7),
        dict(brightness=0.1, contrast=0.0, opacity=0.35),
        dict(brightness=1.0, contrast=0.99, opacity=1.0),
        dict(brightness=0.0, contrast=0.0, opacity=1.0),  # CPU no-op path
    ]
    for props in cases:
        layer = BrightnessContrastLayer(
            brightness=props["brightness"], contrast=props["contrast"]
        )
        layer.opacity = props["opacity"]
        assert_gpu_cpu_parity([layer, gradient_raster()], (48, 40), gpu_render, msg=str(props))


@requires_gpu
def test_black_point_gpu_matches_cpu(gpu_render):
    from slip.layers.black_point_layer import BlackPointLayer

    cases = [
        dict(black_point=0.2, lift=0.1, opacity=1.0),
        dict(black_point=-0.3, lift=-0.2, opacity=0.5),
        dict(black_point=0.49, lift=-0.49, opacity=0.9),
        dict(black_point=0.0, lift=0.0, opacity=1.0),  # CPU no-op path
    ]
    for props in cases:
        layer = BlackPointLayer(
            black_point=props["black_point"], lift=props["lift"]
        )
        layer.opacity = props["opacity"]
        assert_gpu_cpu_parity([layer, gradient_raster()], (48, 40), gpu_render, msg=str(props))


@requires_gpu
def test_saturation_gpu_matches_cpu(gpu_render):
    from slip.layers.saturation_layer import SaturationLayer

    cases = [
        dict(saturation=0.0, opacity=1.0),   # full grayscale
        dict(saturation=2.5, opacity=1.0),   # boost (clipping)
        dict(saturation=0.5, opacity=0.6),
        dict(saturation=1.0, opacity=1.0),   # CPU no-op path
    ]
    for props in cases:
        layer = SaturationLayer(saturation=props["saturation"])
        layer.opacity = props["opacity"]
        assert_gpu_cpu_parity([layer, gradient_raster()], (48, 40), gpu_render, msg=str(props))


@requires_gpu
@pytest.mark.parametrize("vibrance, opacity", [(100, 1.0), (-100, 1.0), (60, 0.4), (0, 1.0)])
def test_vibrance_gpu_matches_cpu(gpu_render, vibrance, opacity):
    from slip.layers.vibrance_layer import VibranceLayer

    layer = VibranceLayer(vibrance=vibrance)
    layer.opacity = opacity
    assert_gpu_cpu_parity([layer, gradient_raster()], (48, 40), gpu_render, msg=f"{vibrance} {opacity}")


@requires_gpu
def test_colorize_gpu_matches_cpu(gpu_render):
    from slip.layers.colorize_layer import ColorizeLayer

    cases = [
        dict(color="#FF4040", strength=1.0, opacity=1.0),
        dict(color="#4040FF", strength=0.4, opacity=0.8),
        dict(color="#00FF80", strength=0.15, opacity=1.0),
        dict(color="#4C8BF5", strength=0.0, opacity=1.0),  # CPU no-op path
    ]
    for props in cases:
        layer = ColorizeLayer(color=props["color"], strength=props["strength"])
        layer.opacity = props["opacity"]
        assert_gpu_cpu_parity([layer, gradient_raster()], (48, 40), gpu_render, msg=str(props))


@requires_gpu
def test_tint_gpu_matches_cpu(gpu_render):
    from slip.layers.tint_layer import TintLayer

    cases = [
        dict(color="#C08040", strength=0.8, preserve=True, opacity=1.0),
        dict(color="#C08040", strength=0.8, preserve=False, opacity=1.0),
        dict(color="#103050", strength=1.0, preserve=True, opacity=0.4),
        dict(color="#4C8BF5", strength=0.0, preserve=True, opacity=1.0),  # no-op path
    ]
    for props in cases:
        layer = TintLayer(color=props["color"], strength=props["strength"],
                          preserve_luminosity=props["preserve"])
        layer.opacity = props["opacity"]
        assert_gpu_cpu_parity([layer, gradient_raster()], (48, 40), gpu_render, msg=str(props))


@requires_gpu
def test_color_grading_gpu_matches_cpu(gpu_render):
    from slip.layers.color_grading_layer import ColorGradingLayer

    cases = [
        dict(lift=0.1, gamma=1.4, gain=1.2, temperature=0.0,
             shadows="#000000", highlights="#FFFFFF", opacity=1.0),   # LGG fast path
        dict(lift=0.0, gamma=1.0, gain=1.0, temperature=0.7,
             shadows="#000000", highlights="#FFFFFF", opacity=1.0),   # temperature only
        dict(lift=0.0, gamma=1.0, gain=1.0, temperature=0.0,
             shadows="#203050", highlights="#FFFFFF", opacity=1.0),   # shadow tint
        dict(lift=0.0, gamma=1.0, gain=1.0, temperature=0.0,
             shadows="#000000", highlights="#FFD080", opacity=1.0),   # highlight tint
        dict(lift=-0.2, gamma=0.6, gain=1.8, temperature=-0.5,
             shadows="#502010", highlights="#80C0FF", opacity=0.65),  # everything
        dict(lift=0.0, gamma=1.0, gain=1.0, temperature=0.0,
             shadows="#000000", highlights="#FFFFFF", opacity=1.0),   # no-op path
    ]
    for props in cases:
        layer = ColorGradingLayer(
            lift=props["lift"], gamma=props["gamma"], gain=props["gain"],
            temperature=props["temperature"],
            shadows_tint=props["shadows"], highlights_tint=props["highlights"],
        )
        layer.opacity = props["opacity"]
        assert_gpu_cpu_parity([layer, gradient_raster()], (48, 40), gpu_render, msg=str(props))


@requires_gpu
def test_invert_gpu_matches_cpu(gpu_render):
    from slip.layers.invert_layer import InvertLayer

    cases = [
        dict(strength=1.0, r=True, g=True, b=True, opacity=1.0),
        dict(strength=1.0, r=True, g=False, b=False, opacity=1.0),
        dict(strength=0.5, r=True, g=True, b=False, opacity=0.7),
        dict(strength=0.0, r=True, g=True, b=True, opacity=1.0),   # no-op path
        dict(strength=1.0, r=False, g=False, b=False, opacity=1.0),  # no-op path
    ]
    for props in cases:
        layer = InvertLayer(strength=props["strength"],
                            invert_r=props["r"], invert_g=props["g"], invert_b=props["b"])
        layer.opacity = props["opacity"]
        assert_gpu_cpu_parity([layer, gradient_raster()], (48, 40), gpu_render, msg=str(props))


@requires_gpu
def test_vignette_gpu_matches_cpu(gpu_render):
    from slip.layers.vignette_layer import VignetteLayer

    cases = [
        dict(amount=0.6, radius=0.8, softness=0.5, roundness=0.0, feather=0.5, color="#000000", opacity=1.0),
        dict(amount=1.0, radius=0.5, softness=0.8, roundness=0.0, feather=0.5, color="#000000", opacity=1.0),
        dict(amount=-0.4, radius=1.2, softness=0.3, roundness=0.0, feather=0.5, color="#000000", opacity=1.0),
        dict(amount=0.8, radius=0.9, softness=0.6, roundness=0.5, feather=0.2, color="#101020", opacity=1.0),
        dict(amount=0.5, radius=0.8, softness=0.5, roundness=-0.6, feather=0.9, color="#FF0000", opacity=0.7),
        dict(amount=0.0, radius=0.8, softness=0.5, roundness=0.0, feather=0.5, color="#000000", opacity=1.0),  # no-op
    ]
    for props in cases:
        layer = VignetteLayer(
            amount=props["amount"], radius=props["radius"], softness=props["softness"],
            roundness=props["roundness"], feather=props["feather"], color=props["color"],
        )
        layer.opacity = props["opacity"]
        assert_gpu_cpu_parity([layer, gradient_raster()], (48, 40), gpu_render, msg=str(props))


@requires_gpu
def test_remove_background_gpu_matches_cpu(gpu_render):
    from slip.layers.remove_background_layer import RemoveBackgroundLayer

    cases = [
        dict(key="#FFFFFF", tolerance=0.15, feather=0.05, opacity=1.0),
        dict(key="#40B0FF", tolerance=0.4, feather=0.3, opacity=1.0),
        dict(key="#FFFFFF", tolerance=0.1, feather=0.02, opacity=0.6),
        dict(key="#FFFFFF", tolerance=0.0, feather=0.05, opacity=1.0),  # no-op path
    ]
    for props in cases:
        layer = RemoveBackgroundLayer(
            key_color=props["key"], tolerance=props["tolerance"], feather=props["feather"]
        )
        layer.opacity = props["opacity"]
        assert_gpu_cpu_parity([layer, gradient_raster()], (48, 40), gpu_render, msg=str(props))


@requires_gpu
def test_heightmap_gpu_matches_cpu(gpu_render):
    from slip.layers.heightmap_layer import HeightmapLayer

    cases = [
        dict(strength=1.0, invert=False, opacity=1.0),
        dict(strength=2.0, invert=True, opacity=1.0),
        dict(strength=1.0, invert=False, opacity=0.5),
        dict(strength=0.0, invert=False, opacity=1.0),
    ]
    for props in cases:
        layer = HeightmapLayer(strength=props["strength"], invert=props["invert"])
        layer.opacity = props["opacity"]
        assert_gpu_cpu_parity([layer, gradient_raster()], (48, 40), gpu_render, msg=str(props))


@requires_gpu
def test_normal_map_gpu_matches_cpu(gpu_render):
    from slip.layers.normal_map_layer import NormalMapLayer

    cases = [
        dict(strength=2.0, ix=False, iy=False, opacity=1.0),
        dict(strength=6.0, ix=True, iy=False, opacity=1.0),
        dict(strength=1.0, ix=False, iy=True, opacity=1.0),
        dict(strength=3.0, ix=True, iy=True, opacity=0.5),
    ]
    for props in cases:
        layer = NormalMapLayer(strength=props["strength"], invert_x=props["ix"], invert_y=props["iy"])
        layer.opacity = props["opacity"]
        assert_gpu_cpu_parity([layer, gradient_raster()], (48, 40), gpu_render, msg=str(props))


@requires_gpu
def test_upscale_gpu_matches_cpu(gpu_render):
    from slip.layers.upscale_layer import UpscaleLayer

    cases = [
        dict(scale_x=2.0, scale_y=2.0, filter="Smooth", opacity=1.0),
        dict(scale_x=0.5, scale_y=0.75, filter="Smooth", opacity=0.8),
        dict(scale_x=3.0, scale_y=1.5, filter="Nearest", opacity=1.0),
        dict(scale_x=1.0, scale_y=1.0, filter="Smooth", opacity=1.0),  # CPU no-op
    ]
    for props in cases:
        layer = UpscaleLayer(
            scale_x=props["scale_x"], scale_y=props["scale_y"], filter=props["filter"]
        )
        layer.opacity = props["opacity"]
        spec = RenderSpec.from_layers([layer, gradient_raster()], 48, 40)
        cpu = image_array(SlipRenderer.render(spec))
        gpu = image_array(gpu_render(spec))
        diff = np.abs(cpu.astype(int) - gpu.astype(int)).max()
        assert diff <= 2, f"{props} max channel diff {diff}"


@requires_gpu
def test_render_texture_gpu_matches_cpu(gpu_render):
    from slip.core.layer_tree import LayerTree, OutputTexture
    from slip.core.texture_format import TextureFormat
    from slip.layers.output_texture_layer import OutputTextureLayer

    tree = LayerTree()
    target = OutputTexture(name="Target", width=16, height=16, layers=[gradient_raster(16, 16)])
    tree.output_textures.append(target)
    rt = OutputTextureLayer(output_name="Target")
    tree.add_layer(rt)
    spec = RenderSpec.from_layers(
        [rt], 32, 32, format=TextureFormat(),
        outputs=tree.output_textures, owner_output=None,
    )
    cpu = image_array(SlipRenderer.render(spec, include_background=False))
    gpu = image_array(gpu_render(spec))
    diff = np.abs(cpu.astype(int) - gpu.astype(int)).max()
    assert diff <= 2, f"max channel diff {diff}"


# --- Phase 3: blend-mode parity (W3C formulas vs QPainter) ----------------

BLEND_MODES = list(ALL_BLEND_MODES)


@requires_gpu
@pytest.mark.parametrize("mode", BLEND_MODES)
def test_blend_mode_matches_cpu_with_partial_alpha(gpu_render, mode):
    """Every blend mode matches the CPU (QPainter or NumPy), including partial alphas."""
    src = make_import_layer(RED, size=20)
    src.blend_mode = mode
    src.opacity = 0.65
    dst = make_import_layer(BLUE, size=24)

    assert_gpu_cpu_parity([src, dst], (24, 24), gpu_render, tol=2, )


@requires_gpu
@pytest.mark.parametrize("mode", BLEND_MODES)
def test_blend_mode_matches_cpu_opaque(gpu_render, mode):
    src = make_import_layer(GREEN, size=16, x=3.0)
    src.blend_mode = mode
    dst = make_import_layer(RED, size=16, x=-3.0)

    assert_gpu_cpu_parity([src, dst], (32, 32), gpu_render, tol=2)


# --- Generator pass (procedural layers) -----------------------------------

@requires_gpu
@pytest.mark.parametrize("settings", [
    {"size": [20, 12]},
    {"size": [20, 12], "rotation": 33.0, "scale": [1.5, 0.75], "position": [3.3, -2.1]},
    {"size": [22, 16], "bevel": 6, "bevel_segments": 64, "feather": 4.0, "rotation": -20.0},
    {"size": [22, 16], "bevel": 5, "color": "#80FF4020", "opacity": 0.6, "blend_mode": "Multiply"},
    {"size": [18, 18], "bevel": 9, "bevel_segments": 3, "blend_mode": "Clip", "opacity": 0.8},
    {"size": [18, 10], "blend_mode": "Subtract", "pivot": [0.0, 0.0], "rotation": 45.0},
    {"size": [24, 18], "bevel_top_left": 8, "bevel_bottom_right": 3, "bevel_segments": 5, "rotation": 15.0},
    {"size": [24, 18], "border_width": 3.5, "border_color": "#C0FFFF00", "feather": 1.5, "bevel": 4},
])
def test_rect_generator_matches_cpu(gpu_render, settings):
    from slip.layers import create_layer_from_dict

    rect = create_layer_from_dict({"name": "Shape", "type": "rect", "color": "#40C0FF", **settings})
    backdrop = make_import_layer(RED, size=32)
    assert_gpu_cpu_parity([rect, backdrop], (32, 32), gpu_render, tol=2, msg=str(settings))


@requires_gpu
@pytest.mark.parametrize("settings", [
    {"shape": "Ellipse", "size": [26, 14], "rotation": 25.0},
    {"shape": "Polygon", "sides": 6, "size": [24, 24], "feather": 3.0},
    {"shape": "Polygon", "sides": 3, "size": [30, 20], "scale": [1.2, 0.8], "blend_mode": "Add"},
    {"shape": "Star", "sides": 5, "inner_radius": 0.4, "size": [28, 28], "rotation": 10.0, "opacity": 0.7},
    {"shape": "Star", "sides": 12, "inner_radius": 0.8, "size": [28, 28], "blend_mode": "Clip"},
    {"shape": "Polygon", "sides": 5, "size": [28, 28], "border_width": 4, "border_color": "#FFFFFF"},
])
def test_shape_generator_matches_cpu(gpu_render, settings):
    from slip.layers import create_layer_from_dict

    layer = create_layer_from_dict({"name": "Shape", "type": "shape", "color": "#40C0FF", **settings})
    backdrop = make_import_layer(RED, size=32)
    assert_gpu_cpu_parity([layer, backdrop], (32, 32), gpu_render, tol=2, msg=str(settings))


@requires_gpu
@pytest.mark.parametrize("settings", [
    *({"noise_type": noise_type} for noise_type in (
        "Linear Gradient", "Radial Gradient", "Angular Gradient", "Diamond Gradient",
        "Value", "Perlin", "Simplex", "Voronoi", "Voronoi Edges")),
    {"noise_type": "Perlin", "fractal": "Ridged", "seamless": True, "distortion": 1.5, "seed": 7, "rotation": 20.0},
    {"noise_type": "Value", "fractal": "Ping-Pong", "octaves": 6, "lacunarity": 2.5, "gain": 0.7, "position": [3.5, -1.25]},
    {"noise_type": "Voronoi", "distance_metric": "Chebyshev", "jitter": 0.4, "size": [20, 30], "blend_mode": "Overlay"},
    {"noise_type": "Simplex", "color_low": "#00000000", "color_high": "#FF40C0FF", "opacity": 0.8, "scale": [1.5, 0.5]},
])
def test_noise_generator_matches_cpu(gpu_render, settings):
    from slip.layers import create_layer_from_dict

    layer = create_layer_from_dict({"name": "Noise", "type": "noise", **settings})
    backdrop = make_import_layer(RED, size=32)
    assert_gpu_cpu_parity([layer, backdrop], (32, 32), gpu_render, tol=2, msg=str(settings))


@requires_gpu
@pytest.mark.parametrize("settings", [
    {},
    {"points": [[0.1, 0.1], [0.9, 0.2], [0.6, 0.5], [0.95, 0.9], [0.2, 0.8]], "feather": 2.0, "rotation": 15.0},
    {"points": [[0.0, 0.0], [1.0, 1.0], [1.0, 0.0], [0.0, 1.0]], "border_width": 3, "border_color": "#FFFFFF"},
    {"points": [[0.5, 0.0], [1.0, 0.5], [0.5, 1.0], [0.0, 0.5]], "size": [26, 14], "blend_mode": "Multiply"},
])
def test_polygon_generator_matches_cpu(gpu_render, settings):
    from slip.layers import create_layer_from_dict

    layer = create_layer_from_dict({"name": "Polygon", "type": "polygon", "color": "#40C0FF", "size": [28, 28], **settings})
    backdrop = make_import_layer(RED, size=32)
    assert_gpu_cpu_parity([layer, backdrop], (32, 32), gpu_render, tol=2, msg=str(settings))


@requires_gpu
@pytest.mark.parametrize("wrap", ["Clip", "Repeat", "Mirror"])
@pytest.mark.parametrize("transform", [{}, {"x": 3.0, "y": -2.0}, {"scale_x": 2.0, "scale_y": 2.0}])
def test_image_wrap_matches_cpu(gpu_render, wrap, transform):
    layer = gradient_raster(10, 8)
    layer.wrap = wrap
    for key, value in transform.items():
        setattr(layer, key, value)
    backdrop = make_import_layer(RED, size=32)
    assert_gpu_cpu_parity([layer, backdrop], (32, 32), gpu_render, tol=2, msg=f"{wrap} {transform}")


@requires_gpu
@pytest.mark.parametrize("settings", [
    {"type": "noise", "size": [12, 10]},
    {"type": "noise", "size": [12, 10], "wrap": "Repeat", "seamless": True, "rotation": 20.0},
    {"type": "noise", "size": [12, 10], "wrap": "Mirror", "noise_type": "Linear Gradient"},
    {"type": "noise", "size": [12, 10], "infinite": True, "position": [4, 2], "scale": [1.5, 0.75]},
    {"type": "rect", "size": [6, 6], "bevel": 2, "wrap": "Repeat", "color": "#40C0FF"},
    {"type": "shape", "size": [8, 6], "wrap": "Mirror", "shape": "Star", "color": "#40C0FF"},
])
def test_generator_wrap_matches_cpu(gpu_render, settings):
    from slip.layers import create_layer_from_dict

    layer = create_layer_from_dict({"name": "Wrapped", **settings})
    backdrop = make_import_layer(RED, size=32)
    assert_gpu_cpu_parity([layer, backdrop], (32, 32), gpu_render, tol=2, msg=str(settings))


@requires_gpu
@pytest.mark.parametrize("settings", [
    {},
    {"position": "Inside", "width": 2, "color": "#FF8000C0"},
    {"position": "Center", "width": 3, "shape": "Diamond", "opacity": 0.6},
    {"width": 4, "shape": "Square", "color": "#40C0FF"},
])
def test_outline_matches_cpu(gpu_render, settings):
    from slip.layers import create_layer_from_dict

    outline = create_layer_from_dict({"name": "Outline", "type": "outline", **settings})
    shape = create_layer_from_dict({"name": "Polygon", "type": "polygon", "color": "#FFFFFF", "size": [18, 18],
                                    "feather": 1.5, "points": [[0.1, 0.1], [0.9, 0.2], [0.6, 0.9]]})
    assert_gpu_cpu_parity([outline, shape], (32, 32), gpu_render, tol=2, msg=str(settings))


@requires_gpu
@pytest.mark.parametrize("settings", [
    {}, {"levels": 4, "matrix": "8x8"}, {"levels": 3, "matrix": "2x2"}, {"levels": 6, "opacity": 0.5},
])
def test_dither_matches_cpu(gpu_render, settings):
    from slip.layers import create_layer_from_dict

    dither = create_layer_from_dict({"name": "Dither", "type": "dither", **settings})
    tol = 0 if settings.get("opacity", 1.0) >= 1.0 else 1  # integer math; the opacity mix rounds in float
    assert_gpu_cpu_parity([dither, gradient_raster(32, 24)], (32, 24), gpu_render, tol=tol, msg=str(settings))


# --- Phase 3: full-stack parity -------------------------------------------

@requires_gpu
def test_full_stack_gpu_matches_cpu(gpu_render):
    """A project using every ported layer type composites within 8-bit rounding."""
    from slip.layers.black_point_layer import BlackPointLayer
    from slip.layers.brightness_contrast_layer import BrightnessContrastLayer
    from slip.layers.color_grading_layer import ColorGradingLayer
    from slip.layers.colorize_layer import ColorizeLayer
    from slip.layers.exposure_layer import ExposureLayer
    from slip.layers.heightmap_layer import HeightmapLayer
    from slip.layers.invert_layer import InvertLayer
    from slip.layers.normal_map_layer import NormalMapLayer
    from slip.layers.remove_background_layer import RemoveBackgroundLayer
    from slip.layers.saturation_layer import SaturationLayer
    from slip.layers.tint_layer import TintLayer
    from slip.layers.vignette_layer import VignetteLayer
    from slip.layers.crop_layer import CropLayer

    raster = gradient_raster(64, 48)
    raster.blend_mode = "Screen"
    raster.opacity = 0.9
    layers = [
        ExposureLayer(exposure=0.4, offset=0.05, gamma=0.9),
        BrightnessContrastLayer(brightness=0.1, contrast=0.2),
        SaturationLayer(saturation=1.4),
        BlackPointLayer(black_point=0.1, lift=0.05),
        ColorizeLayer(color="#4C8BF5", strength=0.3),
        TintLayer(color="#C08040", strength=0.4),
        ColorGradingLayer(lift=0.05, gamma=1.2, gain=1.1, temperature=0.3),
        InvertLayer(strength=0.2, invert_r=True, invert_g=False, invert_b=False),
        VignetteLayer(amount=0.5, radius=0.9, softness=0.4),
        RemoveBackgroundLayer(key_color="#202020", tolerance=0.2, feather=0.1),
        HeightmapLayer(strength=1.2),
        NormalMapLayer(strength=2.0),
        CropLayer(name="crop", width=100, height=100),  # structural: no in-frame work
        raster,
    ]

    assert_gpu_cpu_parity(layers, (64, 48), gpu_render)


@requires_gpu
def test_unsupported_layer_falls_back_to_cpu_per_frame(qapp):
    """RenderThread: unsupported frames silently fall back to CPU and keep the GPU enabled."""
    from slip.layers.group_layer import GroupLayer

    group = GroupLayer(name="group")
    spec = RenderSpec.from_layers([group], 16, 16)
    expected = image_array(SlipRenderer.render(spec))

    thread = RenderThread()
    thread.set_use_gpu(True)
    results, fallbacks = [], []
    thread.render_done.connect(lambda comp, seq: results.append(image_array(comp)))
    thread.gpu_fallback.connect(fallbacks.append)
    thread.start()
    try:
        thread.submit(spec, 1)
        deadline = 5.0
        waited = 0.0
        while not results and waited < deadline:
            qapp.processEvents()
            waited += 0.005
        assert results, "GPU-enabled thread never produced a frame"
        np.testing.assert_array_equal(results[0], expected)
        assert not fallbacks  # per-frame fallback is silent
        assert thread._gpu_state is not False  # GPU stays enabled
    finally:
        thread.stop()
        thread.wait(2000)


def test_missing_moderngl_degrades_gracefully(qapp, monkeypatch):
    """A missing optional dependency must never kill rendering: GPU off renders
    without importing the engine at all; GPU on disables once with a notice."""
    import sys

    monkeypatch.setitem(sys.modules, "slip.core.gpu_engine", None)

    spec = RenderSpec.from_layers([make_import_layer(RED)], 16, 16)
    expected = image_array(SlipRenderer.render(spec))

    thread = RenderThread()
    results, fallbacks = [], []
    thread.render_done.connect(lambda comp, seq: results.append(image_array(comp)))
    thread.gpu_fallback.connect(fallbacks.append)
    thread.start()
    try:
        thread.submit(spec, 1)  # GPU off: no gpu_engine import attempt at all
        waited = 0.0
        while not results and waited < 5.0:
            qapp.processEvents()
            waited += 0.005
        assert results, "CPU render failed while moderngl was missing"
        np.testing.assert_array_equal(results[0], expected)
        assert not fallbacks

        thread.set_use_gpu(True)
        thread.submit(spec, 2)
        waited = 0.0
        while len(results) < 2 and waited < 5.0:
            qapp.processEvents()
            waited += 0.005
        assert len(results) == 2
        np.testing.assert_array_equal(results[1], expected)
        assert len(fallbacks) == 1
        assert thread._gpu_state is False  # permanently disabled for the session
    finally:
        thread.stop()
        thread.wait(2000)


def test_context_failure_falls_back_permanently(qapp, monkeypatch):
    """RenderThread: context creation failure disables GPU for the session and notifies."""
    from slip.core.gpu_engine import GpuUnavailableError

    def broken_init(self):
        raise GpuUnavailableError("no GL driver")

    monkeypatch.setattr("slip.core.gpu_engine.GpuRenderer.__init__", broken_init)

    spec = RenderSpec.from_layers([make_import_layer(RED)], 16, 16)
    expected = image_array(SlipRenderer.render(spec))

    thread = RenderThread()
    thread.set_use_gpu(True)
    results, fallbacks = [], []
    thread.render_done.connect(lambda comp, seq: results.append(image_array(comp)))
    thread.gpu_fallback.connect(fallbacks.append)
    thread.start()
    try:
        thread.submit(spec, 1)
        waited = 0.0
        while (not results or not fallbacks) and waited < 5.0:
            qapp.processEvents()
            waited += 0.005
        assert results and fallbacks
        np.testing.assert_array_equal(results[0], expected)
        assert thread._gpu_state is False  # permanently disabled for the session
    finally:
        thread.stop()
        thread.wait(2000)


@requires_gpu
@pytest.mark.parametrize("offset", [(0.5, 0.5), (-0.5, -0.5), (-38.5, 60.6), (0.3, 0.7), (2.5, -3.5)])
def test_an_image_moved_between_pixels_lands_on_whole_pixels_like_the_cpu(gpu_render, offset):
    """Qt snaps a moved-only, 1:1 image to whole pixels; the GPU must too, or a one-pixel line
    drawn between pixels turns half transparent (and an outline of it half transparent too)."""
    layer = make_import_layer(RED, size=5, x=offset[0], y=offset[1])
    spec = RenderSpec.from_layers([layer], 16, 16)
    gpu = image_array(gpu_render(spec))
    assert set(np.unique(gpu[..., 3])) <= {0, 255}
    assert_gpu_cpu_parity([layer], (16, 16), gpu_render, tol=0, msg=str(offset))
