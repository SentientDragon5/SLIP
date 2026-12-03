"""Run a layer's declared Actions (slip.layers.properties.Action).

An action computes values from the image composited below its layer, such as the
Horizon tilt or a recommended crop. The inspector buttons and the chat assistant
both run actions through here, so they always see the same input.
"""

from PySide6.QtGui import QImage

from slip.core.layer_tree import LayerTree
from slip.core.render_spec import RenderSpec
from slip.core.renderer import SlipRenderer
from slip.layers.base_layer import BaseLayer


def image_below(layer_tree: LayerTree, layer: BaseLayer) -> QImage:
    """Composite of the layers under `layer` in its own stack (root or group)."""
    siblings, index = layer_tree.find_parent(layer)
    if siblings is None:
        raise ValueError(f"Layer '{layer.name}' is not in the active output.")
    output = layer_tree.active_output
    spec = RenderSpec.from_layers(
        siblings[index + 1:],  # index 0 is the top of the stack
        layer_tree.width,
        layer_tree.height,
        format=output.get_effective_format(),
        outputs=layer_tree.output_textures,
        owner_output=output.name,
    )
    return SlipRenderer.render(spec, include_background=False)


def run_layer_action(layer_tree: LayerTree, layer: BaseLayer, action_name: str) -> str:
    """Run `action_name` on `layer` and return its one-line summary."""
    if not any(action.name == action_name for action in layer.ACTIONS):
        available = ", ".join(action.name for action in layer.ACTIONS) or "none"
        raise ValueError(
            f"Layer '{layer.name}' has no action '{action_name}' (available: {available})."
        )
    return getattr(layer, action_name)(image_below(layer_tree, layer))
