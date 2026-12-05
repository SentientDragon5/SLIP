# Outline

**Inherits:** [Layer](class_layer.md)

**YAML type:** `outline`

Filter layer stroking the outline of the image below.

## Properties

| Type | Name | Default |
|---:|---|---|
| Color | [color](#property-color) | `#000000` |
| int | [width](#property-width) | `1` |
| String | [position](#property-position) | `Outside` |
| String | [shape](#property-shape) | `Circle` |

Also accepts the properties of [Layer](class_layer.md).

## Property Descriptions

<a id="property-color"></a>

Color **color** = `#000000`

Color of the stroke; its alpha scales the stroke's opacity.

---

<a id="property-width"></a>

int **width** = `1`

- Range: 1 to 32 px

Stroke width in pixels.

---

<a id="property-position"></a>

String **position** = `Outside`

- Options: Outside, Inside, Center

Outside strokes behind the image, Inside over its edge, Center straddles the edge.

---

<a id="property-shape"></a>

String **shape** = `Circle`

- Options: Circle, Square, Diamond

Footprint of the stroke: round corners (Circle), or the crisp pixel-art Square and Diamond.
