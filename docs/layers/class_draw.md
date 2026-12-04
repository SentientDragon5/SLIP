# Draw

**Inherits:** [Transform Layer](class_transform_layer.md) **<** [Layer](class_layer.md)

**YAML type:** `draw`

Pixels painted on the canvas with the brush, eraser, line and fill tools.

## Description

The drawing is stored in layer space and can extend past the frame in any direction. Saving writes it to `textures/` as a PNG cropped to the painted pixels (`path`), placed at `origin`.

## Properties

No properties of its own.

Also accepts the properties of [Transform Layer](class_transform_layer.md), [Layer](class_layer.md).

Does not accept `wrap`.

## YAML Keys

Written in project YAML but edited elsewhere in the editor.

| Type | Name | Default |
|---:|---|---|
| Vector2 | [size](#property-size) | `[0, 0]` |
| String | [path](#property-path) | `""` |
| Vector2 | [origin](#property-origin) | `[0, 0]` |
| String | [id](#property-id) | `""` |

## Property Descriptions

<a id="property-size"></a>

Vector2 **size** = `[0, 0]`

Frame size in pixels as [w, h] (set to the canvas size when the layer is made); pivot and anchors refer to it. The drawing may extend past it.

---

<a id="property-path"></a>

String **path** = `""`

PNG holding the saved pixels (written to textures/ on save).

---

<a id="property-origin"></a>

Vector2 **origin** = `[0, 0]`

Layer pixel where the top left of the saved PNG goes.

---

<a id="property-id"></a>

String **id** = `""`

Identifies the layer's pixels in memory, so undo can bring back unsaved painting. Written automatically.
