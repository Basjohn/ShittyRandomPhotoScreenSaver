# Waveform Ribbon: the concept brief

## Summary

The operator's concept brief for Waveform Ribbon, word for word. The mode has shipped; the brief still owns its intent
(sections 1 to 3), the hard gates (section 7) and the risks (section 10). Its OpenGL build notes, settings list and
build order were out of date and are removed. How the mode works now:
[Waveform Ribbon](../Reference/Waveform_Ribbon.md); open work: [Tasks/Waveform](../Tasks/Waveform.md). The brief's
images are in `references/waveform_ribbon_concept_package.zip` (local, not in the repository). Gate B names the drawing
path of the brief's day; which backend binds today is the [Guardrails'](../Guardrails.md#non-negotiable-boundaries).

## Index

- [Included image](#included-image)
- [1. Concept summary](#1-concept-summary)
- [2. What should react](#2-what-should-react)
- [3. What should stay stable](#3-what-should-stay-stable)
- [7. Hard gates / non-negotiables](#7-hard-gates--non-negotiables)
  - [Gate A — Same-scene low/high integrity](#gate-a--same-scene-lowhigh-integrity)
  - [Gate B — No second renderer](#gate-b--no-second-renderer)
  - [Gate C — One logical clock](#gate-c--one-logical-clock)
  - [Gate D — Real dormancy and cleanup](#gate-d--real-dormancy-and-cleanup)
  - [Gate E — Bounded cost](#gate-e--bounded-cost)
  - [Gate F — Live music legibility](#gate-f--live-music-legibility)
  - [Gate G — Stable transparency quality](#gate-g--stable-transparency-quality)
  - [Gate H — Low-react still attractive](#gate-h--low-react-still-attractive)
- [10. Risks / failure modes to avoid](#10-risks--failure-modes-to-avoid)

## Included image
- `Waveform_Ribbon_Concept.png`

This package intentionally includes the **single approved Waveform Ribbon concept image** (the standalone annotated
concept board), not the mixed multi-mode board and not the failed Terrain / Skyline / Tunnel mock.

---

## 1. Concept summary

**Waveform Ribbon** is a 3D audio visualizer built from one or more flowing translucent ribbon strips that travel
through space as a continuous representation of live music.

The visual target is:
- elegant and readable at low react;
- more energetic, thicker, brighter, twistier, and more particle-accented at high react;
- still the **same scene**, with the same camera, environment, and general composition.

This is not meant to be a chaotic particle storm. The core identity is the **ribbon itself**.

---

## 2. What should react

Recommended musical mappings:

- **Overall amplitude / energy**
  - global emissive intensity;
  - bloom contribution;
  - optional slight overall expansion.

- **Bass / low frequencies**
  - ribbon body width / thickness;
  - slower large-scale undulation.

- **Mid frequencies**
  - twist amount;
  - vertical and lateral deformation;
  - waveform complexity.

- **High frequencies**
  - edge shimmer;
  - particle accents / small sparks;
  - fine surface detail and glow accents.

- **Transient hits**
  - brief local brightness spikes;
  - short-lived particle bursts;
  - temporary increase in curvature/tension.

---

## 3. What should stay stable

To keep the mode legible and artistically controlled, these should remain stable across low and high react:

- camera angle and framing;
- environment and lighting design;
- floor/reflection setup;
- overall scene composition;
- ribbon continuity (always flowing, not snapping apart);
- color-family identity unless an explicit palette mode says otherwise.

The reactivity should feel like the music is animating the ribbon, **not replacing the scene**.

---

## 7. Hard gates / non-negotiables

These are the hard gates that should be met before calling the mode successful:

### Gate A — Same-scene low/high integrity
Low react and high react must clearly read as the **same visualizer scene**.
- Same camera.
- Same environment.
- Same composition.
- Reactivity changes the ribbon behavior, not the whole visual identity.

### Gate B — No second renderer
The mode must not introduce a separate parallel rendering architecture.
It should live inside the accepted SRPSS Qt Quick / OpenGL path.

### Gate C — One logical clock
No mode-private simulation clock or timer loop.
Use the canonical visualizer logical/runtime cadence.

### Gate D — Real dormancy and cleanup
When the mode is inactive:
- no retained heavy ribbon resources;
- no persistent per-frame work;
- resources retire correctly.

### Gate E — Bounded cost
The mode must have a bounded vertex count, ribbon count, particle count, and post cost.
No runaway geometry or pathological transparency cost.

### Gate F — Live music legibility
The user must be able to perceive:
- bass widening / body response;
- mid deformation / twist;
- high shimmer / particle accents.

If the mapping is too muddy to read, the mode has failed artistically.

### Gate G — Stable transparency quality
Overlapping translucent ribbons must remain visually convincing.
No severe sorting artifacts, broken blending, or unreadable glow washout.

### Gate H — Low-react still attractive
Quiet passages must still look composed and pleasing, not dead.

---

## 10. Risks / failure modes to avoid

- making it a generic particle scene instead of a ribbon scene;
- too much camera or environment change between reactivity states;
- overusing bloom until the ribbon loses form;
- chaotic color cycling that destroys readability;
- excessive complexity before the single-ribbon version is good;
- unbounded mesh history or particle counts.

---
