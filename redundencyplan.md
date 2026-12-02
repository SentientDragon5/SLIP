# SLIP Redundancy Fix Plan

**Status**: In progress (this document is the working record).
**Evidence base**: repo audit (file sizes, AST dead-code scan, duplication census) + GPU-vs-CPU benchmark (1024²/4 adj: CPU 198ms vs GPU 13ms = 15x; 2048²: 636ms vs 46ms = 14x).

## Findings driving the plan

1. **Triple-math problem**: every adjustment-layer formula is maintained in 3 places
   (u8 `apply()`, float `apply_float()`, GLSL shader). Rec.601 luma weights are
   re-derived 18x (12 NumPy sites + 6 shaders) despite `rec601_luma()` existing in
   `slip/core/texture_format.py` with exactly one caller.
2. **GPU under-use**: shader engine covers all 12 adjustment layers + blend pass and is
   bit-parity-tested, but is wired only into the interactive canvas. Variables-panel
   previews run `SlipRenderer.render()` synchronously on the GUI thread; Upscale/Group/
   Render Texture frames silently fall back to CPU.
3. **Dead code**: 8 unreferenced defs + stale pycache.
4. **UI cohesion**: twin card classes in `variables_panel.py` (~250 duplicated lines),
   `inspector.py` bypasses the shared `render_thumbnail()`, hard-coded hex bypasses
   `theme.py`.
5. **`layer_tree.py` = 1563 lines** with 4 unrelated jobs (state/CRUD, YAML
   serialize/apply/validate ~800 lines, OutputTexture model, reconciliation).
6. **renderer ↔ gpu_engine duplication**: layer-iteration order logic and buffer
   conversion each written twice.

## Batches

### Batch 1 — Dead code deletion (zero risk)
- `icons.py`: `render_svg_icon`, `get_layer_icon`
- `inspector_widgets.py`: `inspector_text_row`
- `import_layer.py`: `_on_image_loaded` (never connected)
- `texture_format.py`: `channel_count`, `srgb_to_linear_u8_table`, `linear_to_srgb_u8_table`
- `slider.py`: `get_value`, `setCornerMode`
- stale `__pycache__/png_layer.cpython-312.pyc`
- KEEP `console_panel.restore_streams` (audit false positive: used by tests)

### Batch 2 — Shared layer math
- New `slip/layers/image_math.py`: `bgra_view(img)`, `rec601_luma(rgb)`,
  `blend_opacity(x, target, op)`
- Replace duplicated call sites across the 12 adjustment layers
- `common.glsl`: one `rec601()` helper so shader copies read one constant

### Batch 2 status — DONE
- `slip/layers/image_math.py`: `bgra_view(img)`, `rec601_luma(rgb)`, `blend_opacity(x, target, opacity)` — one source of truth for the buffer view, the Rec.601 weights, and the opacity blend.
- Rec.601 weights now appear only in `image_math.py` (Python) and `common.glsl`'s `rec601()` (GLSL); the duplicate definitions in `texture_format.py` and the six shaders are gone.
- All 12 adjustment layers, `CropOverlayItem`, and the renderer's 8-bit conversions use the helpers; `blend_opacity()` short-circuits scalar 0/1 (no allocation in the common opaque case) and accepts per-pixel opacities (vignette falloff).
- Tests: `tests/test_image_math.py` (4); full suite green including the GPU parity harness (±1 LSB).

### Batch 3 — Shaders wherever possible
- 3a: Port **UpscaleLayer** to a GPU textured-quad pass (removes CPU fallback on canvas)
- 3b: Route **variables-panel previews** through the GPU engine (no GUI-thread freeze)
- 3c: Support **nested Render Texture** specs inside the GPU path (recursive render)
- 3d (deferred): GPU float stage (RGBA16F/32F FBOs) for >8-bit declared outputs —
  needs its own parity harness; export stays CPU by design (byte-exact quantization
  is a correctness boundary)

### Batch 3 status — DONE
- **3a** `UpscaleLayer` ported to `upscale.frag`: full-screen inverse-scale resample about the canvas centre (manual bilinear for Smooth, exact nearest for FastTransformation, epsilon for the bottom-edge texel boundary), with a `_bind_upscale` uniform binder and a GPU parity test (±2 LSB).
- **3b** Variables-panel previews now composite on a dedicated `PreviewThread` (GPU path enabled, CPU fallback per frame) instead of synchronously on the GUI thread; the panel requests previews only for outputs without a cached image and updates cards on `render_done`.
- **3c** Nested Render Texture specs render on the GPU in the same GL context via a size-keyed FBO pool (save/restore around the nested composite), then draw as a transformed quad; missing/cyclic targets stay transparent. Parity test added.
- Batch 6 (below) landed with this work: `iter_composite_layers()` in `renderer.py` is now the single ordering/visibility helper for both renderers.
- Full suite: 120 tests passing; offscreen app smoke boot clean.

### Batch 4 — UI cohesion
- Extract shared base for `OutputTextureCardWidget` / `TextureCardWidget` twins
- `inspector.py` inline thumbnails → shared `render_thumbnail()`
- Hard-coded hex strings → `theme.py` constants (highest-value sites)

### Batch 4 status — DONE
- New `VariableCardBase` in `variables_panel.py` owns frame setup, the 54px thumbnail, selection state, mouse press/drag, and the "Move to Group" menu; `OutputTextureCardWidget` and `TextureCardWidget` now supply only their specific rows and three hooks.
- `inspector.py` preview thumbnails route through the shared `render_thumbnail()` (output preview + imported image, including the QPixmap-to-QImage path).
- New theme tokens replace scattered hex literals: `COLOR_TEXT_INVERSE`, `COLOR_SELECTION_ALT`, `COLOR_ACCENT_HOVER`, `COLOR_THUMB_BG`, `COLOR_CHECKER_A/B`.
- Verified: full suite green (118 tests), offscreen app smoke boot, and both card variants constructed with selection/drag hooks exercised.

### Batch 5 — `layer_tree.py` split
- `slip/core/layer_yaml.py`: dumper + `to_yaml`/`apply_yaml`/`_validate_yaml_dict`
- `slip/core/output_texture.py`: the `OutputTexture` model
- Re-export from `layer_tree.py` so existing imports keep working

### Batch 5 status — DONE
- `slip/core/output_texture.py`: `OutputTexture` model + `GRAYSCALE_LAYER_TYPES` (134 lines), re-exported from `layer_tree.py`.
- `slip/core/layer_yaml.py`: `LayerYamlMixin` (all YAML serialize/apply/validate/reconcile methods, 899 lines) plus the indented YAML dumper, re-exported from `layer_tree.py` so every existing import keeps working.
- `layer_tree.py` reduced from 1755 to 747 lines; now only state/CRUD/output selection/variables. Full suite green (118 tests).

### Batch 6 — renderer ↔ gpu_engine consolidation
- Shared layer-iteration helper (always-on-top split, reverse order, visibility/opacity
  skip) defined once in `renderer.py`, imported by `gpu_engine.py`

### Batch 6 status — DONE
- `iter_composite_layers()` in `renderer.py` is the single source of truth for normal/always-on-top ordering and visibility/opacity gating; both `SlipRenderer._composite()` and `GpuRenderer._composite_spec()` consume it.

## Execution order
1 → 2 → 4 → 5 → 3a/3b/3c → 6, tests green after each batch.
