# Shape

**Inherits:** [Filled Shape Layer](class_filled_shape_layer.md) **<** [Procedural Layer](class_procedural_layer.md) **<** [Transform Layer](class_transform_layer.md) **<** [Layer](class_layer.md)

**YAML type:** `shape`

An ellipse filling the frame, or a regular polygon or star centered in it (outer radius half the frame's short side, first corner pointing up).

## Properties

| Type | Name | Default |
|---:|---|---|
| String | [shape](#property-shape) | `Ellipse` |
| int | [sides](#property-sides) | `5` |
| float | [inner_radius](#property-inner-radius) | `0.5` |

Also accepts the properties of [Filled Shape Layer](class_filled_shape_layer.md), [Procedural Layer](class_procedural_layer.md), [Transform Layer](class_transform_layer.md), [Layer](class_layer.md).

## Property Descriptions

<a id="property-shape"></a>

String **shape** = `Ellipse`

- Options: Ellipse, Polygon, Star

Ellipse fills the frame; Polygon and Star sit centered in it.

---

<a id="property-sides"></a>

int **sides** = `5`

- Range: 3 to 64

Corners of the polygon, or points of the star.

---

<a id="property-inner-radius"></a>

float **inner_radius** = `0.5`

- Range: 0 to 1

Star only: radius of the inner corners as a fraction of the outer radius.
