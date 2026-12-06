# SDF Group

**Inherits:** [Group](class_group.md) **<** [Transform Layer](class_transform_layer.md) **<** [Layer](class_layer.md)

**YAML type:** `sdf_group`

A group that merges its shape children into one smooth shape.

## Properties

| Type | Name | Default |
|---:|---|---|
| float | [smoothness](#property-smoothness) | `16.0` |
| Color | [color](#property-color) | `#FFFFFF` |
| float | [border_width](#property-border-width) | `0.0` |
| Color | [border_color](#property-border-color) | `#000000` |
| float | [feather](#property-feather) | `0.0` |

Also accepts the properties of [Group](class_group.md), [Transform Layer](class_transform_layer.md), [Layer](class_layer.md).

## Property Descriptions

<a id="property-smoothness"></a>

float **smoothness** = `16.0`

- Range: 0 to 10000 px

How far, in pixels, shapes blend into each other where they meet (0: a sharp union).

---

<a id="property-color"></a>

Color **color** = `#FFFFFF`

Fill color.

---

<a id="property-border-width"></a>

float **border_width** = `0.0`

- Range: 0 to 10000 px

Width of the border painted inside the edge, in layer pixels (0: no border).

---

<a id="property-border-color"></a>

Color **border_color** = `#000000`

Border color.

---

<a id="property-feather"></a>

float **feather** = `0.0`

- Range: 0 to 10000 px

Softens the edge over this many layer pixels, centered on the edge.
