# R-296: the Studio preview stood still after an edit, and for two frames on every loop

Status: fixed 16 Dec; measured in the real Studio window on Display 1 (hidden, 4K, 150 %).

## Symptom

- Operator: editing Waveform's Pulse Speed while the Studio plays freezes the preview (about two seconds).
- Found while reviewing the clip loops: in every mode that replays recorded answers the picture repeated two frames just
  before the wrap and then moved twice as far.

## Cause

- **The edit.** The exact history at a moving instant exists only by replaying from the start of the pass. The 7 Nov fix
  restarted the pass instead of chasing the instant, which still replayed the clip's 2 s lead-in under the frame budget
  and threw the music back to the start. The first edit also resized the preview: the "Modified" mark appeared, the
  header wrapped, and a new extent retires the history.
- **The loop.** `Cycles` built all of the next pass's ticks (about 1,200) at the first read: 11 ms in one step, over the
  8 ms budget, so the replay reported itself unfinished and the transport held a frame. The hold dropped its wall
  reference, so the frame after it stood still as well.

## Fix

- While playing, an edit is applied to the running history, which plays on (`exact_replay.PassRestart._plays_on`); the
  next paused edit, seek or longer step is exact again. "Modified" always has its room.
- A later pass's tick is built when it is first read. `StudioTransport.hold` keeps its wall reference.

## Proof

`tests/test_studio_change_while_playing.py` (every Studio family), `tests/test_studio_header_layout.py`,
`tests/test_studio_clip_loop.py` (`test_the_wrap_builds_only_the_ticks_it_plays`, `test_a_held_frame_costs_only_itself`).
Playing at 4K, the Pulse Speed edit takes 94 ms over 2 frames with no gap
(`.artifacts/evidence/studio/harness/20261216_pulse_playing/`). Pictures across the wrap: no repeated frame in Waveform,
Spectrum, Spline Curve or Oscilloscope (`.artifacts/evidence/studio/clip_loop/20261216_clip_loop/`).

## Lesson

Comparing the evaluator's states across the wrap passed, because the states were right and only late. A check for a
smooth preview has to watch the presented frames, and a timing run has to press Play: the 12 Dec receipts timed a paused
Studio.
