# Rect

**Inherits:** [Transform Layer](class_transform_layer.md) **<** [Layer](class_layer.md)

**YAML type:** `rect`

A filled rectangle; its size defaults to the parent frame (the canvas).

## Properties

| Type | Name | Default |
|---:|---|---|
| Color | [color](#property-color) | `#FFFFFF` |
| float | [bevel](#property-bevel) | `0.0` |
| String | [bevel_shape](#property-bevel-shape) | `Chamfer` |

Also accepts the properties of [Transform Layer](class_transform_layer.md), [Layer](class_layer.md).

## YAML Keys

Written in project YAML but edited elsewhere in the editor.

| Type | Name | Default |
|---:|---|---|
| Vector2 | [size](#property-size) | `[0, 0]` |

## Property Descriptions

<a id="property-color"></a>

Color **color** = `#FFFFFF`

Fill color.

---

<a id="property-bevel"></a>

float **bevel** = `0.0`

- Range: 0 to 10000 px

Size of the corner cut in pixels (clamped to half the short side).

---

<a id="property-bevel-shape"></a>

String **bevel_shape** = `Chamfer`

- Options: Chamfer, Round

Chamfer cuts the corners straight; Round rounds them.

---

<a id="property-size"></a>

Vector2 **size** = `[0, 0]`

Size in pixels as [w, h]; 0 on an axis uses the parent's size (the canvas).
