# SLIP v5 Plan

**Status**: Draft (2026-12-02)
**Assumption**: the repo has no version tags and `slip/__init__.py` says `0.1.0`, so "v5" here means
the next shippable milestone after the current uncommitted work. Phase 5 bumps `__version__`
and tags it so later milestones have a real baseline.

---

## Current state (audit 2026-12-02)

| Area | Finding |
| :--- | :--- |
| Tests | 174 passing offscreen in ~9s. 11 deprecation warnings (`QMouseEvent.pos()`, deprecated `QMouseEvent` ctor in tests). |
| Uncommitted work | 21 modified files (+855/-85) plus untracked `slip/chat/`, `auto_crop.py`, `horizon_layer.py`, `skin_tone_layer.py` + shader, `comparison.py`, `horizon_overlay.py`, 2 test files. Last commit: "finished redundency fix". |
| Build | **Frozen exe has no shaders.** `gpu_engine.SHADER_DIR` resolves to `slip/layers/shaders/` next to the module, but `slip.spec` only bundles `images/`. |
| Build | `slip.spec` is git-ignored (`*.spec` in `.gitignore`), so a fresh clone cannot run `make build`. |
| Build | Spec lists `slip.ui.node_graph` (module deleted) and bundles the whole `images/` folder (personal test photos, `.saves/`, a 5712x4284 JPEG) into the exe. |
| Build | 12 modules missing from `hidden_imports` (gpu_engine, layer_yaml, render_thread, upscale_layer, ...). They are reached by static import so this is cosmetic, but the list is stale and misleading. |
| Fail Fast | 22 `except Exception` sites: `project_io.py` (6), `chat/` (6), `render_thread.py` (3), `layer_yaml.py` (2), `inspector.py` (2), others (3). |
| Dead files | 12 stale `.pyc` in `slip/ui/__pycache__` for deleted modules; `slip_debug.log` (58 KB) in repo root; `sample_output/` and `examples/sample_output/` overlap. |
| Size hotspots | `variables_panel.py` 1326, `inspector.py` 993, `color_picker.py` 983, `layer_yaml.py` 915, `main_window.py` 913 lines. |
| Docs | `todo.md` has duplicated checked/unchecked copies of the same items; skin tone, horizon, auto crop and comparison have code + tests but are still unchecked. README has no feature overview and no install prerequisites beyond the Python version. |

---

## Phase 0 - Land the in-flight work (blocker for everything else)

1. Review the uncommitted diff by feature and commit in logical slices:
   - Chat panel (`slip/chat/`, `test_chat.py`, requirements/credits changes)
   - Auto crop + horizon layer + overlay (`auto_crop.py`, `horizon_layer.py`, `horizon_overlay.py`, tests)
   - Skin tone layer + shader (`skin_tone_layer.py`, `skin_tone.frag`, test)
   - Before/after comparison (`comparison.py`, `test_comparison.py`)
   - Output texture prefab/override + output card interaction changes
2. Confirm the chat model IDs in `slip/chat/panel.py` (`MODEL_OPTIONS`) against the current Gemini model list before shipping; a wrong default fails on the first message.
3. Confirm the API key never lands in the project YAML, `.saves/`, or logs (keyring only).

**Done when**: `git status` is clean, suite green, each feature is its own commit.

## Phase 1 - Release blockers (build and packaging)

1. Bundle shaders: add `('slip/layers/shaders', 'slip/layers/shaders')` to `datas`, and have
   `SHADER_DIR` resolve via `sys._MEIPASS` when frozen.
2. Track the spec: remove `*.spec` from `.gitignore` (keep ignoring PyInstaller's generated ones by name if needed) and commit `slip.spec`.
3. Stop bundling `images/`. If the welcome screen needs examples, ship a small curated `examples/` folder instead.
4. Prune `hidden_imports` to what PyInstaller genuinely cannot see (`google.genai`, `keyring` backends, `moderngl`); delete `slip.ui.node_graph` and the per-module list.
5. Add a smoke test: build, launch `builds/slip.exe` offscreen, assert the GPU engine compiles at least one shader (or logs a clear "no GPU" fallback), then exit.

**Done when**: a fresh clone runs `make install && make build` and the exe renders with the GPU path active.

## Phase 2 - Fail Fast and cleanup pass

Per `agents.md` tenets (Fail Fast, Delete Aggressively).

1. Audit the 22 `except Exception` sites. Keep only true boundaries (render thread top-level, chat network call, user-facing file open) and narrow each to the exceptions it can actually handle; surface the rest.
2. Delete `slip_debug.log`, stale `__pycache__`, and consolidate `sample_output/` into `examples/`. Add `make clean` to CI/pre-commit habit.
3. Fix the `QMouseEvent.pos()` deprecations (`position().toPoint()`) in `variables_panel.py` and the tests.
4. Split the two worst files along existing seams, mirroring the Batch 5 `layer_tree.py` split:
   - `variables_panel.py` -> cards (`VariableCardBase` + subclasses) / panel / preview wiring
   - `inspector.py` -> output-texture inspector sections vs. layer inspector dispatch
5. Rewrite `todo.md`: remove duplicate items, tick finished work, move shipped notes into `history.md`.

**Done when**: no bare `except Exception` outside documented boundaries, zero warnings in the suite, no file over ~900 lines that has an obvious seam.

## Phase 3 - Fix known output-texture behavior (from todo.md)

1. **Format override semantics**: the output's default format comes from the layer tree (effective format); a user override behaves like any other parameter (reset arrow, saved to YAML only when it differs). Today the "default" is semi-arbitrary.
2. **"Add as layer"** parameter on output textures.
3. **Output card clicks**: first click on an output is near-instant; select on mouse-up only when released over the card; double-click opens its layer tree; inspector shows the output. (Interaction tests exist in `test_output_card_interaction.py`; extend them for the latency case.)
4. Per-output destination/format/batch controls left over from section 6 of `todo.md`; move canvas settings into the root output inspector.

## Phase 4 - v5 headline features

Recommended scope, in order. Anything not listed moves to v6.

### Must
1. **Project as folder** (replaces the ZIP `.slip`):
   - `<project>/project.slip` (YAML), `textures/`, `.saves/`, `scripts/custom/`.
   - Migration: opening an old ZIP `.slip` extracts to a folder next to it; old file is left untouched.
   - Optional `git init` + `agents.md` on project creation (Godot-style).
2. **Custom Python layers**: load `scripts/custom/*.py` from the project folder into the registry at project open (explicit, with a trust prompt, since this executes code). Each layer records its source path. Git-repo layer packages come later; design the loader so a package is just another directory it scans.
3. **YAML editor shows only overrides**: serialize parameters only when they differ from defaults (the pattern `TextureFormat` already uses).

### Should
4. **Variables tab types**: add `Float`, `Int`, `Bool`, `Color` alongside `Texture2D`, plus parameter binding (layer field -> project variable). Curves/Gradients/Texture1D are v6.
5. **Rectangle and Ellipse layers**: first vector layers, both as GPU shaders with SDF + feather, reusing `TransformLayer` and the gizmo. Polygon/star/hypocycloid/freeform follow in v6 using the same base.
6. **Upscale algorithms**: add Bicubic and Lanczos to `upscale.frag` with parity tests (currently Smooth/Nearest only).

### Later (v6+)
- Node graph modality and tri-modal selection sync
- Array/Mirror modifiers, layer parenting
- Text layer, spot retouch brush
- CST-preserving YAML editor, gutter highlight, fold sync
- Git-repo layer packages, sub-scene instancing with overrides
- Move snapping logic into the guide layer and expose snapping to layer scripts (open question in `todo.md`)

## Phase 5 - Release

1. Bump `slip/__init__.py` to `0.5.0` (or `5.0.0` if "v5" is meant literally), show it in the window title / About.
2. Update README: feature list, layer list, install prerequisites (GPU/OpenGL 3.3 requirement, optional Gemini key), and the new project-folder format.
3. Append a v5 section to `history.md`; reset `todo.md` to v6 items.
4. `git tag v5` and attach `slip.exe` to a GitHub release.

---

## Risks

- **Custom layers execute arbitrary code** from a project folder. Needs an explicit per-project trust prompt; never auto-load from an opened folder silently.
- **Project-format migration** can lose data. Keep the old ZIP readable for one release and write a round-trip test before switching the save path.
- **GPU parity**: each new shader (shapes, bicubic/Lanczos) needs a CPU oracle and a parity test before it is wired into the canvas, as in `shader_plan.md`.
