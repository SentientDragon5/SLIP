# Tint

**Inherits:** [Layer](class_layer.md)

**YAML type:** `tint`

Adjustment layer for tinting image tones with optional luminance preservation.

## Properties

| Type | Name | Default |
|---:|---|---|
| Color | [color](#property-color) | `#4C8BF5` |
| float | [strength](#property-strength) | `0.5` |
| bool | [preserve_luminosity](#property-preserve-luminosity) | `true` |

Also accepts the properties of [Layer](class_layer.md).

## Property Descriptions

<a id="property-color"></a>

Color **color** = `#4C8BF5`

Color blended into the image.

---

<a id="property-strength"></a>

float **strength** = `0.5`

- Range: 0 to 1

How strongly the tint color is mixed in.

---

<a id="property-preserve-luminosity"></a>

bool **preserve_luminosity** = `true`

Keep each pixel's original brightness while tinting.
