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
| **Vignette Layer** | Recomputed 2D meshgrids (`np.linspace`) and radial distance maps (`np.sqrt`) every frame. | Cached normalized radial distance grid in `_DIST_CACHE[(w, h)]`. | Distance math executed once per resolution change; subsequent renders are instant. | 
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

