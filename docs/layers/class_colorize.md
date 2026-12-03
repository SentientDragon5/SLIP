# Colorize

**Inherits:** [Layer](class_layer.md)

**YAML type:** `colorize`

Adjustment layer tinting luminance with a single target color.

## Properties

| Type | Name | Default |
|---:|---|---|
| Color | [color](#property-color) | `#4C8BF5` |
| float | [strength](#property-strength) | `1.0` |

Also accepts the properties of [Layer](class_layer.md).

## Property Descriptions

<a id="property-color"></a>

Color **color** = `#4C8BF5`

Target color the image luminance is mapped onto.

---

<a id="property-strength"></a>

float **strength** = `1.0`

- Range: 0 to 1

Mix between the original (0) and fully colorized (1) image.
