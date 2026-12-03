# Normal Map

**Inherits:** [Layer](class_layer.md)

**YAML type:** `normal_map`

Filter layer converting heightmap luminance into a tangent-space normal map.

## Properties

| Type | Name | Default |
|---:|---|---|
| float | [strength](#property-strength) | `2.0` |
| bool | [invert_x](#property-invert-x) | `false` |
| bool | [invert_y](#property-invert-y) | `false` |

Also accepts the properties of [Layer](class_layer.md).

## Property Descriptions

<a id="property-strength"></a>

float **strength** = `2.0`

- Range: 0 to 10

Bump intensity: how steep the surface slopes from the height values are.

---

<a id="property-invert-x"></a>

bool **invert_x** = `false`

Flip the X (red) direction.

---

<a id="property-invert-y"></a>

bool **invert_y** = `false`

Flip the Y (green) direction; enable for DirectX-style normal maps.
