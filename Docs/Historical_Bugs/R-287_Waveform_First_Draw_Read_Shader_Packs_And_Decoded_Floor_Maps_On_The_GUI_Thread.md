# R-287: Waveform's first draw read its shader packs and decoded its floor maps on the GUI thread (0.39 s)

Status: Fixed on the 13.2t branch (12 Dec), not accepted until the lead re-measures on a calm machine.

## Symptom

Waveform only (Feeds off), the GUI thread stalled 0.39 s when Waveform first drew (R-283's audit, GUI-thread stacks):
- `native_route._shader_pack` (reached from `waveform_program`, `_program`, `settings`): about 35 `.qsb` files read from
  disk one by one, every call;
- `waveform_plan.floor_images` -> `_decode_floor_images` -> `slope_pixels` (reached from `native_route.waveform_resources.send`):
  the albedo, roughness and height maps decoded and the height's slope baked in numpy.

## Cause

Step 6 (8 Dec) had moved the floor decode to the pool, but only as a reservation started by an activation request
(`native_route.prepare_mode`): a mode that was already the first mode (the Studio's preview, the saver's start) had no
request, and a send that overtook the pool's queue decoded itself. Nothing was ever kept: a second send (a new floor
key, a lost texture, a second display) decoded again. `_shader_pack` had no memory at all and no preparation.

## Fix

The owner of the rule is `rendering/quick/scene3d/waveform_prefetch.py` (module docstring). The floor maps are
prepared on the pool before their first send and kept only while a Waveform consumer exists: a native item holding
Waveform's resources (`native_route._ModeContent`; the active mode on a display, the Studio's preview) acquires before
its send and releases when its program changes to another mode, its route binds another content kind, or it closes
(`NativeVisualizerRoute.close`: owner retirement, the Studio closing; a weakref finalizer is the backstop). The last
release drops the maps (about 25 MB); the next activation request prepares them again on the pool
(`native_route.prepare_mode`). `waveform_plan.floor_images` takes the kept maps with no decode.
`native_route._shader_pack` reads each file once per process (Waveform's 592 KB of packs, no pixels), and
`_prepare_waveform`'s pool work builds the program once so the packs are in memory before the GUI thread's own build.
The owner starts the first mode's preparation at configuration on both engine paths (`_prepare_first_mode`: the
worker path returned early before; its draw is on this GUI thread either way, the engine worker only publishes
frames), and releases it at retire if never taken. Shaders and pixels are byte-identical.

## Bar

`tests/test_native_waveform_route.py`, each with a negative control seen failing (the keep-until-release line, the
worker path's call, the hold in `_resources_for`, the release on a program change, each removed in turn): prepared maps
equal the synchronous decode with no second decode; nothing kept without a consumer or from a dropped request; maps go
when the last of two consumers leaves, re-entry decodes on a pool thread and the item's send decodes nothing on the GUI
thread; the route's close releases; the worker-path configure prepares the first mode; the packs are read once and
warmed by the pool. Canonical Waveform L identical (run on the first form of the change; re-run on this one is in the
report).

Limit: a texture the core finds lost after the last consumer left decodes on the GUI thread once and keeps the maps.
