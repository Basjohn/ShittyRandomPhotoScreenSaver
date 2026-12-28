# N6.3 · Smoke

## Summary

Smoke Signals was Waveform's Preset 13 until 27 Dec 2026, when the operator had it taken out; its values are in Git
(`git show 0a1c25f79:presets/visualizer_modes/waveform_ribbon/preset_13_smoke_signals.json`). The new design is
[deferred](../../../Future_Work.md#primitives-after-the-ice-deferred-27-dec-2026) (operator, 27 Dec 2026) and has no
builder. **Main still has the first design** behind the Studio's Smoke switch, off in every preset. The operator refused
it on 22 Dec: "Generally very unappealing visually, I'd suggest a complete redesign. Both the smoke effect is poor and
pixelated, the ribbons are again jerky/blocky and not smooth and the novelty of the effect is not truly felt." The
ribbons are smooth since 23 Dec. A second design for the smoke was built and refused beside [its
plate](#smoke-signals-composition); a third is drafted and was never compiled. Nothing here is work until the operator
takes it up again; the page is all a new builder needs: what is wanted, what failed and why, and how to begin.

## Index

- [What is wanted](#what-is-wanted)
- [What was tried, and why it was refused](#what-was-tried-and-why-it-was-refused)
- [Where everything is](#where-everything-is)
- [How to begin](#how-to-begin)
- [How the draft works](#how-the-draft-works)
- [Learned about the engine and the cost](#learned-about-the-engine-and-the-cost)
- [What remains](#what-remains)
- [Smoke Signals composition](#smoke-signals-composition)

## What is wanted

The lead's direction of 23 Dec, in short; the plate is the bar.

- **Few sources.** Two or three plumes on the wave's highest crests, clear night between them. Never smoke along the
  whole wave.
- **A hit is a puff.** It leaves its crest at once and rolls up from the flow, brighter, thicker and rounder the
  stronger the hit is, clear of the crest within .4 s. Between hits a thin thread, which the voice bends and thickens.
- **It rises.** Fast at first, then slower; it leans, winds into one or two large spirals high in the picture and is
  gone before the edge.
- **Thin, almost clear sheets,** three or four over each other. They shine only where they fold or are seen edge-on, in
  hair lines of uneven width that break off and never run side by side. No dark contour anywhere.
- **Room.** The wave stands low enough to leave the upper 40 % of the picture to the smoke.
- **Colour by age,** not by place: peach at the crest, then coral, then lavender.
- **A floor that answers:** blurred coral and violet columns, as wet asphalt gives a city at night. Four floor styles
  are there to compare ("Soft Mirror" now, "Streaks", "Light Pools", "Mirror").
- **Light and music.** Nothing leaves the wave in silence and what is in the air fades within seconds. The picture's
  light is never below idle's. A strong hit raises the smoke's own place by at least 32 L* and the picture's by 41 or
  more. No light is eased or dimmed for fear of flashes; follow the Reactivity guide.

## What was tried, and why it was refused

| Try | What it looked like | Why it went |
|---|---|---|
| First design (in main) | Sheets of triangles from two spots | "Poor and pixelated": its folds are finer than a pixel, and no beat can be read in it |
| Second, early pictures | Smooth threads drawn from the place and time each bit of smoke was born | No pixels any more, but satin or marble: even bands |
| Second, last state | The same, frayed, fading with height, each hit a glowing line in the wave's shape | Beside the plate at 2x it is agate or poured paint: broad even fills with dark contours, closed rings and eyes, shapes that do not rise, a wave that fills the picture so the smoke lies on it, colour by place, an empty floor |

**The causes, so nobody tunes values against them.** Smoke let go along both ribbons' whole edges copies the lens
between two crossing ribbons: that is where the rings come from. A grid holds one even amount a cell, so it cannot show
several thin sheets over each other: that is where the fills come from. **What was good and stays:** the clock, the way
a hit is heard (by its own jump on a fixed scale, `hit_strength`; the bus's own figure is a tenth to a third in music
and drowns), no smoke at idle, and a light that never falls below idle's.

## Where everything is

All branches are local to this machine and not pushed.

| What | Where |
|---|---|
| First design, drawn today | main: `core/smoke_sheets.py`, `rendering/gl_programs/smoke_sheets.py`, `waveform_smoke.py`, the packs `waveform_smoke*`, `tests/test_waveform_smoke.py`. (`smoke_flow.py`, in `core` and in `gl_programs`, is an early second design that nothing uses; it goes or is replaced.) |
| Second design, built, tested, measured | commit `6442a2edd`, branch `worktree-agent-ac1e7ff3132d7c9ce`; its concept is this page's text there |
| Third, a draft | branch `smoke-signals-sheets-draft`, on top of the second. Python parses; no shader was compiled, nothing drawn |
| Helpers for pictures and cost | the same branch, `tools/labs/smoke_signals/`; each says in its first line what it takes |
| Pictures of the second design | `.artifacts/evidence/visualizers/waveform/smoke_signals/20261223_motion/` and `20261223_first_pictures/` |

## How to begin

1. A branch from main. **Put the preset back on it first:** its smoke and ribbon values are in no preset of main, and
   `flow.py` below takes a preset by its number.
   `git show 0a1c25f79:presets/visualizer_modes/waveform_ribbon/preset_13_smoke_signals.json`, saved under the same
   name. Then `git merge smoke-signals-sheets-draft`. On 23 Dec five files conflicted. Main's side is right in all; only
   in `core/visualizer_engine/frame_codec.py` the two smoke names then come from `core.smoke_flow` instead of
   `core.smoke_sheets`. The branch deletes the first design's files.
2. Compile: `tools/labs/smoke_signals/bake.py`. Expect errors; it is the shaders' first time.
3. **One early picture before any polish.** `flow.py D:/Temp/Scratch/SRPSS/scratch/smoke/out/try 13 1985_loud1 1920x1080
   4 17.0,20.4,22.0`, then `plate.py` for the plate's crop over yours at 2x. Ask only: do I see a few plumes that rise,
   in clear sheets with bright folds? Try values through the environment variable `SMOKE_TRY` (four rows of four
   numbers, `waveform_plan.py`) without compiling again.
4. If yes: lower the wave in the preset, then motion over two songs, a pause and idle (`motion.py`, `moved.py`), a quiet
   song too (`nightsolong_acousticsoft1`), the floor styles, cost (`cost3.py`).
5. If the sheets fail: go back to the second design's grid, but let smoke go at two or three crests only and read it
   three or four times, each reading shifted by its own slow curl, adding light only where it folds.
6. To finish: the settings Source Place and Source Length no longer reach anything in the draft and become how many
   plumes and how wide (read the settings architecture first; default, control, Studio, presets, repair tool).
   `SMOKE_TRY` and `uSmokeTry` go. `tests/test_waveform_smoke.py` still asks for the second design's clock.

## How the draft works

Up to three plumes stand on crests of the first ribbon; the card looks for them among 128 places along it. A plume
follows its crest softly, dies out where the crest goes and begins anew elsewhere. It lets go 64 rings of points a
second and keeps 256. Each point is carried on by its rise, the wind, a curl made of two noises' crossed slopes, a
rolling ring of air for every hit (the last twelve) and slow whirls high in the picture. The draw joins the rings to
strips and adds light by how much of a sheet lies behind a pixel, so a fold or an edge-on sheet becomes a fine bright
line by itself; at the outline it ends softly within 1.4 pixels, which is what the first design lacked. There is no air
grid and no pressure step any more.

## Learned about the engine and the cost

- **Budget:** up to 1.0 ms at 4K on the 4090 if the picture earns it. The second design took .34 ms at 4K (whole preset
  4.68 ms) and .08 ms at 1080p (2.10 ms), at 2595 MHz; the first .03 ms at 4K. With Smoke off nothing may be
  dispatched, drawn or kept.
- The card's clock swings, so a cost is only worth something with the same frames drawn with and without smoke in turn
  (`cost3.py` does) and the clock beside it. Such a run goes with `run_turn.py --alone`.
- ABI 87 is enough. Compute entries keep stored images and buffers from frame to frame, and a vertex stage may read such
  a buffer.
- The scene has two samples a pixel. A bright outline needs its own soft end, or it steps.
- A slope read over two pixels of the picture (`dFdx`) breaks up into dots at a crease; read the grid to either side.
- A number that is none, once carried on, stays for ever: black blocks for the rest of the song. The first frame of a
  wave has to have its smoke already, and every step that carries something on asks the bits, since compilers drop
  `isnan`.
- Smoke is what came before. A still needs every frame of the last four seconds drawn; one frame alone shows nothing.

## What remains

- The third design: first picture beside the plate, then everything in [How to begin](#how-to-begin).
- The preset's own values (from `0a1c25f79`), seen quiet and loud, in motion over two songs, a pause and idle.
- Its cost at 1080p and 4K.

## [Smoke Signals composition](Plates/Smoke_Signals.jpg)

- Two ribbons, coral and lavender, seen from low in front; a steep fold left of the middle and a quieter return; fine
  strands, few sparks, a dark night and a wet textured floor over the bottom third. This frame first, without smoke.
- Two emitters on the rising coral fold: a broad one from its crest that arcs right and winds into one large spiral, and
  a smaller, lower one. Peach where it leaves the ribbon, lavender as it cools. Old whirls drift out of the frame.
