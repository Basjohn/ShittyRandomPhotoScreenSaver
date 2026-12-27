# HISTORICAL WORK: tools and tests moved to the Vulkan hidden host (19-20 Dec 2026)

## Summary

The operator, 19 Dec: "lock down that tool/test recipe for when it is time". Tools and tests that rendered through the
OpenGL hidden hosts were moved to the native core's Vulkan hidden host (`rendering/native/hosts.py::HiddenHost`), in two
phases: the two shared hosts and a few dependents first, then batches from the written recipe, each batch audited and
lifecycle files read by the lead. Done. The traps of the hidden host that still bind are in [the worktree
rules](../Guardrails/Agent_Worktree_Rules.md).

## Index

- [What was done](#what-was-done)
- [Rejected ways](#rejected-ways)
- [Where one would go on](#where-one-would-go-on)

## What was done

`HiddenDisplayHost` (`tools/expanded_visualizer_evidence.py`) claims the owner's one kept native host as a resident
scene, so one display lives at a time and two take turns; `onboarding_preview_foundry.py` got `NativeHiddenScene`; the
settings, evidence and replay tools and the in-process suite followed in batches 1 to 5. A dependent changes only its
backend pin. Evidence: `.artifacts/evidence/architecture/vulkan_tool_migration/`.

## Rejected ways

`QQuickWindow.grabWindow` blocks the GUI thread holding the GIL and hung where Python drew there: never used (the core
reads back on the render thread). A failing file was never mended by forcing `QT_QPA_PLATFORM`, skipping, loosening a
tolerance, a new environment flag or a retry loop.

## Where one would go on

`tools/gpu_present_trace.py` reads DxgKrnl queue packets that a Vulkan saver under hardware GPU scheduling does not
emit; PresentMon covers Vulkan presents.
