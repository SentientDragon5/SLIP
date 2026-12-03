# Transform Layer

**Inherits:** [Layer](class_layer.md)

**Inherited By:** [Import Layer](class_import_layer.md), [Group](class_group.md), [Crop](class_crop.md), [Render Texture](class_render_texture.md)

Abstract base layer with inherent dimensions, position, scale, and rotation.

## Properties

| Type | Name | Default |
|---:|---|---|
| float | [x](#property-x) | `0.0` |
| float | [y](#property-y) | `0.0` |
| float | [scale_x](#property-scale-x) | `1.0` |
| float | [scale_y](#property-scale-y) | `1.0` |
| float | [rotation](#property-rotation) | `0.0` |

Also accepts the properties of [Layer](class_layer.md).

## YAML Keys

Written in project YAML but edited elsewhere in the editor.

| Type | Name | Default |
|---:|---|---|
| Vector2 | [position](#property-position) | `[0.0, 0.0]` |
| Vector2 | [scale](#property-scale) | `[1.0, 1.0]` |

## Property Descriptions

<a id="property-x"></a>

float **x** = `0.0`

Horizontal offset in pixels. Usually written as position: [x, y].

---

<a id="property-y"></a>

float **y** = `0.0`

Vertical offset in pixels. Usually written as position: [x, y].

---

<a id="property-scale-x"></a>

float **scale_x** = `1.0`

- Range: 0.01 to 1000

Horizontal scale. Usually written as scale: [x, y].

---

<a id="property-scale-y"></a>

float **scale_y** = `1.0`

- Range: 0.01 to 1000

Vertical scale. Usually written as scale: [x, y].

---

<a id="property-rotation"></a>

float **rotation** = `0.0`

- Range: -360 to 360 deg

Rotation in degrees.

---

<a id="property-position"></a>

Vector2 **position** = `[0.0, 0.0]`

Offset in pixels as [x, y].

---

<a id="property-scale"></a>

Vector2 **scale** = `[1.0, 1.0]`

Scale as [x, y], or one number for both.
