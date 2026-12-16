# R-294: a pause, dark displays and Settings collided at the wake or the close

Status: fixed 16 Dec and closed by the operator; hidden tests, and real runs on both displays' full-size windows on a
private desktop. The MSI's own power button and a wake from Windows' own display timeout are Watchlist entries. The work
and its commits: `Docs/Historical_Work/Pause_Wake_And_Settings_2026-12-16.md`.

## Symptom

- Operator: Settings opened over a pause and closed again left PAUSED up and no Visualizer.
- Operator: clicks passed through PAUSED to what lay beneath it.
- The waking key or click also acted: it resumed, or reached a card.
- After a wake the Visualizer's old frame stood still, then cut to nothing before the new one faded in.
- A generation built under a pause had an empty Visualizer card for the whole pause.
- An AUTO-PAUSE deadline passed in the dark resumed everything and paused it again about 1 ms later; a monitor that
  slept was taken for a lost one, and the wake showed PAUSED.
- Feeds and providers kept working in the dark, though a pause stopped them.

## Cause

`engine/pause_owner.py` was sound: one place, reasons that compose. What hung below it was not. A pause, the displays'
power and a Settings session each had a mechanism of its own, written without the others, and each edge was judged
after the next had already been applied.

## Fix

- One rule for hidden work, `PauseState.work_held`: paused for any reason, or dark; caught up once at the end.
- Settings takes an earlier pause over (`PauseOwner.set_reason`), so its close is the resume. Minimize and the displays'
  power stay.
- What is due in the dark is decided before the wake is applied (`AutoPause.settle_before_wake`); a display lost there
  is judged once the displays are back.
- The waking input only wakes (`rendering/runtime_input.py`), and PAUSED takes every click (the shield).
- A pause with nothing to freeze is owed one frame (`OwedFrame`), given up after 1.5 s on a window that draws nothing.
- The card is hidden as the displays go dark, so the return has no old frame to cut.
- PAUSED lifts on the renewed Visualizer's first frame, or after 3 s.
- The Visualizer's park has its own module and named states (`widgets/spotify_visualizer/visualizer_park.py`). It had
  borrowed the crash recovery, so a renewal that threw turned the engine worker off for the run.

## What misled

- "A 72.7 ms gap at each resume" was no stall: while paused only Float draws, about every 70 ms. The HUD lines before
  the resume carry the same figure.
- The one real stall (156 ms) came from a park that dropped the first mode's map preparation; the renewal never asked
  for it again, so the first draw decoded the maps on the GUI thread.

## Tests

`tests/test_pause_owner.py`, `tests/test_auto_pause.py`, `tests/test_display_power.py`, `tests/test_waking_input.py`,
`tests/test_paused_click_resume.py`, `tests/test_paused_resume_glow.py`, `tests/test_settings_paused_overlay.py`,
`tests/test_visualizer_pause_session_renewal.py`, and `tests/test_settings_live_visualizer_presence_l3b.py`
(Settings over a pause with the real Visualizer). Run against the old code, the new cases fail.

An independent audit (16 Dec, `fd89ff881^..6e05d2a48`) found no defect: 50 random orders of a pause, the dark and a
Settings park on the real owner, on the engine worker and in process, each ended running or parked as its reasons say.

## Real runs (16 Dec)

The saver from source on a private desktop, its windows on both displays, the TV really taken out of Windows' desktop
for 8 s where a loss is named (`tools/d1_run.py`, `tools/display_control.py lose`). Evidence:
`.artifacts/evidence/display/d1_run/20261216_c4_*` to `20261216_c10_*`.

- Settings over a pause, then a plain pause and resume, on Spectrum, Oscilloscope and Waveform Ribbon: nothing paused
  afterwards and the Visualizer moves. The Ribbon, whose maps caused the 156 ms stall, never kept a published frame
  waiting longer than 14 ms; its longest step (57 ms) is the one collection at Settings' close, made before the resume.
  After Settings PAUSED stays until the exit reveal's glow and lift have run, about 7 s from the close; that is its
  design, not the fault.
- Clicks, a double click and a middle click under PAUSED reached nothing; the same double click without a pause asked
  for the next image. The key that woke the displays did nothing else.
- A wake under a pause started no provider. The resume refreshed Gmail, which was due, and only re-armed the two Reddit
  cards, whose posts were fresh.
- The console dark, the TV lost and back, the wake; and the same under a pause: both rebuilds in the dark, none after
  the wake, no pause of its own, PAUSED over a full picture where the pause was the user's.

They found three faults no hidden test had:

- **Hover passed through PAUSED:** a card beneath glowed and offered glyphs that took no click. The shield blocks hover
  now (`pausedShieldHover`).
- **A card built in the dark was missing at the wake,** then all there at once after a second. C7 hid the card that the
  dark parked; one built there had never committed a presentation. It stands empty from the first lit frame now
  (`_stand_empty_in_the_dark`).
- **Two false ERRORs:** a display Windows took away, and a decode that outlived its runtime. Neither is an ERROR now
  (the second logs its task as cancelled, a WARNING).

`d1_run`'s `dblclick` step had never been a double click (both presses in one millisecond, which Qt reads as two
clicks), so an earlier pass of it proved nothing.
