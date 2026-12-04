# Rect

**Inherits:** [Filled Shape Layer](class_filled_shape_layer.md) **<** [Procedural Layer](class_procedural_layer.md) **<** [Transform Layer](class_transform_layer.md) **<** [Layer](class_layer.md)

**YAML type:** `rect`

A filled rectangle; its size defaults to the parent frame (the canvas).

## Properties

| Type | Name | Default |
|---:|---|---|
| float | [bevel_top_left](#property-bevel-top-left) | `0.0` |
| float | [bevel_top_right](#property-bevel-top-right) | `0.0` |
| float | [bevel_bottom_left](#property-bevel-bottom-left) | `0.0` |
| float | [bevel_bottom_right](#property-bevel-bottom-right) | `0.0` |
| int | [bevel_segments](#property-bevel-segments) | `1` |

Also accepts the properties of [Filled Shape Layer](class_filled_shape_layer.md), [Procedural Layer](class_procedural_layer.md), [Transform Layer](class_transform_layer.md), [Layer](class_layer.md).

## YAML Keys

Written in project YAML but edited elsewhere in the editor.

| Type | Name | Default |
|---:|---|---|
| float | [bevel](#property-bevel) | `0.0` |

## Property Descriptions

<a id="property-bevel-top-left"></a>

float **bevel_top_left** = `0.0`

- Range: 0 to 10000 px

Size of the top-left corner bevel in pixels (clamped to half the short side).

---

<a id="property-bevel-top-right"></a>

float **bevel_top_right** = `0.0`

- Range: 0 to 10000 px

Size of the top-right corner bevel in pixels (clamped to half the short side).

---

<a id="property-bevel-bottom-left"></a>

float **bevel_bottom_left** = `0.0`

- Range: 0 to 10000 px

Size of the bottom-left corner bevel in pixels (clamped to half the short side).

---

<a id="property-bevel-bottom-right"></a>

float **bevel_bottom_right** = `0.0`

- Range: 0 to 10000 px

Size of the bottom-right corner bevel in pixels (clamped to half the short side).

---

<a id="property-bevel-segments"></a>

int **bevel_segments** = `1`

- Range: 1 to 64

Straight segments across each beveled corner: 1 cuts it flat, more round it off.

---

<a id="property-bevel"></a>

float **bevel** = `0.0`

- Range: 0 to 10000 px

Shorthand for all four corner bevels at once (written when they are equal).
