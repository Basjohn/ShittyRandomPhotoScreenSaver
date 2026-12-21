# Audit the Vulkan path and the native core for waste

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

Find the work the native core does that never reaches the picture, rank it by measured cost, and take out what can go
without changing a pixel. Asked for by the operator on 21 Dec 2026, after a waste in Extruded Bubble had sat through
several rounds of timing: timers show what a step costs, never that its result is thrown away. Five parts: pixels worked
on against pixels kept, the pipeline's targets and passes, the core's processor and memory churn, its structure, and
what a future primitive must know to stay cheap. The lead audits; no agent does.

## Index

- [Rules](#rules)
- [Method](#method)
- [Checklist](#checklist)
- [Findings](#findings)
  - [Ranked](#ranked)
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

## Findings

Input 700 of each take unless a range is given, native 4K, 3D Quality VRS on as shipped, RTX 4090 at 2,595-2,775 MHz.
Evidence: `.artifacts/evidence/performance/waste_audit/` (`20261221_pass_*`, `20261221_tiny_*`, `20261221_cpu_*`,
`scan_*.json`). Whole frames: Night Water 3.6 ms (3.8-7.7 over the take), Kelp Soft Focus 3.5, Ember Drift 4.1
(4.4-10.9), Neon Lake 3.0 / 3.5 / 2.7, Waveform 1.7 / 2.4 (presets 1 and 8), Bubble 0.35.

### Ranked

Exact means the finished frame can stay byte for byte the same.

| # | What is wasted | Costs now | Could save | Exact |
| --- | --- | --- | --- | --- |
| 1 | Ember Drift and Indie Gogo shade two glass looks at every bubble pixel (Atmosphere 0.4 blends them) | glass 3.7-9.0 ms | 2.2-6 ms, a third to a half of the frame | no: a tenth of the glass changes |
| 2 | The render thread looks every value up by name for every pass, each frame | processor: 1.1 ms Extruded Bubble, 0.7 Waveform, 0.36 Neon Lake | nearly all of it | yes |
| 3 | Extruded Bubble blurs its near layer when nothing is in it (Atmosphere 0: Night Water alone of the shipped presets) | 1.15 ms | 1.1 ms on those frames, part of it on others | yes |
| 4 | Neon Lake paints its whole sky, then the lake covers most of it | sky 1.48 / 1.74 / 0.75 ms | about 0.9 / 0.7 / 0.1 ms | yes |
| 5 | Neon Lake builds its whole ground four times a frame, five to twelve triangles for each one on screen, every corner up to six times | 0.5-0.65 ms | about 0.3-0.5 ms | yes |
| 6 | Waveform opens and closes a run for beads that are not there; its ribbon resolve covers the frame for a fourteenth of it | 0.10 + 0.20 ms | about 0.25 ms | yes |
| 7 | Extruded Bubble's glass resolve covers the frame for 9-18 % of it | 0.15-0.19 ms | about 0.1 ms | yes |
| 8 | Kelp and rock: small triangles, leaves shaded 1.6 times a pixel for a fifth of the frame | 1.5 ms | not known: needs trials | order yes, thinner meshes no |
| 9 | Kelp's reflection cube is blurred to eight levels; its glass reads two of them, none past the fourth | 0.28 ms | at most 0.14 ms | yes |
| 10 | The scene copy for glass also copies the depth, which no mode reads | 0.03-0.06 ms and 67 MB | all of it | yes |

### Who gains

Nothing here takes an ability away (operator, 21 Dec: "I'm only making sure we do not remove anything useful"). A fix
makes a step follow what is read or drawn, and the step comes back by itself when something needs it.

- **Every native mode but Spectrum, which is hand-written C++, and every new one:** 2.
- **Any mode, in the core, as soon as it has the case:** 5's indexed meshes, 6's rule that a run with nothing to draw is
  not opened, 6 and 7's resolve bounded to what was drawn, 9's levels made only as far as they are read, 10.
- **Built once in the core, first used by Extruded Bubble:** 3's tiles drawn only where a layer holds something. Any
  later blur, fog or frost layer can take it.
- **One mode's own:** 1, 4, 8, and 5's tiles of ground. Their lessons are in the primitive guidance.

### What each one is

1. **Two looks.** `shadeBubble` returns the clear glass alone from Atmosphere 0.5; below it each pixel also traces the
   ordinary glass (up to eight rays of eight paths) for its remaining tenth at 0.4. Any preset between 0 and 0.5 pays
   both. The same take at 0.5, in turn: 8.0 to 4.7 ms, 6.3 to 3.9, 6.6 to 4.1 and 11.4 to 5.4 (inputs 300, 550, 800,
   1050). It changes the picture, so it waits for the operator's yes on before-and-after clips. The smaller change is
   the glass's own: its clear look whole from 0.4, the haze of the water left as it is.
2. **Values by name.** `ModeProgram::packFrame` walks every field of the record for every pass, copies its name to the
   heap and looks it up: about 5,600 lookups a frame in Extruded Bubble (164 fields, 34 blocks), 5,900 in Waveform (247
   fields, 24 blocks), 1,000 in Neon Lake. `pack` then builds a JSON list of every pass that is the same until the
   program changes. No figure showed it: the record's timer starts after it. Timed since 70c84f953
   (`mesh_buffers_pack_ns`), it is two to three and a half times the whole record, 3-10 % of a processor core at 90
   frames a second (`20261221_cpu_quiet*`, two runs each on a quiet machine, within 4 %). Beside a game it read 1.3-1.5,
   1.1 and 0.5-0.6 ms. Exact form: the places worked out once per program and schema (field offset, member offset,
   kind), the frame then a list of copies.
3. **The near blur.** `near_layer` is 1 while any shell or cluster exists. In Night Water the layer held nothing but its
   clear at every input read from 450 to 1050, and the step still made two mip chains, a clip and a 64-tap gather over
   the frame, changing no pixel. The gather's tile skip was dropped on 19 Dec as "at most 1.3 ms" beside sprites that
   cost 4.9; the sprites are gone, and it is now 17-30 % of those frames. A CPU gate was tried and never closed, since a
   bubble's lens circle is judged by the shader. Exact form: the near fragments mark the tiles they touch, a compute
   entry widens them by the blur's reach, and the gather draws those tiles by an indirect draw: none, no gather.
4. **Neon Lake's sky.** `sky_background` is drawn first over the whole two-sample scene; `basin_prepass` then erases it
   under the lake. Presets 1, 4 and 6 keep 22, 46 and 60 % of it. The 18 Dec reading ("measured not worth its marking")
   was taken while the card's clock ramped, and is overturned. Exact form: the lake's opaque core (distance fade of 1)
   into the depth alone, the sky at the far plane under the depth test, then the prepass as it is, `less_equal`.
   Waveform's sky went the same way on 18 Dec (-8.3 %). To prove: a faded part of the lake in front of an opaque one.
5. **The lake's ground.** `basin` is 1,479,366 vertices without an index, drawn by the prepass, the mirrored lines, the
   surface and the skyline; 40,626 of its 493,122 triangles reach the screen at preset 1 (94,000 at preset 4). Drawn at
   320 x 180, where no pixel work is left, the scene still costs 0.52 ms (preset 4: 0.65). The core has no indexed draw.
   Exact form: an index buffer in the core's mesh, and the ground in tiles left out when they are off screen. The
   mirrored lines also shade every pixel 1.3 times to change under 1 % of them.
6. **Waveform.** `beads` draws nothing at preset 1 and its run still loads, stores and resolves the scene. A rule for
   the core: a run whose passes all draw nothing, on a target already cleared, is not opened. The resolve wants the
   ribbons' rectangle as its scissor. The floor (0.5-1.0 ms) and its pre-pass (0.5-0.6) change about 30 % of the frame,
   but the rest is dim, not empty, so nothing exact is offered there.
7. **Extruded Bubble's resolve**, as Waveform's: the rectangle of the glass drawn. A stencil mark was tried on 18 Dec
   and saved nothing, so this is timed before it is built out.
8. **Kelp.** 975,000 leaf and 645,000 rock triangles on screen, most a few pixels. Geometry alone is cheap (0.06 ms each
   at 320 x 180); the shading of quads on their edges is not. Trials, cheapest first: the rock before the leaves; fewer
   rows on far leaves.
9. **The cube's levels.** The clear glass reads one level (`uProbeLevels - 5`) and its specks level 3.
   `cube_prefilter` makes every level from the one before in 48 passes, so levels 5 to 8 can go where only clear glass
   reads it.
10. **The copied depth.** A capture always makes `capture_depth` and, on a two-sample scene, the nearest depth it is
    copied from. Only the harness samples it. Exact form: the ability stays and the core makes it when a pass of the
    program names it as a sampler, as colour resolves already do: no switch, setting or ABI field. The ice's refraction
    ([N6.8](Design/N6_8_Frost.md)) is its likely first reader and gets it by naming it. A test draws one program that
    reads it and one that does not.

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
  Findings 3, 6 and 7 are the same gap: the core should know that a run draws nothing, or where it draws.
- **Steps do their whole job whatever is read.** The capture and the cube's levels (9 and 10) ignore who reads them,
  though colour resolves already ask.
- **Names at frame time.** Fields, members, meshes and streams are looked up by name while a frame is drawn. They are
  settled at the build, and that is where the lookup belongs (2).
- **`mode_content.cpp` holds seven jobs in 9,800 lines**: parsing, checking, packing, the source, building, syncing and
  recording. Work done once and work done every frame sit side by side and look alike. Split it as the fixes touch it,
  the frame's half first, never as a job of its own.
- **Timers show cost, never waste.** The step in 2 had no timer at all, and 3 and 4 had several. The counts and the skip
  control are now in the core, and the [primitive
  guidance](../Reference/Primitives.md#what-keeps-a-primitive-cheap-and-rich) asks for them at each new sheet.
