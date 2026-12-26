# N6.8 · Ice crystals: the primitive

## Summary

Standing ice crystals as real geometry, for Extruded Bubble's ice: on the bubbles first, then on the sheet's broken rim,
and nowhere else. Designed by the lead on 23 Dec 2026, not started; it follows the [frost
film](N6_8_Frost.md#shell-frost-as-built), which stays as the ground they stand on, and comes after the [whole scene
stands rough](N6_8_Frost.md#whole-scene-first).

## Index

- [Why](#why)
- [What it is](#what-it-is)
- [How it is drawn](#how-it-is-drawn)
- [Users, in order](#users-in-order)
- [What has to be proved first](#what-has-to-be-proved-first)
- [Judged](#judged)

## Why

The operator, 23 Dec: "The ice is also a bit low fidelity on the bubbles?" and "You don't think work on the primitive is
needed?" It is. The frost is a film inside the shell's shading: it has a slope but no body, so no crystal can stand up,
hide another, throw a shadow or pass the glass's outline. Beside the mock at the same enlargement it reads as a printed
leaf. The mock's frost is raised: ridges almost white on the lit side, dark hollows beside them, branches with beads at
their tips, loose flakes before the edge, and splinters that stand out past the rim. The map's sharpness is not the
limit, and no shading of the film gives an outline.

## What it is

`rendering/gl_programs/ice_crystals.py`, pure text, no mode's name in it, as `stones.py` is.

- **The unit is a splinter:** a long narrow body of four sides, a sharp ridge, pointed at the end, sometimes ending in
  a bead. Some eight to twelve triangles.
- **A frond is a twig of the film's own tree.** The growth already keeps every twig in a buffer: where it springs from,
  how it bends, when it freezes. The coarsest levels (256, 1,024 and 4,096 twigs) become geometry; the finer ones stay
  in the film. So film and crystals share one plant, stand in the same place and freeze at the same moment, and nothing
  new is stored for a crystal.
- **Growth:** a splinter is there once its freezing time lies below its bubble's level. It rises out of the glass over
  about .3 s and sinks back as the frost recedes. It never pops, slides or turns by itself.
- **Height** from .01 of the bubble's radius inside the cap to .05 at the rim and the edge, leaning outward along its
  twig. One control, Crystal Height, in the Ice group; at 0 the pass is not in the program.
- **Its place comes from its user:** one function, `crystalFoot(id)`, gives a point on the user's surface, which way is
  up there and when it freezes. The stones have `stoneGround` for the same purpose.

## How it is drawn

- A pass of its own in the glass's sorted transparent target, opaque where a splinter is, so a nearer bubble hides it
  and it hides what lies behind it without any order of drawing. Only the crystals on the side of the glass that faces
  the eye are geometry; the far wall's stay in the film.
- **Mesh shader with a vertex form beside it**, as the stones: a task group takes one bubble and one level, sends
  nothing for a bubble below 60 pixels across, the first level to about 90, two to about 140, three above it. The vertex
  form draws the first two levels, for OpenGL and for cards without mesh shaders. Both systems.
- **Thin things at full size.** The glass is drawn after the upscaler, so nothing smooths a splinter over time. One
  narrower than about 1.2 pixels is drawn that wide and fainter by the same share. Without this the frost crawls.
- **Light:** each side has its own way it faces. The sun reaches it through the clear half of the glass: near white on
  the lit side, the water's dark blue on the other, a little light through thin tips. The foot is darker where splinters
  stand close, from the distance to the nearest stem, which their own map works out (the film's holds it no more since
  26 Dec). High notes light single splinters (Rime Sparkle).
- **A fused pair:** the foot has to lie on the joined skin, groove included, and the join's own branches (`frostJoin`)
  become splinters too, so the collar gets a body.
- **Cost:** .3 ms at 3840 x 2160 in the song's scene, inside the ice's 2.5 ms. The film uses .11 of its .6 there.

## Users, in order

1. The bubbles' frost.
2. The [sheet's](N6_8_Frost.md#research-and-isolated-proofs) broken rim and underside.

Two users of the first design are gone: the mock's spiky clumps and the splinters of a break-up. Below the surface drift
[lumps without points](N6_8_Frost.md#lumps-not-shards) (operator, 25 Dec).

It belongs to Extruded Bubble only, as all ice does. Every other preset stays identical to the pixel (operator, 23 Dec:
"Don't mess with the other presets"): packs of its own, chosen only when the ice is on.

## What has to be proved first

- [ ] Splinters inside the sorted glass target: right against nearer and farther bubbles and against the shell they
  stand on, multisampled and not, on Vulkan and OpenGL.
- [ ] One still bubble of about 380 pixels with 5,000 splinters beside the mock's right-hand bubble, same enlargement.
  Only when that holds does anything else follow.
- [ ] Forty neighbouring frames of a drifting, slowly rising bubble without a crawling or blinking splinter.
- [ ] The foot on a fused pair while it draws together.

## Judged

Beside the mock at the same enlargement, first the pair, then six mid-sized bubbles from a song at full size, then the
whole picture; from the side, above and below; in motion with a pair fusing. The film alone, crystals alone and both, so
that it is plain what each gives. The Visual Auditor sees it cold. Older ice pictures are shown beside it.
