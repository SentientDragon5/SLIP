# Render Texture

**Inherits:** [Transform Layer](class_transform_layer.md) **<** [Layer](class_layer.md)

**YAML type:** `render_texture`

Transformable layer drawing the live composite of a referenced Output Texture.

## Properties

| Type | Name | Default |
|---:|---|---|
| String | [output_name](#property-output-name) | `""` |
| Dictionary | [overrides](#property-overrides) | `{}` |

Also accepts the properties of [Transform Layer](class_transform_layer.md), [Layer](class_layer.md).

## Property Descriptions

<a id="property-output-name"></a>

String **output_name** = `""`

Name of the output texture rendered into this layer (a prefab instance).

---

<a id="property-overrides"></a>

Dictionary **overrides** = `{}`

Per-layer property overrides for the instanced output: {layer name: {property: value}}.
