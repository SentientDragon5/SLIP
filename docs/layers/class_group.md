# Group

**Inherits:** [Transform Layer](class_transform_layer.md) **<** [Layer](class_layer.md)

**YAML type:** `group`

Container layer acting as a folder for child layers, inheriting spatial transforms.

## Properties

No properties of its own.

Also accepts the properties of [Transform Layer](class_transform_layer.md), [Layer](class_layer.md).

## YAML Keys

Written in project YAML but edited elsewhere in the editor.

| Type | Name | Default |
|---:|---|---|
| Array | [layers](#property-layers) | `[]` |
| bool | [expanded](#property-expanded) | `true` |
| bool | [is_expanded](#property-is-expanded) | `true` |

## Property Descriptions

<a id="property-layers"></a>

Array **layers** = `[]`

Child layers, topmost first, in the same format as an output's layers.

---

<a id="property-expanded"></a>

bool **expanded** = `true`

Whether the group is unfolded in the Layer Hierarchy.

---

<a id="property-is-expanded"></a>

bool **is_expanded** = `true`

Older spelling of 'expanded'.
