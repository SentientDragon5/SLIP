# Vignette

**Inherits:** [Layer](class_layer.md)

**YAML type:** `vignette`

Filter layer applying optical vignette shading towards image corners.

## Properties

| Type | Name | Default |
|---:|---|---|
| float | [amount](#property-amount) | `0.6` |
| float | [radius](#property-radius) | `0.8` |
| float | [softness](#property-softness) | `0.5` |
| float | [roundness](#property-roundness) | `0.0` |
| float | [feather](#property-feather) | `0.5` |
| Color | [color](#property-color) | `#000000` |

Also accepts the properties of [Layer](class_layer.md).

## Property Descriptions

<a id="property-amount"></a>

float **amount** = `0.6`

- Range: -1 to 1

Edge shading strength: positive darkens toward the color, negative lightens.

---

<a id="property-radius"></a>

float **radius** = `0.8`

- Range: 0.05 to 2.5

Size of the unshaded center area, relative to the image.

---

<a id="property-softness"></a>

float **softness** = `0.5`

- Range: 0.01 to 1

How gradual the transition from center to edge is.

---

<a id="property-roundness"></a>

float **roundness** = `0.0`

- Range: -1 to 1

-1 follows the image rectangle, +1 is a perfect circle.

---

<a id="property-feather"></a>

float **feather** = `0.5`

- Range: 0.01 to 1

Steepness of the falloff curve.

---

<a id="property-color"></a>

Color **color** = `#000000`

Color the edges fade toward.
