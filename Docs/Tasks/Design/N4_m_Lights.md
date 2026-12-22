# N4.m · Bounded soft-light array

## Summary

Small lights that live in the water and really light what is near them, for Abyssal Lanterns in Extruded Bubble and
later any 3D mode. A few chains of lanterns swim among the bubbles; a compute entry of the native core places them from
a seed and the stream's clock, and the glass, the beads and the plants near them take their light. This page holds the
design, its budget and what remains.

## Index

- [The design](#the-design)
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

## Limits and budget

- Up to 6 colonies: 18 lights, 6 x 48 sparks, one storage buffer.
- **Ceiling at 4K: .5 ms** on the 4090 for all of it with six colonies; the glass part is the one to watch.
- A lantern moves, so with an upscaler on it must write its motion like the bubbles do, or it smears.

## What remains

- [ ] The entry and its check: any clock gives the same chain, link `k` lies on the head's path, nothing enters or
  leaves in view, zero and most colonies, poisoned unused rows, refusals of bad counts and non-finite numbers.
- [ ] Light on a shell against a CPU calculation for near, grazing, behind, inside and far; energy bounded with all of
  them close together; the four chosen are the four strongest.
- [ ] Settings, needs, Studio section; the preset authored beside its plate, judged by the Visual Auditor still and
  moving over two songs.
- [ ] Cost at 4K, with and without the upscaler; older presets' L unchanged and the same picture with Lanterns off.
- [ ] What the older presets could take from it: Deep Water, Abyss and both Kelp Cathedrals first.

## [Abyssal Lanterns lighting study](Plates/Abyssal_Lanterns.jpg)

- Dark blue water with one pale opening of surface at the top and quiet rays; a few large clear shells, two of them
  touching pairs, and thin separate bead streams that lean one way. Little rim glow of their own, so local light shows.
- An amber chain close to the largest pair, warm crescents on both; a green and a rose chain smaller and farther off.
  Looking from the amber chain to the far shells the light must fall away plainly.
- The proof: mute only the light on glass and compare the near rim with a far shell while the lanterns keep moving.
