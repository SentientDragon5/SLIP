# Horizon

**Inherits:** [Crop](class_crop.md) **<** [Transform Layer](class_transform_layer.md) **<** [Layer](class_layer.md)

**YAML type:** `horizon`

Rotates the layers below it to level the horizon and crops away the empty corners.

## Properties

| Type | Name | Default |
|---:|---|---|
| float | [angle](#property-angle) | `0.0` |
| bool | [auto_crop](#property-auto-crop) | `true` |
| float | [guide_y](#property-guide-y) | `0.0` |
| bool | [guide_visible](#property-guide-visible) | `true` |
| Color | [guide_color](#property-guide-color) | `#4C8BF5` |

Also accepts the properties of [Crop](class_crop.md), [Transform Layer](class_transform_layer.md), [Layer](class_layer.md).

## Actions

Computed from the image below the layer. Run one from the inspector button, or ask
the chat assistant, which requests actions instead of guessing their results.

| Action | Button | Description |
|---|---|---|
| `detect` | Detect from Preview | Measure the horizon in the image below and set the rotation that levels it. Use this instead of guessing the angle. |

## Property Descriptions

<a id="property-angle"></a>

float **angle** = `0.0`

- Range: -45 to 45 deg

Degrees to rotate the layers below (positive is clockwise) so the horizon is level.

---

<a id="property-auto-crop"></a>

bool **auto_crop** = `true`

Crop to the largest rectangle of the document's aspect ratio inside the rotated image, so the output has no transparent corners.

---

<a id="property-guide-y"></a>

float **guide_y** = `0.0`

Vertical offset of the level guide from the center, in pixels. Drag it on the canvas.

---

<a id="property-guide-visible"></a>

bool **guide_visible** = `true`

Show the level guide line on the canvas.

---

<a id="property-guide-color"></a>

Color **guide_color** = `#4C8BF5`

Color of the guide line.
