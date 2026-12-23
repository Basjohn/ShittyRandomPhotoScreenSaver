# N6.3 · Smoke

## Summary

Smoke Signals, second design (22 Dec 2026). The operator on the first: "Generally very unappealing visually, I'd suggest
a complete redesign. Both the smoke effect is poor and pixelated, the ribbons are again jerky/blocky and not smooth and
the novelty of the effect is not truly felt." The first drew smoke as folded sheets of triangles from two spots; its
folds were finer than a pixel and nothing in it said "signal". This page holds the new concept, how it stays smooth, its
budget and what remains. The first design's text is in git (`1f1945355`). **The second was refused on 23 Dec beside its
plate and lies on a branch, not in main; main still draws the first.** A new builder takes it from here: [what was tried
and what to do first](#for-the-next-builder).

## Index

- [The concept](#the-concept)
- [How it stays smooth at 4K](#how-it-stays-smooth-at-4k)
- [How it is built](#how-it-is-built)
- [Limits and budget](#limits-and-budget)
- [What remains](#what-remains)
- [For the next builder](#for-the-next-builder)
- [Smoke Signals composition](#smoke-signals-composition)

## The concept

**At first glance:** a glowing coral wave low over a wet night floor, and above it, rising from its whole length, silk
smoke with the wave's own past written in it. Every beat the wave lets a line of light go. The line has the shape the
wave had at that beat; it climbs, and the ones before it climb above it, coral near the wave and violet further up.
Smoke loses itself: on the way each line widens, thins, breaks into finer wisps and goes out before the top, so the
newest is the clearest and the oldest a breath. What was played a few seconds ago is still there to read. That is the
signal.

**What sound does:**

| Sound | What is seen |
|---|---|
| A hit | A line of smoke as bright as the hit is strong leaves the wave along its length, in its shape at that moment, with a push of warm air under it. Its light runs up through the smoke already in the air and is spent within half a second. |
| How loud it is | More smoke, a faster climb and tighter curls; in a quiet passage thin, slow, almost straight threads. |
| The wave's own movement | It stirs the air: where a crest rises the smoke is thrown up, where it sinks the smoke is drawn down. |
| Silence | The wave goes on glowing and lets nothing go; what is in the air drifts on and fades within seconds. |

**Why it is new:** other smoke answers the music only where it starts. This one keeps the last seconds of the music in
the air as shapes, and a real flow, not a drawn swirl, takes them apart.

**Light:** smoke is lit when it leaves, as bright as its hit was strong, and cools as it climbs. It shines where the air
folds it together and is clear where the air spreads it out: that is what makes smoke look like silk, and what keeps the
wave readable behind it. A strong hit shows plainly: its line, the push of air under it and the wave itself answer
together, and the line itself glows for a third of a second as it leaves. A little of its light stands in the haze and
on the floor around it, at once with the hit and spent slowly; it is added to values both already read, so it costs
nothing.

## How it stays smooth at 4K

The air and the smoke are kept on a grid, and a grid drawn large is what looks pixelated. So the grid holds only what is
smooth: how much smoke is at a place, *where along the wave* it was let go and *when*. The threads and the lines of the
beats are drawn from those two numbers for every pixel, as wide as asked and never finer than a pixel (`fwidth`), and
the grid is read through a cubic filter, so it has no squares. No triangle edge and no texel is ever seen. How tightly
the sheet is folded is how fast the time of birth changes from one place of the grid to the next, read to either side:
read over two pixels of the picture, a crease stood in it as a row of dark dots.

## How it is built

On the native core as it is (ABI 87): stored images carried from frame to frame, compute entries and one
draw.

- **The air** is a flat, incompressible flow in the ribbons' own plane, stepped once for each record by the time that
  passed. Warm smoke lifts it, the wave pushes it, wind and rise carry it, and a pressure solve keeps it from piling up.
- **The smoke** is carried by it: amount, birth place, birth time and warmth, let go along the ribbons' upper edges.
- **What the music said** is kept beside it, 64 times a second for 16 seconds. A hit counts by its own jump on the fixed
  scale (`hit_strength`; Reactivity guide 2B), not by the bus's own figure: that one is a tenth to a third in music and
  its lines drowned in the threads.
- **The draw** is one sheet in the ribbons' plane. It comes apart as it ages and as it climbs, first where little was
  let go; its old edges are frayed by small curls that climb with it.
- **What is carried on may never hold a number that is none.** The first frame of a new wave once came without its
  smoke, the flow divided by an empty span, and in a song that begins in silence black blocks stood in the picture from
  then on. That frame has its smoke now, and the two steps that carry something on drop such a number as well.

## Limits and budget

- **Ceiling at 4K: .6 ms** on the 4090, as before.
- **Measured 23 Dec** (1985 from 18 s, each frame with and without smoke in turn, 2595 MHz): the smoke takes **.34 ms at
  4K** (whole preset 4.68 ms) and .08 ms at 1080p (2.10 ms). The first design: .03 ms at 4K, whole preset 4.27 ms.
- With Smoke off nothing is dispatched, drawn or kept.

## What remains

- [~] The flow, the draw and their tests.
- [~] The preset's own values, seen quiet and loud, in motion over two songs, a pause and idle. (A dark and a bright
  picture behind it make no difference: the preset fills the card with its own night.)
- [x] Cost at 1080p and 4K (above).

## For the next builder

**Where it is.** The second design, complete, tested and measured: `6442a2edd` on `worktree-agent-ac1e7ff3132d7c9ce`
(it also holds the soft edge of a mirror image in calm water, `mirrorDrawn(..., calm)`). A draft of a third:
`48aa1d94f` on `smoke-signals-sheets-draft`, wired in but never compiled or drawn. Neither belongs in main.

**What was tried, and why it was refused**

| Try | What it looked like | Why it went |
|---|---|---|
| First design (main) | Sheets of triangles from two spots | "Poor and pixelated": folds finer than a pixel; no beat to be read in it |
| Second, first pictures | Threads drawn from place and time of birth | No pixels any more, but satin or marble: even bands |
| Second, `6442a2edd` | Bands that fray, fade and glow with each hit | Beside the plate at 2x it is agate or poured paint: broad even fills with dark contours, closed rings and eyes, shapes that do not rise, a wave that fills the picture so the smoke lies on it, colour by place instead of age, an empty floor |

**Why, and what to keep.** Smoke let go along both ribbons' whole edges copies the lens between two crossing ribbons:
that is where the rings come from, and no value cures it. A grid holds one even amount a cell, so it cannot show many
thin sheets over each other. Keep the clock and the way it hears a hit (`hit_strength`, by the hit's own jump), the
smooth ribbons, no smoke when idle, light never below idle, and a hit at least as bright as the first design's (32 L*
alone, 47.7 in place).

**What the lead asks for** (23 Dec): two or three plumes on the wave's highest crests, clear night between them; one
puff a hit, brighter, thicker and rounder the stronger it is, a thin thread between hits that the voice bends or
thickens; a puff clear of its crest within .4 s, slowing, leaning, winding into one or two large spirals high up and
gone before the edge; thin, almost clear sheets that shine only where folded or seen edge-on, with uneven, broken hair
lines; the wave low enough to leave the upper 40 % free; colour by age (peach, coral, lavender); a floor of blurred
coral and violet columns, from the reflection styles there are. One early picture beside the plate's crop before polish.

**What I would try first:** the draft. Rings of points stand on a crest of the first ribbon and are carried in the
wave's own coordinate; every hit sends a rolling ring of air through them, slow whirls wind them up high; the draw joins
them to strips and lights each pixel by how much of a sheet lies behind it, so a fold becomes a fine line that ends
softly (the first design's fault). Compile it, try values through `SMOKE_TRY`, look at 1985_loud1 at 17.0 to 22.0 s
beside the plate, then place the wave by the preset. Source Place and Source Length then have to give way to how many
plumes and how wide; `SMOKE_TRY` goes. If the sheets fail, read the second design's grid three or four times, each
reading shifted by its own slow curl.

**Learned about the engine and the cost.** The second design takes .34 ms at 4K; up to 1.0 ms is allowed if the picture
earns it. ABI 87 is enough: compute entries keep stored images and buffers from frame to frame, and a vertex stage may
read such a buffer. The scene has two samples a pixel, so a bright silhouette needs its own soft end. A number that is
none, once carried on, stays for ever: compilers drop `isnan`, so ask the bits. A slope read over two pixels (`dFdx`)
breaks up at a crease: read the grid to either side. The smoke is what came before: a still needs every frame of the
last four seconds drawn. Compare costs frame by frame with and without smoke, since the card's clock swings. Helpers for
that, for strips and for the plate at 2x: `.artifacts/handover/smoke_tools/`.

## [Smoke Signals composition](Plates/Smoke_Signals.jpg)

- Two ribbons, coral and lavender, seen from low in front; a steep fold left of the middle and a quieter return; fine
  strands, few sparks, a dark night and a wet textured floor over the bottom third. This frame first, without smoke.
- Two emitters on the rising coral fold: a broad one from its crest that arcs right and winds into one large spiral, and
  a smaller, lower one. Peach where it leaves the ribbon, lavender as it cools. Old whirls drift out of the frame.
