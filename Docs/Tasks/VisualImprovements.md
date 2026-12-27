# The operator's visual improvements of 22 December

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

Nine improvements the operator asked for on 22 Dec 2026, in the order they are built: the Voxel Sphere's flicker first,
because it can hurt, then its tracer and its fragments, the Pause glyph, a shadow for Extruded Spectrum, three Waveform
looks and Neon Lake's Crescent Gap. Each has one box, `[~]` until the operator has accepted it. **On 23 Dec all are
built and in main but two:** Smoke Signals' new design (8) and the digital clock's distance from its frame (12).

## Index

- [The words](#the-words)
- [The boxes](#the-boxes)

## The words

> Give Extruded Spectrum a proper cast shadow behind it. The shadow should be flat coming out from the extruded shape
> |___ where | is the Spectrum and ___ is the shadow. 90degrees. This is an optional shadow enabled in the Studio.
>
> For Waveform:
> Shadow Theatre's shadows are blocky/smudgy extra around edges. Can we improve that without cost?
> Rain Slick: Can we make the geometry a little more fine and the ribbons significantly smoother/curved? They're a
> little rough.
> Smoke Signals: Generally very unappealing visually, I'd suggest a complete redesign. Both the smoke effect is poor and
> pixelated, the ribbons are again jerky/blocky and not smooth and the novelty of the effect is not truly felt.
>
> For Neon Lake:
> Crescent Gap: Moon has a cut into the black circle that looks unnatural. Colour of moon doesn't match its rays, rays
> don't feel like they come mostly from the lit side, in fact in the middle there are more rays from the darkside. Water
> is transparent to the desktop background which is bad. Water barely reacts even in loudest music.
>
> In Context Menu the Pause Glpyh is misaligned with the other glyphs.
>
> While Voxel sphere has more interesting and rapid reactions it no longer has any fragmentations or particles? The
> tracer also gets stuck in one section often. Other lights also flicker a lot which is undesireable. Light activity is
> good but flickering will kill me and others given I'm epileptic. Light changes need to be generally gentle but still
> reactive. Fragmenting should still be optional and shown off in at least one preset.

On the flicker limit, the same day: "Still make things reactive, rain is not a general trigger." So the limit is for
light only: lamps, glows, zone brightness, bloom, a large area swinging between bright and dark. Those are eased and
still follow the music clearly. Fine moving detail (rain, particles, splashes, ripples, sparkle, fragments, a shape that
moves) is no trigger and is not damped. A Sphere that is calm but answers the music less is not a pass.

Later that day, and it weighs more: "No need to be so paranoid about flashing, one mode was merely too excessive, we do
need a degree of reactivity you know." Again, the same evening: "Make sure extra subagent isn't being overzealous about
'flicker' or flashing either." And on what had been softened for it: "Don't revert it all, balance."

**What holds now:** only a lamp or a large area that strobes at full strength more than about three times a second, over
and over, is out; the design shows that, nobody measures for it. Nothing is eased, damped, dimmed or slowed for fear of
flashing, and a weak answer to a hit is made stronger. Particles, smoke, water, ribbons, fragments and every movement of
shape are never flicker. `light_flicker.py` stays as a tool for a mode somebody complains about. What the Sphere's first
calm version softened comes halfway back (box A). Boxes 8 and 9 are judged by how clearly they answer the music.

## The boxes

- [~] **1. Voxel Sphere: no light strobes.** A measurement any mode can use
  (`tools/visualizer_replay/light_flicker.py`): opposing swings of light a second, for the whole picture, for every
  tenth-of-the-view field and for a single light, with the small moving detail counted apart. The ceiling is WCAG 2.3.1
  and ITU-R BT.1702-3 (Harding); the aim lies far below it. Then the other modes and presets are measured and any near
  the ceiling is named for the lead. *Built 22 Dec:* the lights swell and dim apart from the shape; 0.5 flashes a second
  over any field where it was 2.5-5.0 (the limit is three). Too calm: box A gave the reactions back. *The other modes,
  22 Dec* (every preset, 20 loud seconds of one song, movement counted in): the worst field of any preset has 0-1.0
  flashes a second in Neon Lake, Waveform, Extruded Spectrum, Oscilloscope, Bubble, Extruded Bubble, Devcurve and
  Concrete Rain; no red flash above 0.5, none over the screen. **Only Spectrum comes near the ceiling**: 1.0-3.5 (preset
  1: 0.5), preset 5 above it for its worst second, 4 and 8 on it. Its stills show bars of steady brightness rising and
  falling together, so it is movement of a large filled shape, not a lamp: left alone (the operator exempts movement of
  a shape). Concrete Rain's whole picture swings 4.5 times a second by 2 L* or more (5 L* in one frame at most), below
  what counts as a flash.
- [~] **2. Voxel Sphere: the tracer travels.** Why it stands in one section, mended at that cause; its coverage over
  whole songs. *Built 22 Dec:* its course was a fixed belt over 18 % of the ball, and the ball's turn ran against it. It
  now passes 75-78 % at twice the speed.
- [~] **3. Voxel Sphere: fragments again**, an option, shown off in at least one preset, within box 1's limit. *Built
  22 Dec:* the option had been off in every preset since the eighth round and moved only one closed slab. Now single
  blocks break off where the hit lands (Rainbow Exhaust) or fly in and land (Rainbow Intake); 0.5-1.5 flashes a second
  over any field, against a limit of three.
- [~] **4. Context menu: the Pause glyph in line** with the other rows' glyphs, in both states and at every scale.
      *Built 22 Dec:* every glyph has one box of its own, its ink centred, in the saver and in Settings' preview.
- [~] **5. Extruded Spectrum: a cast shadow** flat on the ground, square to the standing spectrum, from its foot, live
  with the bars; an option in the Studio. *Built 22 Dec:* on the floor behind the bars, sharp at the foot and soft at
  the tips, twice or five times as long as each bar is high; off in every preset (Silver Shine had it stored as on from
  before; turned off, since from the front it only darkened the ghosts). It needs a tilted or turned view to be seen.
- [~] **6. Waveform's Shadow Theatre: clean shadow edges** at no more GPU cost. *Built 22 Dec:* the shadow is read as a
  smooth curve between the light map's cells. The auditor prefers the new edges; two finer points stay open on the
  shadow's own page ([N4.h](Design/N4_h_Shadows.md)).
- [~] **7. Waveform's Rain Slick: finer geometry**, clearly smoother and rounder ribbons. *Built 23 Dec, for every
  preset:* twice the pieces across a bowed ribbon for the same number of points; threads, rims and free strands without
  stairs or dots, as strong as before; rounder stones; Rain Slick's light on the water larger, brighter and more
  colourful than before, with soft edges. How it works: [lines of light](Design/N4_h_Shadows.md#lines-of-light).
  Pictures and strips of neighbouring frames: `waveform/ribbon_rims/`.
  - **Decided 23 Dec:** the smooth ribbons go to every Waveform preset, not Rain Slick alone (they come from the ribbon
    text all presets share). The operator, after seeing old and new: "I don't see a loss so far", then "The rim light
    should be restored but the smoothness of these ribbons maintained." So: rims as bright and strong as before, no
    stairs; reflections no weaker than before (measured the same in 1 to 8, 10 and 11; Rain Slick's light on the water
    came out weaker and is to come back). Night Drive is shown again before the merge.
- [ ] **8. Waveform's Smoke Signals: a new design.** *Deferred (operator, 27 Dec)* with [every new
  primitive](../../Future_Work.md#primitives-after-the-ice-deferred-27-dec-2026). Two tries were turned down; the plate,
  the direction and what was learnt are in [the design](Design/N6_3_Smoke.md).
- [~] **9. Neon Lake's Crescent Gap**: a natural crescent, rays in the moon's colour and mostly from its lit side,
  opaque water that answers the music. *In main 23 Dec after six rounds:* the Visual Auditor found all five wishes met;
  the operator has not seen it live. Left, small: a lone hit's ring still looks drawn, short barred strips beside it, a
  smooth patch in the far channel, two upright creases in crests ([list](Design/N4_k_Shafts.md)).

The Visual Auditor's follow-ups to boxes 1 to 5 (22 Dec; c2434deeb is merged as it is), after boxes 6 to 8, in this
order:

- [~] **A. Sphere: every hit visibly lights its own place**, quickly, and a light still up sinks far enough for the next
  hit to be seen. *Built 23 Dec, halfway between the old lights and the first calm ones:* a hit brightens its place by
  16.0 L* in the median (old 21.5, calm 5.2), a strong one by 19.9 (old 26.0), nine tenths of it after 44 ms (22, 176),
  and more on top where it still glows; the voice's colour is whole after 33 ms (11, 130) and shows from its first
  breath; the tracer's light comes in 0.08 s (0.045, 0.16). Pictures: `sphere/light_flicker/20261223_lively_pictures/`.
- [~] **B. Sphere fragments: the inward burst is weaker.** Its cubes come from a little further out and carry more of
  the ball's light; the smallest crumbs go or grow. *Built 23 Dec:* they start 1.6 times as far out, are lit in their
  own hue and brightest toward the ball, and nothing smaller than half a block is drawn. *Accepted by the lead from the
  pictures, 23 Dec;* one trip in steps of a tenth of a second (`sphere/fragments/20261223_trip/`) shows the pieces grow
  in, turn, come down and fall into place without a leap: place, turn and size all end at the block's own. *Last look,
  23 Dec:* frame by frame they stood clear of the ball at half size from their first picture on, and a near one was cut
  at the picture's top. Now each breaks off its own place whole, flies out and comes home, and turns back before its
  corners meet the edge. Pictures: `sphere/fragments/20261223_leaving/`. *The last piece of it, 23 Dec:* the highest no
  longer gather under the edge, they are as bright as the cubes they came from, and the ball shows a dark gap where a
  block is away, which closes as it lands. Left as it is: with Outtake the pieces are copies over a whole ball; a gap
  there would sink the very patch the hit raised and needs its own way to close. Pictures:
  `sphere/fragments/20261223_home/`.
- [~] **C. Menu glyphs: one optical size and weight** (built with box 10, `rendering/quick/menu_icons.py`): Resume as
  high as Pause, a flat white gear, Images and the two switches' icons larger, the circular arrows heavier.
- [~] **D. Extruded Spectrum's shadow shows itself:** see-through tops cast a lighter shadow than the solid bars, or
  none; from behind it shows on the glossy floor where the mirror image hides its foot; a preset of its own with a
  turned view and Distant. Check whether it is cut at the card's edge or only at the test picture's. *Built 23 Dec:* a
  ghost's shadow has 0.6 of a bar's strength; the shadow lies over the mirror image; preset 5, Long Shadows, is seen
  from behind with the shadow running toward the viewer. Only the test picture cut it: with Allow Overflow its target
  holds all of it up to the window's edge. Kept to the card it is shortened to what fits, and the row gives up 15 % of
  its size at most (from behind it had shrunk to a strip). *Turned round, 23 Dec* (operator: "the Extruded shadow should
  be behind the bars not facing us/users"): it lies on the far side of the row from every view, in plain perspective;
  going round, it draws in to nothing where the view looks along the row and grows out on the other side. Preset 5 is
  seen from high up and a little from the side, with fewer bars and no mirror image. On a nearly black wallpaper it
  hardly shows. Pictures: `extruded_spectrum/cast_shadow/20261223_far_side/`. *The bars' own shape, 23 Dec* (the lead:
  it read as soot; the operator: "half the length they should be"): twice as long (Nearby 1.0, Distant 1.9 bar heights),
  its end firm enough to read each bar's height in it, the gaps between neighbours closed soon behind the foot. The
  expanded view steps back until it holds the whole shadow. Pictures:
  `extruded_spectrum/cast_shadow/20261223_bars_shape/`.

Added by the lead on 22 Dec from the Visual Auditor's findings, low priority, after the boxes above:

- [~] **10. Context menu: one icon column, one label edge.** Labels started at five different places and the Images,
  Dimming and Interaction icons were specks beside the gear. The audited pictures are older than box 4's change: check
  it first. *Built 23 Dec by the Theme Studio's agent:* the icons are drawings of one set
  (`rendering/quick/menu_icons.py`), one size and one weight, Resume as high as Pause, a flat gear, a pointer for
  Interaction Mode (it had Ban Image's sign). The rings of the two rows with a state stand at the row's end. Settings'
  preview draws the same.
- [~] **11. Card icons.** The refresh icon on feed and news cards is far fainter than on Gmail and Reddit (contrast
  1.6:1 light, 2.4 dark, 2.7 glass): one strength on every card. Weather's wind icon is a dot and broken strokes: a
  whole icon as heavy as the drop and the umbrella. Glyphs and their roles only; the themes' colours and the dialogs
  belong to the Theme Studio's agent. *Built 23 Dec by the Theme Studio's agent:* Feeds dimmed its sign to 45 % outside
  Interaction Mode and drew it thin; the sign now has its strength in one place. The wind icon was a frozen frame of a
  moving one and is drawn whole.
- [ ] **12. The digital clock's distance from its frame** (Visual Auditor, 23 Dec): on a card as large as a feed its
      text stands 8-11 px from the frame, far closer than any other card's.
- [~] **13. Extruded Bubble: a bubble dissolves into the surface from its top down** (operator, 24 Dec: "I do like our
  default fade but I'm wondering if there's a cheap dissolve style fade that looks better and basically fades from the
  part reaching the surface down? If this is expensive don't worry about getting it"). Its place is the live plan's
  visual line, item 4, by a fresh builder.
  - *Built (27 Dec), off by default and on in Ice Passage alone:* Dissolve At The Surface, in the Studio under Water &
    Glass. Films of fade beside dissolve on Night Water, Canopy Cut and Ice Passage are in
    `.artifacts/evidence/visualizers/extruded_bubble/ice/20261227_drift_growth_dissolve/`. As wanted below but for one
    thing: what stands above the surface is not cut before the bubble leaves, only from then on. Where it is on beside
    Ice Passage is the operator's to choose.
  - *Before:* a bubble rises until its middle reaches the water's surface (`WATER_SURFACE_Y`), then all of it fades
    evenly in 0.9 s (`FADE_OUT_SECONDS`) while it goes on rising. Its upper half stands above the surface until then.
  - *Wanted:* what is above the surface is gone, and once the bubble leaves, the edge runs on down to its bottom. The
    glass shader knows the height of each place already, so this is a comparison for each pixel of the glass and no
    pass, texture, buffer or number from the simulation: `edge = mix(bottom, min(top, surface), alpha)`. When a bubble
    leaves, how long it takes and every reaction stay as they are. Fading in, popping and leaving at a side or an end
    plane keep the even fade; so do the scenes without a surface.
  - The edge is uneven by the noise the shader has, with a thin bright line of wet film on it that thins as it runs. A
    formation has one edge for all its members (its highest top, its lowest bottom), because it leaves as one body. The
    ice goes with the glass under it, last of all, for it hangs below.
  - All twelve presets share this glass, so the operator sees a film of before and after first (Night Water, Canopy Cut
    and one with ice), and the even fade stays until they have chosen. Cost against main at 4K, on both backends.
- [~] **14. Voxel Sphere: no round spots on the cubes, and single blocks for tracer and voice** (asked for on 24 and
  26 Dec; built 26 Dec, the operator has yet to judge it). The gloss is lines of light over a face and triangles at its
  corners: a wide line with a narrow one beside it, which may fade out partway over the face. The operator chose this
  first version over two later ones: every cube mirrors one light, so all lines run the same way, and a place, lean or
  width of its own for each cube looked contradictory. Nothing on a matt finish, no new control.
  - The tracer is three single blocks at most, which part outward when they come close. The voice is three surface
    blocks that touch, one of them in full light, and walks to its next place block by block ([as
    built](../Reference/Sphere_Visualizer.md)). How the music drives and lights both is unchanged.
  - Pictures and verdicts: `.artifacts/evidence/visualizers/sphere/20261226_line_gloss` (`round_3` is what stands).
