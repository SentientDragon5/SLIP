# Crop

**Inherits:** [Transform Layer](class_transform_layer.md) **<** [Layer](class_layer.md)

**Inherited By:** [Horizon](class_horizon.md)

**YAML type:** `crop`

Output transform layer defining the final crop window of the composite image.

## Properties

| Type | Name | Default |
|---:|---|---|
| String | [aspect_preset](#property-aspect-preset) | `Freeform` |
| float | [dim_opacity](#property-dim-opacity) | `0.4` |

Also accepts the properties of [Transform Layer](class_transform_layer.md), [Layer](class_layer.md).

Does not accept `pivot`, `anchor_min`, `anchor_max`, `wrap`.

## YAML Keys

Written in project YAML but edited elsewhere in the editor.

| Type | Name | Default |
|---:|---|---|
| int | [width](#property-width) | `0` |
| int | [height](#property-height) | `0` |

## Actions

Computed from the image below the layer. Run one from the inspector button, or ask
the chat assistant, which requests actions instead of guessing their results.

| Action | Button | Description |
|---|---|---|
| `recommend` | Recommend from Preview | Frame the visually interesting content of the image below, keeping the aspect preset. |

## Property Descriptions

<a id="property-aspect-preset"></a>

String **aspect_preset** = `Freeform`

- Options: Freeform, 1:1 (Square), 16:9 (Widescreen), 4:3 (Standard), 3:2 (Classic 35mm), 9:16 (Vertical)

Aspect ratio the crop box is locked to.

---

<a id="property-dim-opacity"></a>

float **dim_opacity** = `0.4`

- Range: 0 to 1

How strongly the area outside the crop is dimmed in the viewport.

---

<a id="property-width"></a>

int **width** = `0`

- Range: >= 0

Crop window width in pixels (0 uses the document width).

---

<a id="property-height"></a>

int **height** = `0`

- Range: >= 0

Crop window height in pixels (0 uses the document height).
