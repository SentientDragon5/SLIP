"""
SLIP Render Spec: Immutable layer-state snapshots for race-free rendering.

The GUI thread builds a RenderSpec from the live LayerTree via plain attribute
reads; render threads consume the snapshot and never touch live layer objects.
Render-time materialization rebuilds lightweight instances of the original
layer classes, so snapshot rendering is behavior-identical to live rendering
without duplicating any layer logic.
"""

from dataclasses import dataclass, replace

from PySide6.QtCore import QObject
from PySide6.QtGui import QColor

from slip.core.texture_format import TextureFormat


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
    format: TextureFormat = TextureFormat()  # declared storage format of the output

    @classmethod
    def from_layers(
        cls,
        root_layers,
        width: int,
        height: int,
        bg_color: QColor | None = None,
        format: TextureFormat | None = None,
        outputs=None,
        owner_output: str | None = None,
    ) -> "RenderSpec":
        """Build a spec from live root layers (GUI thread only).

        outputs: the document's OutputTexture objects, enabling Render Texture
        layers to embed the live spec of their referenced output. owner_output
        seeds the cycle-detection set with the output these root layers belong
        to. When outputs is None, Render Texture layers snapshot without a
        nested spec and render transparent.
        """
        resolver = {out.name: out for out in (outputs or ())}
        resolving = {owner_output} if owner_output else set()
        layers = tuple(cls._snapshot_with_resolution(l, resolver, resolving) for l in (root_layers or ()))
        return cls(
            layers=layers,
            width=int(width),
            height=int(height),
            bg_color=QColor(bg_color) if bg_color is not None else None,
            format=format if format is not None else TextureFormat(),
        )

    @classmethod
    def _snapshot_with_resolution(cls, layer, resolver: dict, resolving: set[str]) -> LayerSnapshot:
        """Snapshot a layer, resolving Render Texture references against the document."""
        snap = LayerSnapshot.from_layer(layer)
        if getattr(layer, "LAYER_TYPE", None) == "Render Texture":
            target_name = getattr(layer, "output_name", "")
            nested = cls._build_spec_for_output(resolver.get(target_name), resolver, resolving)
            overrides = getattr(layer, "overrides", None)
            if nested is not None and overrides:
                nested = cls._apply_overrides(nested, overrides)
            snap = replace(snap, state={**snap.state, "nested_spec": nested})
        return snap

    @classmethod
    def _apply_overrides(cls, spec: "RenderSpec", overrides: dict) -> "RenderSpec":
        """Apply Godot-style prefab overrides to a nested spec's layer snapshots.

        Overrides are keyed by layer name and only touch properties the snapshot
        actually has, so a renamed/removed property is ignored rather than
        silently corrupting the render state.
        """
        def apply_to_snapshots(snapshots):
            result = []
            for snap in snapshots:
                state = dict(snap.state)
                props = overrides.get(snap.state.get("name"), {})
                for key, value in props.items():
                    if key not in state:
                        continue
                    original = state[key]
                    if isinstance(original, QColor) and isinstance(value, str):
                        value = QColor(value)
                    state[key] = value
                children = apply_to_snapshots(snap.children) if snap.children else snap.children
                if children:
                    state["layers"] = children
                result.append(replace(snap, state=state, children=children))
            return tuple(result)

        return replace(spec, layers=apply_to_snapshots(spec.layers))

    @classmethod
    def _build_spec_for_output(cls, output_tex, resolver: dict, resolving: set[str]) -> "RenderSpec | None":
        """Build the live spec of a referenced output; None when missing or cyclic."""
        if output_tex is None or output_tex.name in resolving:
            return None
        nested_resolving = resolving | {output_tex.name}
        layers = tuple(
            cls._snapshot_with_resolution(l, resolver, nested_resolving)
            for l in output_tex.layers
        )
        return cls(
            layers=layers,
            width=int(output_tex.width),
            height=int(output_tex.height),
            bg_color=QColor(output_tex.bg_color) if output_tex.bg_color is not None else None,
            format=output_tex.get_effective_format(),
        )
