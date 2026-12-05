# Transform Layer

**Inherits:** [Layer](class_layer.md)

**Inherited By:** [Import Layer](class_import_layer.md), [Group](class_group.md), [Procedural Layer](class_procedural_layer.md), [Draw](class_draw.md), [Text](class_text.md), [Crop](class_crop.md), [Render Texture](class_render_texture.md)

Abstract base layer with inherent dimensions, position, scale, and rotation.

## Properties

| Type | Name | Default |
|---:|---|---|
| float | [x](#property-x) | `0.0` |
| float | [y](#property-y) | `0.0` |
| float | [scale_x](#property-scale-x) | `1.0` |
| float | [scale_y](#property-scale-y) | `1.0` |
| float | [rotation](#property-rotation) | `0.0` |
| Vector2 | [pivot](#property-pivot) | `[0.5, 0.5]` |
| Vector2 | [anchor_min](#property-anchor-min) | `[0.5, 0.5]` |
| Vector2 | [anchor_max](#property-anchor-max) | `[0.5, 0.5]` |
| String | [wrap](#property-wrap) | `Clip` |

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

<a id="property-pivot"></a>

Vector2 **pivot** = `[0.5, 0.5]`

Point of the layer that position places and that rotation and scale turn around, as a fraction of its size: [0, 0] top left, [1, 1] bottom right.

---

<a id="property-anchor-min"></a>

Vector2 **anchor_min** = `[0.5, 0.5]`

Top-left anchor on the parent (the canvas, or the frame of the group the layer is in) as a fraction of its size. Equal to anchor_max on an axis: position is measured from that point.

---

<a id="property-anchor-max"></a>

Vector2 **anchor_max** = `[0.5, 0.5]`

Bottom-right anchor on the parent. Different from anchor_min on an axis: the layer stretches to span the anchors on that axis (scale multiplies the span) and the pivot is placed between them.

---

<a id="property-wrap"></a>

String **wrap** = `Clip`

- Options: Clip, Repeat, Mirror

What shows outside the layer's frame: Clip shows nothing, Repeat tiles the frame, Mirror tiles it flipped back and forth (ping-pong).

---

<a id="property-position"></a>

Vector2 **position** = `[0.0, 0.0]`

Offset in pixels as [x, y].

---

<a id="property-scale"></a>

Vector2 **scale** = `[1.0, 1.0]`

Scale as [x, y], or one number for both.
