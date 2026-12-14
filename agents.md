# Agent Guidelines for SLIP (Scriptable Layered Image Processor)

These guidelines capture established project principles, design requirements, and engineering standards. Follow these rules when contributing to this repository.

Don't build the application unless directly told to.

# Tenants:
**YAGNI** dont write it until you need it
**DRY** extract paterns after second duplication not before
**Fail Fast** Explicit Errors bea silent failures
**Simple First** Write the obvious solution, optimize only if needed
**Delete Agressively** Less code = fewer bugs
**Semantic Naming** Always give variables, parameters, functions with self documenting names that optimize comprehension over brevity

---

## 1. UI/UX & Design Principles

### **Zero-Emoji Policy**
- **NEVER USE EMOJIS** anywhere in the user interface, buttons, labels, or logs.
- Use crisp vector SVG icons rendered via `slip/ui/icons.py` using Qt's `QSvgRenderer`.

### **Layer Hierarchy & Outliner (Blender-Inspired)**
- **Thin, Compact Rows**: Layer items must remain thin (24px row height).
- **Row Layout**:
  - **Left**: Vector layer type icon (`layer_image` for raster, `layer_exposure` for adjustment).
  - **Middle**: Layer name (editable/selectable).
  - **Right**: Interactive visibility eye icon (`eye_open` / `eye_closed`). Clicking directly toggles layer visibility.
- **Drag-and-Drop Reordering**: Layer stack must support smooth internal move reordering, directly synchronizing the canvas compositing order.

### **Inspector & Properties (Godot-Inspired)**
- **Vector2 Controls**: X (red) and Y (green) axes with a toggleable aspect-ratio link button (linked chain vs broken chain). Scale fields should be locked by default.
- **Contextual Reset Buttons**: Show revert/reset icons (`↺`) next to a property ONLY while it is overridden: the user edited it (typing its default value counts) or its value differs from the default. Only the reset arrow ends an override.
- **Numeric Fields & Scrubbing (Blender-Style)**:
  - Keep numbers directly editable.
  - Do NOT display bulky up/down stepper arrows.
  - Support horizontal mouse-locked click-and-drag scrubbing.

### **Where to check for field styling (before adding a control)**
- Reuse `slip/ui/field_editors/`: `Vector2Edit` for ANY paired W/H or X/Y (red X, green Y, aspect link; every W/H pair has `has_link=True`), `Slider` for normalized floats, `DraggableDoubleSpinBox` for single numbers. Never hand-roll two spinboxes for dimensions.
- Wrap rows with `inspector_row()` / `make_reset_btn()` from `slip/ui/inspector_widgets.py`. Every editable field needs a defined default and a reset arrow shown ONLY while it is overridden (generated defaults count, e.g. Crop's document-frame size).
- Overrides: any user edit of a field (typing and committing, a finished scrub or drag, picking a choice even the current one, a checkbox click, a color pick) marks it; the editors report it with `userEdited`, and rows wire it with `FieldOverride(owner, key)` + `track_override()` / `reset_field()`. A layer keeps edited YAML keys in `overridden_fields` and writes them even at their default; preferences and text styles store an edited value the same way. Programmatic value changes never mark a field.
- The mouse wheel never changes a field's value: `slip/ui/wheel_guard.py` (installed on the app) keeps wheel events from spin boxes, combo boxes, sliders and widgets with the `slip_value_editor` property and marks them ignored, so Qt propagates them to the panel's scroll area. Never override `wheelEvent` per widget.
- Every field accepts a `$variable` reference: wrap a custom editor with `make_bindable(editor, (layer, path))` (or `make_vector_bindable` for a `Vector2Edit`); generated rows already do. Enum dropdowns are `ChoiceBox` (shows each choice's Int index). A pair field needs its key in the class's `PAIR_FIELDS`.
- Before writing a new field, copy the pattern from an existing layer inspector (`crop_layer.py`, `guides_layer.py`) or `inspector.py`.

### **Layer properties are declared once**
- Every serialized layer attribute is a `Prop` in the class's `PROPERTIES` (`slip/layers/properties.py`), with a description, default and range. Keys a class parses itself (e.g. `position`) go in `YAML_FIELDS`.
- A layer whose defaults come from elsewhere (a text layer's style) overrides `field_default(name)`; the generated rows' reset arrows return to it.
- Layers whose inspector is plain numbers/colors/bools/choices need no `create_inspector_widget`: `BaseLayer` generates it from `PROPERTIES`. Override only for custom layouts.
- Operations that compute values from the image (e.g. Horizon `detect`, Crop `recommend`) are an `Action` in the class's `ACTIONS`, with a method of the same name taking the image below and returning a one-line summary. That one declaration is the inspector button, the docs entry, and a step the chat assistant requests instead of guessing.
- After changing any `Prop`, regenerate the reference: `python -m slip.layers.reference` (a test fails while `docs/layers/` is stale).

### **Dockable Window Management**
- Use clean, snappy dock options (`AllowNestedDocks | AllowTabbedDocks`).
- Avoid sluggish animations (`AnimatedDocks`) and multi-window grouping locks (`GroupedDragging`).
- Ensure tabbed docks do not show redundant stacked title bars.

---

## 2. Architecture & Layer System

### **Modular Layer Hierarchy**
- **`BaseLayer`**: Pure base class for all layers. Contains ONLY universal layer properties (`name`, `visible`, `opacity`, `blend_mode`, `is_valid`, `create_layer()`, `from_file()`). Contains **NO spatial transform properties**.
- **`TransformLayer(BaseLayer)`**: Abstract base class for layers with dimensions and 2D transforms (`width`, `height`, `x`, `y`, `scale_x`, `scale_y`, `rotation`).
- **Handles resize, not scale**: the gizmo calls `resize_frame(width, height)`. A layer whose frame is not its own `width`/`height` (groups, output textures) sets `FRAME_RESIZABLE = False` and is scaled instead. Images drawn 1:1 go through `placed_image_rect` so they land on whole pixels.
- **Adjustment Layers (e.g. `ExposureLayer`)**: Inherit directly from `BaseLayer` (no spatial transform). Their pixel math is GLSL only: `SHADER_FILE` in `slip/layers/shaders/` defines `vec4 process(vec4 color, vec2 uv)` on premultiplied float RGBA. Every `u_<prop>` uniform is bound from the Prop of that name (plus `u_opacity`); compute derived values in the shader. No NumPy copy of the math.

### **One GPU Render Graph**
- Everything renders through `slip/core/render_graph.py` (compile a RenderSpec to nodes) and `slip/core/gpu_engine.py` (one executor per node kind). There is no CPU renderer and no fallback: Mesa (`slip/gl_backend.py`) stands in when there is no hardware OpenGL 3.3.
- Intermediate textures are RGBA32F, premultiplied; quantize only at output. Never round to 8 bits in a shader.
- Procedural layers give `GENERATOR_SHADER`; images give `frame_image()`; Python custom layers give `process(self, rgba)` (a Python node); GLSL custom layers (`.frag` with `// @layer` and `// @prop` lines) are filter nodes. Templates for both are in `slip/templates/`.

### **Decoupled Discovery & CLI**
- Do NOT hardcode concrete layer classes in `SlipMainWindow`.
- Layers declare their registration metadata (`LAYER_TYPE`, `CLI_FLAG`, `MENU_PARENT`, `MENU_LABEL`, `FILE_EXTENSIONS`).
- `discover_layer_types()` dynamically scans and populates menu items and CLI flags.

### **Canvas Tools: owned by the class that declares them**
- Select (W) belongs to the canvas (`slip/ui/transform_tools.py`): always on the toolbar. Move (G), Rotate (R), Scale (S) and Move Pivot are `TransformLayer.CANVAS_TOOLS`, offered only while a transform layer is selected (an adjustment layer shows Select alone); they work on the whole selection.
- A layer class adds its own tools in `CANVAS_TOOLS` (`CanvasTool` subclasses from `slip/ui/canvas_tools.py`), merged along its bases; each lives in its layer's module (paint tools in `slip/layers/draw/`, Edit Points in `slip/layers/polygon_tool.py`). The toolbar groups tools by the class that declares them, with a divider between groups.
- Move, Rotate and Scale snap like the gizmo (`TransformDrag`); tools that drag points snap through `canvas.snapping_engine` and show `canvas.snap_indicator` guides.
- The tool options bar and the controller only talk to `CanvasTool`; never name a concrete tool or layer there.

### Keep It Lean (KISS & Anti-Bloat)
- **No Double Solving**: Do not implement multiple overlapping solutions for the same issue.
- **Use Native/Built-In Solutions**: Prefer built-in Qt / NumPy / Python capabilities over heavy custom reinventions.
- **High Performance**: Pixel work runs on the GPU; NumPy is for analysis (actions such as Crop recommend) and Python custom layers.
- **Zero Dead Code**: Regularly review code to eliminate orphaned classes, redundant signal chains, and duplicate wrapper logic.

### Attribution
- Always credit third-party libraries, icon sets (e.g. Lucide/Feather), and open-source inspirations in `credits.md`.
