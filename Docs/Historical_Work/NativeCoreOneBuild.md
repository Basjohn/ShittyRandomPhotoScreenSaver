# HISTORICAL WORK: the native core's small changes (24-26 Dec 2026)

## Summary

Everything small the [native core's audit](../Audits/Code_Audit_Native_Core_2026-12-24.md) found, built as ABI 89 to 93:
an upscaler's feature is made once a resize has stopped and a refused one is not asked for again (ABI 89), reports
nobody reads are no longer written every frame, one device admission serves Linux and Windows, the core names the limits
Python repeats, the upscaler probe has a small entry, and mesh pipelines are made ahead while the core notes and remakes
its pipelines ([shaders that prepare themselves](../Tasks/Design/Shader_Preparation.md)). No picture changed, but an
upscaled one while its card is being resized. The two open ends of the resize are boxes in [the performance
list](../Tasks/Performance.md#8v-vulkan-path).

## Index

- [The resize, measured first (24 Dec)](#the-resize-measured-first-24-dec)
- [The rule that is in the code](#the-rule-that-is-in-the-code)
- [Rejected, with the reason](#rejected-with-the-reason)
- [Proved](#proved)

## The resize, measured first (24 Dec)

Every step of a resize paid a whole new upscaler feature (about 32 ms with DLSS, 17 with FSR); lifted, a step cost no
more than Native's, so the feature is made once the size has settled
([R-315](../Historical_Bugs/R-315_Every_Step_Of_A_Resize_Made_A_New_Upscaler_Feature.md); script
`tools/visualizer_replay/upscale_resize_cost.py`, evidence `.artifacts/evidence/performance/upscalers/`). A drag's
median is 0.86 to 0.96 of Native's with DLSS since (4.6 to 5.5 times before).

<a id="beside-step-1"></a><a id="step-2-facts-are-plain-fields-and-state-makes-the-json-finding-8"></a>
<a id="step-3-one-admission-on-both-systems-finding-16"></a><a id="step-4-the-core-names-the-limits-python-repeats"></a>
<a id="step-5-the-upscaler-probes-own-answer-finding-17"></a><a id="step-6-the-small-ones-finding-18"></a>

## The rule that is in the code

`UpscaleRule` (`scene_upscale.h`, tested without a GPU): a new size waits 250 ms without another one (a clock, since a
wheel's notches come 50 to 200 ms apart); a content's first size, another method at the card's size and a take wait for
nothing; a refused size stays lifted until method, quality or size changes; the method takes over in 12 records by a
fade (`upscale_fade.comp`), since its edges change at once otherwise; a resting card asks for records until it is sharp.

## Rejected, with the reason

- A view kept under `globalResourceId()`: a resize keeps a texture's id, so each view keeps its owner's object number.
- A failed instance list going on with none: it refuses the instance, so a start turns to OpenGL with its reason.
- A kept `QVulkanDeviceFunctions` for our barriers: microseconds, and a pointer kept past its device is a crash.
- Holding a failure for ever in the latch: tried at once with other inputs, then three times some four seconds apart,
  then once a minute (`ContentLatch`, `stream_source.h`).
- A list compile writing the modes' cache file: the next start throws away a file over 32 MB. A list compiles on a
  device object of its own that keeps none.
- A recipe from outside believed about its own shaders: entry points, capabilities and limits are read from the code.

## Proved

On the 4090 and in Debian (26 Dec): device loss, latch, job service, mesh and composite checks, and 91 frames of each of
the ten modes the same bytes on ABI 89, 90 and 91. A cold first start of Rain Slick held the window's thread 335 ms at
the longest with ABI 91 and 49 ms with ABI 92: all 16 long compiles ran on the compile threads. The door's rounds are in
`pipeline_door_check.py`.
