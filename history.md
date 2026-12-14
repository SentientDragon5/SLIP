# SLIP — History, Completed Features & Architecture Design

**System**: SLIP (Scriptable Layered Image Processor)

**Primary Design Focus**: Tri-Modal Bidirectional Hybrid Compositor (GUI + Code + Graph)

## 1. Core Design Philosophy: The Tri-Modal Parity Model

SLIP is founded on the principle that creative software should not force an artificial dichotomy between spatial intuition, topological structure, and declarative programming.

Instead of treating code or node graphs as secondary plugins or post-process export targets, SLIP implements **three co-equal interfaces representing the exact same underlying operations and document state**:

```
                 ┌─────────────────────────────────┐
                 │       SLIP Document State       │
                 │   (LayerTree / Output Targets)  │
                 └──────────────┬──────────────────┘
                                │
        ┌───────────────────────┼───────────────────────┐
        │                       │                       │
        ▼                       ▼                       ▼
 1. Hierarchical          2. Graphical            3. Textual
 (Layer Hierarchy)      (Node Graph)            (YAML Declarative)
  - Linear stack &       - Topologic dataflow    - Human-readable code
    group folders          wiring & nodes        - Version-controllable
  - Blender-style        - Multi-output roots    - AST-level precision &
    layer manipulation   - Direct spatial gizmo    reconciliation


```

### The Three Modalities:

1. **Hierarchical (Layer Hierarchy / Outliner)**:

   * Direct, top-down ordered compositing model familiar to traditional visual artists.

   * Folders, nesting, visibility toggling, drag-and-drop order, and contextual layer operations.

2. **Graphical (Topological Graph**:

   * Node-and-wire dataflow graph making layer compositing topology, masks, variables, and procedural modifier passes explicit.

   * Canvas-level direct manipulation gizmos for translation, rotation, and anchor-relative scaling.

3. **Textual (Declarative YAML Code Editor)**:

   * Human-readable, version-controllable representation of every parameter, transformation, and layer definition.

   * Live reconciliation: programmatic code edits instantly reconfigure both the hierarchy and graph, and vice-versa.

All three modalities are mathematically and functionally equivalent. No operation is exclusive to one view; every change updates the shared authoritative document model.

## 2. Workspace & Output Pipeline Architecture

### Dedicated Outputs Tab

Outputs in SLIP are decoupled from fixed single-canvas viewport rendering and are organized inside their own dedicated **Outputs Tab**:

* **Format Flexibility**: While the most common target is an image texture (`.png`, `.jpg`, `.exr`), an output can represent any data sink (e.g., individual texture channels, PBR texture sets such as Albedo / Roughness / Metallic passes, or sub-composition masks).

* **Default Output Texture**: The default root texture (`out`) contains the primary canvas dimensions and compositing pipeline.

* **Sub-Pipelines & Instancing**: Output textures can be instantiated and referenced inside other output pipelines (comparable to scenes in Godot), enabling reusable compound templates (e.g., an instantiable framed text card with procedural parameter overrides).

* **Centralized Export Management**: Each output target in the Outputs tab defines its own export path, target format, resolution, and render parameters. Users can trigger single-target re-exports or execute batch exports across all outputs.

### Procedural Canvas Dimensions & Spatial Modifiers

Certain procedural layers in SLIP actively redefine the composition bounds and spatial extent of downstream rendering:

* **Crop Layer (`CropLayer`)**:

  * Positioned anywhere in the layer stack to crop the final composite output to a designated sub-rectangle.

  * In the canvas viewport, the crop area becomes leveled and defines the active canvas view.

  * **Contextual Underlay View**: If a layer beneath the Crop Layer is selected, the viewport renders the full uncropped source content, applying a darkened semi-transparent overlay to all pixels outside the crop boundary with a crisp white boundary contour.

* **Upscale Layer (`UpscaleLayer`)**:

  * Explicit procedural layer that modifies downstream canvas pixel dimensions using traditional algorithmic resampling.

  * Configurable interpolation kernels: Nearest Neighbor, Bilinear, Bicubic, Lanczos, and Mitchell-Netravali.

  * Parameterized by scale multipliers (e.g., 2x, 4x) or explicit pixel dimension targets (`w`, `h`).

### Global Design Standards

* **Studio Theme (`slip/ui/theme.py`)**: Professional dark slate interface inspired by Blender, Godot 4, and VS Code, using `#4C8BF5` Studio Blue accents (no neon greens or jarring primary colors).

* **Non-Intrusive Background Tasks**: Elimination of blocking modal loading dialogs. All I/O, heavy processing, and exports report through an unobtrusive progress bar and activity label anchored in the bottom-right corner of the status bar.

* **Bi-Directional Selection Sync**: Active selections carry synchronized highlight styles across all three modalities, visually differentiating between items selected in the current pane versus items selected in another active pane.

## 3. Completed Features & Version Milestones

### Core Architecture & State Management

* \[x\] **`LayerTree` Authoritative Document Model**: Fully headless, UI-independent document state managing layer topology, dimensions, and canvas properties.

* \[x\] **Declarative Bidirectional YAML Sync**: Real-time two-way synchronization between document state and human-readable YAML with custom 2-space indentation and compact vector representations.

* \[x\] **Global Undo/Redo Engine**: State snapshots powered by Qt's `QUndoStack` with debounced (400ms) capture on interactive controls.

* \[x\] **Headless Compositing Pipeline (`SlipRenderer`)**: Standalone rendering engine supporting standard blend modes (Normal, Multiply, Screen, Overlay, Darken, Lighten) and dynamic resolution-aware transparency checkerboards.

* \[x\] **Asynchronous Image Loading (`ImageLoader`)**: Background worker thread pool with instantaneous file header inspection (`QImageReader.size()`) for zero-latency canvas setup before decoding.

### Layer Hierarchy & Interactions

* \[x\] **Dynamic Layer Plugin Discovery (`discover_layer_types`)**: Self-registering layer classes with zero tight coupling to the main window.

* \[x\] **Base Layer System**: Abstract `BaseLayer` and `TransformLayer` foundations supporting position, rotation, and scaling.

* \[x\] **Implemented Layer Types**:

  * `ImportLayer`: Local image asset import with mtime caching.

  * `GroupLayer`: Collapsible folder layer with nested compositing and group-level opacity.

  * `ExposureLayer`: Vectorized 256-entry LUT exposure, offset, and gamma correction.

  * `SaturationLayer`: Vectorized 3D luminance interpolation.

  * `ColorizeLayer`: Luminance-preserving color tint mapping.

  * `RemoveBackgroundLayer`: Alpha-distance color keying with tolerance and feathering.

* \[x\] **Outliner Navigation & Context Actions**:

  * Blender-style 24px rows with vector SVG icons.

  * Multi-selection support (Shift+Click contiguous range, Ctrl+Click selective add/remove).

  * Context menu with Cut, Copy, Paste, Delete, and Group actions.

  * Keyboard navigation (Up/Down selection traversal, Del/X delete, Ctrl+Up/Down reorder).

* \[x\] **Quick-Add Command Palette (`Ctrl+Shift+A`)**:

  * Global shortcut opening a focused search input palette.

  * Auto-focuses search bar and inserts first matching layer on `Enter`.

### Inspector & Property Controls

* \[x\] **Custom Vector & Scrub Controls (`Vector2Edit`)**: Blender-style horizontal mouse scrub controls with numeric spinbox overrides.

* \[x\] **Blender-Style Slider Fill Bars**: Integrated fill-bar slider controls for normalized float properties (including layer opacity).

* \[x\] **Contextual Reset Buttons (`↺`)**: Dynamic reset buttons that appear only when a property deviates from its default value.

* \[x\] **Blender-Inspired Compact Color Picker**:

  * Compact HSV color wheel with eyedropper tool.

  * Hex code display with alpha (`#RRGGBBAA`).

  * Native HDR clipboard support (`Color(1.0, 1.2, 1.2, 0.8)`) with bidirectional YAML compatibility.

### Viewport, UI Guidance & IO

* \[x\] **First-Image Camera Reset**: Automatic camera frame reset occurs only upon importing the first canvas-defining image; subsequent layer additions preserve the user's viewport pan/zoom.

* \[x\] **Contextual Empty-State Hints**:

  * Main viewport: "Start a New Project or open a recent project... or start with an example".

  * Layer hierarchy: Centered "Ctrl Shift A to add a new layer" and "Adding a layer will create a new project".

  * Welcome hints automatically hide once document data is initialized.

* \[x\] **Quick Export Pipeline**:

  * Top-right `Export` button displaying the active target path below (`Exporting to: <path>`).

  * Target paths cached directly in project `.slip` / `.yaml` manifests.

  * Right-click and File menu access for "Export As...".

* \[x\] **Project Packaging (`ProjectIO`)**: Declarative `.yaml` save files with relative paths, alongside bundled `.slip` ZIP archives encapsulating project manifests and embedded textures.

## 4. Performance Audit & Optimization History

During interactive testing with multi-megapixel images and rapid slider tweaks, several latency bottlenecks were identified and resolved:

| Subsystem | Root Cause | Implemented Solution | Impact | 
| ----- | ----- | ----- | ----- | 
| **Layer Hierarchy** | `LayerHierarchy.refresh()` completely cleared and recreated all tree item widgets on every slider tick (`node_modified`). | Replaced full tree destruction with in-place `_on_node_modified` updates to existing item widgets. | **Eliminated UI widget thrashing**; zero hierarchy hitching during slider drags. | 
| **Texture Asset Scan** | `TexturePicker.refresh()` scanned disk file sizes and re-scaled thumbnails on full images on every mouse tick. | Disconnected `node_modified` from asset picker; introduced `_THUMBNAIL_CACHE` keyed by cache keys. | **10x faster drag response**; zero redundant I/O or thumbnail downscaling. | 
| **YAML Text Editor** | Live PyYAML string dump and syntax highlighter regex ran synchronously across the entire document on every frame. | Debounced backend text synchronization to 250ms with a single-shot timer. | **Zero editor lag** during continuous inspector slider interaction. | 
| **Canvas Viewport** | `SlipRenderer` allocated a new `QImage` per frame (\~33 MB at 4K) and repeatedly uploaded to GPU. | Preallocated reusable composite buffer `_cached_target_img` across frames. | **Eliminated memory churn** and allocation latency during interactive canvas rendering. | 
| **Color Grading Layer** | 32-bit float matrix transformations and channel-by-channel exponent math on CPU every frame. | Implemented 256-entry 1D lookup table (LUT) fast-paths for Lift, Gamma, Gain, and Temp. | **\~25x acceleration**; math operations run in $O(1)$ through LUT indexing. | 
| **Invert Layer** | Allocated 32-bit float buffers per channel. | Implemented direct uint8 bitwise inversion (`255 - arr`). | Zero float allocations; instantaneous bitwise execution. | 
| **Color Math (Saturation/Tint)** | Extracted separate 2D float channels creating 6+ full-size float allocations per frame. | Vectorized 3D channel slicing and broadcasted luminance math. | Reduced frame allocations from 7 to 2. | 
| **Vignette Layer** | Recomputed 2D meshgrids (`np.linspace`) and radial distance maps (`np.sqrt`) every frame. | `_DIST_CACHE[(w, h)]` was added but a roundness-aware recompute unconditionally overwrote it, so it never hit; the dead cache was removed in Phase 3 and the vignette now runs as a GLSL shader on the GPU path. | CPU path unchanged in practice; GPU path computes the distance field per-fragment with zero allocations. | 
| **Background Notifications** | Modal popup dialogs interrupted user workflows during operations. | Migrated all task tracking to bottom-right status bar progress bar with descriptive activity labels. | **Non-intrusive, fluid UX** without modal interruptions. | 

## 5. Multi-Selection, Modular Field Editors & Build System

### Multi-Selection & Primary Active State
* **Visual Hierarchy Distinction**:
  * **Primary Selected Layer**: Unified row with solid `#27436E` background and `1px solid #4C8BF5` border.
  * **Secondary Multi-Selected Layers**: Unified row with subtle `rgba(76, 139, 245, 0.14)` background and `1px dashed rgba(76, 139, 245, 0.45)` border.
  * Clean presentation without separate boxes around type icons or noisy `[PRIMARY]` text badges.
* **Selection Synchronization**:
  * Synchronized Outliner selection model via `QItemSelectionModel.NoUpdate` to preserve multi-selections while tracking primary focus.
  * Immediate selection assignment when adding new layers via Quick-Add palette or File menu.
* **Batch Inspector Editing**:
  * Inspector supports simultaneous multi-selection editing for shared parameters (e.g., layer opacity, visibility, and blend mode).

### Modular Field Editors (`slip.ui.field_editors`)
* **Package Decoupling**: Centralized all parameter inputs into a dedicated module:
  * [`slider.py`](file:///c:/Users/Logan/Logan/Github/SLIP/slip/ui/field_editors/slider.py): Blender-style fill-bar slider with horizontal scrub drag, direct text input override, and normalized scaling.
  * [`color_picker.py`](file:///c:/Users/Logan/Logan/Github/SLIP/slip/ui/field_editors/color_picker.py): Compact HSV color wheel with screen eyedropper and HDR clipboard support.
  * [`color_box.py`](file:///c:/Users/Logan/Logan/Github/SLIP/slip/ui/field_editors/color_box.py): Color chip trigger button with real-time swatch preview.
  * [`spinbox.py`](file:///c:/Users/Logan/Logan/Github/SLIP/slip/ui/field_editors/spinbox.py): Drag-scrub numeric spinbox.
  * [`vector_edit.py`](file:///c:/Users/Logan/Logan/Github/SLIP/slip/ui/field_editors/vector_edit.py): Two- and three-axis coordinate scrubbers (`Vector2Edit`, `Vector3Edit`).
  * [`text_field.py`](file:///c:/Users/Logan/Logan/Github/SLIP/slip/ui/field_editors/text_field.py): Validated text input fields.
* **Standardized Opacity Scrubber**: Replaced native Qt slider with interactive fill-bar slider across all layer inspectors.

### Welcome Menu & Non-Intrusive Loading
* **Welcome Menu**: Centered canvas start overlay (`CanvasEmptyOverlay`) shown strictly on empty launches with shortcuts for *Start a New Project*, *Open a Project or Image*, and *Start with an Example*.
* **Immediate Action Dismissal**: Menu dismisses instantly when an action is selected so it never lingers or pops up during file loading.
* **Status Bar Loading Indicator**: All long-running operations (image imports, project loading, saves, and exports) display non-intrusively in the bottom-right corner loading bar of [`SlipStatusBar`](file:///c:/Users/Logan/Logan/Github/SLIP/slip/ui/status_bar.py).

### Build Pipeline & Makefile
* **Cross-Platform Makefile**: Added root [`Makefile`](file:///c:/Users/Logan/Logan/Github/SLIP/Makefile) supporting `make install`, `make run`, `make build`, `make clean`, and `make clean-all`.
* **PyInstaller Executable Configuration**: Configured [`slip.spec`](file:///c:/Users/Logan/Logan/Github/SLIP/slip.spec) bundling assets (`images/`), hidden imports (`PySide6`, `yaml`, `PIL`, `numpy`), and windowed application flags into `/builds/slip.exe`.
* **Streamlined Documentation**: Updated [`README.md`](file:///c:/Users/Logan/Logan/Github/SLIP/README.md) with concise quick-start instructions and shortcut reference.

## 6. Race-Free Rendering Foundation (Phase 0 — GPU Shader Preparation)

Research and groundwork for GPU shader rendering (the phased plan, now complete, is summarized in the sections below). This phase contains no GPU code; it makes rendering race-free and refresh-guaranteed before any shader work.

### Problems Fixed
* **Live-reference race (latent)**: `AsyncRenderTask` held live layer references and read them on a `QThreadPool` thread while the GUI thread mutated the same objects during inspector edits and gizmo drags. With future GPU texture caches this would cause permanently stale results.
* **Pending render dropped on error (latent)**: `canvas._on_async_render_error` reset the in-flight flag but never processed `_pending_render`, so renders queued during a failing render were silently lost, leaving a stale preview until the next user action.
* **Duplicated presentation paths**: the synchronous (`render_composite(immediate=True)`) and asynchronous paths each had their own frame-application logic and request-id bookkeeping.

### Implementation
* **Immutable RenderSpec** ([`slip/core/render_spec.py`](file:///c:/Users/Logan/Logan/Github/SLIP/slip/core/render_spec.py)): `RenderSpec.from_layers()` builds deep immutable snapshots of the layer hierarchy on the GUI thread via plain attribute reads only (`LayerSnapshot`: layer class + attribute state + nested children). No layer methods are invoked during snapshotting.
* **Snapshot materialization**: render threads rebuild lightweight instances of the original layer classes (`LayerSnapshot.materialize()`), so rendering behavior is by construction identical to live-layer rendering — zero per-layer logic duplication.
* **Single renderer contract**: `SlipRenderer.render(spec, ...)` is the only entry point; `slip/core/render_worker.py`, `slip/core/project_io.py` (export), and `slip/ui/variables_panel.py` all consume specs.
* **Unified presentation**: `canvas._present_composite()` applies frames for both sync and async renders, guarded by request-id ordering so a stale frame can never overwrite a newer one.
* **Liveness guarantee**: after *every* terminal render event (finished or error), any request coalesced during the render is re-issued. The canvas never blanks on error; the last good frame persists.

### Tests (`tests/test_render_pipeline.py`, no QApplication required)
* Snapshot isolation from live mutations; `QColor` copy-on-spec.
* Materialized-view parity with live layers for adjustment (Exposure), raster transform (Import), and Group compositing — pixel-identical output.
* Preview freshness regression: rendering reflects the state frozen at snapshot time; a rebuilt spec picks up later mutations.
* Always-on-top ordering, output-crop parity, invalid-dimension rejection, and visible/opacity gating.

### Phase 1 — Persistent Render Thread

* **Single render pipeline**: replaced the per-request `QThreadPool` task pool with a persistent `RenderThread` ([`slip/core/render_thread.py`](file:///c:/Users/Logan/Logan/Github/SLIP/slip/core/render_thread.py)) that owns all composite rendering for the session. This is where the GPU context will live in Phase 2.
* **Coalescing without staleness**: submissions replace any request queued but not yet started, so bursts of updates collapse — but the newest request is never dropped, and requests arriving *during* a render are processed afterward (liveness guarantee).
* **Failure survival**: a render exception is reported via `render_failed` and the thread keeps running; the last good frame stays on screen until a newer result arrives.
* **Simplified canvas**: removed the in-flight/pending flag juggling, the duplicated synchronous presentation path, and `slip/core/render_worker.py`. `render_composite(immediate=True)` now bypasses the drag throttle and posts to the thread; all frames flow through `_present_composite` with request-id ordering.
* **Clean shutdown**: the thread stops on `aboutToQuit` so application exit never hangs or orphans the worker.
* **Tests** (`tests/test_render_thread.py`, offscreen Qt event loop): direct-render parity, queued-coalescing keeps only newest, request-during-render liveness, injected-failure survival, and clean stop. Shared image helpers extracted to `tests/helpers.py`.

### Phase 2 — GPU Engine Skeleton + Exposure Pilot

* **`GpuRenderer`** ([`slip/core/gpu_engine.py`](file:///c:/Users/Logan/Logan/Github/SLIP/slip/core/gpu_engine.py)): experimental ModernGL standalone-context compositor with the same `render(spec) -> QImage` contract as the CPU renderer. Two ping-pong FBOs sized to the document; raster layers drawn as textured quads (Normal blend via fixed-function `ONE / ONE_MINUS_SRC_ALPHA` on premultiplied fragments), adjustment layers as full-screen fragment passes, single readback at the end into `ARGB32_Premultiplied`.
* **Shader convention**: `slip/layers/shaders/common.glsl` preamble (`process(vec4 color, vec2 uv)` contract, BGRA↔RGBA swizzle helpers) + one `.frag` per ported layer. Pilot: `exposure.frag`, whose 256-entry LUT texture is computed by `ExposureLayer.compute_lut_u8()` — the exact classmethod the CPU path uses — so parity is bit-exact by construction.
* **All-or-nothing fallback**: any layer type without a shader port raises `UnsupportedLayerError` and the *whole frame* renders on CPU (silent, per frame). Any other GPU failure (context creation, shader, GL error) permanently disables the GPU path for the session, emits a user-visible status notice, and re-renders the frame on CPU — the canvas never blanks or goes stale.
* **Opt-in flag, off by default**: View → "GPU Shader Renderer (Experimental)", persisted to QSettings `renderer/use_gpu`; `RenderThread.set_use_gpu()` toggles the path and lazily creates the GL context on the render thread only.
* **Texture caching**: layer images upload once and key on `(file_path, mtime, size)` (object-identity fallback for path-less images); single-entry LUT cache; bounded texture cache.
* **Debugging lore (all fixed in this phase)**: `moderngl` `dtype='u1'` is an unnormalized integer format that scrambles float renders (use `'f1'`); `QTransform` applies its left factor first, so the FBO y-flip goes leftmost in the fragcoord→image-local mat3; GL mat3 is column-major with tuple `(m11, m12, m13, m21, m22, m23, m31, m32, m33)`; LUT texel centers are addressed as `(v * 255 + 0.5) / 256`.
* **Tests** (`tests/test_gpu_parity.py`, skipped automatically without a GL context): exposure GPU==CPU bit-exact across four parameter sets; identity-quad composite exact; transformed quad and straight-alpha sources within ±2/channel of Qt's integer pipeline; readback y-orientation and alpha ≤ 255; unsupported-layer raise + silent per-frame CPU fallback through `RenderThread`; injected context-creation failure → permanent GPU disable with exactly one notice.
* Full suite: 31 tests passing; app boots smoke-clean offscreen with the GPU path enabled.

* **Crop rect redundancy removed (fail-fast consolidation)**: the crop border / portal mismatch is now structurally impossible instead of merely unlikely. `CropLayer.get_window_size()` is the single source of truth for the scaled crop window; `get_crop_rect()` builds the document-space rect from it, `apply_crop()` consumes `get_crop_rect()`, and the overlay's new `CropOverlayItem.framed_rect()` maps `get_crop_rect()` into scene coordinates — `paint()` no longer carries its own duplicated `width * scale` / center math. `get_active_crop()` is pinned to `canvas_view.gizmo.layer` (the one shared reference for "which layer is being edited") when it is a visible crop, falling back to the topmost visible crop for the indicator mode, so the portal and the dashed gizmo rect cannot reference different crop layers. Guarded by an invariant test with a real `CanvasView`: scale, size, and position are mutated through the same setters the gizmo/inspector use and `framed_rect()` must equal the gizmo's scene rect at every step (9 tests in `tests/test_crop_overlay.py`; 41 total passing).

### Canvas Pan Performance + Crop Overlay Stale-Repaint Fix

* **Pan lag on large documents fixed**: `CropOverlayItem.paint()` now clips every pass (grayscale bleed, color portal, crop border) to `option.exposedRect` (enabled via `QGraphicsItem.ItemUsesExtendedStyleOption`), so repaint cost is proportional to the visible viewport instead of re-rasterizing the full document twice per pan step (~3x 98 MB of software blits per frame on a 5712x4284 image at fit-zoom). Portal clips use `Qt.IntersectClip` so the exposed clip survives the crop-window clip.
* **Grayscale cache now actually caches**: the old key included `QImage.cacheKey()`, which is bumped by every `bits()` access — meaning the cache could never hit and a 98 MB NumPy grayscale rebuild ran nearly every frame. The key is now the composite's identity (with the cached source retained so the id stays valid); rebuilds happen only when a new composite frame arrives. Also fixed a latent use-after-free: the cached QImage wrapped a NumPy buffer it did not own (`_cached_gray_arr` is now retained).
* **Stale-strip artifact fixed**: `CanvasView` switched from Qt's default `MinimalViewportUpdate` to `BoundingRectViewportUpdate`, eliminating the scroll bit-blit stale repaints that made the gray-out vanish when panning past the crop border; added `DontSavePainterState` and `DontAdjustForAntialiasing` optimization flags.
* **Tests** (`tests/test_crop_overlay.py`): exposed-rect clipping (sentinel pixels survive outside the exposed strip), full-color portal correctness inside the crop window, darkened-luminance gray bleed, and grayscale cache reuse/invalidation (5 tests; 37 total passing).

### Crop Layer Pixel Dimensions

* **Editable crop size**: the Crop inspector's static `W x H px` label was replaced with an editable W/H pair (`Vector2Edit`) in pixels, with the Godot-style aspect-lock chain button. Aspect presets drive the lock state (Freeform unlocks, ratio presets lock); external changes (gizmo, undo, presets) live-sync into the fields.
* **`CropLayer.set_size(w, h)`**: clamps to >= 1 px and emits `changed`.
* **`TransformLayer.create_inspector_widget(show_size=True)`**: static size label is now optional; Group/Import keep it read-only, Crop opts out in favor of the editable fields.
* **Tests** (`tests/test_crop_layer.py`): pixel dimension setting with rounding, minimum clamping, crop-rect consistency, preset ratio behavior, Freeform independence, and serialization roundtrip.

### Phase 3 — Full Layer Coverage + Shader-Based Blending

* **All 12 adjustment layers ported to GLSL**: `lut.frag` shared by Exposure, Brightness Contrast, and BlackPoint (their 256-entry CPU LUTs extracted to `compute_lut_u8()` classmethods and uploaded as 256x1 R8 textures, so GPU parity is bit-exact by construction); pure-math shaders for Saturation, Colorize, Tint, Color Grading, Invert, Vignette, Remove Background, Heightmap, and Normal Map (9-tap Sobel with texel-center clamping reproducing `np.pad(mode="edge")`). Each shader mirrors its layer's exact CPU formula including opacity folding, and every CPU no-op early return is mirrored as a binder `None` (pass skipped).
* **Shader-based blending**: raster quads now blend in a fragment shader using the W3C compositing spec formulas on straight-alpha colors, empirically calibrated against QPainter across all 6 modes (worst diff 1 LSB, 2 LSB with painter opacity). The accumulation buffer stays premultiplied; the blend pass ping-pongs FBOs because it samples the destination it writes.
* **Fail-fast uniform binding**: each layer type has an explicit uniform binder in a `_UNIFORM_BINDERS` registry; `ShaderBindingError` is raised if a declared shader uniform is not set, so wiring bugs surface on first render instead of silently rendering with stale defaults.
* **Undo/redo refresh regression guard** (`tests/test_undo_refresh.py`): undo/redo of a property change, a transform, and a reorder all restore document state and re-trigger the canvas preview refresh (both `from_dict` restore paths emit `topology_changed` unconditionally, so the refresh contract holds structurally; the tests pin it).
* **Tests** (`tests/test_gpu_parity.py`): 24 new golden parity tests — per-layer CPU==GPU within ±1 LSB across parameter sweeps and edge cases, all 6 blend modes at opaque and partial alpha (±2), and a full mixed stack using every ported layer type. 65 GPU-path tests total.
* **Cleanup**: `pillow` removed from `requirements.txt` (zero PIL imports); `_debug_composite_stats` and the heightmap debug logging removed; dead vignette `_DIST_CACHE` and duplicated vignette inspector lines removed.

### Phase 4 — Benchmarks, Hybrid-GPU Routing, Default Enablement

* **Benchmark results** (RTX 3050 Laptop 6GB, median of 8 repeats, CPU `SlipRenderer` vs GPU `GpuRenderer` end-to-end including upload and readback):

  | Stack | 1080p CPU/GPU (speedup) | 4K CPU/GPU (speedup) | 8K CPU/GPU (speedup) |
  | ----- | ----- | ----- | ----- |
  | Single Exposure (LUT) | 45 / 25 ms (1.8x) | 165 / 94 ms (1.8x) | 691 / 320 ms (2.2x) |
  | 6-layer point-op stack | 435 / 36 ms (12.2x) | 1,605 / 109 ms (14.8x) | 6,798 / 324 ms (21.0x) |
  | Normal Map (Sobel) | 240 / 31 ms (7.7x) | 601 / 105 ms (5.7x) | 2,381 / 359 ms (6.6x) |
  | Full mixed stack (12 adjustment layers) | 900 / 45 ms (20.2x) | 3,647 / 128 ms (28.4x) | 14,347 / 325 ms (44.1x) |

  Net win at every resolution and stack complexity. The fixed per-frame readback cost (~25 ms at 1080p) is what keeps the single-pass case at ~2x; multi-layer stacks amortize it and win by an order of magnitude. The 8K full-mixed case composites in 325 ms on the GPU against 14.3 s on CPU.

* **Hybrid-GPU routing fixed**: ModernGL's standalone context binds to the OS default adapter, which on this hybrid laptop was the AMD Radeon 780M (integrated) while the RTX 3050 sat idle. Large documents then exhausted the iGPU's shared system memory and the AMD driver force-closed the process with an unrecoverable OOM dialog. `GpuRenderer` now ensures the Windows per-executable graphics preference (`Settings > Graphics > High performance`, stored at `HKCU\Software\Microsoft\DirectX\UserGpuPreferences` as `GpuPreference=2`) exists for `sys.executable`, covering both development runs and the frozen build; routing applies from the next process launch onward. A one-time status notice names the adapter the context actually bound to ("GPU renderer active: NVIDIA GeForce RTX 3050...") so the routing is always visible, with a restart hint when the preference was newly written.
* **Cross-vendor parity hardening**: the concatenated adjustment fragment shaders carried no `#version` directive; the AMD driver silently defaulted to GLSL 3.30 while the NVIDIA driver strictly applied the GLSL 1.10 default and rejected `texture()` / `textureSize()` / `out` varyings, failing every shader on first compile. The engine now assembles the directive explicitly. The golden parity suite (33 GPU tests) is green on both AMD and NVIDIA adapters.
* **Default enablement**: `renderer/use_gpu` flipped to on-by-default (menu item renamed from "GPU Shader Renderer (Experimental)" to "GPU Shader Renderer"); the CPU renderer remains the correctness oracle and the automatic fallback, and the View-menu toggle persists an off choice.
* **Undo/redo refresh regression tests** (`tests/test_undo_refresh.py`): property change, transform, and reorder undo/redo all restore document state and re-trigger the canvas preview refresh; both `from_dict` restore paths emit `topology_changed` unconditionally and the tests pin that contract (4 tests).
* **Cleanup**: `pillow` removed from `slip.spec` hidden imports and `moderngl` plus the newer layer modules added; temp canvas/heightmap debug scaffolding and `slip/core/debug_log.py` deleted; dead vignette cache removed.

### Batch Output Export (Export All Outputs)

* **Export model**: every `OutputTexture` carries `exports: bool = True` and `dims_manual: bool = False` (serialized only when non-default). `LayerTree.get_export_targets(project_path)` resolves `(output, absolute_path)` for each exporting output: an explicit per-output `export_path` wins (relative paths resolve against the project file's directory); otherwise a single exporting output saves as a sibling of the project (`<project>.png`) and multiple exporting outputs save into a `<project>_export/` folder, one PNG per output name. Unsaved projects resolve to the working directory with the stem "output".
* **Quick export is now batch export**: the Export button (and Ctrl+E / Export Image) exports every output with `exports` enabled; `ProjectIO.export_image` gained an `output_tex` parameter so non-active outputs render their own layers/dimensions/background. When no output resolves, the Save-As dialog opens as before.
* **Output Export inspector section**: `Exports` checkbox and `Export Path` field (empty = default, placeholder shows the default `<name>.png`; relative paths resolve against the project). Edits commit undoable "Set Exports / Set Export Path / Clear Export Path" commands and refresh the button/panel.
* **Dimensions**: canvas size stays auto-computed from the largest texture layer unless manually edited in the inspector — manual edits set `dims_manual`, which pins the size against `update_live_canvas_dimensions`. A visible Crop layer overrides the fields entirely: they show the effective crop-window size and are disabled, and `OutputTexture.get_effective_dimensions()` reports the crop window size (used by the inspector header and cards). Canvas compositing dimensions remain crop-free (crop is applied at export/render time as before).
* **Variables panel**: new projects place the default output texture in an `Outputs` group (all new outputs default there; cards fall back to "Textures" for projects that predate it). Output cards gained a middle-elided export destination line (hidden when the output does not export) with the full path on tooltip, show effective (crop-aware) dimensions with a "cropped" marker, and crop their thumbnails via `CropLayer.apply_crop` so the preview matches what an export produces. Card height bumped 72 -> 86.
* **Toolbar**: a folder icon button beside the Export button opens the resolved export destination folder (creating it if needed) in the OS file explorer; the button label shows "exporting to: <path>" for one target, "exporting N outputs to: <folder>" for several, or "no exporting outputs".
* **Tests** (`tests/test_output_export.py`, 9 tests): export-flag serialization roundtrip, target resolution (single sibling, multi folder, explicit/relative path wins, `exports=False` exclusion, unsaved defaults), per-output `export_image` pixel verification, `dims_manual` blocking live auto-sizing, and effective dimensions with visible/hidden crop layers.




### Texture Formats, Render Textures & Inspector Ergonomics

* **Declared texture formats**: every `OutputTexture` now declares a storage format the way a game-engine render texture does - channels (`R`/`RG`/`RGB`/`RGBA`), bit depth (`8`/`16`/`32-bit float`), and color space (`sRGB`/`Linear`) - via the new `TextureFormat` frozen value type (`slip/core/texture_format.py`), serialized only when non-default under the `format` key. The compositing working space stays 8-bit sRGB premultiplied (painting, blending, and GPU parity unchanged); the declared format governs precision, the final buffer's channel layout/quantization, and the color-space encoding at the storage boundary.
* **Precision pipeline**: when an output declares bit depth > 8, consecutive full-frame adjustment layers run through a float32 straight RGBA stage (`apply_float` on all 12 adjustment layers, mirroring each layer's exact u8 math minus the rounding) so stacked adjustments do not quantize between passes; raster layers flush the stage back to the 8-bit surface. `SlipRenderer.render()` still returns the 8-bit display buffer; the new `render_final()` converts to the declared format (Rec.601 luma reduction for `R`, alpha forced opaque for `RGB`, exact IEC 61966-2-1 sRGB<->linear transfer for `Linear`, quantization into the canonical QImage container). Empirically verified Qt containers: 16-bit containers store R,G,B,A in memory order while 32-bit ARGB containers are little-endian BGRA; the default format stays byte-identical to the historical export. Export of 32-bit float forces TIFF (PNG has no float container) with a corrected `.tif` extension and a notice.
* **Layers win over manual**: `OutputTexture.get_effective_format()` overrides the manual channels when the visible stack renders grayscale (a visible Heightmap, or a full-strength `Saturation` at 0), so `R` is inferred rather than fighting the stack; the inspector shows the effective format plus a warning icon when the manual declaration is overridden.
* **Render Texture layers** (`OutputTextureLayer`, drag-drop or YAML; no menu entry): references another output by name and composites its live result as a transformed raster layer - game-engine render-texture semantics. `RenderSpec.from_layers` resolves references by embedding nested specs, with cycle detection (A in B in A renders transparent, as do missing targets); references are re-wired automatically when the target output is renamed (`LayerTree.rename_output`). A warning shows in the inspector when a target is unresolvable or cyclic.
* **Upscale layers** (`UpscaleLayer`, Layer menu): full-frame resample point in the stack - scales everything composited below it about the canvas center through a declared filter (Smooth/Nearest), clearing regions no longer covered.
* **Inspector Output Format section**: Channels / Bit Depth / Color Space combos with an effective-format display. Constraint-driven: selecting `R` on a non-grayscale stack prompts "R cannot be selected, image is not grayscale. Add a grayscale layer? Y/N" - Yes adds a full-desaturation Saturation layer and commits channels `R`; No reverts. The warning icon appears whenever the layer stack overrides the manual format.
* **Editable image dimensions**: raster layers get an editable, aspect-linked Size field (Vector2Edit with the chain toggle) replacing the read-only label; width/height now declare the drawn size and resample the source (rect-based `drawImage`). When dimensions exceed the source resolution the inspector prompts "Image dimensions are greater than source. Add an upscale layer? Y/N" - Yes adds a real Upscale layer at the factor requested/native and reverts the layer to native dimensions; No keeps manual resampling.
* **Outliner**: double-clicking a layer name enters inline rename (Enter/focus-out commits with unique-name enforcement, Esc cancels). Dragging a texture variable or an Output Texture card from the Variables panel into the layer tree adds it as a layer - textures import via `ImportLayer.from_file`, outputs become live Render Texture layers.
* **Godot-style property context menu**: right-clicking any inspector parameter label opens Copy / Cut / Paste / Reset (implemented once in `inspector_row`, so every row gets it; vector fields copy/paste as "x, y" and paste emits through the layer's change path). Cut copies then resets to the row's default; Reset reuses the row's existing revert affordance.
* **Warning icon** (`triangle-alert`) added to `slip/ui/icons.py` (Lucide, credited set).
* **Tests** (`tests/test_texture_formats.py`, 24 tests): TextureFormat validation/serialization, declared-format container mapping, `render_final` channel/depth/color-space conversion plus default byte-identity, float-stage parity with the 8-bit path, fail-fast `apply_float`, Upscale resample/no-op, Render Texture nesting/cycle/missing-target transparency, effective format inference (Heightmap and desaturation), `rename_output` rewiring and duplicate rejection, 32F->TIFF and 16-bit PNG export round-trips, TransformLayer dimension resampling, and registry discovery. Full suite: 102 passing.
* **Known pre-existing issue**: the PySide6 process can fail-fast (0xC0000409) during interpreter teardown after the offscreen test suite and window smoke tests complete (all tests report passing first). Verified present on the pre-batch baseline as well; investigation deferred.

### Inspector Clipping, Crop Reset & Load-Path Redundancy (Fix Round)

* **Vector2 field clipping**: numeric fields inside Vector2Edit forced the inspector dock wider than the window (empirically: spin minimumSizeHint 132px -> Size row minimum 316px -> crop inspector minimum 344px vs a ~345px dock). Spinboxes now use an `Ignored` horizontal size policy so fields shrink in narrow docks and the value text scrolls instead (row minimum 148px). The Aspect Ratio preset combo additionally sizes to a fixed minimum (elided display, full text in the popup), dropping the crop inspector minimum from 344px to 268px.
* **Crop Size reset button**: the Size row now carries the standard revert button; resetting reverts the crop frame to the active document frame - the same bounds `CropLayer.create_layer` adopts at creation - so "default" means "the document window the crop was created to frame". Visibility follows the house convention: hidden whenever the crop frame matches the document frame (deferred initial evaluation because the widget is unparented at construction).
* **Load-path redundancy removal**: `discover_layer_types()` was called 28 times per project load (once per `create_layer_from_dict`) and re-scanned the layers directory with importlib/inspect on every call, although every concrete layer class is already imported and listed in `BUILTIN_LAYER_CLASSES`. The scan is deleted; the function now returns the registry directly and the dynamic import machinery is gone.
* **Fail Fast cleanup**: `create_layer_from_dict` no longer silently falls back to a no-op `BaseLayer` for unknown layer type strings - it raises `ValueError` naming the unknown type and layer, which surfaces as an explicit load failure instead of a silently corrupted document. `TextureFormat.from_dict` no longer swallows `TypeError/ValueError` into the default format (malformed `format` data fails the load loudly). The variables panel preview render and crop-preview application no longer wrap `except Exception` (rendering errors propagate to the boundary handler instead of leaving stale/empty thumbnails).
* **Fixed regression**: an earlier edit consumed the `def update_state` boundary in `LayerItemWidget` while inserting the inline-rename methods, fusing its body into `_commit_rename` and breaking outliner row state updates; the method boundary is restored.
* **Tests** (`tests/test_layer_registry.py`, 4 tests): registry returns builtin classes including non-menu layers, known type-string mapping, unknown-type `ValueError`, and `TextureFormat.from_dict` rejecting invalid data. Full suite: 106 passing. Load profile unchanged in the parts that matter (synchronous PNG decode is inherent work; the redundant discovery scan is gone).

## 7. Redundancy Pass

* **Dead code**: unreferenced helpers deleted (`render_svg_icon`, `get_layer_icon`, `inspector_text_row`, `_on_image_loaded`, `channel_count`, the sRGB u8 tables, `Slider.get_value` / `setCornerMode`) plus stale `__pycache__`.
* **Shared layer math**: `slip/layers/image_math.py` (`bgra_view`, `rec601_luma`, `blend_opacity`) and `common.glsl`'s `rec601()` are the only places the Rec.601 weights and opacity blend live; all 12 adjustment layers use them.
* **Shaders wherever possible**: `UpscaleLayer` runs as `upscale.frag`; variables-panel previews render on a `PreviewThread` instead of the GUI thread; nested Render Texture specs render on the GPU through a size-keyed FBO pool.
* **UI cohesion**: `VariableCardBase` replaces the twin output/texture card classes; inspector thumbnails use the shared `render_thumbnail()`; hex literals moved to `theme.py` tokens.
* **`layer_tree.py` split**: `slip/core/output_texture.py` (model) and `slip/core/layer_yaml.py` (YAML serialize/apply/validate), re-exported from `layer_tree.py` (1755 -> 747 lines).
* **Renderer consolidation**: `iter_composite_layers()` in `renderer.py` is the one ordering/visibility helper for both the CPU and GPU renderers.

## 8. Retouching, Comparison & Output Overrides

* **Skin Tone layer**: targeted hue/saturation adjustment weighted toward warm skin tones, with a GPU shader and parity test (`tests/test_skin_tone.py`).
* **Before / after comparison** (`slip/ui/comparison.py`): bypass all layers or only the active layer, plus split-slider and onion-skin modes (`tests/test_comparison.py`).
* **Output format overrides**: an output's default format comes from the layer tree; a manual value is an override with the usual reset arrow, saved to YAML only when it differs (`tests/test_format_overrides.py`).
* **Prefabs**: "Add as Layer" on an output card instantiates it as a Render Texture layer with per-instance property overrides that do not mutate the source (`tests/test_prefab_overrides.py`).
* **Output card clicks**: select on mouse-up only when released over the card, double-click opens the output's layer tree, a drag does not select (`tests/test_output_card_interaction.py`).
* **YAML shows overrides only**: `BaseLayer.to_dict()` writes a property only when it differs from the class default.

## 9. Console, Chat Assistant & Layer Reference

* **Console dock** (`slip/ui/console_panel.py`): captures `sys.stdout` / `sys.stderr` in-process, timestamps each line, shows stderr in the theme red, marshals worker-thread prints to the GUI thread, caps at 5000 blocks (`tests/test_console.py`).
* **Chat assistant** (`slip/chat/`, a self-contained module): Gemini via `google-genai`, API key stored with `keyring`. Context is the active output's YAML and preview image. Replies are schema-validated YAML; invalid YAML is sent back for a fix before anything is applied. Every applied change can be reverted and reapplied (see section 12 for where the history is stored). Settings view: API key with reset, model, max image size and rescale, and a Usage section (context window fill, tokens per request and per session, as reported by the API). A suggestion box shows on an empty chat; a "thinking" indicator streams the model's thought summaries and the current phase.
* **Layer properties declared once**: every serialized attribute is a `Prop` in the class's `PROPERTIES` (`slip/layers/properties.py`) with description, default and range. That one declaration generates simple inspectors, YAML validation (unknown keys, types, ranges, choices), the chat catalog, and the docs.
* **Layer reference**: `docs/layers/` holds Godot-style class pages (Inherits / Inherited By, properties table, descriptions) generated by `python -m slip.layers.reference`; a test fails while they are stale. The in-app Layer Reference dock is searchable, opens with F1 or "View Documentation" in the hierarchy context menu, and tabs beside the canvas.
* **Layer Actions**: operations that compute values from the image (Horizon `detect`, Crop `recommend`) are an `Action` in the class's `ACTIONS`. One declaration gives the inspector button, the docs "Actions" section, and a step the chat assistant requests instead of guessing values (`slip/core/layer_actions.py`, `tests/test_layer_actions.py`).

## 10. Horizon, Auto Crop & Crop as a Stack Step

* **Auto crop recommendation** (`slip/core/auto_crop.py`): the Crop layer's `recommend` action (`tests/test_auto_crop.py`).
* **Horizon layer** (`HorizonLayer(CropLayer)`): a level guide that drags vertically, an angle slider that rotates the layers below it live, and auto crop to the largest same-aspect rectangle so no transparent corners are exported.
* **Horizon detection**: a Hough-style projection sums the signed vertical gradient along candidate lines (coarse +/-15 deg in 0.5 deg steps, then 0.02 deg refinement). The earlier per-column edge centroid was pulled by bright foreground surf and rotated the wrong way; the new detector finds the sea horizon on cluttered seascapes within 0.3 deg (`tests/test_horizon_layer.py`).
* **Crop overlay follows the stack**: with a layer below the crop selected, the area outside the frame is dimmed with a white border for context; with the crop or anything above it selected (or nothing), only the cropped frame shows. Painting is two vector fills, so it looks the same at every zoom. Root cause of the old "grey disappears when zoomed" and the dimming showing on the wrong layers: the canvas ran with `DontSavePainterState`, so items leaked painter state into each other; the flag is removed and a real-canvas test guards it (`tests/test_crop_overlay.py`).

## 11. Docks, First Image & Responsive Inspector

* **Canvas is a dock**: the central widget is an empty placeholder and the canvas is a closable dock in the same system as every other panel (tabs, pop-out, saved layout; `LAYOUT_STATE_VERSION` bumped so old layouts reset once). The reference dock tabs beside the canvas.
* **First image**: importing or dropping the first image creates an output texture sized to the image with the image as its layer.
* **Responsive inspector**: rows switch from side-by-side to stacked when narrow, checkbox labels wrap, and spin boxes have a capped minimum width, so the inspector fits its dock without horizontal scrolling (`tests/test_inspector_fields.py`).

## 12. Chat History File & Custom Layers

* **`chat_hist.yaml`** (`slip/chat/history.py`): the chat transcript lives in one file beside the project file, replacing the `.saves/` folder of per-edit records. Each applied edit stores an ndiff of the project YAML, from which `difflib.restore()` rebuilds both sides, so edits can still be reverted and reapplied after the project is reopened. Opening a project restores its conversation (and the model's context); Save As carries an unsaved conversation over. The "Max changes" setting (default 16) caps how many edits keep their diff; older messages keep their text.
* **Custom layers** (`slip/layers/custom_layer.py`): a layer can be a Python script defining one `CustomLayer` subclass with `LAYER_TYPE`, `PROPERTIES` and `apply(img)`. YAML references it by path: `script: layers/<file>.py` (relative to the folder holding the `.slip` file) or `script: library:<file>.py` for the shared library (`<user data>/SLIP/layers`) that every project can use. Inspectors, YAML validation and serialization come from the declared `PROPERTIES` like any built-in layer; scripts render on the CPU at 8 bits.
* **Trust**: scripts run with the user's permissions, so a script runs only after the user clicks Trust and Run. Trust is stored per SHA-256 of the file, so any edit asks again. Until then (or when a script is missing or broken) the layer is a placeholder that keeps its settings, changes nothing, and explains why in the inspector. Scripts are checked statically (`ast`) before anything runs.
* **Chat writes layers**: when no built-in layer fits, the assistant returns `scripts` (file name and code) along with the YAML; SLIP checks each script statically, saves it to the project's `layers/` folder, and sends problems back for one repair attempt. The assistant is told which project and library scripts already exist so it reuses them. Writing a script needs a saved project.
* **Saving**: scripts are files beside the project, not inside the `.slip` bundle. Saving to another folder copies the scripts the project uses; "Move to Library" copies a script to the library and points the project's layers at it.
* **VS Code**: a toolbar button beside Export opens the project folder in VS Code, and each custom layer's inspector opens its script there (needs VS Code's `code` command on PATH).
* **Tests**: `tests/test_custom_layers.py` (static checks, trust, placeholders, validation, rebuild after trust, 16-bit output, save-elsewhere, library, the main window's Trust button) and new history tests in `tests/test_chat.py`.

## 13. One Layer Transform, Pivot & Anchors, Rect Layer

* **One transform** (`TransformLayer.local_to_parent(parent_w, parent_h)`): maps layer-local pixels to the parent (the canvas). The CPU draw (`draw_in_frame`), groups, Render Texture layers, the GPU quad (`_fragment_to_image_transform`), the gizmo, snapping targets and live canvas sizing all use it, replacing about seven copies of translate/rotate/scale. The GPU quad now samples the layer's frame (its declared width/height), so resized images match the CPU.
* **Pivot and anchors** (Godot-style, with stretch): `pivot` is the point of the layer that position places and that rotation and scale turn around; `anchor_min`/`anchor_max` are fractions of the parent. Equal anchors measure position from that point; different anchors stretch that axis over the span (scale multiplies it). Defaults (`[0.5, 0.5]` everywhere) reproduce the old layout, and are left out of YAML. A group's frame is its parent's, so children anchor to the canvas and move with the group; group bounds are the union of the children (the old dynamic group width/height and explicit group size were removed).
* **Inspector**: a 3x3 grid of point presets and seven stretch presets (Full Rect, Top/Center/Bottom Wide, Left/Center/Right Tall) that also set the pivot and zero the position; Pivot, Anchor Min and Anchor Max rows with reset arrows. Crop keeps its center-based frame and hides these rows.
* **Gizmo**: sits on the pivot; dragging the pivot circle moves the pivot without moving the image; scaling keeps the opposite edge (or the box center with Alt) fixed for any pivot; moves snap the content box rather than the pivot. The move and scale code was folded into one path each.
* **Rect layer** (`slip/layers/rect_layer.py`): a filled rectangle, white by default, with `bevel` (px) and `bevel_shape` (Chamfer or Round), drawn from a NumPy signed distance with a one-pixel anti-aliased edge. `size` defaults to `[0, 0]`, which follows the parent (the canvas), so a new rect fills the canvas and never drives auto canvas sizing.
* **GPU dispatch by capability**: any layer with a `frame_image()` (raster images, the rect) draws as a textured quad, so adding a rect does not drop the frame to the CPU.
* **Tests**: `tests/test_layout.py` (default layout unchanged, corner and stretch anchors, pivot rotation, groups, YAML round trip, GPU parity for anchored and rect layers, gizmo pivot drag and scaling).

## 14. Test Isolation, Eyedropper, Scrub Speed, Theme & Rulers

* **Settings in tests**: the app reads `QSettings()` with organization and application names set on startup (still `SLIP/SLIP`, so saved layouts carry over). `tests/conftest.py` points the default format at a temporary INI file, so closing the main window in tests no longer overwrites the user's layout, chat settings or script trust.
* **Qt deprecations**: `QMouseEvent.pos()` replaced with `position().toPoint()` (canvas panning, dock tab bar, variable cards); the `hasattr(event, "position")` fallbacks were removed; the card test builds mouse events with a global position.
* **Eyedropper**: the color dialog is a modal popup, and hiding it to show a separate overlay ended its event loop, so the dialog and the overlay were destroyed at once and nothing was picked. The overlay is gone: while active, an application event filter takes the dialog's mouse events (a popup already receives every mouse event, so the dialog never grabs or releases the mouse, which would also drop the popup's own grab and stop outside clicks from closing it). Moves preview the color under the cursor, left click picks it (keeping the current alpha), right click or Escape restores the previous color, and the release that ends a pick is swallowed so it cannot click the control under it. Closing mid-pick restores the cursor. Works on any screen and with display scaling (`tests/test_eyedropper.py`).
* **Scrub speed** (`slip/ui/field_editors/scrub.py`): one place for drag speed. Number fields move one step per 6 px (Shift 0.1x, Ctrl 10x) and carry the leftover below the field's resolution, so slow drags still add up and integer fields no longer jump a step per mouse event; sliders cover their full range over 600 px (was 200). `tests/test_scrub.py`.
* **Theme consistency**: the color picker used Blender grays (`#282828`, `#545454`, `#4772B3`) and its own context-menu stylesheet; it now uses `slip/ui/theme.py` tokens and the global menu style. The slider, text field, vector link button, quick-add palette, canvas welcome screen, layer rows, inspector badges and several inspector labels had drifted copies of theme colors and now use the tokens; new tokens `COLOR_VALUE_FILL` and `COLOR_CAUTION`. Layer default colors (data) and the gizmo's axis colors stay literal.
* **Canvas rulers** (`slip/ui/ruler.py`): top and left rulers in document pixels with 0 at the canvas's top left, round 1/2/5 steps at least 60 px apart and minor ticks, following pan, zoom and resize (the view repaints them with its viewport). View > Rulers (Ctrl+R) toggles them; hidden on the welcome screen. `tests/test_ruler.py`.

## 15. No Popup Boxes: Stray Window Guard

* **Cause**: inspector rows decide whether a property's reset arrow shows before the row exists (`reset.setVisible(current != default)` right after `make_reset_btn()`). A parentless widget that is shown opens as its own top-level window, so every non-default property flashed a small box on screen while the inspector rebuilt, which is what appeared when switching selected layers. One pass through every layer type with non-default values opened 110 such windows. Earlier tests used default values only, so they never saw it.
* **Fix**: `ResetButton` (`slip/ui/inspector_widgets.py`) remembers a visibility request while it has no parent and applies it once it is placed in a row; every existing call site keeps calling `setVisible`.
* **Guard** (`slip/ui/stray_window_guard.py`): an application event filter reports any plain widget shown as its own window (main windows, dialogs, menus, popups and tooltips are real windows). The app logs `[SLIP] Stray window` with a stack to the console; the test suite fails any test that shows one (autouse fixture in `tests/conftest.py`). Tests that measure a panel alone opt in with `show_standalone()`. `tests/test_no_stray_windows.py` switches the main window through every layer type with numeric and bool properties off their defaults.

## 16. Preferences

* **Declared once** (`slip/core/preferences.py`): a `Pref` is a `Prop` (kind, default, range, description) plus `category` and `scope`, so validation, saving and the window all come from the one list. Optional modules add their own with `preferences.register(...)`: the chat module declares `chat.*` in `slip/chat/worker.py`, so core still does not depend on chat.
* **Editor preferences** (`<user data>/SLIP/preferences.yaml`, grouped by category, only values that differ from their default): `renderer.use_gpu`, `chat.model`, `chat.max_image_size`, `chat.rescale_percent`, `chat.max_changes`, `files.recent` (kept in the file, not shown in the window). Invalid values raise on `set`; an invalid value in the file falls back to the default with a console note; keys of modules not loaded are kept as written. The first run moves these values out of QSettings once. Window layout/geometry and script trust stay in QSettings; the API key stays in `keyring`. `ChatSettings` was removed.
* **Project preferences** (`preferences:` block of the project YAML, stored on the LayerTree so it saves, loads and undoes with the document): `textures.channels`, `textures.bit_depth`, `textures.color_space`, which make up the project's default output format. This replaces the `defaults: texture_format:` block; `validate_yaml` reports unknown or invalid entries.
* **Window** (Edit > Preferences, Ctrl+,): Editor and Project tabs, categories on the left, rows from `inspector_property_rows` so off-default values show the reset arrow. The chat panel's settings view uses the same rows (`preference_rows`). Project edits go on the document undo stack.
* **Choice rows** map the combo text back to the declared choice, so non-text choices (bit depth 8/16/32) keep their type.
* **Tests**: `tests/test_preferences.py`; every test gets its own preferences file (`isolated_preferences` in `tests/conftest.py`).

## 17. Projects as Folders

* **Format** (`slip/core/project_folder.py`): a project is a folder holding `project.slip` (the document as YAML), `textures/` (images, copied in on save), `layers/` (custom layer scripts), `chat_hist.yaml`, `.cache/` (regenerable data, never needed to open) and a `.gitignore` that ignores `.cache/`. The project's name (title bar, status messages, quick export, export targets) is the folder name.
* **Saving** (`ProjectIO.save_project`): Save As asks for a name and writes `Name/project.slip`, confirming before replacing another project. Images from outside the folder are copied into `textures/` (same-named different files get `_1`, `_2`, ...) and the saved YAML points at the copies; the open document is left as it was. Plain `.yaml` saves are unchanged. The ZIP bundle writer was removed.
* **New project extras** (Preferences > Files, both off by default): write `agents.md` and the layer reference (`docs/layers/`) into new projects; run `git init` in new projects.
* **Old ZIP projects**: opening one converts it into a folder beside it (`Name.slip` -> `Name/project.slip`) and leaves the ZIP untouched; converting again reopens that folder, and a folder of that name that is not a project is refused. `ProjectIO.load_project` rejects an unconverted ZIP.
* **Tests**: `tests/test_project_folder.py` (path mapping, layout, texture gathering and collisions, extras, conversion round trip, rejection cases).

## 18. Pivot and Anchors Follow-ups

* **Gizmo inside a transformed group**: the gizmo now works in the layer's parent space. `LayerTree.parent_to_document(layer)` composes the transforms of the enclosing groups, the gizmo item carries that transform, and mouse positions are mapped back through it, so a child of a moved, rotated or scaled group is framed where it renders and moves, scales, rotates and re-pivots under the mouse. Snapping (document-space targets) applies only when the parent space is the document itself.
* **Drag regression fixed**: the first version compared Qt transform types with `<=` (PySide enums are not ordered), so every move or scale drag raised and the layer did not move. The gizmo unit tests use a fake canvas without snapping and missed it; `test_dragging_a_rect_in_the_window_moves_it` drags in the real window.
* **Crop rejects pivot and anchors**: the crop is the output window, centered on the canvas and rotating about its center, so `pivot`, `anchor_min` and `anchor_max` are no longer accepted in its YAML (they were inherited and silently ignored). A class lists inherited properties it does not support in `REMOVED_PROPERTIES`; the layer reference says so.
* **Tests**: `tests/test_layout.py` (gizmo framing and moving a child of a rotated, scaled group), `tests/test_crop_layer.py` (crop YAML rejects `pivot`).

## 19. Alt-Drag Pivot & Context Hints

* **Pivot needs Alt**: a plain drag anywhere in the gizmo box, including on the pivot handle, moves the layer; Alt+drag in the box or on the handle places the pivot under the mouse (the image stays still). Alt on a scale handle still scales from the center.
* **Context hints** (`slip/ui/context_hints.py`): the far left of the status bar lists what the mouse and modifier keys do right now, as key chips plus an action (`Alt` `LMB` Move pivot). Mouse buttons draw as SVG mouse icons (`mouse_left` / `mouse_middle` / `mouse_right` in `slip/ui/icons.py`), other keys as keycaps; the bar paints itself (no child widgets). The canvas shows navigation (MMB pan, wheel zoom, Alt+wheel rotate view) and clears the hints when the mouse leaves; the gizmo shows the hints of the part under the mouse (`TransformGizmoItem.HINTS`, per mode). Anything else adds hints with `show_hints(...)`.
* **Tests**: `tests/test_layout.py` (plain drag on the pivot moves, Alt-drag moves the pivot, hit testing with Alt, hints in the real window).

## 20. Blend Modes for Combining Textures

* **New modes**: `Difference`, `Add` (backdrop + layer, clamped), `Subtract` (backdrop - layer, clamped at black) and `Clip` (keeps the backdrop only where the layer has alpha, everywhere else is cut away; opacity fades between no clip and a full clip). `Clip` covers cutouts until masks exist.
* **One list** (`slip/layers/blend.py`): `BLEND_MODES` maps each name to its QPainter composition mode, or to None when QPainter has none. The Prop choices, the inspector combo (it had its own hard-coded copy) and the GPU shader's mode index all come from it. An unknown mode raises instead of falling back to Normal.
* **CPU**: `paint_blended` paints with QPainter for its modes; Add, Subtract and Clip are painted into a transparent canvas-size image and combined with NumPy using the GPU shader's formulas (W3C separable form for Add and Subtract). Transform layers and the upscale layer use it.
* **GPU**: the quad shader treats fragments outside the layer as a transparent source instead of returning the destination, so Clip clears outside the layer; the other modes are unchanged there.
* **Tests**: `tests/test_blend_modes.py` (exact values, Clip inside/outside, alpha and opacity, unknown mode); `tests/test_gpu_parity.py` runs every mode, opaque and with partial alpha.

## 21. Procedural Layers on the GPU (Generator Pass)

* **`ProceduralLayer(TransformLayer)`** (`slip/layers/procedural_layer.py`): a filled shape given as a signed distance in layer pixels, once in NumPy (`shape_distance`) and once in GLSL (`GENERATOR_SHADER`). The base owns `size` (0 follows the canvas, like before), `color`, the new `feather` (softens the edge over that many layer pixels, centered on the edge), antialiasing (one canvas pixel), the size inspector row and serialization. Both paths evaluate the shape at each canvas pixel through the layer's transform, so rotated and scaled shapes stay sharp and CPU and GPU agree to 2 levels everywhere (the old rect resampled a frame image and differed on edge pixels when rotated).
* **Generator pass** (`slip/core/gpu_engine.py`): a full-screen pass maps fragments to layer-local coordinates, turns the distance into coverage and blends in the same shader. Blending lives in `slip/layers/shaders/blend.glsl`, shared with the image quad pass (a separate file rather than `common.glsl`, which carries the adjustment-pass interface).
* **Uniforms from PROPERTIES**: every `u_<name>` a generator shader declares is bound from the Prop `name` (float, int, bool; color as straight RGBA; choice as its index); an unbound uniform raises. No per-layer binder.
* **Rect** is the first generator (`rect.frag`), now only its bevel and distance function.
* **Tests**: `tests/test_gpu_parity.py` (rect generator: rotated, scaled, feathered, rounded, Multiply/Clip/Subtract, partial alpha and opacity), `tests/test_layout.py` (feather profile; rotated rect matches everywhere).

## 22. Shape, Noise and Polygon Layers

* **Generator kinds**: `ProceduralLayer` now only needs `generate(...)` (premultiplied RGBA) and a GLSL `vec4 generate(local, frame_size)`. `FilledShapeLayer` (`filled_shape_layer.py` / `filled_shape.glsl`) builds fills from a signed distance (`shape_distance`) with `color`, `feather` and a `border_width` / `border_color` stroke inside the edge; Rect, Shape and Polygon use it. Noise generates color directly.
* **Rect**: per-corner bevel (`bevel_top_left` ...); `bevel` in YAML sets all four (an explicit corner wins) and is written back when all four match.
* **Shape layer** (`shape_layer.py`): Ellipse, regular Polygon (3-64 sides), Star (`inner_radius`), filling the frame.
* **Noise layer** (`noise_layer.py` / `noise.frag`): linear, radial, angular and diamond gradients, value, Perlin, simplex, Voronoi and Voronoi edges; seed (PCG integer hash, identical on CPU and GPU), frequency, offset, fractal None/fBM/ridged/ping-pong with octaves, lacunarity and gain, domain-warp distortion, Voronoi jitter and distance metric, seamless tiling, invert, low/high colors.
* **Polygon layer** (`polygon_layer.py` / `polygon.frag`): `points` as frame fractions (3-64), even-odd fill. The transform gizmo edits any layer that declares `VERTEX_PROPERTY`: drag a vertex, Shift+click an edge to add one, Ctrl+click a vertex to remove it (keeps at least 3); hints say so.
* **Uniform binding**: vector2 Props bind as `vec2`, list Props as a padded `vec2` array plus `u_<name>_count`. The inspector edits vector2 Props with `Vector2Edit` (`vector2_row`); list Props show their description.
* **Tests**: `tests/test_shape_layer.py`, `tests/test_noise_layer.py`, `tests/test_polygon_layer.py` (including gizmo vertex drag, add, remove); `tests/test_gpu_parity.py` runs each generator.

## 23. Rect Bevel Segments & Linked Corner Bevels

* **Bevel segments** replace `bevel_shape`: `bevel_segments` (1-64) straight segments on each corner's quarter circle, so 1 is the flat cut and higher counts round the corner off (Blender-style). The distance is exact inside and outside on CPU and GPU (`rect.frag` loops up to 64). `bevel_shape` is no longer accepted.
* **Linked corner row**: the four corner bevels share one inspector row, a 2x2 grid in corner order (TL TR / BL BR) with a chain button; linked, editing one sets all four (linking copies the first). It starts linked when all four are equal. Any Props sharing `Prop.group` get such a row (`linked_values_row`, `LinkedValuesEdit`); `labeled_spin_box` and `style_link_button` are shared with `Vector2Edit`.
* **Tests**: `tests/test_layout.py` (flat cut, round limit, linked row), `tests/test_gpu_parity.py` (segment counts 1, 3, 5, 8, 64).

## 24. Wrap Modes, Infinite Noise, Godot Anchor Picker, No Wheel Edits

* **Wrap** (`TransformLayer.wrap`: Clip / Repeat / Mirror): what a layer shows outside its frame, for every transform layer (images, groups, render textures, procedural layers; not Crop). Names follow Blender's image extension and Godot's texture repeat; Mirror is the ping-pong tiling. CPU: `draw_in_frame` fills the parent with the frame as a tiled brush (Mirror tiles a 2x2 flipped block); procedural layers fold their coordinates (`wrap_coordinates`). GPU: `shaders/frame_wrap.glsl` is shared by the image quad pass (Repeat samples with GL_REPEAT) and the generator pass. Shapes treat Clip as unbounded so a feathered edge can reach past the frame.
* **Noise follows the transform**: the noise `offset` was removed; move, rotate and scale the layer instead. Noise is now clipped to its frame by default (it used to fill the parent).
* **Infinite noise** (`infinite`): generated everywhere; size and wrap are ignored (the inspector hides Size), position, rotation and scale still apply, and frequency counts cells across the canvas's short side. `ProceduralLayer.has_frame()` / `frame_wrap()` carry this for any generator.
* **Anchor presets** laid out like Godot's anchor preset picker (checked against `control_editor_plugin.cpp`): point anchors in three rows, each followed by a separator and Top Wide / HCenter Wide / Bottom Wide; a horizontal separator; then Left Wide, VCenter Wide, Right Wide and Full Rect.
* **The mouse wheel never changes a value**: number fields and fill bars ignore it so the panel scrolls (the guides line width now uses `DraggableSpinBox` too).
* **Tests**: `tests/test_frame_wrap.py`, `tests/test_noise_layer.py` (clipped by default, moving moves the noise, infinite), `tests/test_scrub.py` (wheel), `tests/test_gpu_parity.py` (image and generator wrap modes, infinite noise).

## 25. Draw Layer

* **Draw layer** (`slip/layers/draw/`, Layer > Draw Layer): pixels painted on the canvas, stored in layer space in sparse 64x64 tiles (`PixelTiles`) created where something is painted, so a drawing can extend past the canvas in any direction. The frame is pinned to the canvas size when the layer is made, so resizing the canvas later does not move the drawing; position, rotation, scale, pivot and anchors work like any transform layer. A new draw layer is transparent.
* **Rendering**: after each change the tiles are baked into a new QImage placed at its origin in layer pixels (`image_rect`), which the CPU draw and the GPU quad both use (the quad shader now takes the image rect instead of the frame size). Render snapshots share that image, never the tiles. The GPU texture cache keys draw layers by a revision counter (`texture_key`) instead of hashing their bytes.
* **Tools** (`slip/layers/draw/tools.py`, after Aseprite): V move, B brush, E eraser (E again returns to the previous tool), L line (previewed while dragging), F flood fill (within the frame), Shift+click draws a line from the last point, Alt+click picks the composited color, X swaps foreground and background, [ and ] change the size. Hard-edged round brush; lines are Bresenham. Shortcuts work only while the canvas has focus. The transform gizmo hides while a paint tool works on a selected draw layer; a brush outline follows the mouse and the status bar shows each tool's hints. Adding a draw layer selects the brush.
* **Tool options bar** (`slip/ui/tool_options.py`): tool buttons, brush size, foreground / background `ColorPickerBox`es and a swap button, along the top of the canvas inside the Canvas dock (it moves and tabs with the canvas). The brush paints opaque white by default.
* **Undo**: each stroke is one `StrokeCommand` holding the tiles it changed, before and after (not a YAML snapshot). A stroke composites over its starting pixels, so crossing itself does not build up. Draw layers carry an `id` in their YAML; undoing a deletion rebuilds the layer from YAML and the id finds its unsaved pixels again. Copies get a new id and their own pixels. `commit_undo` no longer pushes a step when the YAML did not change.
* **Saving**: project saves write each draw layer as a PNG cropped to its painted pixels into `textures/` (`path`, with `origin` placing it); erasing everything drops the path.
* **Tests**: `tests/test_draw_layer.py` (geometry, tiles, strokes, undo, deletion restore, copies, saving, rendering past the frame, GPU parity, and painting in the real window: brush, Shift line, line tool, fill, eraser toggle, color pick, shortcuts).
* **Tool bar shows what applies**: the paint tools, size and colors appear only while a draw layer is selected; otherwise only Move shows (the bar keeps its height), and the paint shortcuts do nothing.

## 26. Outline & Dither Filters, Project Variables

* **Outline layer** (`outline_layer.py` / `outline.frag`, Filter > Outline): strokes the edge of the alpha below, `width` 1-32 px, Outside (behind the image), Inside or Center (over it), with a Circle, Square or Diamond footprint (the last two for crisp pixel art). The alpha max / min use the same footprint rows on CPU and GPU; the CPU builds each run width once (`dilate`), O(width) passes.
* **Dither layer** (`dither_layer.py` / `dither.frag`, Filter > Dither): ordered Bayer dithering (2x2, 4x4, 8x8) to `levels` values per channel on straight color. The 8-bit path is integer math, identical on CPU and GPU; the float path mirrors it.
* **Generic shader binding**: adjustment layers without a binder of their own bind `u_<prop>` from their Props plus `u_opacity` (`GpuRenderer._bind_generic`); unbound uniforms still fail fast.
* **Project variables** (`slip/core/variables.py`): Float, Int, Bool and Color variables are items of a variable group (`type: float`, `value:`). A layer field references one as `$name`; on load the reference resolves to the value and the layer records the binding (`layer.bindings`), saving writes `$name` back (`layer_dict`). Changing a variable pushes its value into every bound field, clamped to each field's range, so rendering only sees values. A pair component binds too (`position: [$glow, 3]`; `PAIR_FIELDS` / `field_target` map paths like `position.0` to attributes), and an Int sets an enum by index. Validation reports unknown references, type mismatches, bad names and duplicates. Renaming a variable renames its references; deleting it leaves the fields at its value.
* **Variables UI**: Add Variable (panel button or a group's menu) adds a row with the type, the editable name and a value editor (one undo step per edit).
* **Typed references in every field** (`slip/ui/field_editors/reference.py`): `ReferenceField` attaches to any editor (spin box, slider, dropdown, checkbox, color box, each Vector2 axis). Typing `$` opens an inline entry with the variable names; Enter binds, an empty entry unbinds, a plain value unbinds and types it in. A bound field shows `$name` at its left with the value greyed after it, read-only (no caret), and ignores input; clicking it opens the entry on `$name`. The entry is the editor's sibling, not its child: style sheets paint no background for a line edit inside a spin box, which showed the value through the typed reference. `FieldBinding` / `make_bindable` / `make_vector_bindable` (`inspector_widgets.py`) connect it to the layer tree with undo; generated inspector rows, opacity / visible / blend mode, transform position / rotation / scale, size, Crop and Upscale fields are all bindable.
* **Enum dropdowns** (`ChoiceBox`): each choice shows its index greyed on the right, the Int that selects it. The Guides layer now uses the generated inspector (its Props gained labels and sections), so its fields bind like any other.
* **Canvas tools belong to layers** (`slip/ui/canvas_tools.py`): a layer class lists `CANVAS_TOOLS` (merged along its bases, parents first) and each tool lives in its layer's module: `MoveTool` in `transform_layer.py`, Brush / Eraser / Line / Fill in `slip/layers/draw/tools.py`. No selected layer means no tools; the tool options bar and the canvas only talk to `CanvasToolController`, which starts on the layer's own first tool. Tools sharing settings name one `ToolSettings` class, whose options widget the bar shows. `slip/layers/draw_layer.py` and `slip/ui/paint_tools.py` became the `slip/layers/draw/` package.
* **Wheel never edits a field** (`slip/ui/wheel_guard.py`): one app-wide event filter keeps wheel events from spin boxes, combo boxes, sliders and `slip_value_editor` widgets and marks them ignored, so Qt propagates them to the panel that scrolls (Qt has no switch for this: `SH_ComboBox_AllowWheelScrolling` covers combo boxes only, and not every style honors it), replacing the per-widget `wheelEvent` overrides (a dropdown could still change on scroll).
* **Tests**: `tests/test_outline_dither.py`, `tests/test_gpu_parity.py` (outline, dither), `tests/test_variables.py`, `tests/test_draw_layer.py` (tool bar shows the selected layer's tools), `tests/test_scrub.py` (wheel on a dropdown scrolls the panel).

## 27. Text Layer & Text Styles

* **Text layer** (`slip/layers/text_layer.py`, Layer > Text Layer): text drawn from its glyph outlines with a font, size, color, bold, italic, alignment (Left / Center / Right), an outline (width, color) and a drop shadow (offset, color; its alpha is the shadow's opacity, drawn as one silhouette so it never darkens twice). The frame is the text block (widest line by the lines), so pivot and anchors refer to it; outline and shadow spill past it (`image_rect`). The CPU draws an image the GPU places like any raster layer. Unrotated and unscaled, it lands on whole canvas pixels like any image drawn 1:1 (history 28): sharp glyphs.
* **Text Styles are variables** (after Affinity's text styles): a `text_style` variable's value is a mapping of the style fields (`TEXT_STYLE_PROPERTIES`), e.g. `{font: Helvetica, size: 18, color: '#FFFFFF', outline_width: 2, outline_color: '#000000', shadow_offset: [-2, -2], shadow_color: '#000000'}`. A text layer references it with `style: $title` (a mapping written in place works too). It binds like any variable, so renaming, deleting and undo work unchanged.
* **Styles are the defaults, layer fields override**: a style field reads the layer's override if it has one, else the style's value. Setting a field to the style's value removes the override. Saving writes the style reference and only the overrides, and changing the style restyles every layer that uses it except where overridden. `BaseLayer.field_default(name)` is the hook: the generated inspector's reset arrows return to it, and a text layer answers with its style's value.
* **Inspector**: a text box, a Style dropdown (No Style, the project's styles), then the style fields with the style as their defaults (an override shows its reset arrow). Edit Style on a style's row in the Variables panel folds out the same fields, generated from the same Props. New Prop kinds: `font` (a `FontBox` row that shows the family text is actually drawn with, e.g. Tahoma for Helvetica on Windows) and `text_style`.
* **Tests**: `tests/test_text_layer.py` (defaults and overrides, saving only overrides, restyling, copies, styles written in place, validation, outline and shadow bounds, GPU parity, inspector defaults and the style editor).

## 28. Handles Resize the Frame, Text Box, Font Picker, Whole-Pixel Placement

* **Handles change width and height, not scale**: dragging a transform handle resizes the layer's frame (`TransformLayer.resize_frame`), so text, shapes and images stay sharp instead of being resampled. The fixed edge or pivot stays put as before. Layers whose frame is not their own set `FRAME_RESIZABLE = False` and still scale: groups (their frame is the children's) and output textures. An axis stretched between anchors also still scales, since its size comes from the anchors.
* **Import layers save their drawn size**: `size: [w, h]` is written when it differs from the file's native size; left out, the layer is native size again.
* **Text box**: `box: [w, h]` (the handles set it; the key is not `size`, which is the font size). 0 fits the text on that axis; a width wraps lines at the last space that fits (a word wider than the box stays whole). Inspector row "Box" with W / H and a reset arrow back to fitting.
* **Font picker** (`slip/ui/field_editors/font_box.py`, `FontBox`): clicking the text or the arrow selects the text and lists every font under it; typing narrows the list to families containing what was typed (any case), the text keeping focus. Enter or a click picks; leaving without picking restores the current family. `familyChosen` reports picks only (QFontComboBox's `currentFontChanged` also fires for each typed prefix). Dark list style, since the completer's list is its own window.
* **Whole-pixel placement** (`TransformLayer.placed_image_rect`): an image drawn 1:1 with only a move lands its top-left on whole canvas pixels, on the CPU and the GPU alike. Before, the GPU sampled a layer at a half-pixel offset (e.g. a draw layer at x = -38.5) between texels, so a 1 px white outline showed as half-transparent grey, while the CPU snapped it. The text layer's own sub-pixel shift (history 27) was removed for this.
* **Tests**: `tests/test_layout.py` (handles resize for any pivot, groups and stretched axes scale, import size saved), `tests/test_gpu_parity.py` (images moved between pixels land on whole pixels, exact parity), `tests/test_text_layer.py` (box wrapping, saving and fitting again, the font picker filtering without choosing).

## 29. Vibrance Layer

* **Vibrance** (`slip/layers/vibrance_layer.py` / `vibrance.frag`, Color > Vibrance, after Lightroom): `vibrance` from -100 to +100. Each pixel's saturation change is weighted by how muted it is (1 - HSV saturation), so a boost livens dull colors and barely touches vivid ones, and a cut mutes dull colors first. A boost is held back by half on skin hues (orange, 25 degrees +/- 40). Opacity scales the amount. CPU (8-bit and float paths) and GPU share the math.
* **Shared hue helpers**: `hue_and_saturation` and `hue_band_weight` moved from the Skin Tone layer into `slip/layers/image_math.py`, with GLSL mirrors in `common.glsl`; Skin Tone and Vibrance both use them.
* **Tests**: `tests/test_vibrance.py` (boost favors muted colors and spares skin, cut mutes dull colors first, zero and opacity, saving), `tests/test_gpu_parity.py` (boost, cut, partial opacity, zero).

## 30. Every Edit Is an Override

* **Rule**: a field the user edits is an override, even when the value typed is the one it already had, until its reset arrow clears it. The arrow shows exactly while a field is overridden (edited, or away from its default), and YAML writes exactly those fields.
* **Editors report edits** (`userEdited`): spin boxes when typed text is committed (Enter or leaving the field; only focusing does nothing), a scrub ends or a step key is pressed; sliders when a drag ends or typed text is committed; `Vector2Edit` / `LinkedValuesEdit` with the axis or field index; `ChoiceBox` and `FontBox` on any pick, the current one included; `ColorPickerBox` on a picker change. Checkboxes use `clicked`.
* **Layers** (`BaseLayer.overridden_fields`): `mark_override` / `clear_override` / `is_overridden` by YAML key (a pair such as `position` is one key). `layer_dict` writes edited keys at their current value; loading marks every key the YAML writes. Text layers ignore style fields filled in from the style, the Rect `bevel` shorthand counts for every corner, and the Crop's always-saved width and height do not count as edits on load.
* **Rows** (`slip/ui/inspector_widgets.py`): `FieldOverride` + `track_override()` / `reset_field()` drive every generated row and the hand-built ones (Transform position, rotation, scale, size; Crop aspect and size; Upscale scale, and its filter is now a generated choice row with a reset arrow; Text box; shape size; opacity, visibility and blend mode on every selected layer).
* **Pinning sizes**: typing a canvas dimension, even the current one, pins the output against auto-sizing (`dims_manual`), and the Canvas Dimensions Size row gained a reset arrow that unpins it. Typing a shape's or text box's axis pins that axis, even at the canvas or fitted size (before, typing the canvas size back went on following the canvas).
* **Output formats and preferences**: picking a channel, bit depth or color space (even the default) is an override, and outputs keep their overrides when the project default changes. Editor and project preferences stay saved once edited, even at the default, until reset. A text style's field is overridden while the style writes it. Text layer fields the user edits keep their value when the style changes.
* **Tests**: `tests/test_field_overrides.py` (typing the current canvas size, focus without typing, a field typed at its default saved and reloaded then reset, current choice, transform pair, appearance on a multi-selection, shape axis pin, text style change), plus updated `tests/test_format_overrides.py` and `tests/test_preferences.py`.

## 31. One GPU Render Graph, Mesa, No Legacy (render_graph_plan.md phases 1-5 and 8)

* **Render graph** (`slip/core/render_graph.py`): a RenderSpec compiles to nodes (`empty`, `raster`, `generator`, `filter`, `place`, `python`); groups are subgraphs and a Render Texture compiles its referenced output in place. `slip/core/gpu_engine.py` runs one executor per node kind; each node renders into its own pooled texture, returned to the pool when its last reader has run.
* **Float everywhere**: intermediates are RGBA32F premultiplied, every pass ends with `valid_premultiplied()`, and quantizing happens once, at readback or export (`texture_format.encode_output`). 16- and 32-bit outputs render on the GPU. The shaders lost their 8-bit rounding (`quant8`), and Exposure, Brightness Contrast and Black Point moved from 256-entry lookup tables to formula shaders. The full-stack golden changed by at most 6/255: the banding that 8-bit rounding between twelve layers left in the normal map is gone.
* **Generic uniforms**: a filter's uniforms bind from its Props (`u_<name>`, a color to a vec3 or vec4) plus `u_opacity`; values a shader derives (Vibrance's skin band, Color Grading's tint switches) are computed in GLSL. The 15 hand-written binders and the LUT texture cache are gone; an unbound uniform is still an error.
* **Every layer on the GPU**: Guides draw into a parent-sized raster, Horizon is a rotation placement, Groups are subgraphs, and Python custom layers are a node that reads the texture below, runs the script's `process(self, rgba)` (float32 straight RGBA, NumPy) and uploads the result.
* **The CPU renderer is deleted**: `slip/core/renderer.py` (`SlipRenderer`), every layer's `apply` / `apply_float` / `render` / `draw_in_frame`, the NumPy copies of the generators (noise, shapes, polygon, rect), CPU blending (`blend.py` keeps only the ordered mode names), the preview thread, the per-frame CPU fallback and the "Use GPU" setting. The checkerboard brush moved to the canvas.
* **Mesa when there is no GPU** (`slip/gl_backend.py`): at startup a child process probes for hardware OpenGL 3.3 (about 2 s the first time, cached in QSettings and run again only when the display drivers change); without it, the `opengl32sw.dll` Mesa llvmpipe that ships with Qt is loaded for ModernGL. Preferences > Renderer > Force software rendering (or `SLIP_SOFTWARE_GL=1`) forces it. The status bar names the renderer. If no context can start at all, SLIP says so in a dialog and exits.
* **Legacy removed** (phase 8): old YAML schema and key spellings, ZIP `.slip` conversion, compatibility aliases, the QSettings preference migration, silent export defaults.
* **Tests**: `tests/test_gpu_render.py` (NumPy references for exposure, saturation and Porter-Duff; goldens for every layer type, blend mode, wrap and generator; startup without OpenGL), `tests/test_render_graph.py` (compiler structure), goldens under `tests/golden/<test file>/` (rewrite with `SLIP_UPDATE_GOLDENS=1`, then review the diff). Behavior tests for noise, shapes, polygons, vibrance, skin tone and custom layers now read rendered pixels. `make test-software` runs the suite on Mesa.

## 32. Node Cache and GPU Readback (render_graph_plan.md phase 6)

* **Node cache** (`slip/core/gpu_engine.py`): a node's key is its kind, size and the exact values its executor binds or reads (generator transform uniforms and Props, filter Props and opacity, a placement, an upload key, a Python layer's class and Props), plus its inputs' keys. A frame runs only the nodes whose key is not cached, walking down from the root and stopping at cached results, so editing the top layer re-runs only its node, and going back to earlier values re-runs nothing. Because keys come from what is bound, no revision counters are needed and a stale hit cannot happen.
* **Budget**: results stay cached least recently used first out, within `NODE_CACHE_BUDGET_BYTES` (1 GiB) for the canvas render thread. Exports, layer actions, the comparison view and the variables preview use a budget of 0: a texture goes back to the pool as soon as its last reader has run, as before. A result still to be read in the current frame is never evicted.
* **GPU readback for display**: the display image is quantized on the GPU (a pass writing 8-bit BGRA top row first into an RGBA8 target) and read straight into the QImage. Converting the 33 MB float readback in NumPy took about 64 ms of every 1080p frame.
* **Timing** (10 layers at 1920x1080: Exposure, Saturation, Vibrance, Tint, Vignette, Color Grading, Normal Map, Noise, Rect over a photo; median of 7 frames):

  | Renderer | Before (no cache, NumPy readback) | Unchanged frame | Top layer edited | Layer under 8 others edited |
  | :--- | ---: | ---: | ---: | ---: |
  | RTX 3050 Laptop | 85 ms | 12 ms | 17 ms | 19 ms |
  | Mesa llvmpipe | 660 ms | 15 ms | 28 ms | 100 ms |

* **Tests**: `tests/test_node_cache.py` (a top edit runs one node and matches an uncached render, an unchanged frame runs nothing, an edit below re-runs what is above, earlier values hit the cache, the budget bounds what stays).

## 33. GLSL Custom Layers and Templates (render_graph_plan.md phase 7)

* **GLSL custom layers** (`slip/layers/custom_layer.py`, `ShaderLayer`): a `script:` may name a `.frag` file. One file holds everything: `// @layer <Type>` names it, `// @prop <name> <float|int|bool|color> <default> [min=] [max=] [step=] [label=] "description"` lines declare its fields (bound to `u_<name>`, a color as vec3 or vec4), and `vec4 process(vec4 color, vec2 uv)` is the adjustment, like a built-in filter. It renders as a filter node through the generic uniform binding; the program and node-cache keys include the file's SHA-256, so an edited shader renders anew after Reload. A shader cannot read files or run programs, so it needs no trust.
* **Errors are a visible state**: the shader is compiled when its class is built (`GpuRenderer.filter_shader_problem`). A compile error (with its line in the user's file: the source starts with `#line 1`, read from NVIDIA's and Mesa's log formats), a uniform no `@prop` binds, or a bad annotation makes a placeholder that names the problem in the inspector and passes the image through.
* **Templates** (`slip/templates/custom_layer.py`, `custom_layer.frag`): small, commented, working layers (a warmth push) explaining the array or color they get, Props, opacity and Reload. `new_script_from_template` copies one into `layers/custom_<n>` (n free for both kinds) named "Custom <n>", and trusts the Python copy since SLIP wrote it. Bundled by `slip.spec`.
* **Quick-add palette**: typing "custom" lists Custom (Python) first (Enter picks it) and Custom (GLSL). Choosing one writes the script (a saved project is needed), adds the layer and opens the file in VS Code. Palette rows are now entries (a layer class or an action) rather than only classes.
* **Tests**: `tests/test_custom_layers.py` (a shader layer renders without trust, an edited shader renders the new code, compile errors with the right line, unbound uniforms and bad annotations as placeholders that pass the image through, numbered templates that run, no template without a saved project, "custom" + Enter in the palette).

## 34. SDF Group Layer

* **SDF Group** (`slip/layers/sdf_group_layer.py`, YAML `sdf_group`, Layer > SDF Group Layer): a group whose Rect, Shape and Polygon children merge into one shape. Their signed distances are smooth-unioned over `smoothness` pixels (0: a sharp union) and the result is filled with the group's own `color`, `border_width`, `border_color` and `feather`, like a single shape. Only the children's geometry counts; other children are not drawn, and the inspector says how many.
* **Render graph**: two node kinds. A `shape_field` node runs a shape's own `shape_distance` in the group's pixels and writes the distance to red, smooth-unioned with the field of the shapes below it (one node per visible shape, so the node cache re-runs only from an edited shape up). A `shape_fill` node colors the merged field with `filled_shape.glsl`, the same code that fills a single shape. The group's transform places the result.
* `pixels_per_unit` moved from ProceduralLayer to TransformLayer (shapes and the SDF group both antialias with it); GroupLayer writes its YAML type from LAYER_TYPE, so subclasses write their own.
* **Tests**: `tests/test_sdf_group_layer.py` (a sharp union matches the shapes drawn alone, smoothness bridges a gap, the group's style replaces the children's colors, non-shapes and hidden shapes are left out, YAML round trip, goldens with a border and with a rotated, scaled, feathered group).

## 35. Must Haves: Duplicate, Names, Fields, Presets and Canvas Tools

* **Ctrl+D** (Edit menu and the layer list's menu) duplicates the selected layers, each copy right after its original (`LayerTree.duplicate_selection`). **Copy names count up**: "Arm 1" copies as "Arm 2" (`get_unique_layer_name`).
* **Number fields** drop trailing decimals ("12 px", "12.5 px") and keep full precision (`trimmed_number`). Every width/height pair has the aspect link (Shape and Text sizes included).
* **New variables from fields**: typing an unknown `$name` creates the variable with the field's type and value and binds it in one undo step (`LayerTree.bind_new_variable`).
* **Layer presets**: a class's `PRESETS` (`Preset` in `properties.py`, `from_preset`) appear in the quick-add palette: Circle, Star, Triangle, Pentagon, Hexagon, Octagon (Shape) and Square, Rounded Rect, Pill (Rect).
* **Canvas tools** (`slip/ui/transform_tools.py`), always on the toolbar before the selected layer's own tools: Select (W: click, Shift adds, Ctrl toggles, drag a box, click empty to clear; one layer shows the gizmo, several show outlines and drag together), Move (G), Rotate (R), Scale (S) and Move Pivot, each dragging anywhere to change the whole selection around the middle of its pivots. G / R / S also follow the mouse until a click or Enter (Esc or right-click cancels). `SelectionTransform` does the math in document pixels and maps it back into each layer's parent. Gizmo and tools share `TransformLayer.resize_box`. Layer visibility moved from V to H.
* **Tests**: `test_duplicate_layers.py`, `test_layer_names.py`, `test_new_variable_binding.py`, `test_layer_presets.py`, `test_canvas_tools.py`.

## 36. Export Compression Settings

* **Why**: PNG exports were stored uncompressed (Qt reads `quality` as the PNG compression level, and 95 meant none): a flat 1280x640 card was 3.3 MB instead of 70 KB.
* **Settings** (`slip/core/export_settings.py`): GIMP's export options that Qt can write, each a `Prop` with a default: PNG compression level (9), JPEG and WebP quality (90, high but lossy), JPEG progressive and optimize (on), WebP lossless (off), TIFF compression (LZW, for 32-bit float outputs). An Output Texture keeps the ones the user edited in `export_overrides`, written as `export:` even at their default; `write_image` applies them. Not offered: JPEG subsampling, smoothing and DCT method, WebP alpha quality (no Qt option).
* **Inspector**: under Export Path, only the rows of the format the export path writes (PNG when there is none; TIFF for 32-bit float; WebP hides Quality while Lossless is on), each with a reset arrow while edited; a scrub is one undo step.
* **Tests**: `tests/test_export_settings.py`.

## 37. Procedural Layer Follow-ups

* **Shape modes**: Hypocycloid (`sides` cusps, distance to a 24-segment polyline of one half arc), Ring (`inner_radius` hole, `arc` sweep centered on the top), Squircle (`corner_exponent`, gradient-normalized superellipse filling the frame) and Cross (`arm_width`), with presets Astroid, Ring, Squircle and Cross.
* **Noise options**: Minkowski distance for Voronoi (`minkowski_exponent`), `normalize` (stretches each octave of Perlin and Simplex from its measured range to 0..1; Value and Voronoi already fill it), and `seamless` Simplex (cross-fades the noise with copies shifted one period back, which softens contrast toward the middle of each tile).
* **Inspector**: the Wrap row hides for infinite noise (`TransformLayer.has_frame()`); Polygon shows an X / Y row per vertex that stays in sync with canvas edits (`ProceduralLayer.list_property_editor`).
* **Tests**: shape, noise and polygon test files; layer reference regenerated.

## 38. Tool Ownership, Snapping, Edit Points

* **Tools by class**: Select stays the canvas's; Move, Rotate, Scale and Move Pivot are `TransformLayer.CANVAS_TOOLS`, so an adjustment layer shows Select alone. `canvas_tool_groups()` returns one group per declaring class and the toolbar draws a divider between groups. A tool declares `STARTS_ACTIVE` (the brush) instead of "the class's first tool"; tools get `activate()` / `deactivate()` hooks.
* **Snapping in the tools**: `TransformDrag` snaps the selection box when moving, rotation to the cardinal angles and 15 degree steps, and the box edges when scaling, with the gizmo's guides (Ctrl off for move and scale, Alt off for rotate). `SnappingEngine` takes a list of `moving_layers` to ignore.
* **Edit Points** (`slip/layers/polygon_tool.py`): the polygon layer's tool (drag a vertex, click an edge to add one, Ctrl+click to remove, snapping with Alt to bypass, one undo step per edit, overlay while active). The gizmo's vertex code and `VERTEX_PROPERTY` are gone.
* **Typed shapes**: `BaseLayer.parse_preset` lets a class make a preset from the palette text; Shape reads "12 gon", "7-sided", "6 point star", and has presets for the polygon names up to Dodecagon.
* **Draw layer size**: the editable Size row moved from `ProceduralLayer` to `TransformLayer.frame_size_row` and any layer with a `size` field uses it; resizing the frame leaves the pixels alone.
* **Tests**: `test_canvas_tools.py` (snapping), `test_polygon_layer.py` (the tool), `test_layer_presets.py`, `test_draw_layer.py`.

## 39. Crop and Upscale Resize the Stack

* **In place**: as exported, the first visible Crop or Horizon cuts everything below it to its window and an Upscale resamples everything below it to the scaled size; layers above see the new size as their canvas (`compile_stack(resizing=True)`, `Placement.nearest` for the Nearest filter). 2k image, crop to 1k, upscale 2x now exports 2k; an upscale below the crop is cut by it. The viewport still renders at the document size.
* **One size rule**: `exported_size` in `render_graph.py` walks the stack the same way, and `OutputTexture.get_effective_dimensions` uses it, so the inspector and the export agree.
* **Tests**: `test_output_export.py`.
