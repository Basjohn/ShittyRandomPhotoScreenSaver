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

- A new mode puts its reusable primitives and its renderer and simulation in their final native owner first. The lab
  composes them through the core's hidden host with explicit camera, time and replay inputs; its free knobs are
  exploratory, and only controls proven useful become Settings.
- An existing mode is drawn through the native core with immutable snapshots (the process's hidden host, as
  `tools/_native_snapshot_capture.py` does). Never monkeypatch module globals or copy a renderer into a lab.
- Admission to the product binds the **same** components to registration, the one logical clock, typed Settings,
  presets, the lifecycle and Studio; nothing is rewritten on the way.
- Labs written before the native core keep their own programs; do not copy that into a new one.

Time is an explicit fixture or replay input. No lab scheduler, DSP, Settings schema, palette, preset store or second
simulation becomes an authority.

## Execution and proof

Use project Python and explicit CLI paths; no environment-variable configuration. Automated GPU/native probes need an
external deadline over their entire process tree. Reuse the Windows Job ownership in
`tools.build_runner.BuildProcessOwner` for a bounded launcher: it owns the probe process, not a product build. Legal
renderer retirement is still required before successful exit. See [Qt/QML observability](Qt_QML_Observability.md).

Prove driver capture, resize, interleaved context ownership, failure cleanup and idempotent retirement at the shared
boundary (`tests/test_lab_render_target.py`). Then prove the mode's same-scene low/high output and measured warm GPU
cost; a successful FBO read is not visual or musical acceptance. Native Settings/runtime rendering and operator
acceptance remain separate gates. Adopters include the release-media Visualizer cases,
Foundry's production visualizer captures and the Extruded Bubble composition lab.

## Waveform Ribbon's labs

`tools/labs/waveform_ribbon_lab.py` renders flat landmarks and lit pictures beside the mock around the retained
`tools/gl_reference/waveform.py:WaveformScene` (the native core draws the product's); `waveform_ribbon_preflight.py`
prepares reference and projection. Explicit output goes to `.artifacts/evidence/`, disposable checks to
`.artifacts/scratch/`.
