# Vulkan tool and test migration (recipe, locked 19 Dec 2026)

[Return to Small Changes box 4](../Tasks/Small_Changes.md) · Operator, 19 Dec: "lock down that tool/test recipe for when
it is time". Runs after the side-defect list and the full build, beside the settings architecture work
(`Current_Plan.md`, "Order decided 19 Dec").

## Summary

Tools and tests that still render through the OpenGL hidden hosts move to the native core's Vulkan hidden host. The work
comes in two phases, and the split between them is fixed. The lead (or the one Opus 5.5 Medium helper) moves the two
shared GL hosts and two or three dependents, writing down any change to this recipe. The Workhorse (Sonnet 5.5 Medium)
then migrates the rest in batches, from this recipe alone, and the Auditor (Sonnet 5.5 High) reads every batch.
Lifecycle code always gets the lead's review.

## Index

- [Inventory](#inventory)
- [Phase 1: the pattern (lead or Opus)](#phase-1-the-pattern-lead-or-opus)
- [Phase 2: the batches (Workhorse)](#phase-2-the-batches-workhorse)
- [Rules every change keeps](#rules-every-change-keeps)
- [Done means](#done-means)

## Inventory

The owner of the list is Small Changes box 4, "Tools still on OpenGL (survey, 18 Dec)": re-survey it at the start with
`grep -rn "QOpenGLContext\|backend=\"opengl\"\|QSG_RHI_BACKEND\|GraphicsApi.OpenGL" tools tests`.

- **The two shared GL hosts:**
  - `tools/expanded_visualizer_evidence.py::HiddenDisplayHost` (QOpenGLContext; it raises off OpenGL; pinned);
  - `tools/onboarding_preview_foundry.py`, which uses the same host, is pinned too, and pops `QSG_RHI_BACKEND`.
- **Their dependents:** the evidence and capture tools box 4 names, and the `visualizer_replay` tools.
- **Tools that pin `backend="opengl"`.**
- **Defaults to flip:** `owner_render_parity.py --api` and `bubble_particle_brightness_probe.py --backend`.
- **The in-process suite:** the tests that build either host or pin a backend.
- **`tools/gpu_present_trace.py`** reads DxgKrnl queue packets and presents, which a Vulkan saver under hardware GPU
  scheduling does not emit (19 Dec: 0.7 submissions a second traced for a 90 Hz saver; presents also sit under the
  Present keyword `0x8000000`, outside its `0xFFFF` mask). PresentMon covers Vulkan presents meanwhile.

## Phase 1: the pattern (lead or Opus)

1. **Read the Vulkan route before writing anything.**
   - `rendering/native/hosts.py::HiddenHost` is the native core's hidden host. No window is ever shown.
   - The core's readback is on the render thread, at the window's device pixels. `native/core/python/host_check.py`
     and `tools/visualizer_replay/native_stream_player.py` show it.
   - `QQuickWindow.grabWindow` deadlocks against Python render nodes and is never used.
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

## Phase 2: the batches (Workhorse)

Batches of 4-6 tools or test files, in the inventory's order. One commit per file, on the Workhorse's own branch.

1. **Replace the backend pin or host construction with Phase 1's.** Change nothing else in the file unless this guide
   says so.
2. **Run the file and its direct importers:** `tools/run_chunked.py --chunks 8 --jobs 2 --log <paths>`, in the
   background, plus `tests/test_no_visible_test_windows.py`.
3. **Fix a failure by understanding it, never by:**
   - forcing `QT_QPA_PLATFORM`;
   - `pytest.skip`;
   - loosening a tolerance;
   - a new environment flag;
   - a retry loop.
   If a failure is the product's, file it in SideDefects and stop that file.
4. **Report per file:** what changed, the tests and their counts, and anything the recipe did not cover. The Auditor
   reads each batch's diff (read only). The lead reviews any file that touches lifecycle, threads or the core.

## Rules every change keeps

- **No visible window, ever.** The never-shown host only; never `d1_run` (the lead's) and never Display 0.
- **Frozen settings sources only.** Never test against presets, never test exact values (`Test_Durability.md`).
- **Linux parity.** The host code has no Windows-only path; a platform branch names why.
- **Additive is debt.** The GL host code that no caller needs any more is deleted in the same batch, not kept "for
  later".
- **Measure, don't assume.** A tool whose timing changes (a replay cost tool) is re-baselined only at the operator's
  4am window (memory: re-baseline timing).

## Done means

- No tool or test outside the OpenGL fallback's own checks builds a GL context or pins OpenGL.
- The two GL hosts are gone, or remain only for those named checks.
- The chunked suite is green on Vulkan. Box 4's test review (waste, churn, durability) is recorded in Hygiene.
