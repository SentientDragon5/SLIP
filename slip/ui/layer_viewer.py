"""
SLIP Layer Viewer (Deprecated alias for Layer Hierarchy).
Re-exports from slip.ui.layer_hierarchy for backward compatibility.
"""

from slip.ui.layer_hierarchy import (
    LayerHierarchy,
    LayerViewer,
    LayerItemWidget,
    LayerTreeWidget,
)

__all__ = ["LayerHierarchy", "LayerViewer", "LayerItemWidget", "LayerTreeWidget"]
