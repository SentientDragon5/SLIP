# Heightmap

**Inherits:** [Layer](class_layer.md)

**YAML type:** `heightmap`

Adjustment layer converting input imagery to grayscale heightmap.

## Properties

| Type | Name | Default |
|---:|---|---|
| float | [strength](#property-strength) | `1.0` |
| bool | [invert](#property-invert) | `false` |

Also accepts the properties of [Layer](class_layer.md).

## Property Descriptions

<a id="property-strength"></a>

float **strength** = `1.0`

- Range: 0 to 5

Scale applied to the grayscale height values.

---

<a id="property-invert"></a>

bool **invert** = `false`

Treat dark areas as high instead of low.
