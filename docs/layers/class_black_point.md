# Black Point

**Inherits:** [Layer](class_layer.md)

**YAML type:** `blackpoint`

Adjustment layer controlling Black Point, Lift, and Shadow Roll-off.

## Properties

| Type | Name | Default |
|---:|---|---|
| float | [black_point](#property-black-point) | `0.0` |
| float | [lift](#property-lift) | `0.0` |

Also accepts the properties of [Layer](class_layer.md).

## Property Descriptions

<a id="property-black-point"></a>

float **black_point** = `0.0`

- Range: -0.5 to 0.5

Shadow threshold: raises (crushes) or lowers the point that maps to black.

---

<a id="property-lift"></a>

float **lift** = `0.0`

- Range: -0.5 to 0.5

Minimum output level (pedestal) applied to the darkest tones.
