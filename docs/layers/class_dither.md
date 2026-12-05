# Dither

**Inherits:** [Layer](class_layer.md)

**YAML type:** `dither`

Filter layer reducing the image below to a few dithered levels per channel.

## Properties

| Type | Name | Default |
|---:|---|---|
| int | [levels](#property-levels) | `2` |
| String | [matrix](#property-matrix) | `4x4` |

Also accepts the properties of [Layer](class_layer.md).

## Property Descriptions

<a id="property-levels"></a>

int **levels** = `2`

- Range: 2 to 256

Values per channel after dithering (2 is one bit: on or off).

---

<a id="property-matrix"></a>

String **matrix** = `4x4`

- Options: 2x2, 4x4, 8x8

Bayer matrix size: larger matrices give more in-between tones.
