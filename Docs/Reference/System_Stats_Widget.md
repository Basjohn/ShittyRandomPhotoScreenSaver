# System Stats Widget — Current Product Contract

Status: **CPU/MEMORY/UPTIME/NETWORK/GPU (NVIDIA) IMPLEMENTED / PUBLIC — CURRENT ARCHITECTURE REFERENCE**
Current sequencing authority: `Current_Plan.md`
Stable widget/family id: `system_stats`

## 0. Decision

System Stats is admitted only while its measurement cost remains beneath meaningful product noise and it is
completely dormant without an active card consumer. `--usage` is separate, broader diagnostic telemetry, not
the System Stats product sampler.

The admitted source set is intentionally small, and every source rides the **same** sampler pulse: CPU, RAM, system
uptime, aggregate network counters, and since 26 Dec 2026 the GPU through its driver's own library (4.5). The operator
lifted the September refusal of the GPU on 24 Dec; what stays refused is the way tried then, Windows' counters.

### 0.1 Current runtime behavior and source-cost boundary

Whole-system CPU/RAM source observations measured roughly 0.5–1.5 ms across idle and bounded CPU-contention runs. The
persistent Windows GPU/VRAM counter candidate returned `query_error`, took about 363 ms on first setup and is **not** in
the product. The driver's library costs 0.08 ms a reading (4.5). No diagnostic or PID-scoped fallback was added.

System Stats is implemented as a normal product family. The family is activated by default so Setup and its pill are
visible; the member remains disabled by default. One runtime-generation owner submits a low-priority sample only while
at least one real retained-card lease is active; additional displays share its immutable snapshot. The cadence is
fixed-delay from completion with a canonical 10-second minimum/default (user-adjustable slower); one sample may be in
flight, and final release fences completion and closes/clears source ownership. Settings construction stays
source-inert.

The retained card can show CPU load, RAM percentage plus used/total, system uptime, aggregate Network ↓/↑ throughput and
the GPU's load. Each metric has a canonical default-on presentation/monitoring checkbox. Disabled metrics are skipped
inside the **same single sampler pulse** rather than spawning alternate samplers or merely hiding work. Enabled metric
panels reflow through the shared horizontal/vertical `content_extent`: extra width opens text/value lanes, extra height
above the authored baseline distributes panel spacing, and reducing height hides complete trailing panels rather than
shrinking them all. The fixed panel/step baseline and a single retained metric-stack Edit role use the shared
OverlayCard content padding to convert the family-local Y rail into the physical card paint boundary; Edit handles and
real panel bottoms must never cross the bottom inset on Save/reopen or after uniform corner scale. Panel selection
persists while cards are temporarily hidden, and reversing Y reflow restores those complete cards without republishing
outer geometry. Direct-axis CUSTOM changes remain presentation state rather than Settings geometry. The metric-panel
outline uses the scale-aware 1.25 px baseline so it visually joins the authored 5 px accent block without changing that
accent.

The card uses semantic Widget Theme roles, ordinary stacking/global-CUSTOM normalization and an original packaged
monochrome gear/spanner header asset. The Widgets-page family pill sizes to its actual label instead of clipping `System
Stats`. The temporary `--devstats` feature gate and parser token are retired, with one-time profile compatibility admission for the formerly
hidden family without enabling its member. Installed soak/visual debt lives only in `Current_Plan.md`.

## 1. Product goal

Provide a quiet glanceable card for the user-selected subset of exactly these admitted public metrics:

- whole-system CPU usage;
- whole-system RAM usage;
- system uptime;
- aggregate network receive/transmit throughput;
- the graphics card's load at full clock, where its driver tells it.

Other hardware telemetry is not pending. AMD and Intel are a box in [the quality of life list](../Tasks/QoL.md).

This is not Task Manager and not SRPSS diagnostics.

The card should help a user answer “is the machine busy?” without becoming part of the load being measured.

## 2. Explicit non-goals

The product sampler must not collect or display:

- SRPSS process RSS/USS/private memory;
- process tree / child enumeration;
- process/thread/handle counts;
- per-process CPU/GPU tables;
- per-process or disk IO enumeration/counters;
- temperatures/fan sensors;
- per-core graphs;
- historical database/long-lived charts;
- top-process lists;
- diagnostic log parsing;
- `--usage` heavy topology refresh;
- continuous frame-rate sampling;
- arbitrary user-configurable 100 ms / 1 s monitoring cadence.

Do not turn product Settings into a telemetry-profiler surface.

## 3. Architectural principle — event-owned lifetime, sparse sampled values

Activation/dormancy should be event-owned. Usage percentages themselves are rate measurements and require observations
over time, so a tiny bounded periodic sample while a consumer exists is acceptable and more truthful than pretending
CPU/network utilization can be fully event-driven.

Design target:

```text
card admission / retirement events
        -> acquire/release one runtime-generation-shared sampler lease
        -> while lease_count > 0, sample cheap OS-maintained counters every ~10 s
        -> immutable accepted snapshot
        -> all retained cards consume same snapshot
```

No QML polling timer. No timer per monitor. No sampler when lease count is zero.

### Cadence

- **10 seconds is the canonical minimum/default interval.** Settings may make the shared sampler slower, up to one hour.
- **One reading comes early after a start:** CPU and network are rates and need two readings, so the second follows the
  first by one second, once per start. Without it the card says nothing for ten seconds each time it comes back. The
  GPU's first reading is likewise taken when the card begins to show, not at the next pulse. That one samples
  everything, so a CPU or network reading that comes less than 0.9 s after the last keeps its baseline and its result,
  and the early second reading stays owed until it was taken.
- Faster-than-10-second product sampling is forbidden; the UI enforces the same minimum.
- There is still exactly one fixed-delay owner. Changing the interval alters only its next completion-relative one-shot;
  Uptime and Network never create their own timers.
- One collection may be in flight. If a cadence edge arrives while it is still running, skip it; never queue telemetry
  samples.
- Sampling phase does not need wall-clock exactness. Low priority and bounded drift are preferable to competing with
  visual presentation.

## 4. Admitted source set

### 4.1 CPU — admitted

Prefer a whole-system OS cumulative-counter source where one cheap read gives total/idle/kernel/user time. Compute usage
from the delta between the previous accepted sample and the current sample.

Requirements:

- no process enumeration;
- no per-core enumeration unless a later feature explicitly justifies it;
- first sample is “warming / unavailable” rather than inventing a percentage;
- negative/reset/wrap anomalies reject that sample rather than displaying nonsense.

An existing cheap library helper may be used only if measurement proves it does not invoke the expensive process-tree
paths used by `--usage`.

### 4.2 RAM — admitted

Read one whole-system memory-status snapshot on the same sampling pulse:

- used/total or used percentage;
- no USS/private/process memory;
- no extra cadence.

### 4.3 Uptime — admitted

Capture boot time once when the admitted source is constructed and derive elapsed system uptime on the existing sample
pulse. No polling source, history or per-frame clock is required.

### 4.4 Network throughput — admitted

Read one aggregate OS network byte-counter snapshot on the existing pulse. The first observation warms a private
baseline; subsequent receive/transmit rates are deltas divided by actual monotonic elapsed time. This performs no
network request, per-process enumeration or adapter rediscovery and owns no second cadence.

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

**The cost** (26 Dec, RTX 4090, driver 610.88, the machine under other load): a reading as the card takes it 0.08 ms in
the middle, 95 of 100 under 0.17, longest 0.45; the driver's four calls are 0.045 of it. Its start is 14 to 39 ms, once.
Both on the sampler's worker. The library is opened only once a card with the row begins to show, after the first
picture, and goes with the last lease.

**A moment, not an average.** The driver keeps a history of the busy % (0.21 ms to read) and of the power, none of the
clock, and a busy average does not go with one moment's clock. So one reading scatters: under an even load around 31 %,
eight of ten lay between 23 and 41 (998 readings), where the busy % said 72.

**The row shows only while load and clock both read well**; watts may be missing. Otherwise it fades, the card closes
up, and the log has one `[GPU_LOAD]` line with the reason. Never a zero or a guess. One failed reading is answered by
one fresh start at the next pulse (a driver reset) while the row stays as it is; a second is final for that start of the
sampler, so the row does not flap. A driver that gave no reading is remembered for the process until one comes, so no
place is kept for the row the next time. A machine without the driver never sees the row.

## 5. Sampler owner

One small product sampler owner coordinates the admitted source set.

Current owner:

```text
SystemStatsRuntimeService  (one per runtime generation)
    lease_count
    generation
    current immutable snapshot
    cheap source handles/counter query
    one low-priority scheduled worker pulse while lease_count > 0
```

Do not create one sampler per display/card.

### Lease rules

- first admitted card lease starts/warms the sampler;
- additional displays reuse the same accepted snapshot;
- last lease release cancels future cadence and closes/clears the admitted System Stats source state;
- in-flight completion carries generation and is discarded after last-release/recreation;
- family deactivation forces lease release;
- ordinary card disable forces that card’s lease release;
- Settings being open does not acquire a lease;
- catalogue/descriptor import does not construct the sampler.

The single runtime-generation service already shares accepted snapshots among display leases. Do not build an
additional generic monitoring framework without another demonstrated consumer.

## 6. Dormancy contract

Implemented admission:

```text
widgets.family_activation.system_stats
AND widgets.system_stats.enabled
AND at least one admitted presentation consumer
```

Because this is presently one widget, do not invent a broad speculative `system` family with unused members merely for
future symmetry. A same-name singleton family is acceptable if that best fits current family-activation machinery.

With zero effective consumers:

- no recurring sample;
- no worker reservation;
- no open PDH/performance query;
- no retained history/baseline beyond what is needed to safely shut down;
- no QML animation/callback keeping the card alive;
- no diagnostic `--usage` service activation.

Dormancy must be tested by counters/owner cardinality, not inferred because the card is invisible.

## 7. Threading / scheduling

Sampling must not run on the GUI thread or Visualizer logical-cadence thread.

Use the existing managed worker infrastructure at low priority if it can schedule a sparse one-shot without creating a
new permanent worker/thread. The owner schedules the next sample only while it still has a lease.

Prefer:

- OS calls with bounded constant work;
- no Python loop over processes/threads/adapters each pulse;
- persistent counter handles only when they materially avoid rediscovery cost;
- close/recreate handles cleanly on runtime generation change or source failure;
- skipped sample over queue growth.

Do not add a second general scheduler framework for this card.

## 8. Accepted snapshot

The landed cross-thread payload is tiny and immutable:

```text
SystemStatsRuntimeSnapshot
    revision
    accepted_monotonic
    CpuRamSample  # historical class name retained for compatibility
        cpu_status / cpu_pct | None
        ram_status / ram_used_bytes / ram_total_bytes | None
        uptime_status / uptime_seconds | None
        network_status / network_rx_bps / network_tx_bps | None
        gpu_status / gpu_load_pct / gpu_clock_mhz / gpu_power_w | None
```

Formatting (GB strings, whole-number percentages, labels) belongs in neutral preparation/presentation, not the source
collector.

Unchanged values may still advance accepted age/revision if needed for freshness, but presentation should not rebuild
its tree just because another 10-second sample arrived.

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

No cadence/rejection/architecture commentary belongs on the user-facing card.

Exact labels/layout are eyes-on work, but principles are binding:

- no scrolling graphs/history in v1;
- no twitchy decimal percentages; integer display is enough unless evidence says otherwise;
- small presentation easing between accepted samples is optional, finite and purely visual;
- displayed value changes do not change preferred geometry;
- canonical metric-selection checkboxes decide which underlying observations are sampled and which panels are rendered;
  they do not create a second sampler/cadence;
- authored geometry remains stable, while shared CUSTOM `content_extent` may redistribute enabled panels horizontally or
  vertically without mutating those settings;
- the admitted metrics do not collapse into a different card architecture when one value is warming or unavailable; only
  the GPU's row leaves, whole.

### 9.1 Over the fullscreen Visualizer

By choice: a switch on the System Stats page (Show Over Fullscreen Visualizer,
`widgets.system_stats.show_over_fullscreen`), off by default and only with the widget on. It is the third overlay of
`core/settings/fullscreen_overlays.py`, `system_stats`, top right; corner, Always Show, Card, Border and Fill
Opacity stand on the Fullscreen page, place and size in Fullscreen Edit.

- **Rows of their own for this place** (`SystemStatsRows.qml`, `SystemStatsCompactRow.qml`; lead, 26 Dec): the card's
  readings, order and choice of rows, a quarter narrower at the same type size, each a section of its own. The small
  print that never changes stays on the card; memory used stays here, and download and upload are a pair. A row without
  a bar is lower. Bars and sections start and end on whole pixels.
- **It wears Now Playing's card** (operator, 26 Dec), and what that card does decides here too: the theme's own fill,
  as see-through as the theme makes it, never denser for the sake of a contrast figure; the theme's border, round
  corners and shadow. **Card** off (the default): each section is a small card of its own in that look. Card on: the
  sections stand together on one such card, in the widget's own section colours. **Border** can be switched off; the
  corners stay round and, as Now Playing's without a border, the shadow is crisp. **Fill Opacity** makes the fill weaker
  or stronger, with the card and without it. Text, names and bars keep the widget's own colours.
- **The reader is the card's.** The covered card's own lease goes on while the rows are on screen
  (`SystemStatsPresentationModel.set_overlay_shown`) and stops when they are gone, when the saver is paused or the
  displays are off. No second lease, reader or timer. Another display's card is used when this one has none.
- **When it shows.** Always Show is on by default, since the card has no event of its own. Off: it comes with entering,
  a new preset, a new track and playback going on, as its siblings do together, and goes again.
- **Size.** The overlays' font size and its own scale, at most a third of the display's width, no taller than what the
  controls leave, and no smaller than its small print can be read (9 px). Edit resizes from the frame on screen and
  stops at the same two bounds; a stored scale beyond them stays stored until a resize changes what is seen.
- **Place.** The sections, not their text, stand on the margin: with the text on it they crowd the display's side.
  It stands in its corner, level with its siblings. The 3D control hint, seen there once a mode for a few seconds, steps
  in beside it; the other overlays keep below the hint where System Stats does not stand (`topRightReserve`).
- **Edit** has a part for it only while it is shown.

## 10. Icon contract

System Stats uses the landed **project-owned monochrome gear + spanner icon** through the normal resource/build/package
path. Tint/opacity follows existing header/icon semantics. Do not replace it with a fetched web icon, icon-font
dependency or family-local loader.

The icon is decorative identity only; it owns no animation cadence or accelerated surface.

## 11. Retained Quick / ordinary normalization

System Stats uses the same ordinary retained-card rules as the mature widgets:

- one retained Quick component inside the existing engine/window;
- stable item identity;
- descriptor uses the shared uniform **corner/wheel** outer-resize contract plus horizontal/vertical `content_extent`
  axes. The shared `OverlayWidget` authored-root transform is always enabled, but its **effective scale is 1.0** when an
  axis-only gesture has updated the corresponding logical extent. Only a real corner/wheel scale produces a non-unit
  outer/logical ratio. Do not infer the gesture from whether two dimensions happen to differ during separate Qt property
  updates; that can make a Y-only drag temporarily shrink the whole scene;
- side extent reflows enabled metric panels only; corners/wheel remain uniform and shared Restore Size clears extent
  back to authored geometry without changing X/Y/display;
- shared whole-card normalization/40% floor outside family side-drag policy;
- global CUSTOM disables authored stacking/adjacency globally;
- non-CUSTOM shared stacking/auto-fit;
- shared Widget Theme/Style Overrides/card border/header/glow semantics;
- shared edit-mode ownership;
- no family-specific layout manager or theme cascade.

CUSTOM child editing uses the same descriptor/session/persistence owner as the other retained widgets. The stable role
set is:

```text
header
header_separator
metric_panels
```

`header` owns the header position, size and semantic left/right orientation. Flipping it also reverses the authored
label/detail/value/accent placement inside every enabled metric card without creating separately movable label or value
proxies. `header_separator` owns the visible horizontal line; its larger Edit hit surface tracks the actual painted
stroke. `metric_panels` is **one editable block** enclosing the entire visible CPU/Memory/Uptime/Network stack (and the
GPU's row while it is there) and the gaps between enabled cards. Moving or scaling it projects the same geometry record
onto all enabled cards and scales their shared gaps with their height. The metric internals retain their QML-authored
positions relative to their own card; they do not have their own CUSTOM Edit handles or persisted role geometries.

**Y compaction and complete-panel admission:** the selected metrics remain the canonical monitored set; reducing card
height or resizing the grouped metric block must not change Settings or sampler selection. The family keeps each panel's
baseline height/step while the logical height contracts, rather than recomputing panel height from the new outer extent;
a taller-than-baseline card may expand panel spacing/height. It admits only complete leading panels that fit above the
authored bottom margin. An incomplete trailing card is hidden as a whole, and reappears when the Y extent increases.
This presentation-only count does **not** feed back into panel height, preferred outer size, a parent-growth requirement
or the shared CUSTOM owner. The one retained grouped Edit target follows the requested stack continuously up to the same
card paint boundary, retaining a resize surface while later panels are hidden; its visible rectangle may reserve empty
space for a hidden trailing card. There is no per-panel handle, repeated delegate creation, poll or new persistence
field. Save/reopen must agree with that painted boundary, not an unclipped logical stack.

The three-role semantic array remains stable when the metric subset, panel extent or authored normalization changes. Its
retained selected Edit delegate reads `childNormalizationWidth`/`childNormalizationHeight` on the family root; repeated
CPU/Memory/Uptime/Network samples do not reconstruct Edit roles. All metric cards share the same family-owned group
reflow and the shared CUSTOM owner persists only its block geometry.

These three roles persist through the ordinary CUSTOM `size_payload.child_geometry` carrier; Restore Size returns
them to the authored geometry without changing metric-selection Settings. Old per-metric child edit records do not
participate in the current layout. They are not repurposed as independent label/value/track layout authorities.

The sampling edge remains separate from editing: accepted runtime samples emit `sampleChanged`, child edits emit
`customGeometryChanged`, and changes to the parent logical reflow box emit only `contentExtentChanged`. That last narrow
signal invalidates `authoredWidth`/`authoredHeight` without republishing unchanged metric labels, font, colour or
configuration values on each pointer sample. Dragging/resizing child roles must not start/stop/wake the sampler, and a
10-second sample must not rebuild or republish child geometry.

Do not create a custom-GL card merely because the data resembles a performance HUD. QML rectangles/text/bars are
sufficient.

## 12. Settings contract

Canonical Settings/default state is landed and limited to:

- family activation entry;
- Enabled;
- Position / Monitor;
- ordinary font family/size controls consistent with other families;
- default-on CPU, Memory, Uptime, Network and GPU Load metric checkboxes;
- one user-facing Update Interval in seconds, canonical default/minimum 10 and maximum one hour;
- Show Over Fullscreen Visualizer, off by default (9.1).

Do not expose worker priority, counter backend, diagnostic process fields, history length or rejected hardware-provider
strategy. The interval control changes the one existing shared fixed-delay owner; it does not create another timer.

Defaults live only in `core/settings/default_settings.py`; derived snapshot/SST outputs must be regenerated/audit-gated.
Any new bucket ids participate in canonical UI-state schema with closed-by-default, one-open local scope.

## 13. Failure / fallback policy

If the GPU does not read well, its row leaves and the rest stays (4.5). A maker's library that costs over 0.1 ms a
reading is not used.

If CPU/RAM itself cannot meet the burden bar:

- shelve System Stats.

Do **not** respond by:

- sampling on the UI thread;
- hiding expensive calls behind 30–60 second pauses and calling them free;
- reducing Visualizer cadence/reactivity;
- inventing a durable stale-cache layer for sampled values instead of retaining the last accepted in-memory snapshot
  honestly;
- using `--usage` diagnostics as a silent fallback;
- leaving a warm sampler resident while the card is disabled.

## 14. Acceptance summary

Current implementation contract (installed validation status lives in `Current_Plan.md`):

- one shared sampler feeds every card instance;
- 10-second minimum/default cadence remains sufficient; slower user-selected intervals are allowed;
- no consumer means literally no recurring product telemetry work;
- CPU/RAM sources avoid process/thread enumeration;
- the GPU is read through its driver's library alone, and nothing of it is loaded before a card shows it;
- no diagnostic `--usage` service or heavy collector is reused;
- ordinary widget normalization/theme/CUSTOM contracts are inherited;
- the header has a canonical themed glyph or project-owned gear+spanner asset without a new icon subsystem;
- contention A/B shows no meaningful Visualizer freshness/reactivity/presentation-tail regression;
- the widget remains observably cheaper than the diagnostic system it was inspired by.
