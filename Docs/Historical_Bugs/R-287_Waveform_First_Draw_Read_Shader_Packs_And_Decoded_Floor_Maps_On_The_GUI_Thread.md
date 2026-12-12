# R-287: Waveform's first draw read its shader packs and decoded its floor maps on the GUI thread (0.39 s)

Status: Fixed on the 13.2t branch (12 Dec), not accepted until the lead re-measures on a calm machine.

## Symptom

Waveform only (Feeds off), the GUI thread stalled 0.39 s when Waveform first drew (R-283's audit, GUI-thread stacks):
- `native_route._shader_pack` (reached from `waveform_program`, `_program`, `settings`): about 35 `.qsb` files read from
  disk one by one, every call;
- `waveform_plan.floor_images` -> `_decode_floor_images` -> `slope_pixels` (reached from
  `native_route.waveform_resources.send`): the albedo, roughness and height maps decoded and the height's slope baked in
  numpy.

## Cause

Step 6 (8 Dec) had moved the floor decode to the pool, but only as a reservation started by an activation request
(`native_route.prepare_mode`): a mode that was already the first mode (the Studio's preview, the saver's start) had no
request, and a send that overtook the pool's queue decoded itself. Nothing was ever kept: a second send (a new floor
key, a lost texture, a second display) decoded again. `_shader_pack` had no memory at all and no preparation.

## Fix

The owner of the rule is `rendering/quick/scene3d/waveform_prefetch.py` (module docstring, exact statement). In short:
- The floor maps are decoded on the app's IO pool, requested by the owner at configuration (both engine paths) and at
  an activation request, and by any route that binds Waveform with nothing pending or held
  (`NativeVisualizerRoute._prepare_for_bind`: the saver, the Studio preview, capture tiles).
- They are kept (about 25 MB) only while a native item holds Waveform's resources (`_ModeContent`: acquire before the
  send; release on a program change, a bind of another content kind, route close, or the finalizer). The last release
  drops them; re-entry prepares again on the pool.
- An untaken reservation is dropped at supersede, at the first idle sync settling on another mode or an item taking
  over, at a display park, at retire and at the requesting route's close.
- `waveform_plan.floor_images` takes kept maps with no decode. The GUI-thread decodes left: the pool job had not started
  when the send came (the send takes the reservation over, never waits behind the queue), none was requested, or the
  kept or reserved maps were of another floor key (a key mismatch decodes here). A texture lost after the last consumer
  left decodes on the GUI thread again and is not kept.
- `native_route._shader_pack` reads each file once per process (592 KB, no pixels); `_prepare_waveform`'s pool work
  builds the program once so the packs are in memory before the GUI thread's own build.
Shaders and pixels are byte-identical.

## Bar

`tests/test_native_waveform_route.py`, each with a negative control seen failing: prepared maps equal the synchronous
decode with no second decode; nothing kept without a consumer; maps go when the last of two consumers leaves and
re-entry decodes on a pool thread; route close and a bind of another content kind release; a Studio-route bind of
Waveform submits the pool preparation and its first send decodes nothing on the GUI thread; the worker-path configure
prepares the first mode; the owner's first reservation is released when its first mode settles or parks. Canonical
Waveform L identical.
