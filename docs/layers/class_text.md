# Text

**Inherits:** [Transform Layer](class_transform_layer.md) **<** [Layer](class_layer.md)

**YAML type:** `text`

Text in a style; fields set on the layer override the style's.

## Properties

| Type | Name | Default |
|---:|---|---|
| String | [text](#property-text) | `Text` |
| TextStyle | [style](#property-style) | `{}` |
| String | [font](#property-font) | `Arial` |
| float | [size](#property-size) | `48.0` |
| Color | [color](#property-color) | `#FFFFFF` |
| bool | [bold](#property-bold) | `false` |
| bool | [italic](#property-italic) | `false` |
| String | [align](#property-align) | `Left` |
| float | [outline_width](#property-outline-width) | `0.0` |
| Color | [outline_color](#property-outline-color) | `#000000` |
| Vector2 | [shadow_offset](#property-shadow-offset) | `[0, 0]` |
| Color | [shadow_color](#property-shadow-color) | `#000000` |

Also accepts the properties of [Transform Layer](class_transform_layer.md), [Layer](class_layer.md).

Does not accept `wrap`.

## YAML Keys

Written in project YAML but edited elsewhere in the editor.

| Type | Name | Default |
|---:|---|---|
| Vector2 | [box](#property-box) | `[0, 0]` |

## Property Descriptions

<a id="property-text"></a>

String **text** = `Text`

The text; each new line starts a line.

---

<a id="property-style"></a>

TextStyle **style** = `{}`

Text style: a Text Style variable ($name) or a mapping of style fields written in place. Its fields are this layer's defaults; a field set on the layer overrides it.

---

<a id="property-font"></a>

String **font** = `Arial`

Font family (a family the system does not have falls back to a similar one).

---

<a id="property-size"></a>

float **size** = `48.0`

- Range: 1 to 2000 px

Font size in pixels.

---

<a id="property-color"></a>

Color **color** = `#FFFFFF`

Fill color of the glyphs.

---

<a id="property-bold"></a>

bool **bold** = `false`

Bold weight.

---

<a id="property-italic"></a>

bool **italic** = `false`

Italic.

---

<a id="property-align"></a>

String **align** = `Left`

- Options: Left, Center, Right

Alignment of the lines within the text block.

---

<a id="property-outline-width"></a>

float **outline_width** = `0.0`

- Range: 0 to 200 px

Outline around the glyphs in pixels (0: none).

---

<a id="property-outline-color"></a>

Color **outline_color** = `#000000`

Outline color.

---

<a id="property-shadow-offset"></a>

Vector2 **shadow_offset** = `[0, 0]`

Shadow offset in pixels as [x, y] ([0, 0]: no shadow).

---

<a id="property-shadow-color"></a>

Color **shadow_color** = `#000000`

Shadow color (its alpha is the shadow's opacity).

---

<a id="property-box"></a>

Vector2 **box** = `[0, 0]`

Text box in pixels as [w, h] (the canvas handles set it): a width wraps lines at it; 0 on an axis fits the text.
