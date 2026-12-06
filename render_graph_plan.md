# Plan: One GPU Render Graph (with Mesa for machines without a GPU)

Status: built. Phases 1-8 are done; history.md sections 31-33 record what was built and where it differs from this plan (no `shader_uniforms()` was needed: derived values live in the shaders).

## 1. Goals

1. **Modular.** Python code runs inside the pipeline as ordinary Python: a function that takes NumPy arrays and returns NumPy arrays, with nothing SLIP-specific to learn beyond declaring its properties.
2. **Optimal.** Built-in operations are fast: shaders on the GPU, never a slower duplicate.
3. **Ready for a node graph.** The render engine is a graph of nodes from day one; the layer stack is just the simplest graph (a chain). The future graph editor becomes a second view of a structure that already exists.
4. **No fallbacks.** One implementation per operation and one render path. Errors are shown, not swallowed or silently routed elsewhere.
5. **Runs everywhere.** Machines without OpenGL 3.3 hardware run the same GPU code on the CPU through Mesa's software OpenGL.

## 2. Where we are today

**Two renderers.**
- `SlipRenderer` (`slip/core/renderer.py`, 330 lines): QPainter plus NumPy. It has an 8-bit path and a float "stage" for 16/32-bit outputs.
- `GpuRenderer` (`slip/core/gpu_engine.py`, 786 lines): ModernGL. It composites the stack by ping-ponging between two RGBA8 textures, so it is 8-bit only.

**Up to three implementations per built-in adjustment.**
- `apply()`: 8-bit NumPy, mostly 256-entry lookup tables.
- `apply_float()`: float NumPy for 16/32-bit outputs.
- A GLSL shader.

The GPU side has 14 hand-written uniform binders (`_UNIFORM_BINDERS`). Procedural layers already use one generic binder that reads `PROPERTIES` and binds `u_<name>`. Procedural layers also keep a NumPy copy of each generator as a CPU path.

**GPU gaps and fallbacks.**
- Group, Guides, Horizon (when rotated) and Python custom layers have no GPU path. A frame containing any of them silently renders on the CPU (`UnsupportedLayerError`).
- Any other GPU error disables the GPU for the rest of the session.

**CPU-only callers.**
- Export (`ProjectIO.render_final`).
- Layer actions (`layer_actions.image_below`, used by Crop recommend and Horizon detect).
- Render Texture's nested render on the CPU path.
- The tests, which use the CPU renderer as their reference.

**Measured on this machine** (1080p, noise plus exposure):

| Renderer | Time per frame |
| :--- | ---: |
| RTX 3050 (hardware OpenGL) | about 20 ms |
| Mesa llvmpipe (software OpenGL, the copy PySide6 ships as `opengl32sw.dll`) | about 0.8 s |
| `SlipRenderer` (CPU) | about 8.4 s |

All 100 GPU parity tests (`tests/test_gpu_parity.py` plus the GPU cases in `tests/test_layout.py`) pass unchanged on llvmpipe.

## 3. Target architecture

### 3.1 The graph

A frame is a directed acyclic graph of nodes. Each node turns zero or more input textures into exactly one output texture.

```
Node
  key        hash of (kind, parameters, input keys) - also the cache key
  kind       which executor runs it (3.2)
  inputs     tuple of upstream nodes
  params     a frozen snapshot of the layer's values (today's LayerSnapshot)
  size       output width x height
```

A compiler turns the current document into a graph:

- **A layer stack becomes a chain.** For each layer bottom to top:
  - An **adjustment** becomes a filter node whose input is "everything below".
  - A **content layer** (image, rect, text, draw, noise, ...) becomes a content node (its pixels in layer space) feeding a **place-and-blend** node. That node's two inputs are the content and everything below, and it applies the transform, opacity and blend mode.
  - Separating content from blending is what the graph editor needs. A content node can later feed several places, a mask, or another node.
- **A group** is a subgraph compiled into its own texture, then placed and blended like any content layer.
- **A Render Texture layer** references the root node of another output's graph. That graph is compiled once and shared, so two references are rendered once. A reference cycle is a compile error that names the layers.
- **Crop and Horizon** become the output node's crop window. Horizon's rotation is a transform node on everything below.
- **An output** ends in an output node. It converts to the output's format (8/16/32-bit, RGBA or grayscale) on the GPU and reads the result back.

### 3.2 Node kinds (executors)

| Kind | Inputs | What runs | Today's equivalent |
| :--- | :--- | :--- | :--- |
| Filter | 1 (or more) | full-frame fragment shader reading `u_source` | `_render_adjustment` |
| Generator | 0 | fragment shader `generate(local, frame_size)` in layer space | `_render_generator` |
| Raster | 0 | uploads a `frame_image()` (image, text, draw, guides) | `_texture_for_image` |
| Place and blend | 2 | transform with `local_to_parent`, opacity, blend mode | `_draw_quad` |
| Transform | 1 | rotate or resample a texture (Horizon, Upscale) | Horizon CPU `render()` |
| Python | 1 or more | download, run user NumPy code, upload | custom layer `apply()` |
| Output | 1 | crop, format conversion, readback | `_readback` plus CPU finalize |

### 3.3 Uniform binding

- Every shader node binds its uniforms from the layer's `PROPERTIES` (`u_<name>`), the way procedural layers already do.
- A layer that needs derived values (a lookup table, a color converted to linear) provides a `shader_uniforms()` method returning extra name/value pairs.
- The 14 hand-written binders are deleted. A shader uniform that nothing binds is an error (today's `_check_uniforms_bound`, applied everywhere).

### 3.4 Texture format

- Intermediate textures are float RGBA. Quantization happens once, in the output node.
- This makes 16- and 32-bit outputs work on the GPU, and removes `apply_float()` and the CPU float stage.
- Choice for review: RGBA32F everywhere, or RGBA16F. Half floats cannot represent every 16-bit integer level, so RGBA32F is the safe default.

### 3.5 Caching (what makes interactive editing fast)

- Each node's output texture is cached by its key, in a least-recently-used pool with a memory budget.
- Changing a parameter changes that node's key and the keys of the nodes after it. Everything upstream is reused, so dragging a slider on the top layer re-runs one or two passes instead of the whole stack.
- Image sources are keyed by a revision counter on the layer (bumped on edit) instead of hashing the image bytes every frame. This is already in the todo for draw layers.

### 3.6 Python nodes (goal 1)

- A Python custom layer becomes a Python node. Its user-facing API:

  ```python
  class WarmGlow(CustomLayer):
      LAYER_TYPE = "Warm Glow"
      PROPERTIES = (Prop("amount", "float", 0.5, "How strong the glow is.", min=0.0, max=1.0),)

      def process(self, rgba):        # float32 array, shape (height, width, 4), straight alpha
          rgba[..., 0] += self.amount * 0.1
          return rgba
  ```

- The array is float32 with straight alpha, at the output's full precision. It replaces today's QImage `apply()` with `bgra_view`, so scripts work the same at any bit depth.
- **Transfers:** the scheduler downloads once before a run of consecutive Python nodes and uploads once after it.
  - On Mesa the transfer is nearly free, because the "GPU" is system memory.
  - On a hardware GPU each direction costs a few milliseconds at 1080p.
  - Node caching hides this when the Python node is not the one being edited.
- The trust model is unchanged: SHA-256 per file, Trust and Run, placeholder until trusted.

### 3.7 GLSL custom layers (the fast path for users)

- A `.frag` file in `layers/` (project) or the library. It is a filter node with a user shader.
- Properties are declared in the shader with one-line annotations, so there is a single file:

  ```glsl
  // @prop amount float 0.5 min=0 max=1 "How strong the glow is."
  uniform float u_amount;
  vec4 process(vec4 color, vec2 uv) { ... }
  ```

- Compile errors are shown in the inspector with the line number. The layer passes its input through until the error is fixed. That is a visible state, not a fallback.
- Choice for review: a shader can't read files or run programs, so GLSL layers could skip the trust prompt. A broken shader can still hang a hardware GPU until Windows resets the driver.

### 3.8 Choosing hardware OpenGL or Mesa (goal 5)

- Windows binds `opengl32.dll` once per process, so the choice must be made before anything loads OpenGL.
- **At startup**, SLIP runs a short check in a child process (`slip.exe --probe-gl`, or `python -m slip.gl_probe` from source). The check creates an OpenGL 3.3 context and prints the renderer name.
  - The result is remembered (QSettings, keyed by the display driver version), so later launches skip the check.
  - If there is no hardware OpenGL 3.3, SLIP copies PySide6's `opengl32sw.dll` once to `<user cache>/SLIP/mesa/opengl32.dll` and loads it before ModernGL starts.
- The status bar always names the renderer, for example "Renderer: NVIDIA GeForce RTX 3050" or "Renderer: Mesa llvmpipe (software)".
- An editor preference "Force software rendering" exists for testing and for broken drivers.
- **Tests:** the suite runs on the default renderer. A second command runs the GPU tests forced onto Mesa, so the software path is always checked.
- **Packaging:** confirm PyInstaller's Qt hook bundles `opengl32sw.dll` (its Qt hook utilities mention it), and add it to `slip.spec` if not.

### 3.9 Errors (goal 4)

- No per-frame fallback and no "disable the GPU for the session".
- A failed frame keeps the last good frame on screen and shows the error (status bar and Console), naming the layer when the error comes from one.
- If OpenGL cannot start at all, even with Mesa, SLIP shows a startup error explaining why. There is no CPU renderer to fall back to.

### 3.10 Preparing for the node graph (goal 3)

- The graph from 3.1 is the data model the editor will show. The editor itself (section 12 of `todo.md`) is not part of this plan.
- Node keys, node kinds and explicit input lists are the pieces the editor needs. Nothing in this plan assumes a strict stack beyond the compiler from 3.1.
- Saving a graph to YAML is designed with the editor, later. Until then YAML stays a layer list and the compiler builds the chain.

## 4. What gets deleted

| What | Where | About |
| :--- | :--- | ---: |
| CPU renderer (keep only the checkerboard background brush, moved to the canvas) | `slip/core/renderer.py` | 300 lines |
| `apply()` / `apply_float()` on built-in adjustments | 16 layer modules | 800 lines (estimate) |
| NumPy copies of the generators | `procedural_layer.py`, shape, noise, polygon, rect | 400 lines (estimate) |
| Hand-written uniform binders | `gpu_engine.py` | 160 lines |
| Per-frame fallback, `UnsupportedLayerError`, the "use GPU" setting and its menu action | `render_thread.py`, `preview_thread.py`, `preferences.py`, `main_window.py` | 80 lines |
| CPU-vs-GPU parity tests | `tests/test_gpu_parity.py` and per-layer tests | replaced (section 6) |

Layer actions (Crop recommend, Horizon detect) keep their NumPy analysis code. Analysis is not rendering: they read the GPU's output as an array.

## 5. Phases

Each phase leaves the app working and the suite green.

### Phase 1: graph engine with today's behavior
- Add the graph data model and the compiler (stack to chain, groups to subgraphs, Render Texture to shared nodes).
- Rebuild `GpuRenderer` around executors and a texture pool. Each node gets its own texture; no ping-pong pair.
- Keep RGBA8 textures in this phase, so every existing parity test stays a valid check.
- **Done when:** all current GPU tests pass through the new engine, and the old `_composite_spec` loop is gone.

### Phase 2: every layer on the GPU
- Port the four gaps:
  - Group: subgraph.
  - Guides: raster node (QPainter draws the lines into a layer-sized image).
  - Horizon rotation: transform node.
  - Python custom layers: Python node, using the 3.6 API.
- Delete `UnsupportedLayerError` and the per-frame fallback. GPU errors follow 3.9.
- **Done when:** every built-in layer type and a trusted custom layer render on the GPU in a test that fails on any fallback.

### Phase 3: float textures, export and actions on the GPU
- Switch intermediates to float (3.4). The output node does format conversion, grayscale and crop.
- Route export and `layer_actions.image_below` through the GPU engine.
- **Done when:** export tests for 8, 16 and 32-bit, grayscale and cropped outputs pass through the GPU.

### Phase 4: Mesa selection and packaging
- Add the startup probe, Mesa loading, the status bar renderer name and the "Force software rendering" preference (3.8).
- Bundle the DLL with the exe and update the README (OpenGL is no longer a requirement).
- **Done when:** the full suite passes forced onto Mesa, and the built exe starts on Mesa with the preference forced.

### Phase 5: delete the CPU renderer and the duplicates
- Remove everything in section 4.
- Move tests to the strategy in section 6.
- **Done when:** `SlipRenderer`, `apply_float` and the hand-written binders no longer exist, and the suite is green.

### Phase 6: node caching
- Add the 3.5 cache and layer revision counters.
- **Done when:** a test shows that changing the top layer's parameter re-runs only that layer's nodes, and a timing check on a 10-layer 1080p stack is recorded in `history.md`.

### Phase 7: custom layer templates and the palette
- Add the Python template (3.6 API) and the GLSL template (3.7). They live in `slip/templates/` and are copied into `layers/` when used.
- In the quick-add palette (Ctrl+Shift+A), typing "custom" shows two entries: "Custom (Python)", which Enter picks by default, and "Custom (GLSL)". Choosing one:
  1. creates `layers/custom_<n>.py` or `.frag` from the template (needs a saved project),
  2. adds the layer to the stack,
  3. opens the file in VS Code.

### Phase 8: remove legacy support and prune tests
Independent of phases 1 to 7. It can be done first or in parallel.
- Remove:
  - the old `document:` / `layers:` / `outputs:` YAML schema (`layer_yaml.py`),
  - old key spellings (`is_expanded`, `file_path`, bare `x` / `y`, `scale_x` / `scale_y` keys),
  - ZIP `.slip` conversion (`project_folder.convert_bundle`),
  - `OutputTexture`'s "legacy assignment",
  - compatibility aliases (`status_bar.py`, `slider.py`),
  - silent defaults such as "512x512 if uninitialized" in export.
- Delete the tests that only cover removed behavior.

## 6. Testing strategy after the CPU renderer is gone

- **Small NumPy references in the tests**, for operations whose math matters:
  - exposure, saturation, the blend modes, alpha compositing,
  - transforms with pivot and anchors,
  - format conversion.
  They are short and live only in `tests/`, not in the app.
- **Golden images** for everything else: small PNG or EXR results in `tests/golden/`, compared with a per-test tolerance. They are regenerated with an explicit command after an intended change, and the diff is reviewed.
- **Structure tests** for the graph: compiler output for stacks, groups, references and cycles; cache hits and misses.
- **Both renderers in CI:** the GPU tests run on the default renderer and forced onto Mesa (3.8).

## 7. Risks

- **Mesa age:** PySide6's `opengl32sw.dll` is Mesa 11.2 (2016). It passed everything so far, but float textures (phase 3) are new ground. Mitigation: test phase 3 on Mesa first. A newer Mesa build can be shipped instead if needed (3.8 is the only place that changes).
- **Pixel changes:** float intermediates move some 8-bit results by one level compared with today. Expected; goldens are regenerated once and reviewed.
- **Readback cost:** thumbnails and Python nodes read from the GPU. On hardware this is a few milliseconds per 1080p transfer. Caching (phase 6) keeps it off the interactive path.
- **Memory:** RGBA32F at 1080p is 33 MB per texture. The cache needs a budget, about 1 GB by default, as an editor preference.
- **Software speed:** Mesa is about 40 times slower than this machine's GPU (but 10 times faster than today's CPU renderer). Large documents on software rendering will feel slow; caching matters most there.
- **Threads:** each render thread (canvas, previews) has its own GL context, as today. Shared textures between them are not part of this plan.

## 8. Decisions for review

1. Float format: RGBA32F everywhere (recommended), or RGBA16F to save memory.
2. Python custom layer API: `process(rgba)` with float32 straight alpha (recommended), or keep the QImage `apply()`.
3. GLSL custom layers without a trust prompt (recommended), or the same Trust and Run as Python.
4. Delete the CPU renderer entirely in phase 5 (recommended), or keep it as a test-only reference.
5. Order: phase 8 (legacy cleanup) first, because it is small and independent (recommended), or after phase 7.
6. Cache memory budget default: 1 GB.
