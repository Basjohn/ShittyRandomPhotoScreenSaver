# Shared visualizer lab contract

Every future mode starts with a Lab, but **not with a disposable renderer**. The implementation rule for post-native
modes is production-components-first / Lab-host-first: reusable GPU primitives and mode-owned renderer/simulation
pieces land at their final native owners, while `tools/labs/<mode>_lab.py` is a thin offscreen host that composes
those exact pieces with explicit fixture inputs. Its recipe can precede Settings and mode registration; it may expose
temporary free knobs, but it never becomes a second renderer, solver, clock, DSP lane, camera controller or
persistence authority. The target image and mode's focused contract own visual requirements. See
[visual tuning](Visualizer_Visual_Tuning.md) for mock/lab/production comparisons and music capture.

## Context, target and capture

`tools/labs/render_target.py:OffscreenRenderTarget` owns the GUI-thread Qt offscreen surface, validated OpenGL 4.6
context, RGBA8 colour/depth24 framebuffer and lazy diagnostic quad. Reuse it rather than copying setup or importing
a transition capture merely to obtain a context. Construction leaves its context current; `current()` scopes an entire
GL operation and restores the caller's previous context. `bind()` clears the target; `read_rgba()` returns an owned,
contiguous, top-left raw RGBA array. Alpha conversion belongs to the exporting caller. Additive glow needs an explicitly
chosen backdrop when an opaque reference is required.

`resize()` admits a complete replacement before deleting the previous target; failure retains the last admitted
dimensions/resources and raises. Callers own projection changes and scene-specific HDR/MSAA/OIT targets. The shared
target adds no scene resize policy, window, timer, polling or GL-state cache. It is a diagnostic output target, not a
runtime framebuffer authority.

Retire scene/host resources under `with target.current():` before `target.close()`, using `try/finally` or `ExitStack`
from first successful allocation. Close is idempotent; failed resource retirement restores a foreign caller's context
and remains retryable. Partial admission and failed resize propagate loudly. A render error invalidates the preview;
do not quietly retain a stale image and call that success.

## Scene and renderer composition

- For legacy OpenGL-era experiments, the retained labs may still own local recipe/program resources where that is
  historical architecture. **Do not copy that pattern into newly authored native modes.**
- For a new post-flip mode, first put reusable primitives and mode-owned renderer/simulation components in their
  final native owner. The Lab composes them through the core's hidden/harness host with explicit camera/time/replay
  inputs. Free Lab knobs are exploratory inputs only; only controls proven useful graduate into durable Settings.
- For an existing mode, draw through the native core with immutable snapshots (the process's hidden host, as
  `tools/_native_snapshot_capture.py` does); admission, drawing and retirement stay with the native route. Never
  monkeypatch module globals or copy a renderer into the lab.
- Promotion to production binds the **same** components to registration, the sole logical clock, typed Settings,
  mutable presets, capability/lifecycle admission and Studio. There is no later phase whose job is to rewrite or
  port a finished Lab implementation into production.

Time is explicit fixture/replay input. Production admission later uses the sole Visualizer logical clock. No lab
scheduler, DSP pipeline, Settings schema, palette, presets store or renderer-side simulation becomes a second authority.
There is no universal lab recipe schema: mode-specific scene inputs remain at their focused owner.

## Execution and proof

Use project Python and explicit CLI paths; no environment-variable configuration. Automated GPU/native probes need an
external deadline over their entire process tree. Reuse the Windows Job ownership in
`tools.build_runner.BuildProcessOwner` for a bounded launcher: it owns the probe process, not a product build. Legal
renderer retirement is still required before successful exit. See [Qt/QML observability](Qt_QML_Observability.md).

Prove driver capture, resize, interleaved context ownership, failure cleanup and idempotent retirement at the shared
boundary (`tests/test_lab_render_target.py`). Then prove the mode's same-scene low/high output and measured warm GPU
cost; a successful FBO read is not visual or musical acceptance. Native Settings/runtime rendering and operator
acceptance remain separate gates. Adopters include the Visualizer cost probes, the release-media Visualizer cases,
Foundry's production visualizer captures and the Extruded Bubble composition lab.

## Bubble two-node gradient

`.venv\Scripts\python.exe tools/labs/bubble_gradient_mapper_lab.py` opens the interactive control. Add
`--capture tmp/bubble_gradient_mapper/prototype.png` for a finite control render plus wide/narrow/shifted fixtures.
The shared `GradientMapper` uses semantic slider styling, independent Dark/Light nodes, keyboard fine movement, one
gesture commit and the existing undo interface. Normalized top-left content endpoints project through the actual
content aspect: zero/one occur at Dark/Light and the physical blend normal matches their line. A minimum span prevents
undefined coincident endpoints. Geometry is Qt-free in `core/gradient_geometry.py`.

The lab uses the production Custom gradient settings/capture path, without a renderer-input override. Named
recipes retain their existing pixels; custom endpoint persistence and compound recipe/node Undo are implemented.
See `Docs/Reference/Bubble_Gradient.md` for the current contract.

## Waveform Ribbon entry point

`tools/labs/waveform_ribbon_preflight.py` performs reference/projection preparation only. The detailed live boundaries
requirements are in `Docs/Reference/Waveform_Ribbon_Lab_Plan.md` (Perspective only; Orthographic removed 5 Nov 2026). The scene lab is
`tools/labs/waveform_ribbon_lab.py` (flat landmark renders and lit renders beside the mock; status in Lab Plan WR-03).
Its `Lab` owns only the offscreen target, fixture and explicit camera around the shared retained
`rendering/quick/scene3d/waveform.py:WaveformScene`; production callers supply their existing Quick frame/context.
Use `.artifacts/evidence/` for explicit retained output and `.artifacts/scratch/` for disposable checks.
