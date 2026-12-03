# Invert

**Inherits:** [Layer](class_layer.md)

**YAML type:** `invert`

Adjustment layer for inverting color channels (negative effect).

## Properties

| Type | Name | Default |
|---:|---|---|
| float | [strength](#property-strength) | `1.0` |
| bool | [invert_r](#property-invert-r) | `true` |
| bool | [invert_g](#property-invert-g) | `true` |
| bool | [invert_b](#property-invert-b) | `true` |

Also accepts the properties of [Layer](class_layer.md).

## Property Descriptions

<a id="property-strength"></a>

float **strength** = `1.0`

- Range: 0 to 1

Mix between the original (0) and fully inverted (1) image.

---

<a id="property-invert-r"></a>

bool **invert_r** = `true`

Invert the red channel.

---

<a id="property-invert-g"></a>

bool **invert_g** = `true`

Invert the green channel.

---

<a id="property-invert-b"></a>

bool **invert_b** = `true`

Invert the blue channel.
