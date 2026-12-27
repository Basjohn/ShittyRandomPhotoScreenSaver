# HISTORICAL WORK: the graphics backend decision (5 Nov 2026 and its addenda)

## Summary

Why the native core exists and why it has this shape. Decided by the lead at the operator's request on 5 Nov 2026 and
amended until 17 Dec. The core is built and Vulkan is the default; what is in force is in
[Guardrails](../Guardrails.md), [the core's decisions](../Future_Work/Native_Core_P3_Decisions.md) and
`Docs/Tasks/NativeCore.md`. This page holds the reasons, the rejected ways and the operator's words.

## Index

- [What was decided, and why](#what-was-decided-and-why)
- [The triggers, and what fired](#the-triggers-and-what-fired)
- [Rejected](#rejected)
- [The operator's later words, and what they replaced](#the-operators-later-words-and-what-they-replaced)

## What was decided, and why

- **A native C++ render core, never Python-driven Vulkan.** Calling Vulkan or QRhi from Python per draw would be worse
  than the OpenGL it replaced: more calls a frame, each contending for the GIL with the logical tick, which was the
  measured bottleneck. The core records frames natively; Python only publishes frame data.
- **QRhi as the recording layer, inside Qt Quick.** Qt tracks barriers, resource lifetime across frames and render-pass
  compatibility inside its own frame, one window and scene owner stays, and one core serves Vulkan and the OpenGL
  fallback. The GIL is not in QRhi (C++).
- **What Vulkan was not expected to buy** (5 Nov): temporal upscalers smear thin lines, particles and flashes; driver
  overhead was not the bottleneck; a Python port of 31,000 lines of GL code would have bought nothing.
- **Universal, in three pieces** (operator, 7 Nov: "The Native Core and the Vulkan support once we've finished this set
  of optimization and fixes? We should have it be universal so we have improvements to all visualizer modes which are
  more needed than ever when it could be going fullscreen."): the engine in its own process (P2), one core for
  everything we draw, transitions included, never OpenGL and Vulkan in one window (P3), and reduced resolution for soft
  layers only (lines, dots, particles and rims stay native).
- **Upscalers** were kept possible and scoped to a mode's scene pass (operator, 7 Nov: "We also should not close the
  door on whatever small benefits FSR3+ or DLSS 4+ could give us and *where*"). Since built as a [Render
  Method](../Future_Work/Scene3D_Quality_Architecture.md#6-render-method-one-reconstruction-or-anti-aliasing-path).

## The triggers, and what fired

The core was to start on a measured trigger: a GPU budget broken at display size, the render thread starving behind
GIL-held Python, a capability the API lacked, or a driver blocker. By 7 Nov starvation was met (the Waveform tick held
the GIL 67-75% of the time, 7.5 ms median live against 1.5 ms of its own work) and the GPU budget was close (Extruded
Bubble 8.2 ms at display size under load).

## Rejected

- A Vulkan backend driven from Python, and a hand-rolled Vulkan application outside Qt Quick.
- Whole-frame upscaling; FSR 1 on the whole picture (operator, 5 Nov: "smeary and ugly").
- A lower tick rate with interpolation: it moves transients, so reaction is lost.
- Second choices not taken: per-mode GPU simulation (only where a profile shows it), compiled hot loops (if the worker
  process were rejected), free-threaded CPython (a spike only).
- Keeping the Python OpenGL renderer beside the core.

## The operator's later words, and what they replaced

11 and 12 Nov:

"Vulkan is not the fallback backend, it needs to be the front strong stable
face." "We are a custom OpenGL and Vulkan Pipeline. Vulkan goes through QRhi from your suggestions but it should
still be Vulkan. If we rely on QT then we run into other issues no?" "We want the best native core with Vulkan
support we can muster, no shortcuts only smart low limitation direction with high potential ceilings. Async
compute would be very useful for things like GIL contention, Transitions and Visualizers firing at the same time
or other calculations but ultimately I leave it to you to get us to Parity+ with an emphasis on the plus." "Don't
strictly build primitives when they have a consumer, we like to open potential. High potential primitives should
be built regardless, low potential only when a consumer."

That replaced "a raw pass is Vulkan-only" (both backends then drew the same pixels) and "Qt Quick owns the device" (the
core makes it, D6), and admitted async compute without waiting for a consumer (D9).

23 Nov: new modes after parity may be Vulkan-only. The same day, SMP moved behind the new art and a programme of product
improvements; he readmitted it on 23 Dec.

17 Dec:

"Vulkan is the primary, OGL is only a fallback for everything new we skip OGL. Only keeping it alive and
stable as an existing fallback. We do not let OGL hobble us and make full use of Vulkan and the native core for best
fidelity and performance."

That is the rule in force: everything new is Vulkan's, OpenGL is a fallback kept working.

The order of new modes that stood here (Melt Pool, then Concrete Rain) is superseded: Concrete Rain is built and Melt
Pool is deferred.
