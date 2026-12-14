# Polygon

**Inherits:** [Filled Shape Layer](class_filled_shape_layer.md) **<** [Procedural Layer](class_procedural_layer.md) **<** [Transform Layer](class_transform_layer.md) **<** [Layer](class_layer.md)

**YAML type:** `polygon`

A filled polygon through `points`, each a fraction of the frame ([0, 0] top left, [1, 1] bottom right), so resizing the frame scales the outline. Edges may cross: the even-odd rule decides what is inside. Edit the vertices on the canvas with the Edit Points tool.

## Properties

| Type | Name | Default |
|---:|---|---|
| Array | [points](#property-points) | `[[0.5, 0.1], [0.9, 0.9], [0.1, 0.9]]` |

Also accepts the properties of [Filled Shape Layer](class_filled_shape_layer.md), [Procedural Layer](class_procedural_layer.md), [Transform Layer](class_transform_layer.md), [Layer](class_layer.md).

## Property Descriptions

<a id="property-points"></a>

Array **points** = `[[0.5, 0.1], [0.9, 0.9], [0.1, 0.9]]`

Vertices as [x, y] fractions of the frame, in order (3 to 64). On the canvas, with the Edit Points tool: drag a vertex, click an edge to add one, Ctrl+click a vertex to remove it.
