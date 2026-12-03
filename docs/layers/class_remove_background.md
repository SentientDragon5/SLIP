# Remove Background

**Inherits:** [Layer](class_layer.md)

**YAML type:** `remove_background`

Filter layer keying out a specified background color with feathering.

## Properties

| Type | Name | Default |
|---:|---|---|
| Color | [key_color](#property-key-color) | `#FFFFFF` |
| float | [tolerance](#property-tolerance) | `0.15` |
| float | [feather](#property-feather) | `0.05` |

Also accepts the properties of [Layer](class_layer.md).

## Property Descriptions

<a id="property-key-color"></a>

Color **key_color** = `#FFFFFF`

Background color made transparent.

---

<a id="property-tolerance"></a>

float **tolerance** = `0.15`

- Range: 0 to 1

How far a color may be from the key color and still be removed.

---

<a id="property-feather"></a>

float **feather** = `0.05`

- Range: 0 to 0.5

Width of the soft edge between removed and kept areas.
