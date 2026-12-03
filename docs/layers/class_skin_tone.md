# Skin Tone

**Inherits:** [Layer](class_layer.md)

**YAML type:** `skin_tone`

Warm skin-tone warmth/saturation adjustment in a targeted hue band.

## Properties

| Type | Name | Default |
|---:|---|---|
| float | [hue_center](#property-hue-center) | `25.0` |
| float | [hue_range](#property-hue-range) | `40.0` |
| float | [min_saturation](#property-min-saturation) | `0.15` |
| float | [saturation](#property-saturation) | `0.3` |
| float | [warmth](#property-warmth) | `0.25` |
| float | [strength](#property-strength) | `1.0` |

Also accepts the properties of [Layer](class_layer.md).

## Property Descriptions

<a id="property-hue-center"></a>

float **hue_center** = `25.0`

- Range: 0 to 360

Center of the targeted hue band, in degrees on the color wheel.

---

<a id="property-hue-range"></a>

float **hue_range** = `40.0`

- Range: 1 to 180

Width of the targeted hue band, in degrees.

---

<a id="property-min-saturation"></a>

float **min_saturation** = `0.15`

- Range: 0 to 1

Pixels less saturated than this are left alone.

---

<a id="property-saturation"></a>

float **saturation** = `0.3`

- Range: -1 to 2

Saturation change inside the band (negative reduces).

---

<a id="property-warmth"></a>

float **warmth** = `0.25`

- Range: -1 to 1

Shift toward warm (positive) or cool (negative) inside the band.

---

<a id="property-strength"></a>

float **strength** = `1.0`

- Range: 0 to 2

Overall amount of the adjustment.
