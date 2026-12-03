# Guides

**Inherits:** [Layer](class_layer.md)

**YAML type:** `guides`

Composition Guides layer rendering golden spirals, rule of thirds, diagonals, etc.

## Properties

| Type | Name | Default |
|---:|---|---|
| bool | [show_rule_of_thirds](#property-show-rule-of-thirds) | `true` |
| bool | [show_third_points](#property-show-third-points) | `true` |
| bool | [show_golden_ratio](#property-show-golden-ratio) | `false` |
| bool | [show_golden_spiral](#property-show-golden-spiral) | `false` |
| String | [spiral_orientation](#property-spiral-orientation) | `Top-Left` |
| bool | [show_center_cross](#property-show-center-cross) | `false` |
| bool | [show_diagonals](#property-show-diagonals) | `false` |
| bool | [show_harmonic_armature](#property-show-harmonic-armature) | `false` |
| Color | [guide_color](#property-guide-color) | `#4A9EFF` |
| String | [line_style](#property-line-style) | `Solid` |
| int | [line_width](#property-line-width) | `1` |

Also accepts the properties of [Layer](class_layer.md).

## Property Descriptions

<a id="property-show-rule-of-thirds"></a>

bool **show_rule_of_thirds** = `true`

Draw the rule-of-thirds grid.

---

<a id="property-show-third-points"></a>

bool **show_third_points** = `true`

Mark the four thirds focal points.

---

<a id="property-show-golden-ratio"></a>

bool **show_golden_ratio** = `false`

Draw the golden ratio (phi) grid.

---

<a id="property-show-golden-spiral"></a>

bool **show_golden_spiral** = `false`

Draw the golden (Fibonacci) spiral.

---

<a id="property-spiral-orientation"></a>

String **spiral_orientation** = `Top-Left`

- Options: Top-Left, Top-Right, Bottom-Left, Bottom-Right

Corner the golden spiral starts from.

---

<a id="property-show-center-cross"></a>

bool **show_center_cross** = `false`

Draw a cross through the center.

---

<a id="property-show-diagonals"></a>

bool **show_diagonals** = `false`

Draw the harmonic diagonals.

---

<a id="property-show-harmonic-armature"></a>

bool **show_harmonic_armature** = `false`

Draw the harmonic armature.

---

<a id="property-guide-color"></a>

Color **guide_color** = `#4A9EFF`

Color of the guide lines.

---

<a id="property-line-style"></a>

String **line_style** = `Solid`

- Options: Solid, Dashed, Dotted

Stroke style of the guide lines.

---

<a id="property-line-width"></a>

int **line_width** = `1`

- Range: 1 to 10

Guide line thickness in pixels.
