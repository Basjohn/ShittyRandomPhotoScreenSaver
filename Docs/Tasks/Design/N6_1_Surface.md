# N6.1 · Dynamic surface field

## Summary

Water that is struck: a bounded field of height and velocity, stepped by the core and checked against a CPU reference.
Neon Lake's water reads its slope and bend, and drops, crowns and spray stand on the real water. Built with Rainfall
Echo; what is left is a look at a running card, and the picture's next gains in Neon Lake's own list.

## Index

- [Scope and status](#scope-and-status)
- [Rainfall Echo](#rainfall-echo)
- [Rainfall Echo composition](#rainfall-echo-composition)

## Scope and status

[Rainfall Echo concept](Mockups.md#rainfall-echo) · [EB ice reference](Mockups.md#frost-and-ice)

It stands on the lake's [terrain coordinates](../../Reference/Primitives.md#e24). The native compute declarations live
in `rendering/native/mode.py` and `native/core/src/compute_passes.cpp`.

- [~] **The field** (22 Dec 2026): `core/surface_field.py` holds its numbers and its CPU reference,
  `rendering/gl_programs/surface_field.py` the compute entries any mode with water can use. Height and velocity in every
  cell, two substeps of 1/240 s a step, 120 steps a second on the logical clock. Python sends only counters: the core
  rolls the strikes from a seed and the step's number, and the few that are asked for (a beat) ride in the record. A
  frame makes up at most four steps (0.033 s); a longer gap is left out, and a clock that goes back starts again. The
  count of steps goes round with the clock (194 days). Nothing crosses onto land and a shore gives a wave back; the
  outer edge swallows. The spread of the spread is the water's skin, which makes short waves run ahead: that is what
  draws one drop out into rings within rings. A drop also echoes three times as its hollow closes.
- [~] **Checked against the reference** by `native/core/python/surface_field_check.py`, on Vulkan with validation and on
  OpenGL: the same field cell for cell, the same steps however frames split them, a gap, hits put in once, bounded
  energy and no leak onto land. Evidence `.artifacts/evidence/native_core/surface_field/`. `tests/test_surface_field.py`
  holds the reference's own rules without a GPU. Each step reads its cells a tile of 12 by 12 at a time, which made room
  for a field of 1008 by 576 cells.
- [~] **Read by the water's fragment, not by the mesh.** The lake's cells are several times coarser than a ring, so
  displacing them would only step the rings; the slope and bend tilt the mirror and carry the light instead
  (`rendering/gl_programs/neon_struck_water.py`). A crest is followed along the water's own sharpest bend, and its light
  dissolves where rings meet and in their middles, where the water bends as much both ways: a line by height or by level
  water broke into dashes there. [Its cost](../../Reference/Benchmarks.md#what-each-visualizer-costs) hardly follows the
  resolution: .21 ms at 2560x1440, .23 at 4K (26 Dec).

## Rainfall Echo

- [~] **Splashes vary and are soft** (operator, 22 Dec: "We want more variation and less sharpness to the splashes
  though than in the mocks"). The mocks' crowns are one crisp crown stamped at several sizes: do not copy them. Each
  strike draws its own kind and shape from its seed: most are a ring alone or a low soft spatter, some a lopsided crown
  with uneven, missing and leaning points, few a tall one with a rebound drop. Size, height, lean, point count, life and
  start time all differ, and a crown changes shape as it lives (a sheet rises, frays, falls back). Edges are thin water,
  seen through and faded by thickness and motion, never an outline; distance softens them more. How deep the water is
  decides too: a thin film spatters, a pool crowns. Judged: no two crowns in a still look alike, and none reads as an
  icon at 3x. Concrete Rain uses the same splashes.
- [~] **On Neon Lake's own water** (22 Dec 2026, ABI 87): `rendering/gl_programs/neon_rain.py` draws crowns with their
  rebounding column, thrown drops, falling streaks and the far strikes too small for the field, all standing on the
  lake's surface as its waves move it. The variant exists only while Rain is above 0; without it nothing is stepped,
  drawn or bound. Land, brush edits, shoreline and the music's own waves are untouched.
- [~] **Four settings** in a Rain bucket: Rain (how often), Drop Size, Splashes (how much stands up) and Rain Reaction
  (loud passages rain harder; each beat lands as a large drop of its own, never lost between frames). Older presets
  carry Rain 0 and draw as before.
- [ ] Judge orbit, repainting under rain and a long silence on a running card. Reactivity by recorded music, with the
  stores (re-captured with the rain's two new variants).

## [Rainfall Echo composition](Plates/Rainfall_Echo.jpg)

- [~] **Preset 7, Rainfall Echo** (22 Dec 2026): water over most of the view under two low dotted ranges, the farther
  one paler in the rain's mist, an overcast dim sky, no Celestial Body, Water Lines or idle glints. Visual Auditor,
  against the plate and on its own: 3.5 / 4.5, 5 / 6, 5.5 / 6.5, 6 / 7, 6.5 / 7.5. The last round's one blocker (low
  splashes as flat jagged hoops) is fixed after it and not audited again. Evidence
  `.artifacts/evidence/visualizers/shockwave_grid/rainfall_echo/`.
- Next gains: [Neon Lake's list](../Lake.md#rainfall-echos-next-gains).
- Keep [Ice Passage](N6_8_Frost.md) in EB's own surface domain.
