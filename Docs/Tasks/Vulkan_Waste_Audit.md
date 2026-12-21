# Audit the Vulkan path and the native core for waste

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

Find the work the native core does that never reaches the picture, rank it by measured cost, and take out what can go
without changing a pixel. Asked for by the operator on 21 Dec 2026, after a waste in Extruded Bubble had sat through
several rounds of timing: timers show what a step costs, never that its result is thrown away. Five parts: pixels worked
on against pixels kept, the pipeline's targets and passes, the core's processor and memory churn, its structure, and
what a future primitive must know to stay cheap. The lead audits; no agent does.

**21 Dec: closed.** Nine of eleven findings are in the core or the mode, two were measured and left (7, 8). On the card
Neon Lake costs 25-40 % less, Night Water 19, Waveform 7-11, Kelp 10, and the render thread's work a frame is a fifth to
a third of what it was, with every compared frame the same but for the grain of Neon Lake's light on the water (5). The
glass (1) the operator judged on clips: Ember Drift costs up to half as much. The lens past the frame's edge is kept in
every preset (operator, 21 Dec).

## Index

- [Rules](#rules)
- [Method](#method)
- [Checklist](#checklist)
- [Findings](#findings)
  - [Ranked](#ranked)
  - [What the fixes saved](#what-the-fixes-saved)
  - [Who gains](#who-gains)
  - [What each one is](#what-each-one-is)
  - [Looked at and left](#looked-at-and-left)
  - [Structure](#structure)

## Rules

- A finding is measured before it is ranked, and ranked before anything changes. Code that merely looks wasteful is not
  a finding (the 30 Nov audit, `Docs/Historical_Work/Native_Core_Vulkan_Audit.md`, tried several that saved nothing).
- A fix lands only when every compared frame is byte-equal and repeated timings, taken in turn, agree on the saving.
- Reactivity, the 90 Hz cadence, refresh, vsync and the pacer are off limits. Nothing here lowers quality.
- Material (operator, 21 Dec: "3 on waveform 3 from EB, 3 from Neon Lake and Preset 2 of Bubble. The rest are very light
  and closer to controls"): Waveform's presets 1, 6 and 8; Extruded Bubble's 1 (Night Water), 2 (Kelp Cathedral Soft
  Focus) and 6 (Ember Drift, all with Auto Rotate armed); Neon Lake's 1, 4 and 6; Bubble's 2. One 12 s take each of
  `cindarellaman_heavy2`, display-wide at 3840 x 2160, no upscale, on the hidden host. The settings and the script that
  records them again are kept in `.artifacts/evidence/performance/waste_audit/20261221_inputs/`.

## Method

`tools/visualizer_replay/native_pass_waste.py` plays a take to one input and draws that frame again and again. Per pass
it says how many fragments were shaded and samples kept (`count_scene_passes`, `split_scene_runs`), how many pixels of
the finished frame change when that pass draws nothing (`skip_scene_passes`), and how much shorter the frame is without
it. Many fragments and few changed pixels make a suspect. The first use of each control is checked: the split frame must
be byte-equal to the merged one, and the frame must come back the same after the last pass was skipped.

## Checklist

- [x] 1 Pixels: every pass of the ten takes, worked on against kept.
- [x] 2 Pipeline: clears, loads, stores, resolves and copies nothing needs (research 6.6's table, per target).
- [x] 3 Processor and memory: what a record does again although nothing changed; memory held for nothing.
- [x] 4 Structure: what makes waste likely or hard to see.
- [x] 5 Primitives: what a new one must know to be cheap and still look rich (operator, 21 Dec: "look for and document
  anything that a future primitive should be aware of to not be costly while still being visually rewarding").
- [x] The ranked list goes to the operator before a fix lands.
- [x] 2, 3, 4, 5 (shared corners), 6, 9, 10 and 11 landed and proved (operator, 21 Dec: "Core fixes first"): ABI 82 on
  Windows; the wiring in `tests/test_native_core_spared_work.py`, the pictures in
  `native/core/python/spared_work_check.py`.
- [x] The Linux core built with the same source.
- [x] 1: clear glass alone from Atmosphere 0.4, on the operator's word from clips of Ember Drift and Indie Gogo ("it's
  no worse at all and should be brought in").
- [x] The lens past the frame's edge, found by the operator on those clips: built for every bubble and kept in every
  preset (operator, 21 Dec: "Why would I possibly want to undo the fix?"; point 1 below).
- [x] 8: tried five ways and left (operator, 21 Dec: "the small triangles only if it is worth it"): it is not.
- [x] 5: the ground out of view is not worked out: 0.09-0.17 ms, Neon Lake 4-8 %, proved with the camera turning.

## Findings

Input 700 of each take unless a range is given, native 4K, 3D Quality VRS on as shipped, RTX 4090 at 2,595-2,775 MHz.
Evidence: `.artifacts/evidence/performance/waste_audit/` (`20261221_pass_*`, `20261221_tiny_*`, `20261221_cpu_*`,
`scan_*.json`). Whole frames: Night Water 3.6 ms (3.8-7.7 over the take), Kelp Soft Focus 3.5, Ember Drift 4.1
(4.4-10.9), Neon Lake 3.0 / 3.5 / 2.7, Waveform 1.7 / 2.4 (presets 1 and 8), Bubble 0.35.

### Ranked

Exact means the finished frame can stay byte for byte the same.

| # | What is wasted | Cost | Could save | Exact | State |
| --- | --- | --- | --- | --- | --- |
| 1 | Ember Drift and Indie Gogo shade two glass looks at every bubble pixel (Atmosphere 0.4 blends them) | glass 3.7-9.0 ms | 2.2-6 ms, a third to a half of the frame | no: a tenth of the glass changes | landed (operator, 21 Dec) |
| 2 | The render thread looks every value up by name for every pass, each frame | processor: 1.1 ms Extruded Bubble, 0.7 Waveform, 0.36 Neon Lake | nearly all of it | yes | landed |
| 3 | Extruded Bubble blurs its near layer when nothing is in it (Atmosphere 0: Night Water alone of the shipped presets) | 1.15 ms | 1.1 ms on those frames, part of it on others | yes | landed |
| 4 | Neon Lake paints its whole sky, then the lake covers most of it | sky 1.48 / 1.74 / 0.75 ms | about 0.9 / 0.7 / 0.1 ms | yes | landed |
| 5 | Neon Lake builds its whole ground four times a frame, five to twelve triangles for each one on screen, every corner up to six times | 0.5-0.65 ms | about 0.3-0.5 ms | yes | landed |
| 6 | Waveform opens and closes a run for beads that are not there; its ribbon resolve covers the frame for a fourteenth of it | 0.10 + 0.20 ms | about 0.1 ms | yes | the run landed; the resolve is not worth bounding |
| 7 | Extruded Bubble's glass resolve covers the frame for 9-18 % of it | 0.15-0.19 ms | 0.04 ms at most | yes | not worth bounding |
| 8 | Kelp and rock: small triangles, leaves shaded 1.6 times a pixel for a fifth of the frame | 1.5 ms | 0.15 ms at most, and the leaves then speckle | no | not worth it |
| 9 | Kelp's reflection cube is blurred to eight levels; its glass reads two of them, none past the fourth | 0.28 ms | at most 0.14 ms | yes | landed |
| 10 | The scene copy for glass also copies the depth, which no mode reads | 0.03-0.06 ms and 67 MB | all of it | yes | landed |
| 11 | Every run on a two-sample scene ends by merging its samples into images nothing reads before the next run does it again | 0.10-0.17 ms | all of it | yes | landed |

### What the fixes saved

The old core (f9579d0ef) against the new, both open on one machine and drawing in turn, six pairs an input, quiet, the
card at 2,595-2,775 MHz (`20261221_turns/`). All 307 compared frames of the ten takes are byte-equal, 30 or 31 a take.
Neon Lake's are held against its own packs baked again: the half Moon's fix of 20 Dec had not reached the shipped ones.

| Take | Card, ms at inputs 300 / 700 / 1050 | Less | Render thread, us a frame |
| --- | --- | --- | --- |
| Night Water | 7.02 / 3.65 / 4.98 to 6.08 / 2.62 / 3.92 | 19 % | 1,569 to 442 |
| Kelp Soft Focus | 3.56 / 3.55 / 4.24 to 3.16 / 3.15 / 3.85 | 10 % | 1,472 to 273 |
| Ember Drift | 7.66 / 4.17 / 10.92 to 7.52 / 4.06 / 10.84 | 1 % | |
| Neon Lake 1 | 2.95 / 3.08 / 2.97 to 1.88 / 1.95 / 1.89 | 36 % | 486 to 99 |
| Neon Lake 4 | 3.51 / 3.60 / 3.54 to 2.52 / 2.53 / 2.51 | 29 % | |
| Neon Lake 6 | 2.49 / 2.62 / 2.48 to 2.03 / 2.12 / 2.04 | 18 % | |
| Waveform 1 | 1.84 / 1.71 / 1.79 to 1.62 / 1.52 / 1.60 | 11 % | 962 to 180 |
| Waveform 6 | 1.83 / 1.68 / 1.68 to 1.63 / 1.50 / 1.49 | 11 % | |
| Waveform 8 | 2.51 / 2.45 / 2.48 to 2.33 / 2.26 / 2.30 | 7 % | |
| Bubble 2 | 0.40 / 0.33 / 0.39, the same | 0 | 90 to 53 |

The ground out of view came after, timed the same way (`20261221_ground/`): Neon Lake 1 1.94 / 2.00 / 1.87 to 1.85 /
1.89 / 1.79 ms, 4 2.52 / 2.50 / 2.50 to 2.43 / 2.40 / 2.41, 6 2.09 / 2.17 / 2.01 to 1.91 / 2.00 / 1.84. With it the
three stand 40, 32 and 25 % under the old core.

### Who gains

Nothing here takes an ability away (operator, 21 Dec: "I'm only making sure we do not remove anything useful"). A fix
makes a step follow what is read or drawn, and the step comes back by itself when something needs it.

- **Every native mode but Spectrum, which is hand-written C++, and every new one:** 2.
- **Any mode, in the core, as soon as it has the case:** 5's shared corners (a mesh sent with `weld`), 6's rule that a
  run with nothing to draw is not opened, 9's levels made only as far as they are read, 10, 11.
- **Built once in the core, first used by Extruded Bubble:** 3's tiles drawn only where a layer holds something. Any
  later blur, fog or frost layer can take it.
- **One mode's own:** 1, 4, and 5's ground out of view. Their lessons are in the primitive guidance.

### What each one is

1. **Two looks.** `shadeBubble` returns the clear glass alone from a point of Atmosphere on; below it each pixel also
   traces the ordinary glass (up to eight rays of eight paths). The point was 0.5, and Ember Drift and Indie Gogo stand
   at 0.4: a tenth of a look at the price of a whole one. **Landed:** the point is 0.4 (`EB_CLEAR_WHOLE`, its one home).
   Every preset follows the one setting; those two are the only shipped ones between 0 and 0.5. In turn, with the lens
   below: Ember Drift 7.52 / 4.06 / 10.73 to 4.38 / 2.99 / 5.19 ms, Indie Gogo 5.68 / 3.20 / 3.17 to 3.34 / 2.60 / 2.56
   (`20261221_glass/`). **The lens past the frame's edge.** A bubble's bent view that left the frame fell back to
   the water straight behind the pixel: a straight cut through the bubble, sharp and unbent past it. The 19 Dec fix for
   Kelp filled it only where the pixel looked up at the water surface, at 45 to 93 reads a pixel. Now every look of the
   glass fills it: the light along the frame's edges is averaged once a frame into a 72 x 22 image (`eb_frame_edge`),
   and a pixel makes nine reads of it. Clear presets cost 0 to 0.13 ms less than before the fill, Night Water 0.005 to
   0.02 more (0.5 % at most). Kept by the operator. Soft Rays and Deep Water were looked at last, turning: no cut at any
   edge (`20261221_glass/edges_presets_3_10.png`); in the original Kelp Cathedral no bubble crossed the edge.
2. **Values by name.** `packFrame` walked every field of the record for every pass, copied its name to the heap and
   looked it up: about 5,600 lookups a frame in Extruded Bubble, 5,900 in Waveform, 1,000 in Neon Lake. No figure showed
   it, since the record's timer started after it. **Landed:** `planFrame` works the places out once for a program and a
   record layout, and the frame is a list of copies: 1,109 to 16 us in Night Water, 666 to 21 in Waveform.
3. **The near blur.** In Night Water the layer held nothing but its clear at every input read from 450 to 1050, and the
   step still made two mip chains, a clip and a 64-tap gather over the frame. **Landed:** a compute entry lists the 32
   px tiles the layer's light can reach and the gather draws those by an indirect draw: none, no gather (0.87 ms at
   input 700). Vulkan, and a layer of whole tiles; otherwise the whole frame as before (`defocus_gather_whole` is the
   A/B).
4. **Neon Lake's sky.** `sky_background` was drawn first over the whole scene and erased under the lake. Presets 1, 4
   and 6 keep 22, 46 and 60 % of it. The 18 Dec reading ("measured not worth its marking") was taken while the card's
   clock ramped. **Landed:** the land's depth first, then the sky, its body and its shafts' source at the far plane
   under the depth test, none of them writing depth, so the card drops what the land hides before working on it. The
   land has covered all it stands before since 5 Nov, so no faded part of it needed proving; land that fades again would
   show nothing behind it, and a test says so.
5. **The lake's ground.** `basin` is 1,479,366 vertices drawn by the prepass, the mirrored lines, the surface and the
   skyline; 40,626 of its 493,122 triangles reach the screen at preset 1. **Landed:** a mesh sent with `weld` keeps its
   repeated corners once (267,240 here) and is drawn by their places. It costs the GUI thread 8.6 ms when the ground is
   made, where the plain copy cost 2 and making the ground itself 30. **Landed:** a corner first asks whether anything
   there could be in view (`basinUnseen`), and only then works out where the music has put the land. It tests, every
   frame and against that frame's camera, the box that holds every height the land can reach and every triangle with
   that corner; past one side of the view, the corner is left there and its triangles are clipped whole. Of the ground's
   0.14 to 0.30 ms of corner work, 0.04 to 0.09 is left. The skip on against the same shaders with it off: 236 frames,
   none different, over Auto Rotate at the lowest, highest and widest views and from a corner, both ends of the hand's
   orbit, and land painted past the lake. A check that is too greedy is seen (a control). Against the old code the
   glints of light on the water differ in their grain (at most 0.06 % of the pixels by more than 8 levels): the card
   rounds a reworked sum differently. **The holes it uncovered.** The surface was drawn where its depth equals the
   prepass's, both from one vertex stage. That held only while the driver worked the stage out alike in two pipelines,
   and with the new check it no longer did: holes all over the land. The prepass now has its own stage, set a hair
   behind (`PREPASS_BEHIND`), which also ends the risk on other cards.
6. **Waveform.** `beads` draws nothing at preset 1 and its run still loaded, stored and merged the scene. **Landed** as
   a rule of the core: a run whose passes all draw nothing, on a target already cleared, is not opened. The ribbon
   resolve's pass itself is 0.02-0.04 ms of its run, the rest being the run, so bounding it to the ribbons' rectangle
   could save no more than that.
7. **Extruded Bubble's resolve**, as Waveform's: 0.04 ms at the most.
8. **Kelp.** 975,000 leaf and 645,000 rock triangles on screen, most a few pixels. Geometry alone is cheap (0.06 ms each
   at 320 x 180); the shading of quads on their edges is not. **Tried on 21 Dec and left as it was**, Kelp Soft Focus at
   3.15 / 3.15 / 3.80 ms:
   - The rock and the stalks before the leaves: the same to 0.01 ms.
   - The leaves' depth first, then only the leaves seen lit: a sixth of the leaf shading is left, 0.15 to 0.2 ms saved
     (5 %), but leaves speckle where the two draws land a bit apart, on this very card.
   - The same with the leaves' solid middles laid a little behind them, so the picture is the same to the bit: nothing
     saved. What the leaves cost is not the light worked out for the hidden ones.
   - Half the rock's rows and columns everywhere: 0.3 ms, and the rock's relief goes soft. Its rows are a pixel tall
     only because the ground lies flat to the eye, and they carry the hills' outlines.
9. **The cube's levels.** The clear glass reads one level (`uProbeLevels - 5`) and its specks level 3, while
   `cube_prefilter` made every level from the one before. **Landed:** the step names the `deepest` level read, a value
   of the frame; the rest are made once with their texture and held.
10. **The copied depth.** **Landed:** a capture copies the depth when a pass of the program names it as a sampler, as
    colour resolves already did: no switch, setting or ABI field. The ice's refraction
    ([N6.8](Design/N6_8_Frost.md)) is its likely first reader and gets it by naming it. A test draws one program that
    reads it and one that does not.
11. **Merges nobody reads** (found while fixing 6). A run on a multisampled target ended by resolving every attachment
    the program reads anywhere, though the next run on that target does it again: Kelp's three runs made three such
    images for nothing, Night Water's and Waveform's three and two. **Landed:** a run resolves what is read before the
    target's next run, the last run everything (`resolve_every_run` is the A/B: 0.13 ms Night Water, 0.17 Kelp, 0.10
    Waveform).

### Looked at and left

- **Clearing by the pass on Vulkan.** Built, measured and rejected on 15 Nov ([D14 point
  12](../Future_Work/Native_Core_P3_Decisions.md)): 0.06 ms at best, slower with a capture, and unsafe with a resolve.
  Not tried again.
- **Ember Drift's water** (1.3 ms against Night Water's 0.4) is its dust clouds and embers, noise that moves and shows
  at every pixel. A cost, not a waste.
- **Bubble.** Nothing to take at 0.35 ms.
- **The record copied twice** on its way in (485 KB in Extruded Bubble) and the stream writes: 0.02-0.08 ms together.

### Structure

What let these stand:

- **A step cannot be empty.** `when` is a flag each mode sets by hand, and it says what exists, not what is drawn.
  Findings 3, 6 and 7 are the same gap: the core should know that a run draws nothing, or where it draws. It now knows
  the first for every run and the second for the near blur.
- **Steps did their whole job whatever is read.** The capture, the cube's levels and a run's resolves (9, 10 and 11)
  now ask who reads them. A new step asks from the start.
- **Names at frame time.** Fields and members are now settled at the build (2, and a test keeps it so). Meshes and
  streams are still found by name while a frame is drawn: few, and microseconds.
- **`mode_content.cpp` holds seven jobs in 9,800 lines**: parsing, checking, packing, the source, building, syncing and
  recording. Work done once and work done every frame sit side by side and look alike. Split it as the fixes touch it,
  the frame's half first, never as a job of its own.
- **Timers show cost, never waste.** The step in 2 had no timer at all, and 3 and 4 had several. The counts and the skip
  control are now in the core, and the [primitive
  guidance](../Reference/Primitives.md#what-keeps-a-primitive-cheap-and-rich) asks for them at each new sheet.
