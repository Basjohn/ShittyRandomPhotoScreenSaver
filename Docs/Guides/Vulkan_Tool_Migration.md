# Vulkan tool and test migration (recipe, locked 19 Dec 2026)

[Return to the live plan](../../Current_Plan.md) · Operator, 19 Dec: "lock down that tool/test recipe for when
it is time". Runs after the side-defect list and the full build, beside the settings architecture work
(`Current_Plan.md`, "Order decided 19 Dec").

## Summary

Tools and tests that still render through the OpenGL hidden hosts move to the native core's Vulkan hidden host. The work
comes in two phases, and the split between them is fixed. The first phase moves the two shared GL hosts and two or three
dependents, writing down any change to this recipe. The second migrates the rest in batches, from this recipe alone, and
an audit reads every batch. Lifecycle code always gets the lead's review.

## Index

- [Inventory](#inventory)
- [Phase 1: the pattern](#phase-1-the-pattern)
- [Phase 2: the batches](#phase-2-the-batches)
  - [What Phase 1 changed (19 Dec)](#what-phase-1-changed-19-dec)
  - [Phase 2, batch 1: the settings tools (19 Dec)](#phase-2-batch-1-the-settings-tools-19-dec)
  - [Phase 2, batch 2 (19 Dec)](#phase-2-batch-2-19-dec)
  - [Phase 2, batch 3 (19 Dec)](#phase-2-batch-3-19-dec)
  - [Phase 2, batch 4 (20 Dec)](#phase-2-batch-4-20-dec)
  - [Phase 2, batch 4b (20 Dec)](#phase-2-batch-4b-20-dec)
  - [Phase 2, batch 5 (20 Dec)](#phase-2-batch-5-20-dec)
  - [The in-process suite on Vulkan (20 Dec)](#the-in-process-suite-on-vulkan-20-dec)
- [Rules every change keeps](#rules-every-change-keeps)
- [Done means](#done-means)

## Inventory

The owner of the list is Small Changes box 4, "Tools still on OpenGL (survey, 18 Dec)": re-survey it at the start with
`grep -rn "QOpenGLContext\|backend=\"opengl\"\|QSG_RHI_BACKEND\|GraphicsApi.OpenGL" tools tests`.

- **The two shared GL hosts:**
  - `tools/expanded_visualizer_evidence.py::HiddenDisplayHost`: moved in Phase 1 (the native core's hidden host);
  - `tools/onboarding_preview_foundry.py`: moved in batch 4 (`NativeHiddenScene`); its worker still pops
    `QSG_RHI_BACKEND`, now so the worker starts the product's default API.
- **Their dependents:** the evidence and capture tools box 4 names, and the `visualizer_replay` tools.
- **Tools that pin `backend="opengl"`.**
- **Defaults to flip:** `owner_render_parity.py --api` and `bubble_particle_brightness_probe.py --backend`.
- **The in-process suite:** the tests that build either host or pin a backend.
- **`tools/gpu_present_trace.py`** reads DxgKrnl queue packets and presents, which a Vulkan saver under hardware GPU
  scheduling does not emit (19 Dec: 0.7 submissions a second traced for a 90 Hz saver; presents also sit under the
  Present keyword `0x8000000`, outside its `0xFFFF` mask). PresentMon covers Vulkan presents meanwhile.

## Phase 1: the pattern

1. **Read the Vulkan route before writing anything.**
   - `rendering/native/hosts.py::HiddenHost` is the native core's hidden host. No window is ever shown.
   - The core's readback is on the render thread, at the window's device pixels. `native/core/python/host_check.py`
     and `tools/visualizer_replay/native_stream_player.py` show it.
   - `QQuickWindow.grabWindow` blocks the GUI thread, holding the GIL, until the render thread renders; it hung where
     Python drew there and is never used.
2. **Move `HiddenDisplayHost` onto it, keeping its public surface** (constructor, `scene`, show and present, frame
   capture, teardown), so dependents change only their backend pins.
   - Keep the GL path only where a caller is GL by contract: the OpenGL fallback's own checks. Name each such caller.
3. **Teardown** is where the risk is. The host releases the native item, the route and the mappings before the window.
   - Use `tests/test_window_edge_release.py`'s and the leak checks' pattern for RSS and QObject growth across 20
     create/destroy cycles.
   - Run `tests/test_no_visible_test_windows.py`.
4. **Migrate two or three dependents of different kinds:** one evidence tool, one replay tool, one test file. Prove
   each the same way:
   - its output (pixels, records) agrees with its old output within the tool's own tolerance, or a stated difference
     is accepted at 3x zoom against the operator's wallpapers;
   - its test passes with a mutation control.
5. **Record what changed** in this guide, under Phase 2's steps (a step that needed more than its pins). Then Phase 2
   starts.

## Phase 2: the batches

Batches of 4-6 tools or test files, in the inventory's order. One commit per file, on the batch's own branch.

1. **Replace the backend pin or host construction with Phase 1's.** Change nothing else in the file unless this guide
   says so.
2. **Run the file and its direct importers:** `tests/run_chunked.py --chunks 8 --jobs 2 --log <paths>`, in the
   background, plus `tests/test_no_visible_test_windows.py`.
3. **Fix a failure by understanding it, never by:**
   - forcing `QT_QPA_PLATFORM`;
   - `pytest.skip`;
   - loosening a tolerance;
   - a new environment flag;
   - a retry loop.
   If a failure is the product's, file it in SideDefects and stop that file.
4. **Report per file:** what changed, the tests and their counts, and anything the recipe did not cover. An audit reads
   each batch's diff (read only). The lead reviews any file that touches lifecycle, threads or the core.

### What Phase 1 changed (19 Dec)

Evidence: `.artifacts/evidence/architecture/vulkan_tool_migration/20261219_phase1/`.

- **`HiddenDisplayHost` is the native core's hidden host now, on either API.** It claims the owner's one kept host
  as a resident scene (`native_capture.claim_hidden_host`, facts J1) and dresses the host's own `QQuickWindow` with the
  `QuickDisplayWindow` hooks the scene controller calls, taking them off at `close()`. The GL context, texture and
  PyOpenGL readback are gone. Its surface is unchanged except two things:
  - `share=` is gone. One display lives at a time: a second live one is refused ("another resident scene"). Two
    displays take turns on the host (`test_a_style_leaves_nothing_that_changes_another_displays_pixels`).
  - `read()` renders one more frame, because the core reads back at the end of a frame it draws. A native item whose
    inputs did not change records nothing new in it. `set_photo(image)` sits beside `set_wallpaper`.
- **A dependent changes only its pin.** Drop `backend="opengl"` from `configure_quick_graphics`. Then call
  `start_quick_backend()` right after the application (before any window: an unshown `QuickDisplayRuntime` makes one).
  The host also starts the backend when no core is loaded. In the suite, which still runs on OpenGL, the same host
  draws on the core's OpenGL host. A test fixture's "needs the Windows QPA GL" skip becomes the `native_core` fixture,
  which closes the kept host at the module's end.
- **The tool-only `srpssRenderPixelRatio` is gone.** On the core's host, QML's `Window.window.devicePixelRatio` is the
  render target's ratio (measured: 1.25 on a 150 % primary).
- **Teardown:** 20 create/destroy cycles on Vulkan, one host made: no QObject growth, every scene collectable, RSS
  cycles 10-20 +1.1 MB (about 0.1 MB a cycle, inside the run's ±0.8 MB noise; the step to +11 MB came at cycle 4). Kept
  as `tests/test_hidden_display_host_lifecycle.py`, structural, with a mutation control.
- **The dependents proved in Phase 1:**
  - `expanded_visualizer_evidence.render_views` (evidence tool), old GL host against the new Vulkan one: every
    presentation geometry is identical. Pixels differ by at most 13 levels on Spectrum and Oscilloscope (Vulkan's
    glow is slightly brighter: lit share +0.008 at most). On Extruded Bubble the bubbles' trails differ in a few
    pixels, up to 56 levels. Shown at 3x in `views_gl_vs_vulkan_3x.png`.
  - `owner_production_replay` (replay tool): the logical digests are identical for Spectrum, Bubble, Oscilloscope and
    DevCurve. Extruded Bubble differs only because a started Vulkan run draws its `Needs(VULKAN)` controls. Control:
    the same Vulkan run with the abilities reported as OpenGL's gives GL's series exactly (the SideDefects entry on
    the reactivity stores is the same cause).
  - `tests/test_fullscreen_visualizer_edges.py` (test file): green. Its mutation control (the expanded card following
    pixel shift again, in `DisplayScene.qml`) fails both layouts.
- **A tool that builds a `QuickDisplayRuntime` delivers its deferred deletions** before it returns
  (`QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)`). Otherwise the runtime's hosted window
  lives until the interpreter exits, and on Vulkan the process segfaulted after writing its report
  (`owner_production_replay`, exit 139).
- **Readers of the old host's GL internals moved to `read()`.** `owner_render_parity`'s `SceneMirror` now reads the
  frame once and cuts each region from it. `left_gl_errors` and its test are gone, since PyOpenGL no longer reads.
  `test_visualizer_expansion_overlays._render` no longer calls `glFinish`: the core's offscreen frame waits for the
  GPU.
- **The parity mirror reads once per frame.** `owner_render_parity`'s `NativeSceneMirror` no longer attaches a second
  frame driver to the hidden host's window: in one measured run (19 Dec, `20261219_parity_mirror/`, Spectrum, 1098
  mirror frames; the tool's OpenGL process, `--native-only`, no baseline compared, so it shows read counts and frame
  recording only, not pixel parity or Vulkan behaviour) it recorded no frame beside the host's own (737 recorded), so
  removing it cannot change pixels. Why it recorded nothing is not measured (likely: the host draws two frames per
  input, `render` then `read`'s own, and a native surface records only when its stream, program or settings changed).
  `tests/test_owner_render_parity_mirror_read.py` holds the one read per frame.
- **`native_capture` remembers the kept host's window and ratio per host, not per `id`.** A host closed through
  `bootstrap.close_native_hidden_host` and a new one at a recycled id got the old window or ratio
  (`tests/test_native_capture_host_identity.py`).
- **A display left open at exit closes before the host** (`_close_live_displays`, registered after the host's own
  exit hook, so it runs first). A scene that fails part way is torn down as `close` tears one down.
- **Left for Phase 2's batches (named by the audit, 19 Dec; done in batch 4):** eight test files still skipped off the
  Windows QPA ("needs the Windows QPA GL") and describe a `QQuickRenderControl` host: `test_overlay_controls`,
  `test_qtquick_child_lock_scene`, `test_visualizer_control_hint_once_per_mode` and
  `test_visualizer_expansion_{covered_presentation, fullscreen_edit, two_display_edit, widget_cover, overlays}`. Each
  takes the `native_core` fixture instead and its docstring names the native core's hidden host.
- **Untested claim, open in `Future_Work.md`:** `test_visualizer_expansion_overlays._render` relies on the core's
  offscreen frame waiting for the GPU.
- **`tools/onboarding_preview_foundry.py` had its own GL host, not this one.** Replaced in batch 4 (below) by
  `tools/surface_material_capture.NativeHiddenScene` (the same face, already native).
- **GL by contract (stays):** `tests/test_native_hidden_host_owns_no_window.py` (the OpenGL fallback surface's
  render-thread check), `tests/test_bubble_shader_compile.py`, `tests/test_conventions_include.py`,
  `tests/test_scene3d_glsl_mirrors.py`, `tests/test_qtquick_blinds_transition.py` (GLSL compiled on a GL context),
  `tests/native_gl_warm_child.py`, `tools/conventions_identity.py` and `tools/card_surface_capture.py` (their subject
  is the OpenGL identity or a GL texture), and `native_stream_player`'s `--api opengl` side (rule (b) compares both
  APIs). Check each against its own docstring before its batch.

### Phase 2, batch 1: the settings tools (19 Dec)

The settings rework's gates run on the product backend first (`Current_Plan.md`'s order entry). Settings' own tools
(`settings_native_corners`, the Studio captures, `live_check_settings_session`) already ran on Vulkan, and the
in-process settings tests flip with the suite. Moved here, the tools whose subject is a setting's drawn effect:

- **`tools/expanded_display_styles_evidence.py`** (the Display Style setting) and **`tools/now_playing_edit_sheet.py`**
  (Fullscreen Edit of the overlays). Pin dropped, `start_quick_backend()` after the application. The styles tool's
  Windows-QPA refusal is gone: the native host needs no GL.
  - Now Playing's `geometry.json`, OpenGL against Vulkan: identical.
  - The styles tool's `report.json`: identical.
  - Its stills differ in three ways. With the run's abilities reported as OpenGL's (the control), Borders To Edge and
    Hide Borders match OpenGL within 7 levels, so Extruded Bubble's Vulkan-only controls make that difference. The
    first style's Extruded Bubble and every style's preset toast differ by capture timing: the tool reads after a
    fixed frame count, while the item's and the toast's fades run on the wall clock (SideDefects).
- **`tools/onboarding_preview_foundry.py`** (Settings' onboarding previews) is left for its own batch. Its previews
  are shipped assets (`onboarding_assets.rcc`), so new pixels are a media change: propose them first.

### Phase 2, batch 2 (19 Dec)

Evidence for both batches: `.artifacts/evidence/architecture/vulkan_tool_migration/20261219_codex/`.

- **The six `qtquick_*_smoke.py` widget tools** used a shown window to drive `grabToImage`. Drop the pin, start
  the backend after the application, then use `surface_material_capture.NativeHiddenScene` and `crop_item` on the
  readback. Report the started API and scene ratio. A crop includes what the scene drew in the item's rectangle.
  The fixture cases that repeat a model identity each need their own ordinary presentation host on the same scene.
  Retire them before closing the scene. Friend Pulse reserves the host before checking for Qt messages so the
  device announcement reaches the log before widget construction.
- **Clock, Friend Pulse/System Stats, Gmail, Reddit and Weather** produced 4, 8, 4, 4 and 5 nonempty captures.
  The same hidden scene on OpenGL gave identical case fields apart from paths. Maximum channel differences on the
  busy backgrounds were 2, 4, 2, 3 and 2 levels respectively. Straight RGBA differed by up to 85 levels, premultiplied
  by at most 4. The sampled Friend Pulse glow differed by less than 0.001. The original shown windows were never run.
- **Abandonment Issues** needed one approved fixture repair. The empty constructor required 30 arguments.
  Use `AbandonmentIssuesPresentationConfig.from_widgets_mapping({})` as the base for the same case overrides,
  as in `tests/test_qtquick_abandonment_issues_presentation.py`. All five cases ran on both APIs with matching
  metadata apart from paths. The busy backgrounds differed by at most two levels.

### Phase 2, batch 3 (19 Dec)

- **`native_transition_capture`** starts the default backend when it creates the application. A 320 by 180
  Crossfade at half progress was pixel-identical on Vulkan and OpenGL.
- **`owner_worker_gate`** starts the backend before its unshown runtime and keeps the existing retirement drain.
  Spectrum to Extruded Bubble matched in process and on the worker for 549 frames. **`spectrum_filter_diagnostic`**
  also starts the backend on the normal platform. Its ordinary and expanded owners agreed on source targets and
  displayed values over 23 inputs of `samesea_sustainedchallenge` with the frozen tier 2 fixture. Both JSONL
  streams matched OpenGL byte for byte. These checks cover records, not rendered pixels.
- **`owner_render_parity --api`** defaults to Vulkan for the native compare. The separate worker comparison
  keeps its GL owner scene because it refuses Vulkan. A playing record that builds pipelines holds the target,
  even when it builds the last pipeline. The next publication advances preparation. Check the
  current composite's accepted count and warm progress before reading the held target. Pending work alone never
  ends the draw wait.
  - Spectrum to Extruded Bubble, input 361: the core accepted the frame and created two pipelines. Another 600 hidden
    frames left its record count at three and draws at zero. Playing streams advance on a new publication
    (`native/core/src/mode_content.cpp`, `warmAsksNextRecord`). The mirror now reads the held target for that input. The
    full replay finished all 549 inputs and matched all 361 hashes from before the timeout. Traced and uninstrumented
    runs held 16 and 4 warming inputs respectively and differed at 12 hashes. The Vulkan mirror now selects the core's
    `diagnostic_warm_all` policy on each generic content, so no input's draw is spent on pipelines and the hashes no
    longer follow the pipeline cache (two replays with the cache cleared between them agreed on all 549 hashes of each
    run); the product's gradual warm-up is untouched and the hashes prove no timing. No acceptance baseline was
    compared.
- **`bubble_particle_brightness_probe --backend`** defaults to Vulkan (32 cases). Create the application directly
  after selecting the API so a second bootstrap cannot override an explicit OpenGL request. Against that control,
  30 whole frames matched exactly and two differed by at most one level. Four radiance hashes differed.
- **`overhead_baseline`** measures only native transition wall times. Its outer GL target supplied dimensions
  and the GL renderer string. The paired GL queries never ran, so the load block was empty. Take the size and
  renderer from the actual capture and keep the empty load block. Use scratch for the one-frame check. No timing
  baseline was taken.

### Phase 2, batch 4 (20 Dec)

Evidence: `.artifacts/handover/REPORT.md` (the worktree's) and the smokes' evidence folders.

- **The eight test files** (`test_overlay_controls`, `test_qtquick_child_lock_scene`,
  `test_visualizer_control_hint_once_per_mode`, `test_visualizer_expansion_{covered_presentation, fullscreen_edit,
  two_display_edit, widget_cover, overlays}`) take the `native_core` fixture instead of the Windows QPA skip, and each
  docstring names the native core's hidden host. Control per file: the fixture raising before it yields makes the
  file's tests fail (error) where they ran, never skip.
- **`onboarding_preview_foundry`'s own host is gone** (`_HiddenQuickScene`, `open_hidden_gl_application`, the pin and
  the PyOpenGL readback). `_build_widget_previews` builds `NativeHiddenScene` at 2x and the widgets worker no longer
  pins OpenGL. Two things the recipe did not cover:
  - The scene and a mode's own frame (`_render_spectrum_preview`, `_native_snapshot_capture`) share the core's one
    kept host at different sizes, so a bars render with the scene live closed the host under it ("the hidden host 1 is
    closed"). The foundry now renders the card's bars and the rendered visualizer previews (which never used the
    scene; its parameter is gone) first, then takes the host for the scene. The card's bars keep their own file
    (`card_<mode>_bars.png`): the rendered previews write `<mode>_bars.png` at another size.
  - `qtquick_media_smoke` and `qtquick_achievement_pulse_smoke` (missed by batch 2) and `surface_material_capture`'s
    entry used the foundry's host or `open_hidden_gl_application` and moved to `NativeHiddenScene` with
    `ensure_application()` / `start_quick_backend()`. Their manifests report the started API (Vulkan) and
    `render_loop: threaded`; `surface_material_capture` now starts on Vulkan, as its scene already could.
- **Measured, old GL foundry against the new one** (the old file copied aside from `HEAD`, same families): clocks,
  weather, media, gmail, system audio OSD, reddit, steam, the spectrum card and `visualizer_spectrum`: same size,
  at most 5 levels apart. `borderless_on`: 580 pixels (0.06 %) differ by more than
  8, up to 118, scattered along the card's edge and corners (looked at: same picture). The two smokes: five cases
  each, same sizes, at most 8 levels apart (22 on one Achievement Pulse case; under 0.01 % of its pixels above 8).
  `surface_material_capture --smoke` ran clean on Vulkan.
- The shipped `manifest.json`'s `generation` labels ("hidden Windows-QPA QQuickRenderControl worker") are shipped
  assets and stay until the next onboarding media change; they no longer describe the host.

### Phase 2, batch 4b (20 Dec)

From the audit of batch 4. Each behaviour change was seen failing first under a copy-aside control.

- **`NativeHiddenScene` is the kept host's resident while it lives** (`native_capture.claim_hidden_host`, now with
  `timestamps` for `--cost`; released in `close()`). A capture that would remake the host under it
  (`reserve_hidden_host`) is refused with "holds a resident scene" at the request, not a closed-host error at the
  scene's next frame. A second scene waits for the first. `tests/test_native_hidden_scene_resident.py`.
- **`card_surface_capture`** draws each mode's frame before its scene exists (`render_visualizer_bars`). Its report
  skips only a mode the capture seam refuses (`PreviewCaptureRejected`) or whose route the process's API cannot draw
  (`NativeRouteFailed`, new in `native_capture`: Extruded Bubble on its OpenGL pin, which the old bare `except` also
  reported as "skipped"); any other failure raises. `tests/test_card_surface_capture_bars.py`.
- **The foundry's bars are run-scoped** (the module-level `_CARD_SNAPSHOTS` is gone; the build passes the card's
  snapshot to its one builder). The generator's `GENERATION_LABELS` describe the native host and the transitions
  worker is `--transitions-worker` / `"transitions"` (was `--gl-worker` / `"gl"`). The shipped `manifest.json` and PNGs
  are untouched (media changes are proposed first): its labels stay stale until the next regeneration, and the test no
  longer pins them.

- **After the audit of 4b and 5 (20 Dec):**
  - `NativeHiddenScene` releases its claim when construction fails and when any `close()` step raises (try/finally).
    A resident whose host was closed elsewhere counts as released (`reserve_hidden_host`).
  - `card_surface_capture` skips only `extruded_bubble` (`API_BOUND_MODE`) when a route fails; any other mode's
    failed route raises.
  - `owner_worker_gate` names a clip too short for its script (`ClipTooShort`) instead of `StopIteration`.
  - The `native_core` fixtures fail where the core is expected (both lanes hold one), never skip.
  - **Never run `onboarding_preview_foundry.py --assemble-manifest` on the shipped folder:** it rewrites the shipped
    `manifest.json`, whose `generation` labels the generator now writes new (a media file, proposed to the operator
    first).

### Phase 2, batch 5 (20 Dec)

- **`owner_render_parity`'s worker comparison draws on Vulkan.** The recipe's premise ("it refuses Vulkan") was only
  the tool: its scene is `HiddenDisplayHost`, the native core's host on the process's API since Phase 1, so
  the comparison needed a Vulkan process and nothing else. `--api` now defaults to Vulkan for it too (the native
  compare's default is unchanged); the process is configured with the product default and starts the backend, and
  `--api opengl` keeps the fallback. Control: the old tool refuses `--api vulkan` for it. All nine modes, variant a,
  `single` sampling, on each API: identical paths (0 frames, 0 pixels, 0 levels) and identical logical digests, the
  worker path on the worker, the repeat control and the Slider control as before; the report names the API
  (`graphics_api`). `tests/test_owner_render_parity_vulkan.py` pins that the worker comparison is not refused.
  Not run: `product` sampling and variant b (judged by the same gate, different settings only).
- **Left, with the measured reason:** the native compare's own Vulkan host (`VulkanNativeSceneMirror`, `_VulkanHost`:
  a process on OpenGL with the module's own host). Its accepted baseline hashes (`native_render_parity.json`) were
  drawn by that host, so moving it onto the process's host is a re-baseline, which is the last resort.
- **The deletion pass found nothing to delete.** A scan of the tool modules batch 4 and 5 touched
  (`expanded_visualizer_evidence`, `surface_material_capture`, `onboarding_preview_foundry`,
  `native_transition_capture`, `owner_render_parity`, `_native_snapshot_capture`, `card_surface_capture`) found no
  top-level function or class without a reference; the GL hosts that were left (the foundry's, `left_gl_errors`, the
  PyOpenGL readbacks) went in Phase 1 and batch 4. The remaining `QOpenGLContext` / `backend="opengl"` users are the
  "GL by contract" list, `card_surface_capture` and `conventions_identity` (named above) and the Python GL renderers'
  tests (their subject, on GL contexts of their own). The suite itself runs on Vulkan since 20 Dec (below).

### The in-process suite on Vulkan (20 Dec)

- **`tests/conftest.py` names no backend.** At `pytest_configure` it configures the product default (or the run's
  `--graphics-backend`, the product's switch), makes the `QApplication` and calls `start_quick_backend()`: the core
  starts once a process, on every platform (Linux's own core-loading fixture went with it; the Linux lane on Vulkan is
  not yet run).
- **A test's own Qt Quick window is hosted on the core** by `tests/_invisible_windows.keep_off_screen` through
  `bootstrap.host_quick_window`, which now hosts a window once (a product window that hosted itself keeps its host).
  Unhosted, a shown window hung the process in `processEvents` on Vulkan.
- **About 56 hosted windows a process** (one Vulkan device each; the 57th `vkCreateDevice` failed with -3, destroyed
  windows free theirs): `conftest.py` collects retired windows between tests once more than eight are hosted, and
  deletes every Quick window at the session's end (left to finalisation, each such process exited with 0xC0000005).
- **No file needs an OpenGL process:** each check whose subject is the fallback already starts its own OpenGL child or
  GL context (the "GL by contract" list above), so the suite has no OpenGL batches. `--graphics-backend=opengl`, the
  product's switch, still runs a deliberate OpenGL process.
- **The six `qtquick_*_smoke.py`** (and Media, Achievement Pulse) moved to `NativeHiddenScene` in batches 2 and 4.
- **Stale tests rewritten, not product code:** the core-less display's contracts take `core_less_display`; the
  OpenGL-made stores' compares and the backend-availability control state their run (`run_on("opengl")`); the
  retirement bar counts only its own scene's objects; the live-pixel harness waits for the wallpaper's drawn fade.
- **Slices run (`--chunks 8 --jobs 2`):** the 334 Qt Quick, native and GL files (with the eight standing guards) went
  from 63 failures, four batches crashing at exit and one batch timing out (a hang) to two of 4,990: the finding below
  and `test_studio_chrome.py::test_chrome_paints_once_and_idles` (one evaluation more than its settle under the parallel
  load, green alone and in the two runs before). The 138 files that read the backend's abilities went from one failure
  to none. The wide gate then ran the whole suite on Vulkan: 27 of 32 batches green; the five red batches were a
  transition capture that read a frame kept while pipelines warmed under load, and an acceptance seam's stores without
  the run's API. Both fixed, those batches' 188 files green under the same load
  (`logs/pytest_chunked/20261220_160607_0d2a9462`).
- **A capture waits for its textures (fixed 20 Dec).** On Vulkan the first Extruded Spectrum Mirror snapshot after a
  non-mirror one drew another reflection (23,767 pixels, up to 193 levels): the frame's wallpapers upload on the core's
  job queue while the record draws with the front it holds (the 1x1 placeholder), and the capture was read at that first
  draw. A capture's `DrawWatch(settled=True)` (`rendering/quick/visualizer/native_capture.py`) now counts a draw only
  once the content has no upload job in flight; a live view does not wait.
  `tests/test_capture_waits_for_texture_jobs.py` holds the rule, and `test_extruded_spectrum_studio.py`'s
  production-renderer test is the end-to-end check.

## Rules every change keeps

- **No visible window, ever.** The never-shown host only; never `d1_run` (the lead's) and never Display 0.
- **Frozen settings sources only.** Never test against presets, never test exact values (`Test_Durability.md`).
- **Linux parity.** The host code has no Windows-only path; a platform branch names why.
- **Additive is debt.** The GL host code that no caller needs any more is deleted in the same batch, not kept "for
  later".
- **Measure, don't assume.** A tool whose timing changes (a replay cost tool) is re-baselined only at the operator's
  4am window (memory: re-baseline timing).

## Done means

- No tool or test outside the OpenGL fallback's own checks builds a GL context or pins OpenGL (a target, not today:
    the named exceptions below). The named exceptions stay GL by contract: the "GL by contract"
  list above, plus `tools/card_surface_capture.py` (pinned to OpenGL on purpose; the native core's hidden host on
  OpenGL, so its Extruded Bubble card is skipped there) and `tools/conventions_identity.py`.
- The two GL hosts are gone, or remain only for those named checks.
- The chunked suite runs on Vulkan (done 20 Dec: `conftest.py` names no backend, the core starts once a process, no file
  needs an OpenGL process). Green on Vulkan (20 Dec). Box 4's test review (waste, churn, durability) is
  recorded in Hygiene.
- **The suite's wall time is part of that review (operator, 19 Dec):** 89 minutes on 19 Dec (1,473 files, 32 batches,
  two at a time, about one batch in four GPU-exclusive). Measure per test first (each batch's pytest `--durations`,
  aggregated by `tests/run_chunked.py`), then cut what proves nothing extra: whole-clip replays where a short window
  proves the same, parametrized cases that repeat one path, fixed sleeps and frame counts (they are also the load flakes
  of 19 Dec). Raised to three at a time on 20 Dec once the durability fixes held (3,164 s wall, every batch green)
  (GPU-exclusive batches stay one). Nothing is cut that is a test's only proof of a behaviour.
