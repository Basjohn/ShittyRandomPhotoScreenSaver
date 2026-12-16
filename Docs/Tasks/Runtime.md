# Address startup, widget legibility and ocean preset

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist for runtime side requests: a slow-startup side defect (a prefetch batch asked for before the
optional worker is ready is not retried), theming the Weather detail icons for pale cards, and the Extruded Bubble deep
red ocean preset. The preset checklist lists the gaps against its mock and awaits the lead's side-by-side review. A
release-media side defect for Waveform Ribbon showcases is also listed.

## Index

- [4. Runtime side requests (operator, 5 Nov; run alongside the order
  above)](#4-runtime-side-requests-operator-5-nov-run-alongside-the-order-above)
  - [Slow startup (operator, 6 Nov)](#slow-startup-operator-6-nov)
  - [Widget theme legibility (open)](#widget-theme-legibility-open)
  - [Extruded Bubble: a deep red ocean preset that truly matches the mock (operator 6 Nov,
    not…](#extruded-bubble-a-deep-red-ocean-preset-that-truly-matches-the-mock-operator-6-nov-not-urgent)

## 4. Runtime side requests (operator, 5 Nov; run alongside the order above)

#### Slow startup (operator, 6 Nov)

**Context**

- The held-lock rule is in `Docs/Guardrails/Performance_Optimization_Contract.md` section 5, the optional-worker start
  in its appendix.

- [ ] Side defect: a prefetch batch asked for before the optional image_prefetch child is ready fails as "not
  running" (a logged `[PREFETCH]` error); that batch is not retried.

#### Widget theme legibility (open)

- [ ] Theme the Weather detail asset icons: they remain white and become faint on pale cards.

#### Extruded Bubble: a deep red ocean preset that truly matches the mock (operator 6 Nov, not urgent)

**Context**

- The mock is `Docs/Reference/Extruded_Bubble/Targets/Originals/Preset7Goal.png`.
- One preset only; the shared controls (Ember Grain, Ember Band, Lit Glass, Stream Lanes, Wake Tint) are each dormant at
  0, so no other look changes.
- Details: `Docs/Reference/Extruded_Bubble/Investigation.md` sections 72-73.

- [~] Lead review of side-by-side sheets (mock | ours, full resolution plus crops) of Preset 9 against the mock.
- [ ] Shells are paler and smoother inside than the mock's copper, busy-interior glass, and too many crowd together.
- [ ] Embers are partly along-stream strokes rather than torn debris.
- [ ] The lower right is far too busy (the mock's band fades out there).
- [ ] The shaft corner lacks its bright glittering core.
- [ ] Faint surface ripples at the top.
- [ ] Side defect: the near (defocus) layer stair-steps the rim of a large near shell on some frames (seen with Lit
  Glass off as well).
- [ ] Side defect: `tools/release_media.py` cannot render Waveform Ribbon showcases: the replay raises "Raw musical
  replay requires current PCM reanalysis" because `replay_clip` never drives
  `tools/visualizer_replay/pcm_reanalysis.py`.
