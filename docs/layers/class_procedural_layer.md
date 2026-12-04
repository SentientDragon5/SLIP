# Procedural Layer

**Inherits:** [Transform Layer](class_transform_layer.md) **<** [Layer](class_layer.md)

**Inherited By:** [Filled Shape Layer](class_filled_shape_layer.md), [Noise](class_noise.md)

A layer generated from layer-local coordinates; its size defaults to the parent frame (the canvas).

## Properties

No properties of its own.

Also accepts the properties of [Transform Layer](class_transform_layer.md), [Layer](class_layer.md).

## YAML Keys

Written in project YAML but edited elsewhere in the editor.

| Type | Name | Default |
|---:|---|---|
| Vector2 | [size](#property-size) | `[0, 0]` |

## Property Descriptions

<a id="property-size"></a>

Vector2 **size** = `[0, 0]`

Size in pixels as [w, h]; 0 on an axis uses the parent's size (the canvas).
