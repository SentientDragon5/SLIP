# Brightness Contrast

**Inherits:** [Layer](class_layer.md)

**YAML type:** `brightness_contrast`

Adjustment layer for Brightness and Contrast with 256-entry lookup table.

## Properties

| Type | Name | Default |
|---:|---|---|
| float | [brightness](#property-brightness) | `0.0` |
| float | [contrast](#property-contrast) | `0.0` |

Also accepts the properties of [Layer](class_layer.md).

## Property Descriptions

<a id="property-brightness"></a>

float **brightness** = `0.0`

- Range: -1 to 1

Shifts all tones lighter (positive) or darker (negative).

---

<a id="property-contrast"></a>

float **contrast** = `0.0`

- Range: -1 to 1

Spreads tones away from (positive) or toward (negative) mid-gray. 0 leaves the image unchanged.
