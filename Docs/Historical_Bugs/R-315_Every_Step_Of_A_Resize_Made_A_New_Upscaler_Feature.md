# R-315: every step of a resize made a new upscaler feature (2026-12-24)

**Status:** [~] built and measured with ABI 89, the module with the last correction is not run yet
(`native/core/src/scene_upscale.{h,cpp}`, `mode_content.cpp`, `native/core/shaders/upscale_fade.comp`,
`rendering/quick/bootstrap.py::report_upscalers`). Regression: `tests/test_native_upscale_step.py` (the rule, without a
GPU) and `tests/test_eb_whole_scene_upscale.py` (on the card).

## What was seen

With DLSS or FSR as the Render Method, a drag at a card's corner or the wheel stuttered: each step cost 36 to 39 ms with
DLSS and 22 to 27 with FSR, where Native took 7 to 8. Found by the [audit of the
core](../Audits/Code_Audit_Native_Core_2026-12-24.md) (findings 1 and 9) and measured before anything was changed.

## Causes

1. **A feature belongs to one size.** The core made a new one whenever the size of the card or of the scene differed
   from the last record's. In a drag that is every record, on the render thread.
2. **A refusal was not remembered.** Where the method gave no feature (no card memory left, a size it does not take),
   the next record asked again, and the one after, and no log line said so.

## The fix

- **A size has to hold first.** `UpscaleRule` lifts the scene (the plain stretch that is shown while DLSS starts) until
  the card has kept its size for 250 ms, then one feature is made. A clock and not a count of records: a wheel's notches
  come 50 to 200 ms apart. Where a drag comes back to the size it left, the feature still held is used again.
- **The method fades in.** Its first picture has a history one frame long and other edges than the lifted one, so it
  takes over in 12 records, its share and its jitter growing together.
- **A paused card finishes its picture.** It has no next frame to settle with, so it asks for its own records: until the
  size has held, the 12 of the fade and the 18 of one round of the jitter. Then it records nothing.
- **A refusal is asked for once** per method, quality and size; the scene stays lifted and `report_upscalers` logs it.

## Proof

Extruded Bubble, card 2560 x 1440, four interleaved rounds on each core
(`tools/visualizer_replay/upscale_resize_cost.py`). Other work was on the machine and Native itself was slower in the
second run, so only the ratio inside a round counts (evidence `performance/upscalers/20261224_resize_130100` and
`_134539`):

| | ABI 88 | ABI 89 |
|---|---|---|
| A drag's frame, median: Native | 6.9 to 8.2 ms | 9.1 to 10.2 ms |
| DLSS, times Native's of the same round | 4.6 to 5.5 | 0.86 to 0.96 |
| FSR, likewise | 3.2 to 3.4 | 0.77 to 0.95 |
| Features made in a drag of 40 steps and a wheel of 8 notches | one a step, by its code | none |
| The one frame that makes the settled feature | (every step) | DLSS 35 to 45 ms, FSR 11 to 14 |

**The moment the method takes over**, a paused scene, 1440 x 810 dragged to 1600 x 898, the default look, Kelp Cathedral
and Concrete Rain; every frame measured, five of each run looked at, 4x (evidence `20261224_takeover_abi89`):

- The frame before against the first one of the method: brightness at most 0.06 % apart, under 0.1 % of the pixels by
  more than 8 levels with Extruded Bubble. No frame dark, no dark edge, nothing moves by more than 0.02 px there.
- Over the fade the stepped edges of leaves and stems turn smooth without a step to be seen. While the hand moves they
  are rough: that is the lift.
- Three seconds of dragging make no feature (31 to 86 sizes); released and grabbed again after 0.15 and 0.2 s, none.
- A paused card records for 0.3 to 0.5 s, 30 times with the method, then nothing in the rest of four seconds. With
  Extruded Bubble it ends as near to its settled picture as two settled frames are to each other.
- Concrete Rain's wet street changes its glints after a resize whatever the method: it is marched again for the new
  size, a step for each published frame (`core/kept_street.py`), and Native shows the same (evidence `rain_rest.txt`).

**Without a resize nothing changed:** 12 looks of Extruded Bubble at Native, 48 frames each, are the same to the bit on
both cores, and so are 40 with FSR. DLSS does not give the same bits twice on one core, so it cannot be compared so; its
brightness is the same. The stored reactivity check of the mode has not been asked yet.

**Controls:** on the core of ABI 88 the drag test makes six features in six steps and the resting card records once
instead of 18 times or more. The refusal test fails there only because that core counts no refusals; its own control is
the rule with that line broken.

## Open

- **The first build broke three checks of the core's source.** They read text alone and had not been run before the
  commit. (1) Its list of refusals and that list's lock (`upscalers.cpp`, `g_refused`, `g_refusedMutex`) were plain
  statics, destroyed when the process ends, against the core's rule (`native/core/README.md`, "Module state is never
  destroyed"). `tests/test_native_core_host.py::test_no_module_state_is_destroyed_at_the_processs_end` said so; both are
  made with `*new` now. (2) The resting card's ask for its next record stood between the drawn record and the line that
  retires old geometry (`test_native_eb_port_core.py`); it stands after both now. (3) That ask is the second one a
  record can make, and `test_native_warm_units.py` allowed one: it now names both and wants each behind the rule that
  keeps a playing stream's cadence its own (`warmAsksNextRecord`), and fails for one that is not. Everything above was
  measured on the first module; the second is not run yet.
- The one frame that makes the settled feature is still on the render thread
  ([the plan](../Tasks/NativeCoreOneBuild.md), beside step 1).
- In the drag of three seconds single frames took 65 to 81 ms with Kelp Cathedral and 75 to 79 with Concrete Rain. No
  feature was made in them; they are not compared with Native yet.
- FSR and DLSS were seen on this machine's card alone.
