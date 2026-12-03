# Color Grading

**Inherits:** [Layer](class_layer.md)

**YAML type:** `color_grading`

3-Way Color Grading adjustment layer with lift, gamma, gain, temperature, and tonal tints.

## Properties

| Type | Name | Default |
|---:|---|---|
| float | [lift](#property-lift) | `0.0` |
| float | [gamma](#property-gamma) | `1.0` |
| float | [gain](#property-gain) | `1.0` |
| float | [temperature](#property-temperature) | `0.0` |
| Color | [shadows_tint](#property-shadows-tint) | `#000000` |
| Color | [highlights_tint](#property-highlights-tint) | `#FFFFFF` |

Also accepts the properties of [Layer](class_layer.md).

## Property Descriptions

<a id="property-lift"></a>

float **lift** = `0.0`

- Range: -0.5 to 0.5

Raises or lowers the shadows.

---

<a id="property-gamma"></a>

float **gamma** = `1.0`

- Range: 0.2 to 3

Midtone curve; above 1 brightens midtones.

---

<a id="property-gain"></a>

float **gain** = `1.0`

- Range: 0 to 3

Multiplies the highlights.

---

<a id="property-temperature"></a>

float **temperature** = `0.0`

- Range: -1 to 1

Cool/blue (negative) to warm/amber (positive) white balance shift.

---

<a id="property-shadows-tint"></a>

Color **shadows_tint** = `#000000`

Color pushed into the shadows (black is neutral).

---

<a id="property-highlights-tint"></a>

Color **highlights_tint** = `#FFFFFF`

Color pushed into the highlights (white is neutral).
