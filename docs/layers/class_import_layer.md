# Import Layer

**Inherits:** [Transform Layer](class_transform_layer.md) **<** [Layer](class_layer.md)

**YAML type:** `import`

Layer representing an imported raster image (PNG, JPG, JPEG) with background loading.

## Properties

No properties of its own.

Also accepts the properties of [Transform Layer](class_transform_layer.md), [Layer](class_layer.md).

## YAML Keys

Written in project YAML but edited elsewhere in the editor.

| Type | Name | Default |
|---:|---|---|
| String | [path](#property-path) | `""` |
| String | [file_path](#property-file-path) | `""` |

## Property Descriptions

<a id="property-path"></a>

String **path** = `""`

Image file to load, relative to the project or absolute.

---

<a id="property-file-path"></a>

String **file_path** = `""`

Older spelling of 'path'.
