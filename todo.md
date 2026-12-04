# SLIP — To-Do

Open work only, in the order we want to do it. Finished work is recorded in `history.md`.
Each section lists what it needs ("Needs") so prerequisites land first.

Undo rule: the document undo stack (Ctrl+Z, `commit_undo`) and the chat's revert/reapply history (`chat_hist.yaml`) are separate stacks and stay separate. Anything new that edits the document (gizmo, strokes, preferences that live in the project) goes on the document stack only.

## 1. Foundations (unblock everything below)
- [ ] One layer transform function: `layer_to_document(layer, doc_w, doc_h) -> QTransform` replaces the copies in `transform_layer.py`, `group_layer.py`, `output_texture_layer.py`, `gpu_engine._fragment_to_image_transform` and the gizmo's center math; group bounds and snapping use it too. CPU/GPU parity test.
- [ ] Tests use temporary QSettings: closing the main window in tests currently overwrites the user's saved layout.
- [ ] Fix the `QMouseEvent.pos()` deprecations (`position().toPoint()`) in `variables_panel.py` and the tests.

## 2. Preferences
Every preference has a declared default (like `Prop`), is saved only when it differs, and lives in one of two YAML files.
- [ ] Declare preferences once (key, default, description, range, scope) so the window, validation and saving come from one list, the same way `PROPERTIES` drives the inspector.
- [ ] Editor preferences (per installation): `<user data>/SLIP/preferences.yaml`. Moves out of QSettings: `renderer/use_gpu`, `chat/model`, `chat/max_image_size`, `chat/rescale_percent`, `chat/max_changes`, recent files. Window layout/geometry and script trust may stay in QSettings (machine state, not preferences); the API key stays in `keyring`.
- [ ] Project preferences: a `preferences:` block in the project YAML (only overrides), e.g. default new-texture format, default draw-layer resolution, export folder. A project value overrides the editor value where both exist.
- [ ] Preferences window (Edit > Preferences): Editor / Project tabs, categories on the left, rows built with `inspector_row()` / `make_reset_btn()` so every overridden value shows the reset arrow.

## 3. Projects as folders
Needed by: draw layers (pixels need a `textures/` folder).
- [ ] Project is a folder: `<project>/project.slip` (YAML), `textures/`, `layers/` (custom layer scripts), `chat_hist.yaml`. Opening an old ZIP `.slip` extracts beside it and leaves it untouched; round-trip test before switching the save path.
- [ ] Optional `git init` and `agents.md` on project creation (like Godot); copy `docs/layers/` in beside `agents.md`.

## 4. Pivot and anchors
Needs: 1 (one transform function).
- [ ] `pivot` on every `TransformLayer`: rotation/scale origin as a fraction of the layer, default `[0.5, 0.5]`.
- [ ] `anchor`: the point on the parent that `position` is measured from, as a fraction, default `[0.5, 0.5]` (both defaults reproduce today's layout, so old YAML is unchanged).
- [ ] Parent of a layer inside a group: the group's explicit size if it has one, else the canvas (group bounds come from the children, so anchoring to them would be circular).
- [ ] Inspector: 9-point anchor preset grid (Godot-style); gizmo: draggable pivot handle.
- [ ] Later, only if needed: Godot stretch anchors (left/top/right/bottom with offsets).

## 5. Procedural layers on the GPU
Needs: 1.
- [ ] GPU dispatch by capability, not type name: any layer with an `image` draws as a raster quad (today only `"Import Layer"` does).
- [ ] Generator pass: a shader computes color in layer-local coordinates, then blends with the quad's blend code (move the blend functions into `common.glsl` so both use them).
- [ ] Bind generator uniforms from `PROPERTIES` (`u_<name>`) instead of one hand-written binder per layer.
- [ ] `ProceduralLayer(TransformLayer)` base: size (default the document frame, like Crop), fill color, feather; NumPy CPU oracle and parity test per layer.
- [ ] Rect layer: per-corner radius or bevel, border, feather (SDF).
- [ ] Shape layer: modes circle/ellipse, regular polygon, star, hypocycloid; candidates for more: ring/arc, squircle, cross.
- [ ] Noise layer. Types: gradient (linear, radial, angular, diamond), simple (value), Perlin, simplex, Voronoi, Voronoi edges. Parameters after Godot's FastNoiseLite / NoiseTexture2D and Blender's Noise / Voronoi / Gradient textures (verify against their current docs): seed, frequency/scale, offset, fractal type (none / fBM / ridged / ping-pong), octaves, lacunarity, gain/roughness, distortion (domain warp), Voronoi randomness/jitter, distance metric (Euclidean / Manhattan / Chebyshev / Minkowski), seamless, invert, normalize. Integer hash (PCG) so a seed matches on CPU and GPU. Two colors (low/high) until the `Gradient` variable type exists.
- [ ] Freeform polygon (vertex gizmo) on the same base.

## 6. Blend modes for combining textures
The point of subtextures: combine draw textures with procedural textures (e.g. a rect) through layer operations, using Render Texture layers and groups.
- [ ] Add `Add`, `Subtract`, `Difference` and `Clip` (destination-in: keep what is below only where this layer has alpha), on both QPainter and the GPU blend shader, with parity tests. `Clip` covers cutouts until masks exist.

## 7. Draw layer
Needs: 1, 3 (`textures/`), 6 is useful for combining. Reference: Aseprite for tools, Substance Painter for tool settings.
- [ ] Canvas tool system: active tool, tool options bar (size, foreground/background color via `ColorPickerBox` / `ColorPickerDialog`, X swaps them, Alt eyedropper), shortcuts active only while the canvas has focus, brush cursor.
- [ ] Pixel storage in layer space, not canvas space: the layer has its own pixel format, resolution (pixels per document unit, relative to the canvas or absolute) and origin. Changing the resolution resamples in place without moving the drawing; resizing the canvas does not move it either.
- [ ] Unbounded canvas: store pixels in tiles that are created when painted, so a draw layer can grow past the canvas in any direction (infinite canvas). Saved as tiles or a cropped PNG plus origin in `textures/`.
- [ ] Format: default RGBA 8-bit sRGB (matches the 8-bit compositing working space and painting). The format is a `TextureFormat`, so a draw layer can be `R` 8-bit (future masks) or 16-bit (heightmaps); a project preference sets the default.
- [ ] Tools: B brush, E eraser (toggle; untoggling returns to the previous tool), L line, F flood fill; shift-click draws a line from the last point; hard-edged pixels. Defaults: a new draw layer is transparent; the brush paints opaque white (alpha 255).
- [ ] Stroke undo on the document stack: one command per stroke storing the changed tiles before/after (not a YAML snapshot). Undoing a draw layer's deletion must restore its unsaved pixels (today reconcile rebuilds it from its file path).
- [ ] GPU texture cache keyed by a revision counter on the layer instead of hashing the image bytes, so painting stays live.

## 8. Masks (research first; do not build yet)
- [ ] Study how Substance Painter adds a mask to a layer or folder (right-click: black / white / bitmap mask; the mask is its own stack of paint, fill and generator steps).
- [ ] Defaults to plan for: grayscale, 8-bit, R channel only, canvas resolution. The draw layer's paint code writes to a buffer of any `TextureFormat`, so it can paint masks later; a mask is a child stack on a layer, reusing group machinery.

## 9. Variables
- [ ] Variable types beyond `Texture2D`: `Float`, `Int`, `Bool`, `Color` first; `Curve`, `Gradient` (noise color ramp), `Texture1D` later.
- [ ] Bind layer fields to project variables; reference them in fields as `$variable`.

## 10. Custom layer workflow
- [ ] Custom layers in the Add Layer menu / quick-add palette (today they are added through YAML or the chat).
- [ ] Code viewer tab beside the Canvas for custom layer scripts (for now: Open in VS Code).
- [ ] Layer packages from a git repo (system-wide or per project), and a way to make a git repo from a group of scripts.

## 11. More layers
- [ ] Upscale filters: Bicubic, Lanczos, Mitchell-Netravali in `upscale.frag` with CPU oracles and parity tests; integer-factor or explicit `w`/`h` target.
- [ ] Text layer (font family, size, tracking, leading).
- [ ] Spot retouch brush (non-AI): circular brush filling a spot from the neighborhood mean (uses the canvas tool system from 7).
- [ ] Layer parenting for vector/shape layers; `ArrayModifierLayer` (linear and grid) and `MirrorModifierLayer`.

## 12. Cleanup (Fail Fast, Delete Aggressively)
- [ ] Audit the 20 `except Exception` sites; keep only real boundaries (render thread, chat network call, file open) and narrow them.
- [ ] Remove the remaining fallbacks and cut project size; plan the dependency tree first, keep modularity.
- [ ] Delete `slip_debug.log`; merge `sample_output/` into `examples/`.
- [ ] Split `variables_panel.py` (cards / panel / preview wiring) and `inspector.py` (output-texture sections / layer dispatch).
- [ ] Verify the first click on an output card is near-instant.
- [ ] Open question: move snapping targets (`slip/ui/snapping.py`, composition guides) into `GuidesLayer` and expose snapping to layer scripts?

## 13. YAML editor
- [ ] CST updates that keep cursor position and formatting during live sync.
- [ ] Highlight the active layer's block in the gutter; header quick actions (move up/down, toggle visibility).
- [ ] Fold chevrons synchronized with the Layer Hierarchy fold state.

## 14. Graph and tri-modal sync
- [ ] Node graph editor as an equal view of the compositing topology, synced both ways with Hierarchy and Code.
- [ ] Selection synced across Hierarchy, Graph and Code, styled "selected here" vs "selected elsewhere".

## 15. Release
- [ ] Track `slip.spec` (it is ignored by `*.spec` in `.gitignore`, so a fresh clone cannot `make build`).
- [ ] Stop bundling `images/` (personal test photos, `.saves/`); ship a small curated `examples/` folder if the welcome screen needs one.
- [ ] Prune `hidden_imports` to what PyInstaller cannot see (`google.genai`, `keyring` backends, `moderngl`); drop the deleted `slip.ui.node_graph`.
- [ ] Smoke test: build, launch `builds/slip.exe` offscreen, check a shader compiles, exit.
- [ ] Confirm the chat model IDs against the current Gemini list and that the API key never lands in project YAML, `chat_hist.yaml`, `preferences.yaml` or logs.
- [ ] Bump `slip/__init__.py` (now `0.1.0`), show the version in the title bar / About.
- [ ] README: feature list, layer list, prerequisites (OpenGL 3.3, optional Gemini key), project-folder format.
- [ ] Add a release section to `history.md`, tag, attach `slip.exe` to a GitHub release.


To sort:
- currently custom layers are not showing up in documentation. the fields and parameters should be able to be viewed thru the documentation viewer.
- the sensitivity on dragging a number or slider (any of them) is too high.
- the color wheel's background of the menu is inconsistant with the theme of the project. lets review how the theme works, fix this instance and any other spots that could have issues.
- the canvas is missing some classic features of canvases, such as how photoshop does the ruler to view size on sides.