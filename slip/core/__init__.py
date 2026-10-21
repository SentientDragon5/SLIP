"""
SLIP Core Package: Decoupled LayerTree and Headless Rendering Pipeline.
"""

from slip.core.layer_tree import LayerTree
from slip.core.renderer import SlipRenderer
from slip.core.project_io import ProjectIO

__all__ = ["LayerTree", "SlipRenderer", "ProjectIO"]
