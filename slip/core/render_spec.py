"""
SLIP Render Spec: Immutable layer-state snapshots for race-free rendering.

The GUI thread builds a RenderSpec from the live LayerTree via plain attribute
reads; render threads consume the snapshot and never touch live layer objects.
Render-time materialization rebuilds lightweight instances of the original
layer classes, so snapshot rendering is behavior-identical to live rendering
without duplicating any layer logic.
"""

from dataclasses import dataclass

from PySide6.QtCore import QObject
from PySide6.QtGui import QColor


@dataclass(frozen=True)
class LayerSnapshot:
    """Immutable copy of a single layer's render-relevant state.

    `state` is a shallow copy of the live layer's plain attributes (scalars,
    strings, QColor, and shared QImage references). `children` holds nested
    snapshots for container layers. Values must be treated as read-only after
    construction; the render thread never mutates them.
    """

    layer_class: type
    state: dict
    children: tuple["LayerSnapshot", ...] = ()

    @classmethod
    def from_layer(cls, layer) -> "LayerSnapshot":
        """Snapshot a live layer via plain attribute reads only (no methods)."""
        children = tuple(
            LayerSnapshot.from_layer(child)
            for child in (getattr(layer, "layers", None) or ())
        )
        state = dict(vars(layer))
        if children:
            # Container children are replaced by snapshots; materialize() swaps
            # them for renderable child views at render time.
            state["layers"] = children
        return cls(layer_class=type(layer), state=state, children=children)

    def materialize(self):
        """Rebuild a lightweight renderable instance from this snapshot.

        Skips custom __init__ side effects (file loading, UI construction).
        Layer render()/apply() implementations read only plain attributes, so
        the materialized view renders exactly like the live layer. Call on the
        rendering thread; the returned instance belongs to that thread.
        """
        view = self.layer_class.__new__(self.layer_class)
        QObject.__init__(view)
        view.__dict__.update(self.state)
        if self.children:
            view.layers = tuple(child.materialize() for child in self.children)
        return view


@dataclass(frozen=True)
class RenderSpec:
    """Immutable snapshot of everything one render pass needs."""

    layers: tuple[LayerSnapshot, ...]  # index 0 is visually foremost
    width: int
    height: int
    bg_color: QColor | None = None

    @classmethod
    def from_layers(
        cls,
        root_layers,
        width: int,
        height: int,
        bg_color: QColor | None = None,
    ) -> "RenderSpec":
        """Build a spec from live root layers (GUI thread only)."""
        return cls(
            layers=tuple(LayerSnapshot.from_layer(l) for l in (root_layers or ())),
            width=int(width),
            height=int(height),
            bg_color=QColor(bg_color) if bg_color is not None else None,
        )
