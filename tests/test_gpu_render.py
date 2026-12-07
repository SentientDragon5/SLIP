"""
SLIP GPU rendering tests: every layer type and engine feature against golden
images (tests/golden/test_gpu_render/, written with SLIP_UPDATE_GOLDENS=1 and
reviewed).
"""

import numpy as np
import pytest
from PySide6.QtGui import QImage

from helpers import BLUE, GREEN, RED, assert_matches_golden, image_array, make_gradient_image, make_solid_image
from slip.layers.blend import BLEND_MODES as ALL_BLEND_MODES
from slip.core.render_spec import RenderSpec
from slip.core.texture_format import TextureFormat
from slip.layers.exposure_layer import ExposureLayer
from slip.layers.import_layer import ImportLayer


def make_import_layer(bgra, size=12, **transform) -> ImportLayer:
    layer = ImportLayer(image=make_solid_image(size, size, bgra))
    for key, value in transform.items():
        setattr(layer, key, value)
    return layer


# --- Goldens -------------------------------------------------------------

def test_exposure_renders():
    """Exposure, offset, gamma and opacity combinations."""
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

        assert_matches_golden(GpuRenderer_render(RenderSpec.from_layers([exposure, raster], 48, 40)), msg=str(props))


def GpuRenderer_render(spec):
    from slip.core.gpu_engine import GpuRenderer
    gpu = GpuRenderer()
    try:
        return gpu.render(spec)
    finally:
        gpu.release()


def test_identity_quad_composite_exactly():
    """Untransformed raster layers (Normal blend, opacity 1) composite bit-exact."""
    raster_a = make_import_layer(RED, size=20, x=-4.0)
    raster_b = make_import_layer(BLUE, size=20, x=4.0)
    spec_layers = [raster_a, raster_b]

    assert_matches_golden(GpuRenderer_render(RenderSpec.from_layers(spec_layers, 32, 32)))


def test_transformed_quad_composite_within_tolerance():
    """Transformed raster layers may differ by <= 2 counts/channel from Qt's
    integer bilinear pipeline."""
    raster = make_import_layer(GREEN, size=16, x=3.0, scale_x=1.3, scale_y=0.7, rotation=15.0)
    raster.opacity = 0.8

    assert_matches_golden(GpuRenderer_render(RenderSpec.from_layers([raster], 48, 48)))


def test_readback_preserves_orientation_and_alpha():
    """Top/bottom orientation must survive the GL y-flip roundtrip."""
    top = make_import_layer(RED, size=32)
    top.y = -8.0
    bottom = make_import_layer(BLUE, size=32)
    bottom.y = 8.0

    gpu_arr = image_array(GpuRenderer_render(RenderSpec.from_layers([top, bottom], 32, 32)))

    assert (gpu_arr[4, 16] == RED).all()   # top of the document is red
    assert (gpu_arr[27, 16] == BLUE).all()  # bottom of the document is blue


def test_straight_alpha_source_premultiplies_correctly():
    """A straight-alpha ARGB32 source is premultiplied on upload."""
    img = make_gradient_image(24, 24)
    straight = img.convertToFormat(QImage.Format_ARGB32)  # straight alpha
    layer = ImportLayer(image=straight)
    layer.opacity = 0.6

    assert_matches_golden(GpuRenderer_render(RenderSpec.from_layers([layer], 24, 24)))


# --- Adjustment layers ---------------------------------------------------

@pytest.fixture(scope="module")
def gpu_render():
    """One shared GpuRenderer for the whole module (stateless across renders)."""
    from slip.core.gpu_engine import GpuRenderer
    gpu = GpuRenderer()
    try:
        yield gpu.render
    finally:
        gpu.release()


def assert_renders_golden(layers, size, gpu_render, tol=2, msg=""):
    assert_matches_golden(gpu_render(RenderSpec.from_layers(layers, size[0], size[1])), tol, msg)


def gradient_raster(w=48, h=40):
    return ImportLayer(image=make_gradient_image(w, h))


def test_brightness_contrast(gpu_render):
    from slip.layers.brightness_contrast_layer import BrightnessContrastLayer

    cases = [
        dict(brightness=0.6, contrast=0.4, opacity=1.0),
        dict(brightness=-0.5, contrast=-0.6, opacity=0.7),
        dict(brightness=0.1, contrast=0.0, opacity=0.35),
        dict(brightness=1.0, contrast=0.99, opacity=1.0),
        dict(brightness=0.0, contrast=0.0, opacity=1.0),  # no-op
    ]
    for props in cases:
        layer = BrightnessContrastLayer(
            brightness=props["brightness"], contrast=props["contrast"]
        )
        layer.opacity = props["opacity"]
        assert_renders_golden([layer, gradient_raster()], (48, 40), gpu_render, msg=str(props))


def test_black_point(gpu_render):
    from slip.layers.black_point_layer import BlackPointLayer

    cases = [
        dict(black_point=0.2, lift=0.1, opacity=1.0),
        dict(black_point=-0.3, lift=-0.2, opacity=0.5),
        dict(black_point=0.49, lift=-0.49, opacity=0.9),
        dict(black_point=0.0, lift=0.0, opacity=1.0),  # no-op
    ]
    for props in cases:
        layer = BlackPointLayer(
            black_point=props["black_point"], lift=props["lift"]
        )
        layer.opacity = props["opacity"]
        assert_renders_golden([layer, gradient_raster()], (48, 40), gpu_render, msg=str(props))


def test_saturation(gpu_render):
    from slip.layers.saturation_layer import SaturationLayer

    cases = [
        dict(saturation=0.0, opacity=1.0),   # full grayscale
        dict(saturation=2.5, opacity=1.0),   # boost (clipping)
        dict(saturation=0.5, opacity=0.6),
        dict(saturation=1.0, opacity=1.0),   # no-op
    ]
    for props in cases:
        layer = SaturationLayer(saturation=props["saturation"])
        layer.opacity = props["opacity"]
        assert_renders_golden([layer, gradient_raster()], (48, 40), gpu_render, msg=str(props))


@pytest.mark.parametrize("vibrance, opacity", [(100, 1.0), (-100, 1.0), (60, 0.4), (0, 1.0)])
def test_vibrance(gpu_render, vibrance, opacity):
    from slip.layers.vibrance_layer import VibranceLayer

    layer = VibranceLayer(vibrance=vibrance)
    layer.opacity = opacity
    assert_renders_golden([layer, gradient_raster()], (48, 40), gpu_render, msg=f"{vibrance} {opacity}")


def test_colorize(gpu_render):
    from slip.layers.colorize_layer import ColorizeLayer

    cases = [
        dict(color="#FF4040", strength=1.0, opacity=1.0),
        dict(color="#4040FF", strength=0.4, opacity=0.8),
        dict(color="#00FF80", strength=0.15, opacity=1.0),
        dict(color="#4C8BF5", strength=0.0, opacity=1.0),  # no-op
    ]
    for props in cases:
        layer = ColorizeLayer(color=props["color"], strength=props["strength"])
        layer.opacity = props["opacity"]
        assert_renders_golden([layer, gradient_raster()], (48, 40), gpu_render, msg=str(props))


def test_tint(gpu_render):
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
        assert_renders_golden([layer, gradient_raster()], (48, 40), gpu_render, msg=str(props))


def test_color_grading(gpu_render):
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
        assert_renders_golden([layer, gradient_raster()], (48, 40), gpu_render, msg=str(props))


def test_invert(gpu_render):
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
        assert_renders_golden([layer, gradient_raster()], (48, 40), gpu_render, msg=str(props))


def test_vignette(gpu_render):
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
        assert_renders_golden([layer, gradient_raster()], (48, 40), gpu_render, msg=str(props))


def test_remove_background(gpu_render):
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
        assert_renders_golden([layer, gradient_raster()], (48, 40), gpu_render, msg=str(props))


def test_heightmap(gpu_render):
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
        assert_renders_golden([layer, gradient_raster()], (48, 40), gpu_render, msg=str(props))


def test_normal_map(gpu_render):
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
        assert_renders_golden([layer, gradient_raster()], (48, 40), gpu_render, msg=str(props))


def test_upscale(gpu_render):
    from slip.layers.upscale_layer import UpscaleLayer

    cases = [
        dict(scale_x=2.0, scale_y=2.0, filter="Smooth", opacity=1.0),
        dict(scale_x=0.5, scale_y=0.75, filter="Smooth", opacity=0.8),
        dict(scale_x=3.0, scale_y=1.5, filter="Nearest", opacity=1.0),
        dict(scale_x=1.0, scale_y=1.0, filter="Smooth", opacity=1.0),  # no-op
    ]
    for props in cases:
        layer = UpscaleLayer(
            scale_x=props["scale_x"], scale_y=props["scale_y"], filter=props["filter"]
        )
        layer.opacity = props["opacity"]
        assert_renders_golden([layer, gradient_raster()], (48, 40), gpu_render, msg=str(props))


def test_render_texture(gpu_render):
    from slip.core.layer_tree import LayerTree
    from slip.core.output_texture import OutputTexture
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
    assert_matches_golden(gpu_render(spec))


# --- Blend modes (W3C formulas) ------------------------------------------

BLEND_MODES = list(ALL_BLEND_MODES)


@pytest.mark.parametrize("mode", BLEND_MODES)
def test_blend_mode_with_partial_alpha(gpu_render, mode):
    """Every blend mode, including partial alphas."""
    src = make_import_layer(RED, size=20)
    src.blend_mode = mode
    src.opacity = 0.65
    dst = make_import_layer(BLUE, size=24)

    assert_renders_golden([src, dst], (24, 24), gpu_render, )


@pytest.mark.parametrize("mode", BLEND_MODES)
def test_blend_mode_opaque(gpu_render, mode):
    src = make_import_layer(GREEN, size=16, x=3.0)
    src.blend_mode = mode
    dst = make_import_layer(RED, size=16, x=-3.0)

    assert_renders_golden([src, dst], (32, 32), gpu_render)


# --- Generator pass (procedural layers) -----------------------------------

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
def test_rect_generator(gpu_render, settings):
    from slip.layers import create_layer_from_dict

    rect = create_layer_from_dict({"name": "Shape", "type": "rect", "color": "#40C0FF", **settings})
    backdrop = make_import_layer(RED, size=32)
    assert_renders_golden([rect, backdrop], (32, 32), gpu_render, msg=str(settings))


@pytest.mark.parametrize("settings", [
    {"shape": "Ellipse", "size": [26, 14], "rotation": 25.0},
    {"shape": "Polygon", "sides": 6, "size": [24, 24], "feather": 3.0},
    {"shape": "Polygon", "sides": 3, "size": [30, 20], "scale": [1.2, 0.8], "blend_mode": "Add"},
    {"shape": "Star", "sides": 5, "inner_radius": 0.4, "size": [28, 28], "rotation": 10.0, "opacity": 0.7},
    {"shape": "Star", "sides": 12, "inner_radius": 0.8, "size": [28, 28], "blend_mode": "Clip"},
    {"shape": "Polygon", "sides": 5, "size": [28, 28], "border_width": 4, "border_color": "#FFFFFF"},
])
def test_shape_generator(gpu_render, settings):
    from slip.layers import create_layer_from_dict

    layer = create_layer_from_dict({"name": "Shape", "type": "shape", "color": "#40C0FF", **settings})
    backdrop = make_import_layer(RED, size=32)
    assert_renders_golden([layer, backdrop], (32, 32), gpu_render, msg=str(settings))


@pytest.mark.parametrize("settings", [
    *({"noise_type": noise_type} for noise_type in (
        "Linear Gradient", "Radial Gradient", "Angular Gradient", "Diamond Gradient",
        "Value", "Perlin", "Simplex", "Voronoi", "Voronoi Edges")),
    {"noise_type": "Perlin", "fractal": "Ridged", "seamless": True, "distortion": 1.5, "seed": 7, "rotation": 20.0},
    {"noise_type": "Value", "fractal": "Ping-Pong", "octaves": 6, "lacunarity": 2.5, "gain": 0.7, "position": [3.5, -1.25]},
    {"noise_type": "Voronoi", "distance_metric": "Chebyshev", "jitter": 0.4, "size": [20, 30], "blend_mode": "Overlay"},
    {"noise_type": "Simplex", "color_low": "#00000000", "color_high": "#FF40C0FF", "opacity": 0.8, "scale": [1.5, 0.5]},
])
def test_noise_generator(gpu_render, settings):
    from slip.layers import create_layer_from_dict

    layer = create_layer_from_dict({"name": "Noise", "type": "noise", **settings})
    backdrop = make_import_layer(RED, size=32)
    assert_renders_golden([layer, backdrop], (32, 32), gpu_render, msg=str(settings))


@pytest.mark.parametrize("settings", [
    {},
    {"points": [[0.1, 0.1], [0.9, 0.2], [0.6, 0.5], [0.95, 0.9], [0.2, 0.8]], "feather": 2.0, "rotation": 15.0},
    {"points": [[0.0, 0.0], [1.0, 1.0], [1.0, 0.0], [0.0, 1.0]], "border_width": 3, "border_color": "#FFFFFF"},
    {"points": [[0.5, 0.0], [1.0, 0.5], [0.5, 1.0], [0.0, 0.5]], "size": [26, 14], "blend_mode": "Multiply"},
])
def test_polygon_generator(gpu_render, settings):
    from slip.layers import create_layer_from_dict

    layer = create_layer_from_dict({"name": "Polygon", "type": "polygon", "color": "#40C0FF", "size": [28, 28], **settings})
    backdrop = make_import_layer(RED, size=32)
    assert_renders_golden([layer, backdrop], (32, 32), gpu_render, msg=str(settings))


@pytest.mark.parametrize("wrap", ["Clip", "Repeat", "Mirror"])
@pytest.mark.parametrize("transform", [{}, {"x": 3.0, "y": -2.0}, {"scale_x": 2.0, "scale_y": 2.0}])
def test_image_wrap(gpu_render, wrap, transform):
    layer = gradient_raster(10, 8)
    layer.wrap = wrap
    for key, value in transform.items():
        setattr(layer, key, value)
    backdrop = make_import_layer(RED, size=32)
    assert_renders_golden([layer, backdrop], (32, 32), gpu_render, msg=f"{wrap} {transform}")


@pytest.mark.parametrize("settings", [
    {"type": "noise", "size": [12, 10]},
    {"type": "noise", "size": [12, 10], "wrap": "Repeat", "seamless": True, "rotation": 20.0},
    {"type": "noise", "size": [12, 10], "wrap": "Mirror", "noise_type": "Linear Gradient"},
    {"type": "noise", "size": [12, 10], "infinite": True, "position": [4, 2], "scale": [1.5, 0.75]},
    {"type": "rect", "size": [6, 6], "bevel": 2, "wrap": "Repeat", "color": "#40C0FF"},
    {"type": "shape", "size": [8, 6], "wrap": "Mirror", "shape": "Star", "color": "#40C0FF"},
])
def test_generator_wrap(gpu_render, settings):
    from slip.layers import create_layer_from_dict

    layer = create_layer_from_dict({"name": "Wrapped", **settings})
    backdrop = make_import_layer(RED, size=32)
    assert_renders_golden([layer, backdrop], (32, 32), gpu_render, msg=str(settings))


@pytest.mark.parametrize("settings", [
    {},
    {"position": "Inside", "width": 2, "color": "#FF8000C0"},
    {"position": "Center", "width": 3, "shape": "Diamond", "opacity": 0.6},
    {"width": 4, "shape": "Square", "color": "#40C0FF"},
])
def test_outline(gpu_render, settings):
    from slip.layers import create_layer_from_dict

    outline = create_layer_from_dict({"name": "Outline", "type": "outline", **settings})
    shape = create_layer_from_dict({"name": "Polygon", "type": "polygon", "color": "#FFFFFF", "size": [18, 18],
                                    "feather": 1.5, "points": [[0.1, 0.1], [0.9, 0.2], [0.6, 0.9]]})
    assert_renders_golden([outline, shape], (32, 32), gpu_render, msg=str(settings))


@pytest.mark.parametrize("settings", [
    {}, {"levels": 4, "matrix": "8x8"}, {"levels": 3, "matrix": "2x2"}, {"levels": 6, "opacity": 0.5},
])
def test_dither(gpu_render, settings):
    from slip.layers import create_layer_from_dict

    dither = create_layer_from_dict({"name": "Dither", "type": "dither", **settings})
    assert_renders_golden([dither, gradient_raster(32, 24)], (32, 24), gpu_render, msg=str(settings))


# --- Full stack ----------------------------------------------------------

def test_full_stack(gpu_render):
    """A project using every layer type composites within 8-bit rounding."""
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

    assert_renders_golden(layers, (64, 48), gpu_render)


@pytest.mark.parametrize("offset", [(0.5, 0.5), (-0.5, -0.5), (-38.5, 60.6), (0.3, 0.7), (2.5, -3.5)])
def test_an_image_moved_between_pixels_lands_on_whole_pixels(gpu_render, offset):
    """Qt snaps a moved-only, 1:1 image to whole pixels; the GPU must too, or a one-pixel line
    drawn between pixels turns half transparent (and an outline of it half transparent too)."""
    layer = make_import_layer(RED, size=5, x=offset[0], y=offset[1])
    spec = RenderSpec.from_layers([layer], 16, 16)
    gpu = image_array(gpu_render(spec))
    assert set(np.unique(gpu[..., 3])) <= {0, 255}
    assert (gpu[..., 3] == 255).sum() in (0, 25)  # 0: moved off the canvas


# --- NumPy references: the math that matters most ------------------------------

def _straight_rgb(image) -> np.ndarray:
    """RGB in [0, 1] of an opaque rendered image."""
    pixels = image_array(image).astype(np.float64) / 255.0
    return pixels[..., [2, 1, 0]]


@pytest.mark.parametrize("exposure, offset, gamma, opacity", [(1.3, 0.05, 0.8, 1.0), (-0.7, -0.2, 2.2, 0.55)])
def test_exposure_follows_its_formula(gpu_render, exposure, offset, gamma, opacity):
    layer = ExposureLayer(exposure=exposure, offset=offset, gamma=gamma)
    layer.opacity = opacity
    source = _straight_rgb(make_gradient_image(48, 40))
    adjusted = np.clip(source * 2.0 ** exposure + offset, 0.0, 1.0) ** (1.0 / gamma)
    expected = source + (adjusted - source) * opacity
    result = _straight_rgb(gpu_render(RenderSpec.from_layers([layer, gradient_raster()], 48, 40)))
    assert np.abs(result - expected).max() <= 1.0 / 255.0 + 1e-6


@pytest.mark.parametrize("saturation, opacity", [(0.0, 1.0), (1.8, 0.6)])
def test_saturation_follows_rec601(gpu_render, saturation, opacity):
    from slip.layers.saturation_layer import SaturationLayer

    layer = SaturationLayer(saturation=saturation)
    layer.opacity = opacity
    source = _straight_rgb(make_gradient_image(48, 40))
    luma = (source @ np.array([0.299, 0.587, 0.114]))[..., None]
    amount = 1.0 + (saturation - 1.0) * opacity
    expected = np.clip(luma + amount * (source - luma), 0.0, 1.0)
    result = _straight_rgb(gpu_render(RenderSpec.from_layers([layer, gradient_raster()], 48, 40)))
    assert np.abs(result - expected).max() <= 1.0 / 255.0 + 1e-6


def test_source_over_compositing_follows_porter_duff(gpu_render):
    top = make_import_layer(RED, size=16)
    top.opacity = 0.4
    bottom = make_import_layer(BLUE, size=16)
    result = image_array(gpu_render(RenderSpec.from_layers([top, bottom], 16, 16))).astype(np.float64)
    red, blue = np.array(RED, np.float64), np.array(BLUE, np.float64)
    expected = red * 0.4 + blue * (1.0 - 0.4)  # premultiplied, both opaque
    assert np.abs(result[8, 8] - expected).max() <= 1.0


# --- Layers with their own nodes: group, guides, horizon, Python -------------

@pytest.mark.parametrize("rotation", [0.0, 15.0])
def test_group(gpu_render, rotation):
    from slip.layers.group_layer import GroupLayer

    group = GroupLayer()
    group.layers = [make_import_layer(BLUE, x=4.0, y=2.0), make_import_layer(RED, size=20)]
    group.x, group.rotation, group.opacity = 3.0, rotation, 0.8
    assert_renders_golden([group], (32, 28), gpu_render)


def test_guides(gpu_render):
    from slip.layers.guides_layer import GuidesLayer

    guides = GuidesLayer(show_golden_spiral=True, show_diagonals=True)
    guides.opacity = 0.7
    assert_renders_golden([guides, gradient_raster()], (48, 40), gpu_render)


def test_horizon_rotation(gpu_render):
    from slip.layers.horizon_layer import HorizonLayer

    below = [make_import_layer(BLUE, size=16, x=20.0, y=12.0), make_import_layer(RED, size=48)]
    assert_renders_golden([HorizonLayer(angle=7.5), *below], (48, 40), gpu_render)


def _half_red_layer(opacity=1.0):
    """A Python custom layer halving the red channel."""
    from slip.layers.custom_layer import CustomLayer

    class HalfRedLayer(CustomLayer):
        LAYER_TYPE = "Half Red"

        def process(self, rgba):
            rgba[..., 0] *= 0.5
            return rgba

    layer = HalfRedLayer()
    layer.opacity = opacity
    return layer


@pytest.mark.parametrize("opacity", [1.0, 0.4])
def test_python_layer_runs_process(gpu_render, opacity):
    source = _straight_rgb(make_gradient_image(48, 40))
    expected = source.copy()
    expected[..., 0] = source[..., 0] * (1.0 - 0.5 * opacity)
    result = _straight_rgb(gpu_render(RenderSpec.from_layers([_half_red_layer(opacity), gradient_raster()], 48, 40)))
    assert np.abs(result - expected).max() <= 1.0 / 255.0 + 1e-6


def test_every_layer_type_renders(gpu_render):
    """No layer type is left without a render node."""
    from slip.layers import discover_layer_types

    layers = [layer_class() for layer_class in discover_layer_types()] + [_half_red_layer()]
    image = gpu_render(RenderSpec.from_layers([*layers, gradient_raster()], 32, 24))
    assert (image.width(), image.height()) == (32, 24)


# --- Output node: crop --------------------------------------------------------

@pytest.mark.parametrize("rotation", [0.0, 10.0])
def test_export_crop(rotation):
    from slip.core.gpu_engine import gui_thread_renderer
    from slip.layers.crop_layer import CropLayer

    crop = CropLayer(name="crop", width=30, height=20)
    crop.x, crop.y, crop.rotation = 4.0, -3.0, rotation
    below = [make_import_layer(BLUE, size=12, x=20.0, y=14.0), make_import_layer(RED, size=48)]
    spec = RenderSpec.from_layers([crop, *below], 48, 40)
    cropped = gui_thread_renderer().render_final(spec, include_background=False, apply_output_crop=True)
    assert (cropped.width(), cropped.height()) == (30, 20)
    assert_matches_golden(cropped)


def test_startup_without_opengl_explains_and_exits(qapp, monkeypatch):
    from slip import app, gl_backend
    from slip.core import gpu_engine

    def no_context():
        raise gpu_engine.GpuUnavailableError("OpenGL context creation failed: no driver")

    shown = []
    monkeypatch.setattr(gl_backend, "select", lambda force_software: None)
    monkeypatch.setattr(gpu_engine, "gui_thread_renderer", no_context)
    monkeypatch.setattr(app.QMessageBox, "critical", lambda parent, title, text: shown.append(text))
    with pytest.raises(SystemExit) as exit_info:
        app.start_renderer(headless=False)
    assert exit_info.value.code == 1 and "no driver" in shown[0]


def test_headless_startup_without_opengl_prints_instead_of_a_dialog(qapp, monkeypatch, capsys):
    from slip import app, gl_backend
    from slip.core import gpu_engine

    def no_context():
        raise gpu_engine.GpuUnavailableError("OpenGL context creation failed: no driver")

    monkeypatch.setattr(gl_backend, "select", lambda force_software: None)
    monkeypatch.setattr(gpu_engine, "gui_thread_renderer", no_context)
    monkeypatch.setattr(app.QMessageBox, "critical", lambda *args: pytest.fail("a dialog in a headless run"))
    with pytest.raises(SystemExit) as exit_info:
        app.start_renderer(headless=True)
    assert exit_info.value.code == 1 and "no driver" in capsys.readouterr().err
