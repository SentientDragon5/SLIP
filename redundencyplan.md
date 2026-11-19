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

### Batch 3 — Shaders wherever possible
- 3a: Port **UpscaleLayer** to a GPU textured-quad pass (removes CPU fallback on canvas)
- 3b: Route **variables-panel previews** through the GPU engine (no GUI-thread freeze)
- 3c: Support **nested Render Texture** specs inside the GPU path (recursive render)
- 3d (deferred): GPU float stage (RGBA16F/32F FBOs) for >8-bit declared outputs —
  needs its own parity harness; export stays CPU by design (byte-exact quantization
  is a correctness boundary)

### Batch 4 — UI cohesion
- Extract shared base for `OutputTextureCardWidget` / `TextureCardWidget` twins
- `inspector.py` inline thumbnails → shared `render_thumbnail()`
- Hard-coded hex strings → `theme.py` constants (highest-value sites)

### Batch 5 — `layer_tree.py` split
- `slip/core/layer_yaml.py`: dumper + `to_yaml`/`apply_yaml`/`_validate_yaml_dict`
- `slip/core/output_texture.py`: the `OutputTexture` model
- Re-export from `layer_tree.py` so existing imports keep working

### Batch 6 — renderer ↔ gpu_engine consolidation
- Shared layer-iteration helper (always-on-top split, reverse order, visibility/opacity
  skip) defined once in `renderer.py`, imported by `gpu_engine.py`

## Execution order
1 → 2 → 4 → 5 → 3a/3b/3c → 6, tests green after each batch.
