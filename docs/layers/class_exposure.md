# Exposure

**Inherits:** [Layer](class_layer.md)

**YAML type:** `exposure`

Adjustment layer controlling Exposure (EV), Offset, and Gamma.

## Properties

| Type | Name | Default |
|---:|---|---|
| float | [exposure](#property-exposure) | `0.0` |
| float | [offset](#property-offset) | `0.0` |
| float | [gamma](#property-gamma) | `1.0` |

Also accepts the properties of [Layer](class_layer.md).

## Property Descriptions

<a id="property-exposure"></a>

float **exposure** = `0.0`

- Range: -10 to 10 EV

Brightness in photographic stops; +1 doubles the light, -1 halves it.

---

<a id="property-offset"></a>

float **offset** = `0.0`

- Range: -1 to 1

Adds a constant to every channel, moving the black level.

---

<a id="property-gamma"></a>

float **gamma** = `1.0`

- Range: 0.01 to 10

Midtone curve; values above 1 brighten midtones, below 1 darken them.
