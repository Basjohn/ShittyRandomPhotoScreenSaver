# R-261: Native Extruded Bubble's Auto Rotate re-ran the mode's settings every frame under the GIL

**28 November 2026. Never shipped: found by N5.6's native Vulkan live check, which drew Extruded Bubble with Auto
Rotate at about 7 fps against the Python route's full rate. Fixed in Python (commit `e0b3bae56`); the settings call's
own scans were fixed in the core (commit `f8f05d4f3`, ready for build at the time of writing).**

## What happened

The native route sends a mode's settings to the core only when they change (`NativeVisualizerRoute.sync`). A settings
change is expensive by design: `composite_mode_settings` checks every name against the program, and packs every pass's
block. Expensive is fine for a Settings edit, a preset or a mode start, which happen rarely.

Extruded Bubble's settings carried the camera's pose. That is 42 members: `uViewToWorld`, `uEye` and `uSunBelow` on
every scene program, plus `uWorldToView` and `uSunScreen` on the glass, trails and specks programs. With Auto Rotate on,
the turn and tilt move every frame, so 42 names changed every frame. The rare path then ran on every published frame, on
the GUI thread and holding the GIL: about 2 ms of `settings_values` and 1.6 ms of JSON in Python, then 9 ms in the core
call. Measured offline on anything_mixed2, `mode_blocks` (which also parses the program and packs) took 40 ms median
per frame, up to 53 ms.

A second cause hid behind the first. The settings were memoised on the whole parameter set, and that set includes
`floor_snapshot`, an audio value that changes every frame. So even without Auto Rotate, the memo missed every frame,
and so did the scene memo behind it (`scene_knobs`).

The core's own cost made each miss worse. `check()`, `packSettings` and `drawSettingNumbers` asked `declares()` and
`drawNames()` for each name. Each call scans all 38 passes, and Extruded Bubble has about 937 names. The unfilled-name
part also scanned the 137 record fields for each of 1776 block members.

Nothing failed loudly. Layer L stayed IDENTICAL, because the values were right. Only the frame rate showed it.

## The fix

- **The pose rides the record.** Animation state is per-frame data, never a setting. The 42 members are mat3 and vec
  fields of the record (schema version 2), encoded from the drawn snapshot (`NativeSchema.encode_drawn`, which also
  gives `uSunScreen` the card's drawn geometry). The settings now compute only the lens: projection and tan depend only
  on field of view, aspect and aperture.
- **The memo is keyed on what the settings read.** `_ReadMemo` records which of the parameters the function actually
  read (43 names) and keys on those. Values it never reads, like `floor_snapshot`, can no longer cause a miss.
- **The core indexes the program's names once per call.** One `ProgramNames` index (declared, drawn, triggers, each
  member's passes), the record's field names hashed once, and the settings' names kept as a set. Each name is then a
  lookup instead of a scan.

Since 26 December (ABI 94) numbers alone have a short way of their own (`composite_mode_numbers`), made for what a
transition moves in every frame. A mode's animation still belongs in the record: a changed name or shape takes the
whole way.

After the Python fix, on studio_growing_pains (8 s, 586 frames): the settings were computed once in 587 syncs and sent
to the core once. Per frame, the settings call costs 0.08 ms median and the pose 0.07 ms. L stayed IDENTICAL.

## Proof

- `tests/test_native_eb_program_record.py::test_the_cameras_pose_moves_the_record_and_never_the_settings`: turning the
  camera moves only the record's pose fields and leaves the settings equal. Its control, a module that carries the pose
  in the settings, fails it.
- `tests/test_native_eb_program_record.py::test_the_settings_are_kept_until_a_parameter_they_read_changes`: a value the
  settings never read keeps the memo, and a value they read refreshes it. Its two controls fail it: a memo keyed on the
  whole parameters, and a memo blind to the parameters.
- The nearby route, record identity, arena and schema tests pass (116).
- Evidence: `.artifacts/evidence/visualizer/n5_6_eb_settings/20261128_abb1/`, with the before and after timings, the L
  output and the timing scripts.
- The core fix is timed after its build with `core_settings_cost.py` from that folder, and the live check reruns on
  Display 1.

## Rule

Anything that moves every frame (a camera pose, a time, an audio level) belongs in the per-frame record, never in a
mode's settings. The settings path is for rare changes and may stay expensive. A memo keys on what its function
actually reads, never on a whole bag of values that includes per-frame state. A per-name check over a program builds
its index once, never one scan per name.
