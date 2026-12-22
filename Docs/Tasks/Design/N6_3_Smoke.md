# N6.3 · Smoke

## Summary

Smoke Signals, second design (22 Dec 2026). The operator on the first: "Generally very unappealing visually, I'd suggest
a complete redesign. Both the smoke effect is poor and pixelated, the ribbons are again jerky/blocky and not smooth and
the novelty of the effect is not truly felt." The first drew smoke as folded sheets of triangles from two spots; its
folds were finer than a pixel and nothing in it said "signal". This page holds the new concept, how it stays smooth, its
budget and what remains. The first design's text is in git (`1f1945355`).

## Index

- [The concept](#the-concept)
- [How it stays smooth at 4K](#how-it-stays-smooth-at-4k)
- [How it is built](#how-it-is-built)
- [Limits and budget](#limits-and-budget)
- [What remains](#what-remains)
- [Smoke Signals composition](#smoke-signals-composition)

## The concept

**At first glance:** a glowing coral wave low over a wet night floor, and above it, rising from its whole length, silk
smoke with the wave's own past written in it. Every beat the wave lets a line of light go. The line has the shape the
wave had at that beat; it climbs, and the ones before it climb above it, coral near the wave and violet further up,
until the air rolls them into spirals and they are only smoke. What was played some seconds ago is still there to read.
That is the signal.

**What sound does:**

| Sound | What is seen |
|---|---|
| A hit | A line of smoke as bright as the hit is strong leaves the wave along its length, in its shape at that moment, with a push of warm air under it. |
| How loud it is | More smoke, a faster climb and tighter curls; in a quiet passage thin, slow, almost straight threads. |
| The wave's own movement | It stirs the air: where a crest rises the smoke is thrown up, where it sinks the smoke is drawn down. |
| Silence | The wave goes on glowing and smokes a little; what is in the air drifts on and fades. |

**Why it is new:** other smoke answers the music only where it starts. This one keeps the last seconds of the music in
the air as shapes, and a real flow, not a drawn swirl, takes them apart.

**Light:** smoke is lit when it leaves, as bright as its hit was strong, and cools as it climbs. A strong hit shows
plainly: its line, the push of air under it and the wave itself answer together.

## How it stays smooth at 4K

The air and the smoke are kept on a grid, and a grid drawn large is what looks pixelated. So the grid holds only what is
smooth: how much smoke is at a place, *where along the wave* it was let go and *when*. The threads and the lines of the
beats are drawn from those two numbers for every pixel, as wide as asked and never finer than a pixel (`fwidth`), and
the grid is read through a cubic filter, so it has no squares. No triangle edge and no texel is ever seen.

## How it is built

*In work.* On the native core as it is (ABI 87): stored images carried from frame to frame, compute entries and one
draw.

- **The air** is a flat, incompressible flow in the ribbons' own plane, stepped once for each record by the time that
  passed. Warm smoke lifts it, the wave pushes it, wind and rise carry it, and a pressure solve keeps it from piling up.
- **The smoke** is carried by it: amount, birth place, birth time and warmth.
- **The draw** is a few sheets one behind the other at small distances from the ribbons' plane, each reading the same
  smoke a little displaced, so they part when the camera turns.

## Limits and budget

- **Ceiling at 4K: .6 ms** on the 4090, as before; the first design took about .1 ms.
- With Smoke off nothing is dispatched, drawn or kept.

## What remains

- [ ] The flow, the draw and their tests.
- [ ] The preset's own values, seen quiet and loud, over a dark and a bright picture.
- [ ] Cost at 1080p and 4K.

## [Smoke Signals composition](Plates/Smoke_Signals.jpg)

- Two ribbons, coral and lavender, seen from low in front; a steep fold left of the middle and a quieter return; fine
  strands, few sparks, a dark night and a wet textured floor over the bottom third. This frame first, without smoke.
- Two emitters on the rising coral fold: a broad one from its crest that arcs right and winds into one large spiral, and
  a smaller, lower one. Peach where it leaves the ribbon, lavender as it cools. Old whirls drift out of the frame.
