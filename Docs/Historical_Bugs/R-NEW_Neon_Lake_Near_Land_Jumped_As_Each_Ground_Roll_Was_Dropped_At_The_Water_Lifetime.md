# R-NEW | Neon Lake's near land jumped as each ground roll was dropped at the water's lifetime

**Status:** fixed 28 Nov 2026 (Current_Plan N5.5, the terrain judder). Present since Terrain Reaction's ground pulses
(2a4ac57b, 16 Oct 2026) read the water's drawn wave records, whose 3.2 s lifetime and cap of 16 date from the first
Shockwave Grid (ef09aa53, 3 Oct 2026). Owner: `rendering/gl_programs/shockwave_grid_program.py`
(`shockwave_event_records`, `SHOCKWAVE_FADE_OUT`, `SHOCKWAVE_LIFETIME`, `SHOCKWAVE_CAPACITY`); the land's roll is
`basinGroundPulses` in `rendering/gl_programs/neon_terrain_reaction.py`. Regression bars in
`tests/test_neon_wave_fade_out.py` (all three failed before the fix: a record strength step of 1.0 against 0.05; 16
of 36 densely admitted waves drawn; the GPU land stepping 0.038 against a 0.069 roll, bound 0.15 of it). Evidence:
`.artifacts/evidence/visualizers/shockwave_grid/judder/20261128_box1/` (`before_p1`, `after_p1`: per-frame near land
heights and their summaries from `neon_lake_music_response.py heights`).

## Symptom

Operator, 21 Nov: on Preset 1, terrain near the camera jumps up or down suddenly instead of moving smoothly.

## Cause

1. The renderer draws the newest 16 events younger than 3.2 s (`shockwave_event_records`); the water and the land
   read the same records.
2. The water's crest decays over 1.1 s, so at 3.2 s it was at 5 % and its drop was invisible. The land's ground roll
   decays over 1.6 s: at 3.2 s it still stood at 13 % of its strength, and travelling at 0.55 units a second it had
   gone 1.76 units, which put it right under the camera (kicks start 0.4 to 1.1 units beyond it). The near land lost
   that height in one frame.
3. Dense music kept more than 16 waves alive (up to 18 in growingpains_triplehitbeat), and the cap then dropped a
   wave in mid-life, an even larger step.
4. The lane drives (Rise and Settle easing) are continuous and were not involved: the largest 0.1 % of near land
   steps were all pulse-led.

## Fix

A drawn record's strength now eases to zero between `SHOCKWAVE_FADE_OUT` (3.2 s) and `SHOCKWAVE_LIFETIME` (3.8 s),
so every age before 3.2 s draws exactly as before. The cap is now every wave the admission gap lets live inside
the lifetime (`SHOCKWAVE_LIFETIME / SHOCKWAVE_MIN_GAP + 1`, 43, within the 48-event ring), so no wave is dropped
while it shows. The cost of that is more waves looped per surface evaluation in dense passages: about 21 at most on
the recorded takes, against 16 before.

Heavy1, first 30 s, Preset 1, 442 near land points: the largest per-frame height step went from 0.0418 to 0.0074,
the 99.9th percentile from 0.0215 to 0.0030, and steps of more than 8 times a point's own 99th percentile from 66 to
0. Peaks are unchanged (max 0.193 both; mean 0.106 to 0.108) and so are troughs (median per-point change 0.0000).
The old deepest trough was itself a drop.

## Why it hid

- The water, where the waves were tuned, had decayed to almost nothing by the lifetime. The land's slower roll was
  added later on the same records, and nothing checked the land frame to frame where the drop landed.
- A test train ordered newest first made the old cap keep the oldest, faint waves, so a Water Reaction test compared
  against a nearly calm lake. That test now measures the control on the calm lake itself.

## Lessons

1. When a slower consumer reads a faster consumer's records, the records' lifetime must suit the slowest one, or end
   in a fade.
2. A cap below what the admission rule can produce is a drop in waiting; size it from the rule.
