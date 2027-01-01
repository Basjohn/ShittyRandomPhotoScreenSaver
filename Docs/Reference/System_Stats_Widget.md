# System Stats Widget — Current Product Contract

Stable widget/family id `system_stats`. A quiet glanceable card that answers "is the machine busy?" without becoming
part of the load it measures: whole-system CPU and RAM, system uptime, aggregate network receive/transmit, and the
graphics card's load at full clock where its driver tells it. It is not Task Manager and not SRPSS diagnostics;
`--usage` is separate, broader telemetry and never the product sampler or its fallback.

## 0. Decision

The widget is admitted only while its measurement cost stays beneath product noise and it is completely dormant without
an active card. Every source rides one sampler pulse. The GPU is read through its driver's own library (4.5; operator
lifted the refusal of the GPU on 24 Dec); what stays refused is Windows' counters (they returned `query_error` and took
about 363 ms to set up). The family is activated by default so Setup and its pill are visible; whether its card is on at
first is the canonical default's to say. The former `--devstats` gate is retired, with a one-time profile admission that
does not enable the member.

CPU and RAM source reads measured about 0.5–1.5 ms, idle and under contention.

Out of scope: process memory and tables, process/thread/handle counts, per-process or disk IO, temperatures and fans,
per-core graphs, history charts, log parsing, `--usage` topology refresh, frame-rate sampling and sub-10-second cadence.
AMD and Intel GPUs are a box in [the quality of life list](../Tasks/QoL.md).

## 3. One owner, its cadence and dormancy

`SystemStatsRuntimeService`, one per runtime generation, holds the lease count, generation, current immutable snapshot,
source handles and one low-priority worker pulse while the count is above zero. No sampler per display or card, no QML
poll timer, no second scheduler or monitoring framework without another consumer.

- Admitted only when `widgets.family_activation.system_stats`, `widgets.system_stats.enabled` and at least one card
  consumer all hold. First lease starts and warms; further displays share the snapshot; the last release cancels the
  cadence, fences the in-flight sample by generation and closes source state. Family deactivation and card disable force
  release; open Settings and descriptor import acquire and construct nothing.
- With no consumer: no sample, worker reservation, open query, baseline, QML animation or diagnostic service. Test it by
  counters and owner cardinality, not by invisibility.
- **Cadence:** fixed delay from completion; 10 seconds is the canonical minimum and default, slower up to one hour. A
  faster one is forbidden. Changing the interval alters only the next one-shot; Uptime and Network make no timers. One
  collection is in flight; a due edge meanwhile is skipped, never queued.
- **One early reading after a start:** CPU and network are rates, so the second follows the first by one second, once
  per start, else the card says nothing for ten seconds each time it returns. The GPU's first reading is taken when the
  card begins to show. That one samples everything, so a CPU or network reading less than 0.9 s after the last keeps its
  baseline and result, and the early second reading stays owed until taken.
- Never on the GUI or Visualizer logical thread; use the managed worker at low priority.

## 4. Admitted sources

- **CPU:** one whole-system cumulative-counter read, delta from the previous accepted sample; no process or core
  enumeration; the first sample is warming; negative, reset or wrap anomalies reject the sample. A library helper only
  if measured not to take `--usage`'s process-tree paths.
- **RAM:** one whole-system memory status on the same pulse; used/total, no process memory.
- **Uptime:** boot time read once, elapsed derived on the pulse.
- **Network:** one aggregate byte counter on the pulse, rates from deltas over monotonic time; no network request or
  adapter rediscovery.

### 4.5 GPU — the driver's library admitted, Windows counters rejected

`core/gpu_load/` owns the reading and the number, for this card and for `--usage`. NVIDIA today, Windows and Linux.

**The number.** Task Manager's percent counts busy time at whatever clock the card idles at. Ours is the share of what
the card can do: busy % x clock / full clock while the driver says the clock is low for lack of work, and busy % as it
is while the card runs at the clock it can hold (nothing holds it, or a power or heat limit does). A card that is busy
all the time reads 100; the same work reads the same at every clock. The full clock is the one the card showed when
nothing held it, since the named highest is never reached under load (RTX 4090: 3135 named, 2775 run). A card on its
way up is not held either, so the first such clock counts only at two readings in a row and at half the named highest or
more; a faster one replaces it. Until one was seen the named one stands in and the figure reads an eighth low. One
owner: `core/gpu_load/number.py`.

**The cost** (RTX 4090, driver 610.88, the machine under other load): a reading as the card takes it 0.08 ms in
the middle, 95 of 100 under 0.17, longest 0.45; the driver's four calls are 0.045 of it. Its start is 14 to 39 ms, once.
Both on the sampler's worker. The library is opened only once a card with the row begins to show, after the first
picture, and goes with the last lease. A maker's library that costs over 0.1 ms a reading is not used.

**A moment, not an average.** The driver keeps a history of the busy % (0.21 ms to read) and of the power, none of the
clock, and a busy average does not go with one moment's clock. So one reading scatters: under an even load around 31 %,
eight of ten lay between 23 and 41 (998 readings), where the busy % said 72.

**The row shows only while load and clock both read well**; watts may be missing. Otherwise it fades, the card closes
up, and the log has one `[GPU_LOAD]` line with the reason. Never a zero or a guess. One failed reading is answered by
one fresh start at the next pulse (a driver reset) while the row stays as it is; a second is final for that start of the
sampler, so the row does not flap. A driver that gave no reading is remembered for the process until one comes, so no
place is kept for the row the next time. A machine without the driver never sees the row.

## 8. Accepted snapshot

`SystemStatsRuntimeSnapshot`: `revision` and a `CpuRamSample` (name kept for compatibility) with a status and value
each for CPU percent, RAM used/total, uptime seconds, network rx/tx and GPU load, clock and power.
Formatting belongs to preparation and presentation. A new sample alone rebuilds no QML tree.

## 9. Product UI

The card is deliberately quiet and readable, with four fixed metric panels and the GPU's second among them:

```text
SYSTEM STATS
CPU LOAD                         63%
Across all logical processors
GPU LOAD                         22%
Of the card's full speed
MEMORY                           71%
22.7 GB of 32.0 GB used
UPTIME                           3d 14h
Since system boot
NETWORK                          ↓ 6.20 MB/s
                                 ↑ 340 KB/s
```

No graphs or history, integer percentages, optional finite easing between samples, no cadence or architecture commentary
on the card. A value change never changes preferred geometry, and a warming or unavailable metric keeps the card's
architecture; only the GPU's row leaves, whole.

The rows' order has one owner, `ROW_ORDER` in `rendering/quick/widgets/system_stats.py` (the model's `rowOrder`), for
the card and for the rows over the fullscreen Visualizer. The GPU stands second, so that it is seen: a card too low for
every row drops them from the end, and the GPU's is among the last to go.

The GPU row is built like the others (operator, 26 Dec). Its tooltip has the clock, the watts and in plain words how the
number comes about; it shows while the pointer is the card's to use, as the card's glow does. Where a driver is
installed its place is kept from the start, so no row moves when the first reading comes, the card does not grow while
it fades in and Arrange shows the size the saver has. When it leaves for good, the rows after it close up in one glide.
The authored height holds four rows; a fifth adds 83, which keeps every row's height. A card with fewer other rows
shares its height anew. A box of its own (CUSTOM) keeps its place, size and scale: one that was made for four rows shows
CPU, GPU, Memory and Uptime on a machine with a GPU reading, and Network again without one or in a taller box. A CUSTOM
size saved without a logical box (corner, wheel, a moved part) holds the height of its saved shape, in the saver, in
Edit and in Arrange (`entry_with_its_box`), so it is drawn at the scale it was given. The tooltip stands under the GPU's
row, or over it where there is no room, in the theme's tooltip colours. UPTIME and NETWORK have no bar: their text
stands in the middle of the row.

**Nothing to show.** With no row chosen the card says so in one line of its small print and is as low as that line
needs; the same, in other words, where the GPU's row is the only one chosen and no card can be read (`emptyText`).
While the GPU's first reading is awaited its place is kept and the line does not show; if none comes, the row's place,
the card's height and the line go over into each other in the row's own glide. A box the user made (CUSTOM) stays
stored: the card stands low at its top, fills it in Edit, and has it again when a row is chosen. A box sized in Edit
while the card was low has no room for a row, so it gets the rows' height at its scale once one is chosen
(`height_with_rows_again`). Over the fullscreen Visualizer such a card shows nothing. A few rows are tall ones: in a box
too low for the first of them that row takes the room there is, so a card with a row chosen always shows one.

### 9.1 Over the fullscreen Visualizer

By choice: a switch on the System Stats page (Show Over Fullscreen Visualizer,
`widgets.system_stats.show_over_fullscreen`), off by default and only with the widget on. It is the third overlay of
`core/settings/fullscreen_overlays.py`, `system_stats`, top right; corner, Always Show, Show On Hover, Card, Border
and Fill Opacity stand on the Fullscreen page, place and size in Fullscreen Edit.

- **Rows of their own for this place** (`SystemStatsRows.qml`, `SystemStatsCompactRow.qml`; lead, 26 Dec): the card's
  readings, order and choice of rows, a quarter narrower at the same type size, each a section of its own. The small
  print that never changes stays on the card; memory used stays here, and download and upload are a pair. A row without
  a bar is lower. Bars and sections start and end on whole pixels.
- **It wears Now Playing's card** (operator, 26 Dec), and what that card does decides here too: the theme's own fill,
  as see-through as the theme makes it, never denser for the sake of a contrast figure; the theme's border, round
  corners and shadow. **Card** off: each section is a small card of its own in that look. Card on: the
  sections stand together on one such card, in the widget's own section colours. **Border** can be switched off; the
  corners stay round and, as Now Playing's without a border, the shadow is crisp. **Fill Opacity** makes the fill weaker
  or stronger, with the card and without it. Text, names and bars keep the widget's own colours.
- **The reader is the card's.** The covered card's own lease goes on while the rows are on screen
  (`SystemStatsPresentationModel.set_overlay_shown`) and stops when they are gone, when the saver is paused or the
  displays are off. No second lease, reader or timer. Another display's card is used when this one has none.
- **When it shows.** As its siblings do, together with them: it fades in on entering, a new preset, a new track and
  playback going on, stays a moment and fades out (operator, 27 Dec). **Show On Hover**
  (`fullscreen_overlays.system_stats.hover_reveal`, on by default; operator, 27 Dec) is Now Playing's, from the same
  piece: the pointer arriving where the rows sit fades them back in and holds them, and after it leaves they stay a
  moment and fade. In a shared corner each overlay comes back where it last stood, until an event stacks them afresh or
  an option or Edit changes. What stands keeps its ground: a hover never moves it, and a faded one is found only where
  nothing stands and comes back beside it. Two that faded at the same place come back together, stacked. No click or
  wheel is taken, and in Edit it does nothing. Always Show keeps the rows there. CPU and network need a second to be
  measured anew each time; until then their last numbers stay.
- **Size.** The overlays' font size and its own scale, at most a third of the display's width, no taller than what the
  controls leave, and no smaller than its small print can be read (9 px). Edit resizes from the frame on screen and
  stops at the same two bounds; a stored scale beyond them stays stored until a resize changes what is seen. A box lower
  than all the rows holds the first ones whole and lets the others go from the end, one glide each, as the card does;
  what height is left over the rows share, so they fill the box (operator, 27 Dec).
- **Place.** The sections, not their text, stand on the margin: with the text on it they crowd the display's side. It
  stands in its corner, level with its siblings ([three in one
  corner](../Future_Work/Expanded_Visualizer/01_Expanded_Visualizer_Implementation_Plan.md#g-overlays)). The 3D control
  hint, seen there once a mode for a few seconds, steps in beside it; the other overlays keep below the hint where
  System Stats does not stand (`topRightReserve`).
- **Edit** has a part for it only while it is shown.

## 10. Icon

The project-owned monochrome gear and spanner asset, through the normal resource path, tinted by header/icon semantics.
No web icon, icon font or family loader; it owns no animation or surface. The Widgets-page family pill sizes to its
label.

## 11. Card, scaling and child roles

An ordinary retained card under the [widget guide](../Guides/10_WIDGET_GUIDELINES.md): uniform corner/wheel resize plus
both `content_extent` axes, shared theme, stacking, global `CUSTOM` and edit mode, no family layout manager. The shared
`OverlayWidget` authored-root transform is always enabled, but its **effective scale is 1.0** after an axis-only gesture
has updated the logical extent; only a corner or wheel scale gives a non-unit outer/logical ratio. Never infer the
gesture from two dimensions differing during separate Qt property updates: that can shrink the whole scene during a
Y-only drag. Do not make a custom-GL card of it; QML rectangles, text and bars suffice.

The stable child roles are:

```text
header
header_separator
metric_panels
```

`header` owns header position, size and left/right orientation (flipping also reverses label/detail/value/accent
placement inside every card). `header_separator` is the painted line, with a larger Edit hit surface tracking the
stroke. `metric_panels` is **one block** round the whole visible stack and its gaps: moving or scaling it projects one
geometry record onto all enabled cards and scales the gaps with their height. Metric internals have no handles or
records of their own, and old per-metric records are not repurposed. The retained Edit delegate reads
`childNormalizationWidth`/`childNormalizationHeight`; samples do not rebuild the role array.

**Y compaction:** reducing height or resizing the block changes no Settings or sampler selection. Panels keep their
baseline height and step while the logical height contracts (a taller card may expand them; a first row that would not
fit at all is lowered to the room there is), only complete leading
panels that fit above the bottom margin are shown, and an incomplete trailing one is hidden whole and returns with
height. That count never feeds panel height, preferred size, parent growth or the `CUSTOM` owner. The grouped Edit
target follows the requested stack up to the same paint boundary, so it may reserve empty space for a hidden panel. Edit
handles and real panel bottoms never cross the bottom inset (converted from the family-local Y rail with the OverlayCard
content padding), on Save, reopen or corner scale. The panel outline uses the scale-aware 1.25 px baseline so it joins
the 5 px accent block.

Samples emit `sampleChanged`, child edits `customGeometryChanged`, parent reflow only `contentExtentChanged`, which
invalidates `authoredWidth`/`authoredHeight` without republishing labels or configuration. Dragging never wakes the
sampler; a sample never republishes child geometry.

## 12. Settings

Declared in `core/settings/widget_settings.py` (`SYSTEM_STATS`), which its page, card and sampler read.

Family activation, Enabled, Position/Monitor, ordinary font controls, default-on CPU, Memory, Uptime, Network and GPU
Load checkboxes (they decide what is sampled and rendered, inside the one pulse; panel selection persists while cards
are hidden), one Update Interval (10 s to one hour) and Show Over Fullscreen Visualizer (off). Expose no worker
priority, counter backend, diagnostic fields, history length or provider strategy. Defaults live only in
`core/settings/default_settings.py`.

## 13. Failure

A GPU that does not read well loses its row only (4.5). If CPU or RAM cannot meet the cost bar, shelve System Stats. Do
**not** answer by sampling on the GUI thread, hiding a costly call behind a long pause, lowering Visualizer cadence,
inventing a stale cache (the last accepted in-memory snapshot is kept honestly), falling back to `--usage`, or leaving a
warm sampler while the card is off.
