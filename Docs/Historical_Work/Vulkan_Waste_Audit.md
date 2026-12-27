# HISTORICAL WORK: audit of the Vulkan path and the native core for waste (21 Dec 2026)

## Summary

Asked for by the operator after a waste in Extruded Bubble had sat through several rounds of timing: timers show what a
step costs, never that its result is thrown away. Nine of eleven findings went into the core or a mode and two were
measured and left (7, 8). On the card Neon Lake costs 25-40 % less, Night Water 19, Waveform 7-11, Kelp 10, and the
render thread's work a frame fell to a fifth to a third, every compared frame the same but for the grain of Neon Lake's
light on the water. What a new primitive must know to stay cheap is kept in [the primitive
guidance](../Reference/Primitives.md#what-keeps-a-primitive-cheap-and-rich); the wiring is held by
`tests/test_native_core_spared_work.py` and `native/core/python/spared_work_check.py`.

## Index

- [Rules it worked by](#rules-it-worked-by)
- [Method](#method)
- [Findings](#findings)
  - [Ranked](#ranked)
- [Looked at and left](#looked-at-and-left)
  - [Structure](#structure)
- [What let them stand](#what-let-them-stand)

## Rules it worked by

A finding is measured before it is ranked, and ranked before anything changes: code that merely looks wasteful is not a
finding (the 30 Nov audit, `Native_Core_Vulkan_Audit.md`, tried several that saved nothing). A fix lands only when every
compared frame is byte-equal and repeated timings, taken in turn, agree. The material (the operator, 21 Dec) was
Waveform's presets 1, 6 and 8, Extruded Bubble's 1, 2 and 6, Neon Lake's 1, 4 and 6 and Bubble's 2, one 12 s take each
at 4K; settings and the script that records them again: `.artifacts/evidence/performance/waste_audit/20261221_inputs/`.

## Method

`tools/visualizer_replay/native_pass_waste.py` plays a take to one input and draws that frame again and again. Per pass
it says how many fragments were shaded and samples kept (`count_scene_passes`, `split_scene_runs`), how many pixels of
the finished frame change when that pass draws nothing (`skip_scene_passes`), and how much shorter the frame is without
it. Many fragments and few changed pixels make a suspect. The first use of each control is checked: the split frame must
be byte-equal to the merged one, and the frame must come back the same after the last pass was skipped.

## Findings

4K, VRS on as shipped, RTX 4090. Evidence: `.artifacts/evidence/performance/waste_audit/`.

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

The fix of finding 1 (Ember Drift and Indie Gogo shaded two glass looks at every pixel; the clear glass alone now begins
at Atmosphere 0.4, `EB_CLEAR_WHOLE`) the operator judged on clips: "it's no worse at all and should be brought in". The
lens past the frame's edge, which the operator found on those clips, is filled for every bubble and kept in every preset
(operator, 21 Dec: "Why would I possibly want to undo the fix?").

## Looked at and left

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

## What let them stand

A step's `when` flag said what exists, not what is drawn; steps did their whole job whatever was read; fields were
looked up by name at frame time; `mode_content.cpp` holds seven jobs, so work done once and every frame looked alike
(split it as fixes touch it, the frame's half first); timers show cost, never waste. Kelp's leaves tried both ways left
them speckling or saved nothing; half the rock's rows softens its relief.
