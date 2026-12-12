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

The owner of the rule is `rendering/quick/scene3d/waveform_prefetch.py` (module docstring): the floor maps are prepared
once per process (`remember`/`prepared`; a finished decode is kept even when its request was dropped meanwhile) and
`waveform_plan.floor_images` returns the kept maps with no decode. `native_route._shader_pack` reads each file once per
process; `_prepare_waveform`'s pool work builds Waveform's program once so the packs are in memory before the GUI
thread's own build. The owner (`quick_display_visualizer_owner.configure`) starts the preparation for the first mode, not
only at activation requests. Shaders and pixels are byte-identical (same decode, same files).

## Bar

`tests/test_native_waveform_route.py`: prepared maps equal the synchronous decode, no second decode on the GUI path, a
fill that finishes late is kept, the packs are read once and the pool's work warms them (each fails on the pre-change
sources). Canonical Waveform L identical.

Trade: about 25 MB of floor maps stay held for the process once Waveform has been prepared (before, the maps were
dropped once uploaded).
