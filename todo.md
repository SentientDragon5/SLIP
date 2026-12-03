# SLIP — Active To-Do List

## 1. High-Priority Viewport & Spatial Bug Fixes
- [ ] Tab Detaching Bug: Fix dock widget undocking logic so tabs drag reliably out of tab groups.
- [ ] Layer Visibility Toggle: Fix outliner eye-icon toggling bug in `LayerHierarchy`.
- [ ] Gizmo Anchor Transformation:
  - [ ] Scale from opposite corner by default; hold `Alt`/`Option` to scale from center.
  - [ ] Commit transformed gizmo coordinates to Inspector and YAML editor on drag release.
- [x] Tab Detaching Bug: Fix dock widget undocking logic so tabs drag reliably out of tab groups.
- [x] Layer Visibility Toggle: Fix outliner eye-icon toggling bug in `LayerHierarchy`.
- [x] Gizmo Anchor Transformation:
  - [x] Scale from opposite corner by default; hold `Alt`/`Option` to scale from center.
  - [x] Commit transformed gizmo coordinates to Inspector and YAML editor on drag release.
- [x] Snapping Engine:
  - [x] Implement bounding/center snapping for transform gizmos.
  - [x] Support snap targets: canvas bounds, layer bounds, and composition guides.
- [x] lets decouple the transform (and gizmos in general) from the actual rendered image. moving the gizmo should be instantaneous and fluid. the actual image (rendered as close to real time) can lag (because some operations will), but the gizmo (and the User interface as a whole should be decoupled.)

## 2. Interactive Cropping & Composition Tools
- [x] Crop Tool & Procedural Crop Layer:
  - [x] Freeform bounding box crop and aspect ratio presets (1:1, 4:3, 16:9, 3:2, custom `w:h`), and resolution presets (HD, QHD).
  - [x] Layer-based cropping: Place as a layer in hierarchy to redefine final output canvas dimensions.
  - [x] Canvas rendering: Crop leveled as new active canvas bounds.
  - [x] Out-of-bounds canvas indicator: When selecting layers below the crop, display full uncropped source with a darkened overlay outside a crisp white canvas boundary rectangle.
- [ ] Composition Guides as Non-Rendering Layers:
  - [ ] Convert composition guides into top-level, non-rendering guide layers.
  - [ ] Remove legacy hardcoded guide menu actions.
  - [ ] Rule-of-thirds visual guideline overlay and alignment markers.
- [x] Composition Guides as Non-Rendering Layers:
  - [x] Convert composition guides into top-level, non-rendering guide layers.
  - [x] Remove legacy hardcoded guide menu actions.
  - [x] Rule-of-thirds visual guideline overlay and alignment markers.
- [ ] Automated Spatial Utilities:
  - [ ] Auto horizon leveling algorithm.
  - [ ] Auto crop recommendation engine.

## 3. Photo Adjustments, Retouching & Comparison
- [ ] Skin Tone & Color Range Warmth Layer: Targeted hue/saturation band adjustment for warm skin tones.
- [ ] Black Point Adjustment: Independent black-point calibration separate from exposure/contrast.
- [ ] Vignette Layer Preset Controls: Fine-grained feather, radius, and roundness falloff controls.
- [x] Black Point Adjustment: Independent black-point calibration separate from exposure/contrast.
- [x] Vignette Layer Preset Controls: Fine-grained feather, radius, and roundness falloff controls.
- [ ] Before / After Comparison System:
  - [ ] Master bypass toggle / hotkey to compare against raw source image.
  - [ ] Active layer A/B bypass toggle to preview edits without current active layer.
  - [ ] Split-screen slider and onion-skin comparison modes.
- [ ] Classic Spot Retouch Tool (Non-AI): Circular brush sampling neighborhood mean pixel color and filling targeted blemish/spot.

## 4. Vector & Procedural Transform Layers
- [ ] Crop Layer (`CropLayer`):
  - [ ] Spatial repositioning and sizing gizmo directly on canvas.
  - [ ] Output dimension override for downstream composite pass.
  - [ ] Viewport darkened margin preview when lower layers are selected.
- [x] Crop Layer (`CropLayer`):
  - [x] Spatial repositioning and sizing gizmo directly on canvas.
  - [x] Output dimension override for downstream composite pass.
  - [x] Viewport darkened margin preview when lower layers are selected.
- [ ] Upscale Layer (`UpscaleLayer`):
  - [ ] Traditional algorithmic image resampling and canvas resolution modification.
  - [ ] Dropdown for scaling algorithms (Nearest Neighbor, Bilinear, Bicubic, Lanczos, Mitchell-Netravali).
  - [ ] Target resolution parameters: integer scale factor (2x, 4x, etc.) or explicit pixel dimensions (`w`, `h`).
- [ ] Text Layer: Rich/plain text layer (font family, size, tracking, leading).
- [ ] Rectangle Layer: Position (`x`, `y`), dimensions (`w`, `h`), per-corner radius, per-corner bevel modes, border width, color, and feather.
- [ ] Ellipse Layer: Bounding box, radius, fill, border feather.
- [ ] Regular Polygon Layer: Vertex count, outer radius, border controls.
- [ ] Regular Star Layer: Point count, inner/outer radius ratio.
- [ ] Regular Hypocycloid Layer: Cusp count, radius ratios.
- [ ] Freeform Polygon Layer: Path point manipulation via dedicated vertex gizmo.

## 5. UI, Multi-Selection & Tri-Modal Sync
- [ ] Tri-Modal Selection State & Styling:
  - [ ] Synchronize selection state across all three equal modalities (Hierarchy, Graph, Code).
  - [ ] Distinct visual styling for "Selected here" vs. "Selected in alternate modality".
- [x] Multi-Selection & Inspector Batch Editing:
  - [x] Distinguish primary selected layer vs. secondary multiselected layers (solid primary border, dashed secondary border, unified row container without text badges).
  - [x] Multi-layer batch property editing in inspector for shared parameters (opacity, blend mode, visibility).
  - [x] Immediate selection synchronization upon adding new layers.
- [ ] Multi-Selection Inspector:
  - [ ] Distinguish primary selected layer vs. secondary multiselected layers.
  - [ ] Multi-layer batch property editing in inspector for shared parameters.
- [ ] YAML Code Editor Polish:
  - [ ] Concrete Syntax Tree (CST) updates to preserve cursor position and indentation formatting during live sync.
  - [ ] Active layer bounding highlight box in code gutter.
  - [ ] Header quick-action buttons on active YAML layer blocks (move up, move down, toggle visibility).
  - [ ] Collapsible folding chevrons synchronized with Layer Hierarchy tree fold state.
  - [ ] Don't show the parameters that aren't being overridden
  - [ ] lets make it so that slip projects (instead of currently being a zip archive that is currently loaded and deloaded) that it istead makes a folder. the .slip file is (encoding wise) same as yaml
  - [ ] add a new paramter to all layers, this is the path to the python file.
    - [ ] we want to make it so that the user could add a package of new python layers from a git repo (to the system installation OR this project only)
    - [ ] we want it so that a layer could be added in the project folder as scripts/custom/layer_name.py then these layers can be dynmically generated (if someone opened the project folder with an LLM) or dynamically loaded if the package was stored as a git repo. add a way to make a git repo of a group of scripts.
    - [ ] the project should also have an option to be created with a git repo (like how godot does it), and optionally with an agents.md

## 6. Variables System, Graph Engine & Outputs Tab
Lets change the current "texture picker" into a variables tab. lets add buttons at the top for add new variable (drop down of each type of variable, foldable group) like a shader editor. Textures should auto be added to the variables in a "Textures" group. currently the only variable type should be textures. the project should start with an output texture that is the current workspace
An output texture is a collection of layers with inputs (the current layer tree). there should always be a currently selected output texture, which is in view, if there is no current output texture then show the welcome screen
- [x] Dedicated Outputs Tab (New Pane):
  - [x] Create dedicated dockable pane for project output targets.
  - [x] Support flexible output formats (primarily output textures as PNG, multi-pass albedo/roughness/metallic maps, data exports).
  - [ ] Per-output destination paths, format settings, and batch-render trigger controls.
  - [ ] Canvas settings integrated into main root output texture inspector.
- [ ] Variables Tab (Refactored Texture Picker):
  - [ ] Group by variable types: `Floats`, `Ints`, `Bools`, `Curves`, `Texture2D`, `Texture1D`, `Gradient`.
  - [ ] Parameter anchoring (bind layer attributes/masks to shared project variables).
- [ ] Layer Parenting & Modifiers:
  - [ ] Hierarchical parenting transforms for vector and shape layers.
  - [ ] `ArrayModifierLayer` (linear and 2D grid replication with offset/scale steps).
  - [ ] `MirrorModifierLayer` (axis reflection).
- [ ] Multi-Step & Instantiable Pipelines:
  - [ ] Sub-scene output textures instantiable within other output compositions with parameter overrides.
- [x] Modular Field Editors & UI Modernization:
  - [x] Extract and standardize Blender-style slider fill bar (`Slider`) across all inspector parameters.
  - [x] Decouple color pickers, spinboxes, vector editors, and text fields into modular `slip/ui/field_editors/`.
- [x] Build Pipeline, Makefile & Packaging:
  - [x] Cross-platform `Makefile` (`make install`, `make run`, `make build`, `make clean`, `make clean-all`).
  - [x] Build standalone production executable (`slip.exe`) via PyInstaller into `/builds/`.


[snapping.py#L154-169](textBlock;file:///c%3A/Users/Logan/Logan/Github/SLIP/slip/ui/snapping.py#L154-169) would it be better code design to have this logic be in the guide layer itself, then expose the ability to set snapping  for a transform layer to the layer scripts? [/plan](slashCommand;plan) 

## Graph
- [ ] Topological Node Graph Modality:
  - [ ] Full node-and-wire visual graph editor as an equal representation of compositing topology.
  - [ ] Real-time two-way synchronization with Hierarchy and Code modalities.
- [ ] Multi-Step & Instantiable Pipelines:
  - [ ] Sub-scene output textures instantiable within other output compositions with parameter overrides.
- [ ] Codebase Cleanup & Packaging:
  - [ ] Eliminate dead code and redundant math pathways across adjustment layers.
  - [ ] Build production executable (`slip.exe`) via PyInstaller/Nuitka into `/builds/`.

## 7. Canvas Performance & Overlay Rendering (large documents)

- [x] Extreme pan/zoom lag on large documents (5712x4284 test image):
  - Reason: panning does not re-composite (correct), but every pan step repaints the
    viewport and `CropOverlayItem.paint()` (`slip/ui/crop_overlay.py`) unconditionally
    draws TWO full-resolution document images per repaint (grayscale bleed + full-color
    portal pass) while ignoring `option.exposedRect` — at fit-zoom that is ~3x 98 MB of
    software-raster work per pan step. Additionally `_get_grayscale_bleed_image()` never
    got a cache hit (its key included the QImage `cacheKey()`, which `bits()` access
    bumps every call — see note below), so a 98 MB NumPy grayscale rebuild ran on
    nearly every frame.
  - Fix (shipped): `paint()` now clips all passes to `option.exposedRect` via
    `ItemUsesExtendedStyleOption` (portal passes use `Qt.IntersectClip` so the exposed
    clip survives the crop-window clip); grayscale cache keys on the composite's
    identity (with the source retained so `id()` stays valid). Grayscale rebuild now
    happens only when a new composite frame arrives, and repaint cost is proportional
    to the visible viewport, not the document.
- [x] Crop gray-out overlay disappears when panning past the crop window's right border:
  - Reason: `CropOverlayItem` spans the whole document bounding rect and called
    `update()` (full-item invalidation) on every composite present, while the view ran
    Qt's default `MinimalViewportUpdate`. Full-item dirty regions coalesced across
    scroll bit-blits left stale un-repainted strips (pixels from before the overlay
    painted), which the scroll blit then propagated.
  - Fix (shipped): `CanvasView` now uses `BoundingRectViewportUpdate` (no scroll
    bit-blit; dirty regions are always repainted) plus `DontSavePainterState` and
    `DontAdjustForAntialiasing` optimization flags. Verified by new
    `tests/test_crop_overlay.py` (exposed-rect clipping, portal correctness, gray
    luminance, cache reuse/invalidation — 5 tests).
  - Note for future canvas work: QImage `cacheKey()` is NOT stable across `bits()`
    access; never use it as a cache key for buffers we read via `bits()`.

Output texture issues
- add a "add as layer" parameter to output texture (the behind the scenes )
- the override for the output format is not going completely as expected. the "default" is semi arbitraty. default settings for the output texture come from the layertree, then (like normal parameters with the undo symbol) then the user can override (this gets saved to the yaml)

- [x] Add a console where i can view the live python output inside the application (similar to how blender works):
  - `slip/ui/console_panel.py`: `ConsolePanel` dock (bottom area) with a read-only monospace log capturing `sys.stdout` / `sys.stderr` in-process via `_StreamRedirector`.
  - Every line is timestamped (`[HH:MM:SS]`); stderr lines render in the theme error red; buffered partial writes (print fragments) emit only complete lines; worker-thread prints are marshaled to the GUI thread (QueuedConnection); log is capped at 5000 blocks; Clear button in the header; terminal output still passes through for external debugging.
  - Tests in `tests/test_console.py` (6).
Lets remove the fallbacks. We want to cut down the project size. maintain modularity as much as possible. first plan the dependency tree, then review the project code for concision.

lets add a chat window, where an api can be used to chat with an LLM.
- lets use Gemini API. lets make it so that if this is the first time opening then there is a textbox for pasting api key.
- then once the user has inputtted api key, use import keyring to save natively
- once that is in, the chat window should be its own separate module that i could easily remove or change later.
- use from google import genai. research what model is best for this project. the goal is to be editng the YAML
- we need to pay special care to formatting and validation.

fixes to chat window
- default to below the variables tab instead.
- the window layout and what is being shown should be saved locally (not in project file)
- the context that should be given should include the current output and the yaml.
- add a settings icon in the top right, that when clicked makes the chat window show the settings including the field for the api key (with a reset button to clear it), other settings include what max size of image to send to llm, and by how much to re scale when sending to api. add a dropdown for the model, and any other must needed settings.
- in the chat window, each message should save a cache of the yaml (saved in the project folder as in the .saves folder) add a setting for max saves (default to somethning high like 16) and put a "revert undo" button (like the rest of the gui does revert to default). the revertion can be temporary so that it can be reapplied.
- 

bug
- change it so that when clicking on an output image should be reletively instantaneous if this is the first time clicking on it.
- when clicking on an output image, only change to the image if the mouse up is over the button (ex i click to drag the output image onto the tree as a prefab, or i double clickthe output image to view that layertree, ex click once to select, click twice to open, the inspector should show the inspection of the item (ouput image))
## 8. Layer Reference Docs (for users and the LLM)
- [ ] Declare each layer property once, with its metadata, on the layer class.
  - Today a property's range, step and default are typed inline in each inspector call
    (e.g. `inspector_spin_row("Amount", -1.0, 1.0, 0.05, 0.6, ...)` in `vignette_layer.py`),
    so the 0.6 default is written twice and nothing outside the inspector knows the range.
  - Replace that with a `PROPERTIES` declaration per class: name, label, kind (float/int/bool/
    color/enum), default, min/max/step, enum options, and a one-line description. The class
    docstring becomes the layer's description.
- [ ] Everything else reads that one declaration (no hand-written docs to drift out of date):
  - Inspector rows are generated from it (removes the duplicated ranges/defaults).
  - YAML validation also checks value ranges, types and enum options, not just key names.
  - The chat's `layer_catalog()` sends descriptions and ranges, so the model knows what a
    value means and its scale (e.g. contrast is -1..1, not 0..100).
  - Godot-style in-editor help: a searchable "Layer Reference" dock, the layer's description
    in its inspector header, property descriptions as tooltips on inspector labels, and
    F1 on a layer or a YAML key to open its page.
  - A generated `docs/layers.md` (and a copy in project folders next to `agents.md`), so
    external agents such as Claude Code editing a project folder get the same reference.
- No MCP server or skill needed: the in-app chat already puts the catalog in each prompt,
  and outside agents only need the generated markdown. Consider MCP only if an external
  agent should drive the running app later.
  - we want the docs to be viewable from gh pages. how do we best do this?
  - we want as identical format to gh pages in the application (offline) how do we best do this?
