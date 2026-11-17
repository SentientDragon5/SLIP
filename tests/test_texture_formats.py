"""
Tests for the texture-format / render-texture feature batch:
- TextureFormat value model and declared-format finalization (render_final)
- Float precision pipeline (apply_float parity with the 8-bit path)
- UpscaleLayer and OutputTextureLayer (render texture semantics, cycles)
- OutputTexture format fields, effective format inference, rename_output
- Export honoring declared formats (TIFF for 32F)
"""

import os

import numpy as np
import pytest
from PySide6.QtGui import QImage

from slip.core.texture_format import TextureFormat, final_qimage_format, export_file_format
from slip.core.render_spec import RenderSpec
from slip.core.renderer import SlipRenderer
from slip.layers.base_layer import BaseLayer
from slip.layers.import_layer import ImportLayer
from slip.layers.exposure_layer import ExposureLayer
from slip.layers.saturation_layer import SaturationLayer
from slip.layers.upscale_layer import UpscaleLayer
from slip.layers.output_texture_layer import OutputTextureLayer

from tests.helpers import RED, make_solid_image


def _make_red_layer(size: int = 16) -> ImportLayer:
    layer = ImportLayer(image=make_solid_image(size, size, RED), name="src")
    layer.width = size
    layer.height = size
    return layer


# ---------------------------------------------------------------------------
# TextureFormat model
# ---------------------------------------------------------------------------

def test_texture_format_validation():
    with pytest.raises(ValueError):
        TextureFormat(channels="XYZ")
    with pytest.raises(ValueError):
        TextureFormat(bit_depth=12)
    with pytest.raises(ValueError):
        TextureFormat(color_space="ProPhoto")


def test_texture_format_serialization_roundtrip():
    default = TextureFormat()
    assert default.to_dict() is None  # non-default only
    assert TextureFormat.from_dict(None) == default

    custom = TextureFormat(channels="R", bit_depth=32, color_space="Linear")
    restored = TextureFormat.from_dict(custom.to_dict())
    assert restored == custom


def test_final_qimage_format_mapping():
    F = QImage.Format
    assert final_qimage_format(TextureFormat()) == F.Format_ARGB32
    assert final_qimage_format(TextureFormat(channels="R")) == F.Format_Grayscale8
    assert final_qimage_format(TextureFormat(channels="R", bit_depth=16)) == F.Format_Grayscale16
    assert final_qimage_format(TextureFormat(bit_depth=16)) == F.Format_RGBA64
    assert final_qimage_format(TextureFormat(channels="RGB", bit_depth=16)) == F.Format_RGBX64
    assert final_qimage_format(TextureFormat(bit_depth=32)) == F.Format_RGBA32FPx4


def test_export_file_format_tiff_for_32f():
    assert export_file_format(TextureFormat(), "PNG") == ("PNG", None)
    assert export_file_format(TextureFormat(bit_depth=32), "PNG") == ("TIFF", ".tif")


# ---------------------------------------------------------------------------
# render_final declared-format conversion
# ---------------------------------------------------------------------------

def _gray_out_rgba(img: QImage) -> np.ndarray:
    arr = np.frombuffer(img.bits(), dtype=np.uint8).reshape((img.height(), img.width(), 4))
    return arr[:, :, :3].astype(np.float32) / 255.0


def test_render_final_grayscale_r_channel():
    layer = _make_red_layer()
    spec = RenderSpec.from_layers([layer], 16, 16, format=TextureFormat(channels="R"))
    out = SlipRenderer.render_final(spec, include_background=False, apply_output_crop=False)

    assert out.format() == QImage.Format.Format_Grayscale8
    flat = np.frombuffer(out.bits(), dtype=np.uint8).reshape((16, 16))
    # Rec.601 luma of the solid color (RED is BGRA: R=232, G=25, B=25)
    expected = int(0.299 * RED[2] + 0.587 * RED[1] + 0.114 * RED[0] + 0.5)
    assert np.all(flat == expected)


def test_render_final_rgb_channels_alpha_forced_opaque():
    layer = _make_red_layer()
    spec = RenderSpec.from_layers([layer], 16, 16, format=TextureFormat(channels="RGB"))
    out = SlipRenderer.render_final(spec, include_background=False, apply_output_crop=False)
    assert out.format() == QImage.Format.Format_RGB32


def test_render_final_linear_color_space():
    layer = _make_red_layer()
    spec = RenderSpec.from_layers([layer], 16, 16, format=TextureFormat(color_space="Linear"))
    out = SlipRenderer.render_final(spec, include_background=False, apply_output_crop=False)
    rgb = _gray_out_rgba(out.convertToFormat(QImage.Format.Format_ARGB32))
    # ARGB32 is little-endian BGRA: index 0=B, 1=G, 2=R
    from slip.core.texture_format import srgb_to_linear

    expected_r = float(srgb_to_linear(np.float32(RED[2] / 255.0)))
    expected_g = float(srgb_to_linear(np.float32(RED[1] / 255.0)))
    assert abs(rgb[0, 0, 2] - expected_r) <= 1.0 / 255.0
    assert abs(rgb[0, 0, 1] - expected_g) <= 1.0 / 255.0
    # Red must be significantly lower in linear space than in sRGB space
    assert rgb[0, 0, 2] < RED[2] / 255.0 - 0.05


def test_render_final_default_format_is_byte_identical():
    layer = _make_red_layer()
    spec = RenderSpec.from_layers([layer], 16, 16)
    out = SlipRenderer.render_final(spec, include_background=False, apply_output_crop=False)
    expected = SlipRenderer.render(spec, include_background=False, apply_output_crop=False)
    a = np.frombuffer(out.bits(), dtype=np.uint8)
    b = np.frombuffer(expected.bits(), dtype=np.uint8)
    assert np.array_equal(a, b)


# ---------------------------------------------------------------------------
# Float precision pipeline
# ---------------------------------------------------------------------------

def test_apply_float_missing_is_fail_fast():
    class NotFloatCapable(BaseLayer):
        LAYER_TYPE = "NotFloat"

    layer = NotFloatCapable()
    with pytest.raises(NotImplementedError):
        layer.apply_float(np.zeros((4, 4, 4), dtype=np.float32))


def test_float_precision_matches_8bit_path():
    rng = np.random.default_rng(11)
    h, w = 24, 24
    src = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
    arr = np.frombuffer(src.bits(), dtype=np.uint8).reshape((h, w, 4))
    arr[:, :, 0] = rng.integers(0, 256, (h, w))
    arr[:, :, 1] = rng.integers(0, 256, (h, w))
    arr[:, :, 2] = rng.integers(0, 256, (h, w))
    arr[:, :, 3] = 255

    img_layer = ImportLayer(image=src, name="src")
    img_layer.width, img_layer.height = w, h

    def build_stack():
        ex = ExposureLayer()
        ex.exposure = 0.7
        ex.offset = 0.03
        ex.gamma = 1.15
        ex.opacity = 0.8
        sat = SaturationLayer()
        sat.saturation = 1.6
        sat.opacity = 0.9
        return [img_layer, ex, sat]

    spec8 = RenderSpec.from_layers(build_stack(), w, h)
    s16 = RenderSpec.from_layers(build_stack(), w, h)
    spec16 = RenderSpec(s16.layers, s16.width, s16.height, s16.bg_color, TextureFormat(bit_depth=16))

    out8 = SlipRenderer.render(spec8)
    out16 = SlipRenderer.render(spec16)
    a8 = np.frombuffer(out8.bits(), dtype=np.uint8).astype(np.int16)
    a16 = np.frombuffer(out16.bits(), dtype=np.uint8).astype(np.int16)
    # Float stage should not quantize intermediate results worse than u8 path
    assert np.abs(a8 - a16).max() <= 1


# ---------------------------------------------------------------------------
# UpscaleLayer
# ---------------------------------------------------------------------------

def test_upscale_layer_resamples_composite():
    layer = _make_red_layer(8)
    upscale = UpscaleLayer(scale_x=2.0, scale_y=2.0)
    spec = RenderSpec.from_layers([layer, upscale], 16, 16)
    out = SlipRenderer.render(spec, include_background=False, apply_output_crop=False)
    arr = np.frombuffer(out.bits(), dtype=np.uint8).reshape((16, 16, 4))
    # Upscaled 8x8 red square now covers the whole 16x16 canvas
    assert arr[8, 8, 2] > 200  # R channel red


def test_upscale_layer_identity_is_noop():
    layer = _make_red_layer(8)
    upscale = UpscaleLayer(scale_x=1.0, scale_y=1.0)
    spec = RenderSpec.from_layers([layer, upscale], 8, 8)
    out = SlipRenderer.render(spec, include_background=False, apply_output_crop=False)
    reference = RenderSpec.from_layers([layer], 8, 8)
    ref_out = SlipRenderer.render(reference, include_background=False, apply_output_crop=False)
    assert np.array_equal(
        np.frombuffer(out.bits(), dtype=np.uint8),
        np.frombuffer(ref_out.bits(), dtype=np.uint8),
    )


# ---------------------------------------------------------------------------
# OutputTextureLayer (render texture semantics)
# ---------------------------------------------------------------------------

def test_render_texture_layer_samples_nested_output():
    from slip.core.layer_tree import LayerTree, OutputTexture

    tree = LayerTree()
    target = OutputTexture(name="Target", width=16, height=16, layers=[_make_red_layer(16)])
    tree.output_textures.append(target)

    rt = OutputTextureLayer(output_name="Target")
    tree.add_layer(rt)  # wires _layer_tree_ref

    spec = RenderSpec.from_layers(
        [rt], 32, 32,
        format=TextureFormat(),
        outputs=tree.output_textures,
        owner_output=None,
    )
    out = SlipRenderer.render(spec, include_background=False, apply_output_crop=False)
    arr = np.frombuffer(out.bits(), dtype=np.uint8).reshape((32, 32, 4))
    # Nested 16x16 red composite drawn centered at natural size
    assert arr[16, 16, 2] > 200
    assert arr[2, 2, 3] == 0  # outside the nested image: transparent


def test_render_texture_layer_cycle_renders_transparent():
    from slip.core.layer_tree import LayerTree, OutputTexture

    tree = LayerTree()
    rt_a = OutputTextureLayer(output_name="B", name="RT A")
    rt_b = OutputTextureLayer(output_name="A", name="RT B")
    out_a = OutputTexture(name="A", width=16, height=16, layers=[rt_a])
    out_b = OutputTexture(name="B", width=16, height=16, layers=[rt_b])
    tree.output_textures.extend([out_a, out_b])

    spec = RenderSpec.from_layers(
        [rt_a], 16, 16,
        outputs=tree.output_textures,
        owner_output="A",
    )
    out = SlipRenderer.render(spec, include_background=False, apply_output_crop=False)
    arr = np.frombuffer(out.bits(), dtype=np.uint8).reshape((16, 16, 4))
    assert np.all(arr[:, :, 3] == 0)


def test_render_texture_missing_target_renders_transparent():
    rt = OutputTextureLayer(output_name="Nope")
    spec = RenderSpec.from_layers([rt], 16, 16, outputs=[])
    out = SlipRenderer.render(spec, include_background=False, apply_output_crop=False)
    arr = np.frombuffer(out.bits(), dtype=np.uint8).reshape((16, 16, 4))
    assert np.all(arr[:, :, 3] == 0)


# ---------------------------------------------------------------------------
# OutputTexture format inference + rename wiring
# ---------------------------------------------------------------------------

def test_effective_format_layers_win_over_manual():
    from slip.core.layer_tree import OutputTexture
    from slip.layers.heightmap_layer import HeightmapLayer

    heightmap = HeightmapLayer()
    out = OutputTexture(name="GrayscaleOut", width=16, height=16, layers=[heightmap])
    out.texture_format = TextureFormat(channels="RGBA", bit_depth=16)
    effective = out.get_effective_format()
    assert effective.channels == "R"
    assert effective.bit_depth == 16  # manual depth preserved


def test_effective_format_without_grayscale_layers():
    from slip.core.layer_tree import OutputTexture

    out = OutputTexture(name="Plain", width=16, height=16, layers=[_make_red_layer(16)])
    assert out.get_effective_format().channels == "RGBA"


def test_desaturation_layer_counts_as_grayscale():
    from slip.core.layer_tree import OutputTexture

    sat = SaturationLayer()
    sat.saturation = 0.0
    out = OutputTexture(name="Desat", width=16, height=16, layers=[sat])
    assert out.is_grayscale_stack()
    assert out.get_effective_format().channels == "R"


def test_rename_output_rewires_render_texture_references():
    from slip.core.layer_tree import LayerTree, OutputTexture

    tree = LayerTree()
    rt = OutputTextureLayer(output_name="Old", name="RT")
    target = OutputTexture(name="Old", width=8, height=8, layers=[_make_red_layer(8)])
    consumer = OutputTexture(name="Consumer", width=8, height=8, layers=[rt])
    tree.output_textures.extend([target, consumer])

    applied = tree.rename_output(target, "New")
    assert applied == "New"
    assert target.name == "New"
    assert rt.output_name == "New"


def test_rename_output_rejects_duplicates():
    from slip.core.layer_tree import LayerTree, OutputTexture

    tree = LayerTree()
    a = OutputTexture(name="A", width=8, height=8)
    b = OutputTexture(name="B", width=8, height=8)
    tree.output_textures.extend([a, b])

    applied = tree.rename_output(a, "B")
    assert applied == "B 1"
    assert a.name == "B 1"


# ---------------------------------------------------------------------------
# Export honors declared format
# ---------------------------------------------------------------------------

def test_export_32f_forces_tiff(tmp_path):
    from slip.core.layer_tree import LayerTree, OutputTexture
    from slip.core.project_io import ProjectIO

    tree = LayerTree()
    out = OutputTexture(name="FloatOut", width=16, height=16, layers=[_make_red_layer(16)])
    out.texture_format = TextureFormat(bit_depth=32)
    tree.output_textures.append(out)

    file_path = str(tmp_path / "float_export.png")  # wrong extension on purpose
    ok = ProjectIO.export_image(tree, file_path, output_tex=out)
    assert ok
    corrected = tmp_path / "float_export.tif"
    assert corrected.exists()
    assert not (tmp_path / "float_export.png").exists()

    reloaded = QImage(str(corrected))
    assert not reloaded.isNull()
    assert reloaded.format() == QImage.Format.Format_RGBA32FPx4


def test_export_16bit_png_roundtrip(tmp_path):
    from slip.core.layer_tree import LayerTree, OutputTexture
    from slip.core.project_io import ProjectIO

    tree = LayerTree()
    out = OutputTexture(name="HalfOut", width=16, height=16, layers=[_make_red_layer(16)])
    out.texture_format = TextureFormat(bit_depth=16)
    tree.output_textures.append(out)

    file_path = str(tmp_path / "half_export.png")
    ok = ProjectIO.export_image(tree, file_path, output_tex=out)
    assert ok

    reloaded = QImage(file_path)
    assert not reloaded.isNull()
    assert reloaded.format() == QImage.Format.Format_RGBA64


# ---------------------------------------------------------------------------
# TransformLayer dimension resampling
# ---------------------------------------------------------------------------

def test_transform_layer_dims_resample_source():
    layer = _make_red_layer(16)
    layer.width = 8
    layer.height = 8
    spec = RenderSpec.from_layers([layer], 16, 16)
    out = SlipRenderer.render(spec, include_background=False, apply_output_crop=False)
    arr = np.frombuffer(out.bits(), dtype=np.uint8).reshape((16, 16, 4))
    # 16x16 source drawn into 8x8 rect centered: corners transparent
    assert arr[0, 0, 3] == 0
    assert arr[7, 7, 3] > 0


# ---------------------------------------------------------------------------
# UpscaleLayer registered in discovery
# ---------------------------------------------------------------------------

def test_upscale_layer_registered():
    from slip.layers import discover_layer_types

    types = [cls.LAYER_TYPE for cls in discover_layer_types()]
    assert "Upscale" in types
    assert "Render Texture" in types
