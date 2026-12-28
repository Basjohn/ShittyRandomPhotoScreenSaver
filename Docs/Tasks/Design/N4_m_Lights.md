# N4.m · Bounded soft-light array

## Summary

Small lights that live in the water and really light what is near them, for Abyssal Lanterns in Extruded Bubble and
later any 3D mode: chains of lanterns swim among the bubbles, a compute entry places them from a seed and the stream's
clock, and the glass, beads and plants near them take their light. Built 22 Dec; the light on glass is accepted by the
lead, the rest is `[~]`.

## Index

- [The design](#the-design)
- [How it is built](#how-it-is-built)
- [Limits and budget](#limits-and-budget)
- [What remains](#what-remains)
- [Abyssal Lanterns lighting study](#abyssal-lanterns-lighting-study)

## The design

[Abyssal Lanterns concept](Mockups.md#abyssal-lanterns). Controls and what they do:
[16E](../../Reference/Visualizer_Reference.md#16e-extruded-bubble-abyssal-lanterns-22-dec-2026).

- **A colony is a chain, not a cloud:** two or three bright leaf-shaped lanterns with smaller sparks strung between and
  behind them on one curve. The head follows a slow path, link `k` is where the head was `k` moments ago, so the chain
  is a function of seed and time: no stored state, the same at any frame rate. Paths lean with the stream, keep clear of
  the eye and enter and leave past the frame or in the dark, never by popping. A buffer of loose lights was tried first
  and dropped: the plate asks for something with a body.
- **Few real lights, many small ones:** at most three lights a colony; sparks bloom but light nothing.
- **Light on glass is a reflection, not a wash:** a warm crescent on the near inner wall, a small image on the outer
  wall and a thinner arc through the glass on the far side ([E18](../../Reference/Primitives.md#e18)'s shell model), so
  they slide round the shell. Each shell keeps its four strongest lights, chosen in its vertex stage.
- **On everything else it is irradiance** (`IRRADIANCE_GLSL` in `rendering/gl_programs/extruded_bubble_lanterns.py`); in
  the water a small halo, never a fog.
- **The music:** the voice opens the lanterns (larger, rounder, wider halo), warms the threads and swings the curve; a
  drum hit runs down the chain (kicks the bass's strands, snares the highs', both the voice's). The sum of light is
  bounded.
- **Off costs nothing:** no entry runs, and the glass's text does not hold the loop.
- **Settings** (Lanterns section): Lanterns, Colonies (1 to 6), Lantern Size, Glow, Reach, Light On Glass, Glow In
  Water, Drift Speed, Pulse On Hits, three colours, Hold Colours or let them wander.

## How it is built

- **Who does what:** `core/abyssal_lanterns.py::LanternClock` keeps what must be remembered and gives 54 numbers a
  frame; `rendering/gl_programs/extruded_bubble_lanterns.py` holds all the GLSL (the entry that places links, their
  draw, the pieces put into copies of the glass, speck and habitat texts); `extruded_bubble_program.py::_lanterns` wires
  it.
- **A strand is one line and an S at every moment:** 21 lights on one curve whose bend is about as long as the chain,
  fine ends growing to three slim lanterns, closer toward the ends, no gap; uneven sizes, or the tail reads as a dotted
  line. Then 235 motes thinning away. Two threads of 64 soft pieces wind round it, a hit brightening them where it runs.
  Jittered lights spread evenly read as loose leaves and dots.
- **The voice is heard against the last seconds** (`LanternClock._hear_voice`): the mids against a slow follower of
  themselves, about .2 to .75 from p5 to p95 on the recordings. Bare loudness sat near the middle and was hardly seen.
- **All of a chain stays in the picture** (`intoFrame`): ends and middle are projected and the chain moved as one,
  softly.
- **A chain hands itself from path to path** link by link over a seventh of a path; all links dark at once lost a colour
  for seconds, a fifth of a path showed two short pieces too often. The voice swings a strand in one long wave and its
  own bend gives way, or the two add up to a corner.
- **Each colony keeps its lane** and all lean one way; two chains that hear the same part are half a path apart.
- **A lantern is a flame:** near white in the middle, its colour at the skin. Gold, not brown: a dark orange's light on
  glass is lifted by how dark it is, at the same hue.
- **Light on glass** falls to an eighth at one Reach and to nothing at two; a bead takes a small part, or a string of
  them becomes hard cream discs. Lantern brightness leans on 3.8, the light on a shell on 3.4, neither reached; a chain
  rests dim, or a hit cannot be seen.
- **A hit is an age, not a brightness:** the entry reads age less travel time, .35 s head to tail; like hits within .42
  s are one, a clearly stronger one always shows.
- **Chains go round bubbles** (the large ones, up to 96), by place alone, so the chain stays one curve and its light
  reaches glass. Over the habitat it rides above the rock (`eb_lanterns_ground`).
- **Drawn twice:** behind glass before the glass takes its picture, the rest over it; after an upscaler, so nothing
  smears. Four lights a shell without popping: each is counted less by the fifth.
- **Not lit:** the kelp the lens blurs right before the eye. Rock and kelp take the light at their vertices.

## Limits and budget

Up to 6 colonies: 18 lights, 6 x 384 links, one storage buffer (147 KiB). **Ceiling at 4K: .5 ms** for all of it with
six colonies; the glass is the part to watch. [Measured](../../Reference/Benchmarks.md#what-each-visualizer-costs) +.15
ms at 2.5 GHz (26 Dec). With an upscaler the lanterns draw after it, at the card's size; that cost is not measured.

## What remains

- [~] The entry, its motion and the light on a shell, judged by behaviour in `tests/test_extruded_bubble_lanterns.py`.
- [~] Settings, needs, Studio page and preset 12, authored beside its plate over four recorded songs. The Visual Auditor
  gave round two 6 of 10 against the plate; rounds three and four have not been judged.
- [~] Older presets with Lanterns off are the same to the last bit as before them, except presets 3, 6 and 10, which
  hold a separate cure of thin spikes on fused shells ([side defects](../SideDefects.md)).
- [ ] What the older presets could take from it: Deep Water, Abyss and both Kelp Cathedrals first (Kelp Cathedral takes
  them best; in Canopy Cut's daylight they are pale and belong only in its shadows).

## [Abyssal Lanterns lighting study](Plates/Abyssal_Lanterns.jpg)

- Dark blue water with one pale opening of surface at the top and quiet rays; a few large clear shells, two of them
  touching pairs, and thin separate bead streams that lean one way. Little rim glow of their own, so local light shows.
- An amber chain close to the largest pair, warm crescents on both; a green and a rose chain smaller and farther off.
  Looking from the amber chain to the far shells the light must fall away plainly.
- The proof: mute only the light on glass and compare the near rim with a far shell while the lanterns keep moving.
