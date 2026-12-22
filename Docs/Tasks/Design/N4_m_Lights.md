# N4.m · Bounded soft-light array

## Summary

Small lights that live in the water and really light what is near them, for Abyssal Lanterns in Extruded Bubble and
later any 3D mode. A few chains of lanterns swim among the bubbles; a compute entry of the native core places them from
a seed and the stream's clock, and the glass, the beads and the plants near them take their light. This page holds the
design, what was built and where it departs from the design, its budget and what remains. Built 22 Dec, `[~]`: not
accepted.

## Index

- [The design](#the-design)
- [As built](#as-built)
- [Limits and budget](#limits-and-budget)
- [What remains](#what-remains)
- [Abyssal Lanterns lighting study](#abyssal-lanterns-lighting-study)

## The design

[Abyssal Lanterns concept](Mockups.md#abyssal-lanterns). The lead rewrote this sheet on 22 Dec. The first plan was a
buffer of up to 96 loose lights filled for the shader, tested on its own; the plate asks for something with a body.

- **A colony is a chain, not a cloud.** What the plate shows is a string: two or three bright leaf-shaped lanterns with
  smaller sparks strung between and behind them on one curve. The head follows a slow path through the water, and link
  `k` is where the head was `k` moments ago, so the whole chain is a function of seed and time: no stored state, the
  same at any frame rate, whole from its first frame. Paths lean and rise with the stream (the operator's rule for
  Canopy Cut: kelp, surface and bubbles share one lean), wind gently, keep clear of the eye and enter and leave past
  the frame or in the dark, never by popping.
- **Few real lights, many small ones.** Each colony gives at most three lights (its lanterns); the sparks are drawn and
  bloom but light nothing. The compute entry writes place, squared soft radius and flux; Python sends seeds and the few
  numbers that drive them, never a list.
- **Light on glass is a reflection, not a wash.** A bubble near a lantern shows it as a warm crescent on the near inner
  wall, a small image on the outer wall and a thinner arc through the glass on the far side, as the plate's amber rim
  does. All three come from the light's direction and distance at the shaded point (a soft sphere's representative point
  on the existing shell model, [N4.g](N4_g_Optics.md)), so they slide round the shell as either moves. Each shell keeps
  its four strongest lights, chosen once in its vertex stage: a pixel never loops over all of them.
- **On everything else it is irradiance** (`rendering/gl_programs/lighting.py::SOFT_LIGHT_GLSL`: squared soft radius,
  integrated flux): beads and specks near a chain, leaves, stems and bed. In the water it is a small halo that falls
  with distance, never a fog.
- **The music.** Each colony listens to a part of the sound of its own (one to the voice, one to the bass, one to the
  highs). Sustained sound raises its glow; a hit runs down the chain from head to tail as a travelling brightness with a
  soft tail, so a hit is seen to move. Swimming speeds up a little with the phrase. The sum of all light is bounded: a
  loud passage makes places bright, never the whole picture.
- **Off costs nothing.** No entry is run, nothing is drawn and the glass's own text does not hold the loop (a variant,
  as the habitat's are). Older presets stay the same to the pixel.

**Settings** (Extruded Bubble, a Lanterns section): Lanterns, Colonies (1 to 6), Lantern Size, Glow (quiet to loud),
Reach, Light On Glass, Glow In Water, Drift Speed, Pulse On Hits, three colours, Hold Colours or let them wander.

## As built

`[~]` 22 Dec. Controls and what they do:
[16E](../../Reference/Visualizer_Reference.md#16e-extruded-bubble-abyssal-lanterns-22-dec-2026).

- **Who does what.** `core/abyssal_lanterns.py::LanternClock` keeps what must be remembered (how far the chains swam,
  how loud each part is held, each part's last eight hits by age) and gives it as 53 numbers a frame.
  `rendering/gl_programs/extruded_bubble_lanterns.py` holds all the GLSL: the entry that places the links, their draw
  and the pieces put into *copies* of the glass, speck and habitat texts. `extruded_bubble_program.py::_lanterns` wires
  it. Record schema 4 carries the numbers. The core is unchanged (ABI 87); no target was added.
- **A hit is an age, not a brightness.** Python never says how bright a link is; the entry reads each hit's age less the
  time it needs to reach that link, so the run down the chain is exact at any frame rate. A roll of like hits within .3
  s is one hit; one clearly stronger than the last always shows, so a ghost note never hides its accent.
- **Chains go round bubbles.** The design had none of this: lanterns swam through shells. Each link is pushed off the
  large bubbles (up to 96) by an amount that depends on its place alone, so the chain still is one curve and bends round
  a shell, which is also what brings its light close to glass. Over the habitat it rides above the rock and stays dark
  while its path is still under it (an entry of its own, `eb_lanterns_ground`, that reads the ground).
- **Drawn twice.** What stands behind glass goes in before the glass takes its picture of the scene, so shells bend and
  tint it; the rest is drawn over the glass. Both go to the card after an upscaler, so a lantern has no motion to write
  and cannot smear.
- **Four lights a shell, no pop.** Each of the four strongest is counted less by the fifth, so one that takes another's
  place comes in from nothing.
- **Bound.** A lantern's brightness leans on 3.8 and the light on a shell on 3.4; neither is ever reached.
  A chain has to rest dim: from a bright rest the picture's own shoulder flattens a hit until its run cannot be seen.
- **Two chains that hear the same part are half a path apart,** so while one is dark the other is in the open.
- **Not lit:** the kelp the lens blurs right before the eye. Rock and kelp take the light at their vertices.

## Limits and budget

- Up to 6 colonies: 18 lights, 6 x 48 sparks, one storage buffer.
- **Ceiling at 4K: .5 ms** on the 4090 for all of it with six colonies; the glass part is the one to watch.
- With an upscaler the lanterns draw after it, at the card's own size: nothing of them can smear.

## What remains

- [~] The entry and its check (`tests/test_extruded_bubble_lanterns.py`): any clock gives the same chain, link `k` lies
  on the head's path, nothing enters or leaves in view, zero and most colonies, poisoned unused rows, refusals of bad
  counts and non-finite numbers.
- [~] Light on a shell, judged by behaviour in the same file rather than against a second copy of the formula: it stands
  on the lantern's side and slides round with it, leaves the middle of the shell clear, falls away, is bounded with all
  of them close, behind, before and inside, and the four chosen are the four strongest.
- [~] Settings, needs, Studio page and preset 12, authored beside its plate over two recorded songs. The Visual Auditor
  has not seen it.
- [ ] Cost at 4K, with and without the upscaler: not measured.
- [~] Older presets with Lanterns off: presets 1, 4, 9, 10 and 11 at two moments each are the same picture to the last
  bit as before the change.
- [ ] What the older presets could take from it: Deep Water, Abyss and both Kelp Cathedrals first. Tried in a still:
  Kelp Cathedral takes them best (dark water, so they carry the middle of the picture); in Canopy Cut's daylight they
  are pale and belong only in its shadows.
- [ ] Older than this, seen while judging it: thin bright spikes at the joint of fused shells close to the eye, there
  with Light On Glass at 0 too; the thin far arc shows a small hook at the same crease. The place in the fused shell's
  shader is not found yet.

## [Abyssal Lanterns lighting study](Plates/Abyssal_Lanterns.jpg)

- Dark blue water with one pale opening of surface at the top and quiet rays; a few large clear shells, two of them
  touching pairs, and thin separate bead streams that lean one way. Little rim glow of their own, so local light shows.
- An amber chain close to the largest pair, warm crescents on both; a green and a rose chain smaller and farther off.
  Looking from the amber chain to the far shells the light must fall away plainly.
- The proof: mute only the light on glass and compare the near rim with a far shell while the lanterns keep moving.
