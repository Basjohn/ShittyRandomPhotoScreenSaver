# R-290: A pause kept the Visualizer, and its resume's first frame carried pre-pause audio

Status: fixed by 6B-1 (14 Dec), closed by the operator 16 Dec. The first fix (below) landed and was reverted 14 Dec.

## Symptom

Two faces of one lifecycle, both in the operator's logs:

- **Memory kept while paused.** The overnight soak of `75666ae20` (`logs/evidence_chest/logs75666ae20f.zip`, a 6.6 h
  idle pause) held its running level while paused: medians of 1570 MB main-process private memory and 852 MB dedicated
  VRAM, against 1200 MB and 551 MB in the first soak's generation that was born paused (its Visualizer never drew). The
  operator's resume in the first soak took that generation from 1202 to 1568 MB and from 558 to 877 MB.
- **The first frame after a resume was poisoned.** In the short log `logs/evidence_chest/logsb27fcd8b78.zip` (both
  canaries, the engine worker), each idle-pause resume ran in this order: `Runtime unparked`; a `[SPOTIFY_VIS][LATENCY]`
  warning whose lag was the parked time (`lag_ms=67286.1` for Extruded Bubble after 67.3 s, `lag_ms=28229.2` for Bubble
  after 28.2 s); the fence's "Engine delivered fresh frame ... after reset" 11-12 ms later; and only then the loopback
  stream reopening, 16-30 ms after the unpark. Bubble's first reactive sample (`raw_energy o=0.505 b=0.394`) came from
  that frame.

## Cause

A pause only parked the Visualizer's owner (`quick_display_visualizer_owner.py`: only display power dropped anything).
Its native route (items, programs, meshes, textures and targets), its engine session and its last drawn frame all stayed
for the whole pause, and the resume unparked the same owner. The fresh-frame fence (`arm_reentry_fresh_frame_fence`)
admits the first frame committed after the unpark. On a warm session that frame was analysed from samples retained
before the pause, because no post-resume audio existed yet. The latency check classified such a carried frame as
`stale_source` only after a media playback edge, so the park's gap was reported as `severity=high`.

## Fix

Superseded 14 Dec: the fix below was reverted (its code and tests; `Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`
decision 2 keeps it as the withdrawn form, with the reason). The cause above stands. The fix is 6B-1 (decision 2,
operator 14 Dec; built 14 Dec, awaiting acceptance): a pause parks the Visualizer, frozen and visible, and ends its
engine session; every pause's end rebuilds it on a fresh session with a gentle fade. As built:
`Docs/Future_Work/Pause_Controls_and_Hidden_Work.md` section 5, the paused edge. The first fix, as first built:


`Docs/Future_Work/Pause_Controls_and_Hidden_Work.md` decision 2 (operator, 14 Dec: "All pauses release visualizer
resources (keeping the still frame capture of it)" and "Auto-pauses rebuild the visualizer to prevent first frame
poison and to get us a proper generation after that memory/resource was freed").

**Release.** Every pause (the Settings session's and every auto-pause) and the displays going off release the
Visualizer (`DisplayManager._reconcile_visualizer_release`):

1. The owner parks.
2. With the displays on, the scene takes a still of the card (`grabToImage`, fenced by a serial) and shows it in the
   card's place.
3. The owner retires through the host binding, which keeps the card's stacking reservation, so the widgets around it
   never reflow (`_retire_visualizer_for_release`, `VisualizerHostBinding.retire(keep_stack_reservation=True)`).
4. The native routes close (`release_visualizer_native_content`).

The engine worker's session ends with the owner. The in-process engine's session ends at the owner's retirement too
(`BeatEngine.end_session`, the canonical reset contract). A display-power park only releases that engine, because its
warm re-entry belongs to the fence on both paths.

**Rebuild.** The pause's end, or the displays' return, admits a fresh owner as at start-up
(`_rebuild_quick_visualizer`), so its first frame comes from a new engine session.

- The kept stacking reservation is handed to the admission's own with no reflow between.
- The still fades out under the fresh card. A still not yet taken is withdrawn, and the Settings exit's reveal shows the
  fresh card alone.

**Failure paths.**

- An owner that refuses its release is never resumed or retried. It asks for the generation's reconstruction
  (`visualizer_release_refused`), and so does an admission that raises (`visualizer_rebuild_failed`).
- During a Settings session the engine keeps that request (`engine_handlers.SETTINGS_DEFERRED_RELOAD_KINDS`) and asks
  again at the session's end (`settings_session.replay_deferred_runtime_reload`). A close that rebuilds drops it.

An open Edit session or direct gesture still holds its owner parked, and its end releases it (layout slot saves
included).

## Bar

**Tests**, each with its negative control:

- `tests/test_pause_visualizer_release.py`: the release and the rebuild, the kept reservation, the stale still, the
  Settings exit's reveal, the refused owner that is never unparked, the in-process session end against a park, and the
  slot save.
- `tests/test_visualizer_host_binding.py`: the retirement that keeps the reservation.
- `tests/test_settings_live_visualizer_presence_l3b.py`: the abandoned open's replayed reconstruction.
- `tests/test_settings_live_mode_switch_l3d.py`: the refused release.
- `tests/test_settings_exit_renewal.py`: the renewed owner's new identity.
- `tests/test_display_power.py`: the power edge's release and admission.

The related set (125 files) passed. Nine mutations of the fix each turned their test red.

**Hidden D1 runs** (frozen profile):

- `.artifacts/evidence/display/d1_run/20261214_pause_release_functional` (recorded music, Usu source): `Visualizer
  released still=True native_routes_closed=1` at the pause, and the worker's session stopped. The still held the card's
  place with no reflow. At the resume a new worker (`Worker visualizer started`) opened capture 0.8 s after it and
  started its logical runtime only then, so the fresh card's first frame was analysed from post-resume audio. No
  `[LATENCY]` warning was logged.
- Memory A/B, `performance/pause_memory/20261214_release_float_off` against `_float_off` (the same plan, paused at 1
  min, medians of 15 paused samples): the engine worker's process ends (child processes 54 against 111 MB private,
  threads 56 against 67, handles 1912 against 2132), CPU 0.7 against 5.1 % and GPU busy 0.0 against 2.4 %. Main-process
  private (969 against 961 MB) and dedicated VRAM (553 against 556 MB) do not move in a 5-minute hidden run, whose
  running level (545 MB VRAM) is already the born-paused level: the soaks' gap (about 300 MB VRAM and 370 MB private) is
  shown or refuted by the operator's next soak's paused medians (Watchlist).
