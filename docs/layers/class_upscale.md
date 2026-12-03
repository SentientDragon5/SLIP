# Upscale

**Inherits:** [Layer](class_layer.md)

**YAML type:** `upscale`

Full-frame resample layer: scales the composite below it by scale_x/scale_y.

## Properties

| Type | Name | Default |
|---:|---|---|
| float | [scale_x](#property-scale-x) | `1.0` |
| float | [scale_y](#property-scale-y) | `1.0` |
| String | [filter](#property-filter) | `Smooth` |

Also accepts the properties of [Layer](class_layer.md).

## Property Descriptions

<a id="property-scale-x"></a>

float **scale_x** = `1.0`

- Range: 0.01 to 100

Horizontal resample factor for the composite below.

---

<a id="property-scale-y"></a>

float **scale_y** = `1.0`

- Range: 0.01 to 100

Vertical resample factor for the composite below.

---

<a id="property-filter"></a>

String **filter** = `Smooth`

- Options: Smooth, Nearest

Resampling filter: Smooth interpolates, Nearest keeps hard pixels.
