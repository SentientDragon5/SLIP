# Noise

**Inherits:** [Procedural Layer](class_procedural_layer.md) **<** [Transform Layer](class_transform_layer.md) **<** [Layer](class_layer.md)

**YAML type:** `noise`

Procedural noise or gradient mapped from `color_low` (0) to `color_high` (1).

## Description

Noise is laid out in cells: `frequency` cells span the frame's short side. Gradients span the frame and ignore frequency, fractal and distortion. Move, rotate and scale the noise with the layer's transform; `wrap` decides what shows outside the frame, and `infinite` generates it everywhere.

## Properties

| Type | Name | Default |
|---:|---|---|
| String | [noise_type](#property-noise-type) | `Perlin` |
| int | [seed](#property-seed) | `0` |
| float | [frequency](#property-frequency) | `4.0` |
| String | [fractal](#property-fractal) | `fBM` |
| int | [octaves](#property-octaves) | `4` |
| float | [lacunarity](#property-lacunarity) | `2.0` |
| float | [gain](#property-gain) | `0.5` |
| float | [distortion](#property-distortion) | `0.0` |
| float | [jitter](#property-jitter) | `1.0` |
| String | [distance_metric](#property-distance-metric) | `Euclidean` |
| float | [minkowski_exponent](#property-minkowski-exponent) | `0.5` |
| bool | [normalize](#property-normalize) | `false` |
| bool | [seamless](#property-seamless) | `false` |
| bool | [invert](#property-invert) | `false` |
| bool | [infinite](#property-infinite) | `false` |
| Color | [color_low](#property-color-low) | `#000000` |
| Color | [color_high](#property-color-high) | `#FFFFFF` |

Also accepts the properties of [Procedural Layer](class_procedural_layer.md), [Transform Layer](class_transform_layer.md), [Layer](class_layer.md).

## Property Descriptions

<a id="property-noise-type"></a>

String **noise_type** = `Perlin`

- Options: Linear Gradient, Radial Gradient, Angular Gradient, Diamond Gradient, Value, Perlin, Simplex, Voronoi, Voronoi Edges

Gradient or noise algorithm.

---

<a id="property-seed"></a>

int **seed** = `0`

- Range: 0 to 1e+06

Different seeds give different noise with the same settings.

---

<a id="property-frequency"></a>

float **frequency** = `4.0`

- Range: 0.01 to 1000

Noise cells across the frame's short side.

---

<a id="property-fractal"></a>

String **fractal** = `fBM`

- Options: None, fBM, Ridged, Ping-Pong

How octaves combine: fBM sums them, Ridged folds each into sharp ridges, Ping-Pong bounces each into bands. None uses one octave.

---

<a id="property-octaves"></a>

int **octaves** = `4`

- Range: 1 to 8

Layers of finer noise added on top.

---

<a id="property-lacunarity"></a>

float **lacunarity** = `2.0`

- Range: 1 to 8

Frequency multiplier from one octave to the next.

---

<a id="property-gain"></a>

float **gain** = `0.5`

- Range: 0 to 1

Strength multiplier from one octave to the next (roughness).

---

<a id="property-distortion"></a>

float **distortion** = `0.0`

- Range: 0 to 10

Domain warp: displaces the lookup by noise, in cells.

---

<a id="property-jitter"></a>

float **jitter** = `1.0`

- Range: 0 to 1

Voronoi: how far feature points stray from their cell centers.

---

<a id="property-distance-metric"></a>

String **distance_metric** = `Euclidean`

- Options: Euclidean, Manhattan, Chebyshev, Minkowski

Voronoi: how distance to feature points is measured.

---

<a id="property-minkowski-exponent"></a>

float **minkowski_exponent** = `0.5`

- Range: 0.1 to 32

Voronoi with Minkowski distance: the exponent (1 is Manhattan, 2 is Euclidean; below 1 gives star-shaped cells).

---

<a id="property-normalize"></a>

bool **normalize** = `false`

Stretch each octave of Perlin and Simplex noise to fill 0 to 1 (they cluster around the middle otherwise; the other types already fill it).

---

<a id="property-seamless"></a>

bool **seamless** = `false`

Tile across the frame (frequency is rounded to whole cells; exact when lacunarity is a whole number). Simplex tiles by cross-fading shifted copies, which softens its contrast toward the middle of each tile.

---

<a id="property-invert"></a>

bool **invert** = `false`

Swap the low and high ends.

---

<a id="property-infinite"></a>

bool **infinite** = `false`

Generate everywhere instead of inside the frame: no size and no wrap; position, rotation and scale still move the noise, and frequency counts cells across the canvas's short side.

---

<a id="property-color-low"></a>

Color **color_low** = `#000000`

Color at 0.

---

<a id="property-color-high"></a>

Color **color_high** = `#FFFFFF`

Color at 1.
