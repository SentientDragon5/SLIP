# GPU Shader Rendering — Implementation Plan

Goal: replace NumPy/QPainter raster layer processing with GLSL shaders while keeping the preview
correct and refresh-guaranteed. Principle throughout: **the existing CPU renderer stays as the
correctness oracle and the automatic fallback.** GPU is an accelerator, never a second
source of truth.

---

## 0. Why this plan is structured this way (known failure modes)

Preview-staleness bugs in this codebase come from the async render lifecycle in
`slip/ui/canvas.py` and `slip/core/render_worker.py`. Three concrete problems exist today and
would be amplified by GPU work:

1. **Live-reference race (exists today).** `AsyncRenderTask` keeps *live references* to layer
   objects (`self.layers = list(layers)` is a shallow copy) and renders them on a QThreadPool
   thread while the GUI thread mutates the same objects (inspector edits, gizmo drags). Today
   this produces occasional inconsistent frames. With GPU texture caches keyed on layer state
   it would produce permanently stale caches. Must be fixed before any GPU work.

2. **Pending render dropped on error path (exists today).** `_on_async_render_error` resets
   `_is_rendering_async` but never processes `_pending_render`, so a render queued during a
   failing render is silently lost → stale preview until the next user action. Fix in Phase 0.

3. **Two presentation paths.** `render_composite(immediate=True)` (GUI thread, synchronous) and
   `_start_async_render()` (worker thread) duplicate presentation logic and maintain two
   `_render_request_id`/`_last_rendered_id` counters. Any GPU version must collapse to
   **one** request pipeline or drift between paths will cause stale frames.

Design decisions that follow:

| Decision | Rationale |
|---|---|
| Immutable `RenderSpec` snapshots, built on the GUI thread | Kills the live-reference race; render thread never touches live layer objects |
| One persistent render thread owning the GL context | GL contexts are thread-bound; creating per-QRunnable or on the GUI thread are both bug farms |
| All-or-nothing GPU fallback per frame | If *any* layer lacks a shader, the whole frame uses the CPU renderer. Mixing CPU+GPU pixels within one frame invites compositing-order bugs |
| Export always uses the CPU renderer (initially) | One correct path; GPU export comes later only after parity is proven |
| Uniforms re-bound every frame from the snapshot | Never trust a "value unchanged → skip upload" shortcut for correctness; uniform uploads are nearly free |
| Frame never blanks on error | On any failure the previous frame stays on screen and the CPU path takes over |

---

## Phase 0 — Snapshot refactor (CPU only, no GPU code)

**Goal:** make rendering race-free and refresh-guaranteed before touching the GPU. This phase
alone fixes latent staleness bugs and is verifiable without a GPU.

### Changes

- New `slip/core/render_spec.py`:
  - `dataclass LayerSnapshot`: `layer_id`, `LAYER_TYPE`, `visible`, `opacity`, `blend_mode`,
    transform fields (if `TransformLayer`), `uniforms: dict` (all `LAYER_PROPERTIES` values),
    `source_path` / `source_mtime` (image layers), `children: list[LayerSnapshot]` (groups).
  - `dataclass RenderSpec`: `layers: list[LayerSnapshot]` (index 0 = foremost), `width`,
    `height`, `bg_color`.
  - `RenderSpec.from_layers(layers, w, h, bg_color)` — builds deep snapshots by reading plain
    attributes only; **no layer method calls** (methods may execute NumPy work; snapshots are
    attribute reads).
- `SlipRenderer.render(spec: RenderSpec, ...) -> QImage` becomes the single entry point.
  Internally resolves `LayerSnapshot` → layer behavior via a `LAYER_TYPE`-keyed dispatch the
  existing layer classes register (one function per layer type: `(snapshot, img) -> img`).
- `render_worker.py`: task holds a `RenderSpec`, not layer references.
- `canvas.py`: both `_start_async_render()` and `render_composite(immediate=True)` build a
  `RenderSpec` and go through **one** shared presentation function.
- Fix the error-path bug: `_on_async_render_error` re-issues `_pending_render` exactly like
  `_on_async_render_finished` does.
- Error path additionally re-issues the *latest* request by id if a newer request was coalesced
  away while the failing render was in flight.

### Refresh-liveness guarantee (the core anti-staleness mechanism)

Invariants enforced by the request loop in `canvas.py`:

1. Every signal-triggered request bumps a monotonically increasing `request_seq`.
2. A render completes for a request → result applied only if `result_seq >= last_applied_seq`.
3. After **every** terminal event (finished *or* error), if any request was made during the
   render, exactly one new render is started. No path ever swallows the final request.
4. The canvas never clears its pixmap on error; it keeps showing the last good frame.

### Tests (`tests/test_render_pipeline.py`)

- Signal storm test: fire 200 rapid `node_modified` / `topology_changed` alternating with
  forced async completion, assert the final document state is always the last frame rendered.
- Error-storm test: renderer raises on request N; assert pending request N+1 still renders.
- Snapshot immutability test: mutate a layer after building a spec; assert the spec's values
  did not change.
- Parity test: `SlipRenderer.render(spec)` output identical to current in-place rendering for
  a fixed project (golden images).

**Exit criteria:** all existing behavior + tests pass; the two latent bugs above are fixed;
no GPU code exists yet.

---

## Phase 1 — Dedicated render thread

**Goal:** move rendering off `QThreadPool.globalInstance()` onto one persistent thread that
will later own the GL context. GUI-thread synchronous rendering (`immediate=True`) is
eliminated as a *rendering* path — it becomes "request + wait for result" so there is exactly
one code path.

### Changes

- New `slip/core/render_thread.py`: `RenderThread(QThread)` with:
  - An internal request queue (coalescing: if a newer spec is queued, the older is dropped —
    but **never** the newest).
  - A `render_done(QImage, seq)` / `render_failed(str, seq)` signal pair.
  - Context/state created in `run()` (this is where the moderngl context lands in Phase 2).
- `canvas.py`: `request_render()` posts a spec; `_on_async_render_finished`/`_failed` stay the
  only consumers. `immediate=True` callers (gizmo drags) post a request and are refreshed by
  the result signal — at 30+ FPS throttle latency this is imperceptible, and it removes the
  duplicated presentation code.
- The GUI thread must never block on the render thread. Gizmo dragging relies on the existing
  33 ms throttle; verify drag latency subjectively and via `debug_log` timings.

### Tests

- Order test: queue specs A, B, C rapidly; assert C's result is applied and A/B are never
  applied after C.
- Liveness test: after any burst of requests, the thread is idle only when the last-applied
  frame matches the last request.
- Thread-confinement test: assert no layer object method is invoked from the render thread
  (snapshot values only).

**Exit criteria:** identical visuals to Phase 0; one presentation path; drag interactions stay
smooth.

---

## Phase 2 — GPU engine skeleton + pilot layer

**Goal:** prove the GPU path end-to-end with a minimal, opt-in slice. Default OFF.

### Dependencies

- Add `moderngl>=5.10` to `requirements.txt`. (Standalone offscreen context on a private
  thread — no Qt GL widget changes, no GUI-thread GL.)

### Changes

- New `slip/core/gpu_engine.py`: `GpuRenderer` with the same `render(spec) -> QImage` contract:
  - Offscreen context created **inside the render thread's `run()`** (Phase 1 guarantees
    confinement). Failure to create → raise a typed `GpuUnavailableError`.
  - Two ping-pong FBOs sized to the document; reallocated on document resize.
  - Frame loop mirrors `SlipRenderer.render` semantics exactly:
    1. Clear to transparent (or bg color).
    2. Bottom-up: raster layers drawn as textured quads with their snapshot transform,
       blended in a fragment shader (see Phase 3 blending note).
    3. Adjustment layers: full-screen pass reading the accumulated buffer → ping-pong.
    4. Readback once at the end: `fbo.read()` → `QImage(Format_ARGB32_Premultiplied)`.
  - Texture cache keyed `(layer_id, source_path, source_mtime, pixel_size)`; invalidated
    explicitly on miss of any key component. No heuristic "guess if dirty" logic.
- Shader file convention:
  - `slip/layers/shaders/<layer_type_snake>.frag` alongside each layer module.
  - Layer class declares `SHADER_FILE = "exposure.frag"`.
  - Shared preamble `slip/layers/shaders/common.glsl`: uniform declarations, `process()`
    entry-point contract, premultiply/unpremultiply helpers.
  - Uniform names = `u_` + snake_case property name; `GpuRenderer` binds them from
    `LayerSnapshot.uniforms` **every frame**. Unknown uniform in the shader → fail fast at
    program link validation with a clear error (no silent zero-value uniforms).
- Pilot: `exposure_layer.py` + `exposure.frag` only. All other layers → frame falls back to
  CPU (all-or-nothing rule).
- Enable flag: `settings: use_gpu_renderer` (default `false`), surfaced in a menu with a
  "GPU: on/off (fallback active)" status indicator. Any `GpuUnavailableError` or render
  exception on the GPU path:
  1. Log the full traceback to `slip_debug.log` and stderr.
  2. Permanently disable the GPU path for the session (fallback flag), show a status-bar
     notice.
  3. Re-issue the current request on the CPU path so the frame always appears.

### Parity tests (`tests/test_gpu_parity.py`, run headless via standalone context)

- Golden tests per shader: random 256×256 RGBA inputs × edge-case property values
  (min/max/negative/zero) → GPU vs existing NumPy `apply()`. Acceptance: max per-channel
  difference ≤ 1 (8-bit rounding), alpha exactly equal.
- Semantics test: premultiplied-BGRA ↔ RGBA swizzle round-trip is lossless.
- Fallback tests: injected shader-compile failure and injected context-creation failure →
  assert CPU path produced the frame and the session degraded exactly once.

**Exit criteria:** with `use_gpu_renderer=true`, a document containing only import + exposure
layers renders pixel-identical (±1) to the CPU path and toggling the flag mid-session never
freezes or blanks the canvas.

### Phase 2 status — DONE (as-built notes, 2026-11-13)

Delivered: `slip/core/gpu_engine.py` (`GpuRenderer`), `slip/layers/shaders/common.glsl` +
`exposure.frag`, View-menu toggle persisted to QSettings `renderer/use_gpu` (default off),
per-frame CPU fallback for `UnsupportedLayerError`, permanent GPU disable + status notice for
any other failure, and `tests/test_gpu_parity.py` (8 tests: exposure bit-exact parity,
identity-quad exact, transformed quad ±2, straight-alpha ±2, y-orientation, alpha cap,
unsupported-layer raise + silent per-frame fallback, context-failure permanent fallback).

Deviations from the sketch above (deliberate, keep for Phase 3):

- Texture cache keys on `(file_path, mtime, size)` with object-identity fallback for
  path-less images, not `layer_id`.
- The pilot binds uniforms directly per pass; the generic `u_` + snake_case auto-binder from
  `LayerSnapshot.uniforms` is deferred to Phase 3 when more layers land (YAGNI).
- `SHADER_FILE` class attribute not wired yet — `GpuRenderer._render_view` dispatches on
  `LAYER_TYPE`; introduce the attribute when the second adjustment layer ports.
- Quad blending is fixed-function `glBlendFunc(ONE, ONE_MINUS_SRC_ALPHA)` on premultiplied
  fragments, not a fragment-shader blend (Phase 3 blending work).

Bugs that cost the most debugging time (all fixed, keep as regression lore):

1. `moderngl` texture `dtype='u1'` is an *unnormalized integer* format (RGBA8UI) — rendering
   float output into it is undefined and produced scrambled texels. Always `dtype='f1'`.
2. `QTransform` composition applies the **left** factor first (`(a*b).map(p) == a.map(b.map(p))`
   is false; it is `b`-then-`a` reversed — leftmost applies first), so the FBO y-flip must be
   the left operand of the doc-inverse.
3. GL mat3 uniforms are column-major: `QTransform`'s `x' = m11*x + m21*y + dx` maps to tuple
   `(m11, m12, m13, m21, m22, m23, m31, m32, m33)`.
4. LUT texture lookup coordinates must address the texel center: `(v * 255 + 0.5) / 256`, not
   `(v + 0.5) / 256` for a normalized input `v`.

---

## Phase 3 — Full layer coverage + shader-based blending

**Goal:** port the remaining layers and replace QPainter composition modes.

### Layer ports (one PR per layer, each with golden tests before merge)

Point ops (LUT texture or pure math in shader):
`saturate / brightness_contrast / black_point / colorize / tint / invert / vignette /
remove_background / heightmap`
- 256-entry CPU LUTs become a 256×1 RGBA lookup texture (`sampler2D` indexed by `x/255`) —
  this preserves exact quantization semantics, which maximizes parity with the NumPy path.

Neighborhood op: `normal_map` (Sobel) — 9-tap gather in the fragment shader.

Structural: `crop` stays CPU-side (it operates on output geometry, not pixels).
`guides` stays CPU (overlay UI, `always_on_top`).

### Blending

- GL fixed-function blending cannot express `Overlay` / `Darken` / `Lighten` (matching the
  QPainter modes currently used). All 6 blend modes are therefore implemented in a blend
  fragment shader that samples both the accumulated destination texture and the source quad,
  then writes the blended result. `common.glsl` implements the six functions using the W3C
  compositing spec formulas (same definitions QPainter uses).
- Consequence: blending happens in shader space, so the pipeline must decide premultiplied vs
  straight alpha *inside* the blend function. Decision: keep the accumulation buffer
  premultiplied (matches today's `Format_ARGB32_Premultiplied`), unpremultiply only inside the
  blend math where the spec formulas require straight alpha, re-premultiply on write. This is
  the one place with real parity risk — the golden tests must run all 6 blend modes on
  gradient inputs.

**Exit criteria:** every adjustment layer has a shader + golden test; the full-stack parity
test (a project using every layer type, both blend orders) matches CPU output within ±1.

### Phase 3 status — DONE (as-built notes, 2026-11-15)

Delivered: shader ports for all 12 adjustment layers (`lut.frag` shared by Exposure /
Brightness Contrast / BlackPoint; `saturation.frag`; `colorize.frag`; `tint.frag`;
`color_grading.frag`; `invert.frag`; `vignette.frag`; `remove_background.frag`;
`heightmap.frag`; `normal_map.frag`), shader-based quad blending replacing fixed-function
compositing, fail-fast uniform binding (`ShaderBindingError` when a declared shader uniform
is not set by its binder), and 24 golden parity tests (per-layer with edge cases and CPU
no-op paths, 6 blend modes at opaque and partial alpha, full mixed stack). CPU LUT
computations extracted to `compute_lut_u8()` classmethods so the GPU uploads the exact
same 256×1 R8 tables the CPU indexes (bit-exact for the three LUT layers).

Deviations from the sketch above (deliberate):

- LUT textures are 256×1 single-channel R8 (not RGBA): each channel indexes its own texel,
  which is both smaller and identical in result.
- Binders are explicit per-type methods in a `_UNIFORM_BINDERS` registry (LAYER_TYPE →
  method), not a generic auto-binder over `LayerSnapshot.uniforms` — the layer classes have
  different value types (QColor vs bool vs float) and the explicit signatures document the
  uniform contracts. Returning `None` from a binder skips the pass, mirroring each CPU
  layer's no-op early return exactly.
- Blend shaders implement the W3C compositing spec formulas on straight-alpha colors,
  empirically calibrated against QPainter (probe sweep: all 6 modes ≤ 1 LSB including
  partial alphas; painter opacity ≡ alpha-reduced source, ≤ 2 LSB). The Qt documentation
  premultiplied formulas do NOT match Qt for Overlay / Darken / Lighten partial-alpha cases
  — do not "fix" the shader back to them.
- Raster layer textures stay LINEAR-filtered (their quads can be minified by transforms);
  accumulation FBO textures and LUT textures are NEAREST (passes sample at exact texel
  centers, so filtering must never mix neighbors).
- `exposure.frag` was folded into the shared `lut.frag` (deleted).

Bugs that cost the most debugging time (all fixed, keep as regression lore):

1. Attachment vs texture channel order: QImage uploads are stored-BGRA (sample with a
   `.bgra` swizzle), but FBO attachments hold whatever shaders write — logical RGBA. A
   swizzle-in / swizzle-out pair in `common.glsl` cancelled for symmetric LUT passes but
   silently swapped R and B for asymmetric point-op math (Rec.601 weights). Rule: swizzle
   at the upload sample site only; the adjustment harness passes logical RGBA through.
2. The quad blend shader double-swizzled its output for the same reason (writing
   `vec4(...).bgra` into an attachment that is already logical RGBA).
3. Plain `dict.popitem()` takes no keyword arguments — `popitem(last=False)` is
   `OrderedDict` API. The LRU caches silently worked until they first overflowed, then
   crashed mid-frame.
4. Path-less texture cache keys on `id(image)` are unsafe: freed QImage addresses get
   reused, so stale textures were served to later frames (flaky test failures with huge
   diffs). Path-less images now key on a hash of the actual bytes.
5. `VignetteLayer` builds its distance field with `np.linspace` over pixel indices
   (endpoints inclusive), not texel centers — the shader must convert `frag_uv()` back to
   index space (`(uv * size - 0.5) / (size - 1)`) to reproduce it.

---

## Phase 4 — Cache lifecycle, benchmarks, enablement

### Cache & invalidation hardening

- Texture cache flush triggers wired to the same events the CPU path already responds to:
  - `image_loader.py` invalidation (file mtime change) → drop matching textures.
  - Undo/redo: verify `node_modified`/`topology_changed` fires on undo restore; if undo
    restores layer state without emitting, add the emit — add a regression test asserting the
    preview refreshes after undo of a property change, a transform drag, and a reorder.
  - Document resize → FBO reallocation only (textures are keyed by source, unaffected).
- Explicit no-go: no partial-frame reuse ("only re-render changed layers"). Dirty-region
  optimization is a later, separate effort; sequential full-frame is what the CPU path does
  and parity is the priority.

### Benchmarks (gate for enabling by default)

Microbenchmark comparing CPU vs GPU for: single exposure layer, 6-layer point-op stack,
normal-map layer, full mixed stack — at 1080p / 4K / 8K, measuring upload, process, and
readback separately. Document results in `history.md`.

- Expected result (from research): wins at 4K+, neutral at small sizes, Sobel/normal-map wins
  at all sizes. If any case regresses, keep the CPU default for that case (the flag chooses).

### Enablement

- `use_gpu_renderer` default flips to `true` only if benchmarks show a net win and parity
  tests have been green for a full cycle. CPU renderer is kept indefinitely as fallback.
- After default-on has stabilized, optionally evaluate a `QOpenGLWidget` canvas to eliminate
  the per-frame readback entirely (separate research item — do not fold into this plan).

### Cleanup (separate commit)

- Remove `pillow` from `requirements.txt` (verified: zero `PIL` imports in the codebase).
- Remove the temporary `_debug_composite_stats` diagnostic from `canvas.py` once parity work
  concludes.

### Phase 4 status — DONE (as-built notes, 2026-11-15)

Delivered:

- **Hybrid-GPU routing**: ModernGL's standalone context binds to the OS default adapter,
  which is the integrated GPU on hybrid laptops (observed: AMD Radeon 780M while an RTX
  3050 sat idle; the AMD driver hard-killed the process with an unrecoverable OOM dialog on
  8K workloads). `GpuRenderer` now ensures the Windows per-executable graphics preference
  (`HKCU\Software\Microsoft\DirectX\UserGpuPreferences`, `GpuPreference=2` — the same value
  Settings > Graphics > High performance writes) exists for `sys.executable`, covering both
  dev runs and the frozen build. Routing applies from the next process launch; the render
  thread emits a one-time `gpu_notice` naming the bound adapter ("GPU renderer active:
  ...") with a restart hint when the preference was newly written. Keep in mind the driver
  OOM dialog is a driver-side kill that no Python exception handler can intercept.
- **Cross-vendor parity**: the `#version 330` directive was missing from the concatenated
  adjustment fragment shaders; AMD silently defaulted to GLSL 3.30 while NVIDIA strictly
  applied the GLSL 1.10 default and rejected `texture()` / `textureSize()` / `out`
  varyings. The directive is now assembled by the engine, and the golden parity suite is
  green on both AMD and NVIDIA adapters.
- **Benchmarks** (RTX 3050 Laptop, median of 8 repeats, 4 at 8K; CPU SlipRenderer vs
  GPU GpuRenderer end-to-end incl. readback; `gpu_cold` = texture cache cleared):

  | stack | 1080p CPU/GPU (speedup) | 4K CPU/GPU (speedup) | 8K CPU/GPU (speedup) |
  |---|---|---|---|
  | single exposure | 45 / 25 ms (1.8x) | 165 / 94 ms (1.8x) | 691 / 320 ms (2.2x) |
  | 6-layer point-op | 435 / 36 ms (12.2x) | 1605 / 109 ms (14.8x) | 6798 / 324 ms (21.0x) |
  | normal map (Sobel) | 240 / 31 ms (7.7x) | 601 / 105 ms (5.7x) | 2381 / 359 ms (6.6x) |
  | full mixed (12 layers) | 900 / 45 ms (20.2x) | 3647 / 128 ms (28.4x) | 14347 / 325 ms (44.1x) |

  Net win at every size and stack; readback cost (~25 ms at 1080p) dominates the
  single-pass case only. Full details in `history.md`.
- **Enablement**: `renderer/use_gpu` default flipped to `true` (menu item renamed to
  "GPU Shader Renderer"); QSettings `false` still forces CPU. Undo/redo refresh regression
  tests added (`tests/test_undo_refresh.py`): property change, transform, and reorder all
  restore state and re-trigger the canvas preview (`from_dict` emits `topology_changed`
  unconditionally; the tests pin that contract).
- **Cleanup**: `pillow` removed from `requirements.txt` and from `slip.spec` hidden imports
  (PIL was never imported); missing layer modules and `moderngl` added to the spec; the
  temp `_debug_composite_stats` canvas diagnostic, the heightmap `debug_log` calls, and
  `slip/core/debug_log.py` removed; dead vignette `_DIST_CACHE` and duplicated vignette
  inspector/class lines removed.

Known limitation (documented, not fixable in-process): a GPU driver OOM produces a
driver-level dialog and process kill that no exception handler can catch. The hybrid-GPU
routing removes the common cause (iGPU shared-memory exhaustion); the CPU fallback covers
unported layers and GL errors, and the status notice names the active adapter.

---

## File summary

| File | Status | Purpose |
|---|---|---|
| `slip/core/render_spec.py` | new | Immutable snapshots + spec builder |
| `slip/core/render_thread.py` | new | Persistent render thread, request lifecycle, seq tokens |
| `slip/core/gpu_engine.py` | new (Phase 2) | Context, FBO ping-pong, texture cache, uniform binder |
| `slip/layers/shaders/common.glsl` | new (Phase 2) | Preamble, blend functions, helpers |
| `slip/layers/shaders/*.frag` | new (Phase 2–3) | One per shader-backed layer |
| `slip/core/renderer.py` | modified | `RenderSpec` entry point; remains the CPU oracle |
| `slip/core/render_worker.py` | modified | Consumes specs |
| `slip/ui/canvas.py` | modified | Single request path, liveness loop, fallback flag |
| `tests/test_render_pipeline.py` | new | Liveness / ordering / snapshot tests |
| `tests/test_gpu_parity.py` | new (Phase 2) | Golden parity + fallback tests |

## Explicit anti-goals

- No per-layer CPU/GPU mixing within a frame (all-or-nothing fallback).
- No GPU export path in this effort.
- No dirty-region / partial re-render.
- No Vulkan, no compute shaders, no Qt Quick migration.
- Never let a GPU failure silently leave a stale frame on screen.
