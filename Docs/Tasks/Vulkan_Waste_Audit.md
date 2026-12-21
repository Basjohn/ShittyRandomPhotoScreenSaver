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

## Rules

- A finding is measured before it is ranked, and ranked before anything changes. Code that merely looks wasteful is not
  a finding (the 30 Nov audit, `Docs/Historical_Work/Native_Core_Vulkan_Audit.md`, tried several that saved nothing).
- A fix lands only when every compared frame is byte-equal and repeated timings, taken in turn, agree on the saving.
- Reactivity, the 90 Hz cadence, refresh, vsync and the pacer are off limits. Nothing here lowers quality.
- Material (operator, 21 Dec: "3 on waveform 3 from EB, 3 from Neon Lake and Preset 2 of Bubble. The rest are very light
  and closer to controls"): Waveform's presets 1, 6 and 8; Extruded Bubble's 1 (Night Water), 2 (Kelp Cathedral Soft
  Focus) and 6 (Ember Drift, all with Auto Rotate armed); Neon Lake's 1, 4 and 6; Bubble's 2. One 12 s take each of
  `cindarellaman_heavy2`, display-wide at 3840 x 2160, no upscale, on the hidden host.

## Method

`tools/visualizer_replay/native_pass_waste.py` plays a take to one input and draws that frame again and again. Per pass
it says how many fragments were shaded and samples kept (`count_scene_passes`, `split_scene_runs`), how many pixels of
the finished frame change when that pass draws nothing (`skip_scene_passes`), and how much shorter the frame is without
it. Many fragments and few changed pixels make a suspect. The first use of each control is checked: the split frame must
be byte-equal to the merged one, and the frame must come back the same after the last pass was skipped.

## Checklist

- [ ] 1 Pixels: every pass of the ten takes, worked on against kept.
- [ ] 2 Pipeline: clears, loads, stores, resolves and copies nothing needs (research 6.6's table, per target).
- [ ] 3 Processor and memory: what a record does again although nothing changed; memory held for nothing.
- [ ] 4 Structure: what makes waste likely or hard to see.
- [ ] 5 Primitives: what a new one must know to be cheap and still look rich (operator, 21 Dec: "look for and document
  anything that a future primitive should be aware of to not be costly while still being visually rewarding").
- [ ] The ranked list goes to the operator before a fix lands.

## Findings

None yet.
