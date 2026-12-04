# SLIP — To-Do

Open work only. Finished work is recorded in `history.md`.

## 1. Release blockers (build and packaging)
- [ ] Track `slip.spec` (it is ignored by `*.spec` in `.gitignore`, so a fresh clone cannot `make build`).
- [ ] Stop bundling `images/` (personal test photos, `.saves/`); ship a small curated `examples/` folder if the welcome screen needs one.
- [ ] Prune `hidden_imports` to what PyInstaller cannot see (`google.genai`, `keyring` backends, `moderngl`); drop the deleted `slip.ui.node_graph`.
- [ ] Smoke test: build, launch `builds/slip.exe` offscreen, check a shader compiles, exit.
- [ ] Confirm the chat model IDs against the current Gemini list and that the API key never lands in project YAML, `chat_hist.yaml` or logs.

## 2. Cleanup (Fail Fast, Delete Aggressively)
- [ ] Audit the 20 `except Exception` sites; keep only real boundaries (render thread, chat network call, file open) and narrow them.
- [ ] Remove the remaining fallbacks and cut project size; plan the dependency tree first, keep modularity.
- [ ] Delete `slip_debug.log`; merge `sample_output/` into `examples/`.
- [ ] Fix the `QMouseEvent.pos()` deprecations (`position().toPoint()`) in `variables_panel.py` and the tests.
- [ ] Split `variables_panel.py` (cards / panel / preview wiring) and `inspector.py` (output-texture sections / layer dispatch).
- [ ] Tests use temporary QSettings: closing the main window in tests currently overwrites the user's saved layout.
- [ ] Verify the first click on an output card is near-instant.
- [ ] Open question: move snapping targets (`slip/ui/snapping.py`, composition guides) into `GuidesLayer` and expose snapping to layer scripts?

## 3. Projects as folders and custom layers
- [ ] Project is a folder: `<project>/project.slip` (YAML), `textures/`, `layers/` (custom layer scripts), `chat_hist.yaml`. Opening an old ZIP `.slip` extracts beside it and leaves it untouched; round-trip test before switching the save path.
- [ ] Optional `git init` and `agents.md` on project creation (like Godot); copy `docs/layers/` in beside `agents.md`.
- [ ] Layer packages from a git repo (system-wide or per project), and a way to make a git repo from a group of scripts.
- [ ] Code viewer tab beside the Canvas for custom layer scripts (for now: Open in VS Code).
- [ ] Custom layers in the Add Layer menu / quick-add palette (today they are added through YAML or the chat).

## 4. Layers
- [ ] Upscale filters: Bicubic, Lanczos, Mitchell-Netravali in `upscale.frag` with CPU oracles and parity tests; integer-factor or explicit `w`/`h` target.
- [ ] Rectangle (per-corner radius/bevel, border, feather) and Ellipse layers as SDF shaders on `TransformLayer`.
- [ ] Regular Polygon, Star, Hypocycloid, Freeform Polygon (vertex gizmo) on the same base.
- [ ] Text layer (font family, size, tracking, leading).
- [ ] Spot retouch brush (non-AI): circular brush filling a spot from the neighborhood mean.
- [ ] Layer parenting for vector/shape layers; `ArrayModifierLayer` (linear and grid) and `MirrorModifierLayer`.

## 5. Variables
- [ ] Variable types beyond `Texture2D`: `Float`, `Int`, `Bool`, `Color` first; `Curve`, `Gradient`, `Texture1D` later.
- [ ] Bind layer fields to project variables; reference them in fields as `$variable`.

## 6. YAML editor
- [ ] CST updates that keep cursor position and formatting during live sync.
- [ ] Highlight the active layer's block in the gutter; header quick actions (move up/down, toggle visibility).
- [ ] Fold chevrons synchronized with the Layer Hierarchy fold state.

## 7. Graph and tri-modal sync
- [ ] Node graph editor as an equal view of the compositing topology, synced both ways with Hierarchy and Code.
- [ ] Selection synced across Hierarchy, Graph and Code, styled "selected here" vs "selected elsewhere".

## 8. Release
- [ ] Bump `slip/__init__.py` (now `0.1.0`), show the version in the title bar / About.
- [ ] README: feature list, layer list, prerequisites (OpenGL 3.3, optional Gemini key), project-folder format.
- [ ] Add a release section to `history.md`, tag, attach `slip.exe` to a GitHub release.


we should store the chat (and diffs for undo redo) in a separate file called chat_hist.yaml in the slip project folder

add the ability for the chat to be able to create its own python code so that it can make its own custom layers. we want to be able to save layers into the project folder or into a common library for the executable to use cross project. we need a way of representing custom layers.
lets add a code viewer into the central panel (like how godot does it) so that the user can view the code that represents the layer. the layer's code (if saved to the project, should be saved in a sub folder. the yaml should reference the custom layer by path.)