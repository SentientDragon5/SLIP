# Layer

**Inherited By:** [Transform Layer](class_transform_layer.md), [Upscale](class_upscale.md), [Exposure](class_exposure.md), [Saturation](class_saturation.md), [Vibrance](class_vibrance.md), [Colorize](class_colorize.md), [Remove Background](class_remove_background.md), [Color Grading](class_color_grading.md), [Skin Tone](class_skin_tone.md), [Tint](class_tint.md), [Brightness Contrast](class_brightness_contrast.md), [Invert](class_invert.md), [Vignette](class_vignette.md), [Guides](class_guides.md), [Black Point](class_black_point.md), [Normal Map](class_normal_map.md), [Outline](class_outline.md), [Dither](class_dither.md), [Heightmap](class_heightmap.md)

Base class for all SLIP layer types (raster, adjustment, vector, etc.).

## Properties

| Type | Name | Default |
|---:|---|---|
| String | [name](#property-name) | `""` |
| String | [type](#property-type) | `""` |
| bool | [visible](#property-visible) | `true` |
| float | [opacity](#property-opacity) | `1.0` |
| String | [blend_mode](#property-blend-mode) | `Normal` |

## Property Descriptions

<a id="property-name"></a>

String **name** = `""`

Unique layer name within its output; edits match layers by name.

---

<a id="property-type"></a>

String **type** = `""`

Layer type identifier (see the layer list).

---

<a id="property-visible"></a>

bool **visible** = `true`

Whether the layer contributes to the composite.

---

<a id="property-opacity"></a>

float **opacity** = `1.0`

- Range: 0 to 1

Blend strength of the layer over the layers below.

---

<a id="property-blend-mode"></a>

String **blend_mode** = `Normal`

- Options: Normal, Multiply, Screen, Overlay, Darken, Lighten, Difference, Add, Subtract, Clip

How the layer combines with the layers below.
