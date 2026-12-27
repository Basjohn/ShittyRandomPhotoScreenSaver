# R-320: the interface's thread had no turn left for Rain Slick's pictures (2026-12-27)

**Status:** [~] Fixed 27 Dec 2026 (`rendering/gl_programs/stones.py`, `core/ribbon_continuation.py`,
`core/visualizer_engine/native_schema.py`, `waveform_native_schema.py`, `waveform_native_names.py`,
`rendering/quick/visualizer/implementations/waveform_ribbon.py`). Since the stones came (22 Dec). Regression:
`tests/test_native_waveform_route.py` (what a picture asks of the thread, counted in calls),
`tests/test_ribbon_continuation_culling.py`, `tests/test_visualizer_engine_native_schema.py`,
`tests/test_waveform_pass_values.py`.

## What was seen

At 4K the real app drew 49 pictures a second of Rain Slick while the music's side ran at 90; Canopy Cut, as heavy for
the card, kept 87. The card was a third busy at half its clock.

## Cause

The interface's thread takes each picture of the music's side, works out what the core needs for it and then asks Qt for
a frame. Qt delivers that request on the same thread, in a later turn. For Rain Slick the working out took 7.9 ms
(median) on a quiet PC and 9.7 to 10.8 on a busy one, so the next picture's wake-up was due before Qt's request got its
turn: two pictures, one frame.

5 ms of it was `stone_tiles`, which finds the ground's tiles in view: some 6,000 steps in Python for every picture, with
the same answer as long as the camera holds. Only a preset with stones asks for it, hence this one alone. The rest was
Waveform's record, 2.65 ms, written number by number.

The low clock followed from it: a card that draws half the pictures saves power. It was named as the cause once, in the
page of the first measurement, and that was wrong.

## The fix

The tiles are found in one go and the last camera's answer is kept; the record's camera is kept likewise, its bounds are
worked out in plain numbers, and every mode's record is written with one call. Every value is the same to the bit. A
picture asks 1.8 ms now, and Rain Slick draws 89 a second.

## Lesson

Pictures can be missing with both the card and the processor far from full: one thread that needs most of a picture's
time is enough. Look at the time between a picture's arrival and Qt's request for it before looking at the card.
