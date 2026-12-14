# Shape

**Inherits:** [Filled Shape Layer](class_filled_shape_layer.md) **<** [Procedural Layer](class_procedural_layer.md) **<** [Transform Layer](class_transform_layer.md) **<** [Layer](class_layer.md)

**YAML type:** `shape`

An ellipse or squircle filling the frame, or a regular polygon, star, hypocycloid, ring or cross centered in it (outer radius half the frame's short side, first corner pointing up).

## Properties

| Type | Name | Default |
|---:|---|---|
| String | [shape](#property-shape) | `Ellipse` |
| int | [sides](#property-sides) | `5` |
| float | [inner_radius](#property-inner-radius) | `0.5` |
| float | [arc](#property-arc) | `360.0` |
| float | [corner_exponent](#property-corner-exponent) | `4.0` |
| float | [arm_width](#property-arm-width) | `0.33` |

Also accepts the properties of [Filled Shape Layer](class_filled_shape_layer.md), [Procedural Layer](class_procedural_layer.md), [Transform Layer](class_transform_layer.md), [Layer](class_layer.md).

## Property Descriptions

<a id="property-shape"></a>

String **shape** = `Ellipse`

- Options: Ellipse, Polygon, Star, Hypocycloid, Ring, Squircle, Cross

Ellipse and Squircle fill the frame; the others sit centered in it.

---

<a id="property-sides"></a>

int **sides** = `5`

- Range: 3 to 64

Corners of the polygon, points of the star, or cusps of the hypocycloid.

---

<a id="property-inner-radius"></a>

float **inner_radius** = `0.5`

- Range: 0 to 1

Star: radius of the inner corners as a fraction of the outer radius. Ring: radius of the hole.

---

<a id="property-arc"></a>

float **arc** = `360.0`

- Range: 1 to 360 deg

Ring: angle swept, centered on the top (360 is a full ring).

---

<a id="property-corner-exponent"></a>

float **corner_exponent** = `4.0`

- Range: 1 to 32

Squircle: exponent of the curve (2 is an ellipse, higher is boxier).

---

<a id="property-arm-width"></a>

float **arm_width** = `0.33`

- Range: 0 to 1

Cross: width of the arms as a fraction of the cross's size.
