# SLIP — To-Do

Open work only, in the order we want to do it. Finished work is recorded in `history.md`.
Each section lists what it needs ("Needs") so prerequisites land first.

Undo rule: the document undo stack (Ctrl+Z, `commit_undo`) and the chat's revert/reapply history (`chat_hist.yaml`) are separate stacks and stay separate. Anything new that edits the document (gizmo, strokes, preferences that live in the project) goes on the document stack only.

## 1. Must haves (highest priority)
- [ ] Ctrl+D duplicates the selected layers, each copy placed right after its original.
- [ ] Copy names count up: "Arm 1" duplicates or pastes as "Arm 2", not "Arm 1 1" (`get_unique_layer_name` in `slip/layers/base_layer.py`).
- [ ] Number fields show no trailing decimals by default ("12 px", "12.5 px"); typing and scrubbing keep full precision.
- [ ] Width and height fields always have the aspect link button; the shape layer's Size (`procedural_layer.py`) has none today.
- [ ] Typing a new `$name` into a field creates that variable with the field's type and current value, then binds the field (one undo step).
- [ ] Layer presets in the quick-add palette: typing "circle" adds a Shape layer named Circle that is a circle, "star" a Shape layer named Star that is a star (also polygon, triangle, hexagon, square).
- [ ] Canvas tools, game-engine style, in the toolbar and always available: Select (cursor icon: click a layer on the canvas, Shift/Ctrl+click to add, drag a box, click empty canvas to clear), Move, Rotate, Scale and Move Pivot, all working on a multi-selection. Blender keys: W select, G move, R rotate, S scale; G/R/S pressed with the canvas focused start a mouse-follow transform (click or Enter confirms, Esc or right-click cancels). Layer visibility moves from V to H. Needs an AGENTS.md change: these tools belong to the canvas, not to layers.

## 2. Projects as folders (follow-up)
- [ ] Output thumbnails in `.cache/` (written on save, used by Open Recent / the welcome screen); rebuilt when missing.

## 3. Pivot, anchors and canvas interaction (follow-ups)
- [ ] Context hints for the remaining interactions (`show_hints` in `slip/ui/context_hints.py`): number-field scrubbing (Shift fine, Ctrl coarse), crop and horizon overlay handles, Layer Hierarchy drag, the color picker's eyedropper.
- [ ] Snapping inside a transformed group: the gizmo turns snapping off there, and snap targets of children ignore their group's transform (`snapping.py` uses `parent_rect`). Map targets through `LayerTree.parent_to_document`.

## 4. Procedural layers (follow-ups)
- [ ] Shape modes not built yet: hypocycloid, ring/arc, squircle, cross.
- [ ] Noise options not built yet: normalize, Minkowski distance. Simplex does not tile with `seamless` (wraps periods of a square lattice only), so Repeat shows seams for it.
- [ ] Wrap: hide the Wrap row for infinite noise; consider Blender's "Extend" (edge pixels stretch outward).
- [ ] Polygon: edit vertex positions in the inspector (shows a note now); snap dragged vertices.

## 5. Draw layer (follow-ups)
First version done (history 25): tiled layer-space pixels, brush / eraser / line / fill, tool options bar, stroke undo, cropped PNG in `textures/`.
- [ ] Resolution: pixels per document unit (relative to the canvas or absolute); changing it resamples in place without moving the drawing. Today one layer pixel is one frame pixel.
- [ ] Format: a `TextureFormat` per draw layer (`R` 8-bit for masks, 16-bit for heightmaps) and a project preference for the default (`Pref` with `scope=PROJECT`, like `textures.bit_depth`). Today RGBA 8-bit only.
- [ ] Live painting cost: every mouse move re-bakes the whole drawing into one image and re-uploads it. Bake and upload only the dirty tiles (or draw tiles as separate quads) once drawings get large.
- [ ] Pixel-perfect option for 1 px strokes (drop the L-shaped corners of Bresenham steps, as Aseprite does).
- [ ] A renamed draw layer saves to a new PNG and leaves the old one in `textures/`.

## 6. Masks (research first; do not build yet)
- [ ] Study how Substance Painter adds a mask to a layer or folder (right-click: black / white / bitmap mask; the mask is its own stack of paint, fill and generator steps).
- [ ] Defaults to plan for: grayscale, 8-bit, R channel only, canvas resolution. The draw layer's paint code writes to a buffer of any `TextureFormat`, so it can paint masks later; a mask is a child stack on a layer, reusing group machinery.

## 7. Variables (follow-ups)
Float / Int / Bool / Color variables and `$name` field bindings done (history 26).
- [ ] Variable types `Curve`, `Gradient` (noise color ramp), `Texture1D`.
- [ ] A `Vector2` variable that binds a whole pair (position, scale, size); components bind to Float / Int today.
- [ ] Drag a variable row onto an inspector field to bind it; drag rows between groups (Move to Group menu today).
- [ ] Multi-selection edits copy values to the other selected layers without their bindings.

## 8. Custom layer workflow
- [ ] Custom layers in the documentation viewer: their fields (`PROPERTIES`) and actions should appear in the Layer Reference like built-in layers (project and library scripts, read statically without running untrusted code).
- [ ] Existing project and library scripts in the Add Layer menu / quick-add palette (the palette makes new ones from the templates; existing ones are added through YAML or the chat).
- [ ] Tell the chat assistant about GLSL layers (`available_scripts_text` lists `.py` scripts only; the system prompt shows the Python API).
- [ ] Code viewer tab beside the Canvas for custom layer scripts (for now: Open in VS Code).
- [ ] Layer packages from a git repo (system-wide or per project), and a way to make a git repo from a group of scripts.

## 9. More layers
- [ ] Upscale filters: Bicubic, Lanczos, Mitchell-Netravali in `upscale.frag` with goldens; integer-factor or explicit `w`/`h` target.
- [ ] Text layer follow-ups (layer, Text Style variables and box wrapping done, history 27-28): tracking and leading, shadow blur, editing the text on the canvas, sharp text when rotated or scaled (today the image is resampled like any raster).
- [ ] Spot retouch brush (non-AI): circular brush filling a spot from the neighborhood mean (uses the canvas tool system from 5).
- [ ] Layer parenting for vector/shape layers; `ArrayModifierLayer` (linear and grid) and `MirrorModifierLayer`.

## 10. Cleanup (Fail Fast, Delete Aggressively)
- [ ] No work on the UI thread that can block it: opening and saving projects run synchronously on the GUI thread and `SlipStatusBar` calls `QApplication.processEvents()` to repaint mid-handler (re-entrant: queued signals, including render results, run inside whatever handler started the activity). Move project open/save/export to a worker with results delivered by signal, then delete the `processEvents()` calls.
- [ ] Audit the 20 `except Exception` sites; keep only real boundaries (render thread, chat network call, file open) and narrow them.
- [ ] Remove the remaining fallbacks and cut project size; plan the dependency tree first, keep modularity.
- [ ] Delete `slip_debug.log`.
- [ ] Split `variables_panel.py` (cards / panel / preview wiring) and `inspector.py` (output-texture sections / layer dispatch).
- [ ] Verify the first click on an output card is near-instant.
- [ ] Open question: move snapping targets (`slip/ui/snapping.py`, composition guides) into `GuidesLayer` and expose snapping to layer scripts?

## 11. YAML editor
- [ ] CST updates that keep cursor position and formatting during live sync.
- [ ] Highlight the active layer's block in the gutter; header quick actions (move up/down, toggle visibility).
- [ ] Fold chevrons synchronized with the Layer Hierarchy fold state.
- [ ] find and replace

## 12. Release
Done (uncommitted): spec bundles the shaders and the app icon (`examples/icon/icon.ico`) and copies `examples/cliff` and `examples/icon` beside the exe, hidden imports pruned, version in title bar and Help > About, README rewritten, API-key help box in the chat setup, key-leak test, model IDs checked.
- [ ] Build (`make build`) and smoke test `builds/slip.exe`: the status bar names the GPU, and with Preferences > Renderer > Force software rendering it names Mesa "(software)" after a restart; the window and exe show the icon, Cliff Example and Icon Example open from the welcome screen, the chat panel opens, Export writes a file, `slip.exe --export examples\icon\project.slip` rerenders the icon (examples/icon/README.md).
- [ ] Decide the release version (`slip/__init__.py` is `0.1.0`).
- [ ] Add a release section to `history.md`, tag, attach the `make release` zip to a GitHub release.
- [ ] `make release`: zip `slip.exe`, `examples/`, `README.md` and `credits.md` as `SLIP-<version>-win64.zip` for the GitHub release (leave out exported files such as the 12 MB `examples/cliff/cliff.png`).

## 13. Graph and tri-modal sync
- [ ] Node graph editor as an equal view of the compositing topology, synced both ways with Hierarchy and Code.
- [ ] Selection synced across Hierarchy, Graph and Code, styled "selected here" vs "selected elsewhere".
