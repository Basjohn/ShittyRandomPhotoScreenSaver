# 01 | Expanded Visualizer: one Visualizer over a whole display

## Summary

The contract of the Expanded Visualizer, which takes the one Visualizer over a whole display of the saver: who owns
what, what stays dormant, the geometry, the takeover's states, the wallpaper under it, the widgets, the overlays and
Fullscreen Edit. It is built. The page is cited by section number from the code, so the numbers and names stay. What is
still to be measured or checked is in [`Docs/Tasks/Product.md`](../../Tasks/Product.md), item 3.

## Index

- [Scope](#scope)
- [0. Owners, dormancy, lifecycle and budgets](#0-owners-dormancy-lifecycle-and-budgets)
  - [0.3 Owners (nothing gets a second one)](#03-owners-nothing-gets-a-second-one)
  - [0.4 Dormancy](#04-dormancy)
  - [0.5 Lifecycle](#05-lifecycle)
  - [0.6 The same mode at the card and at the display](#06-the-same-mode-at-the-card-and-at-the-display)
  - [0.7 Budgets, up to 3840x2160](#07-budgets-up-to-3840x2160)
  - [0.8 Layout](#08-layout)
- [B. Product behaviour](#b-product-behaviour)
  - [B1. Input and chrome](#b1-input-and-chrome)
  - [B2. Mode policy and authored state](#b2-mode-policy-and-authored-state)
- [C. Invariants](#c-invariants)
- [D. State machine and transactions](#d-state-machine-and-transactions)
  - [D1. Entering](#d1-entering)
  - [D2. Exiting](#d2-exiting)
  - [D3. Mode requests](#d3-mode-requests)
  - [D4. Moving to another display](#d4-moving-to-another-display)
  - [D5. Startup, Settings, Edit, shutdown](#d5-startup-settings-edit-shutdown)
- [E. Wallpaper under the covered display](#e-wallpaper-under-the-covered-display)
- [F. Widgets under the expanded card](#f-widgets-under-the-expanded-card)
- [G. Overlays](#g-overlays)
  - [Settings home](#settings-home)
- [H. Milestones](#h-milestones)
  - [M3c Fullscreen Edit](#m3c-fullscreen-edit)
  - [M3c: Display styles of the expanded card](#m3c-display-styles-of-the-expanded-card)
  - [M4 to M6](#m4-to-m6)

## Scope

All registered modes can expand, each by one descriptor flag. The Standard saver and the Dashboard have it, in the
existing Quick scene: no extra window, no product fork. SMP may reuse the meaning of a takeover, not the saver's window
code ([SMP plan](../ShittyMusicPlayer/02_ShittyMusicPlayer_Implementation_Plan.md)).

## 0. Owners, dormancy, lifecycle and budgets

### 0.3 Owners (nothing gets a second one)

| Thing | Owner | Never |
| --- | --- | --- |
| Capability `supports_expanded_display` | the mode's descriptor in `core/settings/visualizer_mode_registry.py`, read only through `resolve_expanded_display_capable` (registered, active, enabled and opted in) | a Settings flag or preset field |
| Intent `widgets.spotify_visualizer.expanded_display_requested` | canonical default, model field and normaliser; no mode prefix, so presets and Custom never carry it | a sidecar file, a per-preset copy |
| Effective state (§D) | the reducer `core/expanded_visualizer_takeover.py` (standard library only) and one coordinator a process, `widgets/spotify_visualizer/expanded_display_coordinator.py`, beside the host binding | QML state, ad hoc flags in `DisplayManager` |
| Expanded geometry | `resolve_expanded_visualizer_presentation` (`widgets/spotify_visualizer/presentation_geometry.py`), a variant of the ordinary presentation record | a stretched texture, the CUSTOM rect, the overscanned window |
| Widgets while covered | one display-local visual policy on the retained scene (§F) | `widgets.<id>.enabled`, family activation, layout slots |
| Wallpaper on the covered display | the batch seam in `DisplayManager` (§E) | a second queue, dropped completions |
| Overlay data | the existing Media model and the preset owner (§G) | a second GSMTC query, decoder or art cache |
| Visualizer owner, controller, clock, audio lane, renderer | unchanged (`Docs/Contracts.md`) | anything new |

### 0.4 Dormancy

While the intent is off nothing costs: no new QObject, connection, timer or per-frame branch on the ordinary path; the
reducer runs on events only; no new module is reachable from the common Quick import or an incapable mode (import scan,
`tests/test_visualizer_expansion_capability.py`); `tools/overhead_baseline.py` call counts do not move; a dark display
parks as an ordinary one and runs no fade.

### 0.5 Lifecycle

- One display generation owns one effective state. Every event carries the engine generation, the Visualizer activation
  and the physical display identity; completions carry the reducer's transaction id. Stale ones are rejected, never
  queued. The takeover's own generation is its admission serial, because the engine's advances with every preset and
  mode activation.
- Settings tears the runtime down as ever; the intent persists and the replacement generation judges it once at
  readiness, before anything is shown (no ordinary-card flash).
- Display power: an expanded display parks and resumes as an ordinary one.
- Losing the owning display, or a change of the display arrangement, retires the generation; the intent survives and is
  judged again.
- Terminal exit releases overlays, leases and GPU resources through the existing owners.

### 0.6 The same mode at the card and at the display

Expansion is a viewport, not another renderer.

- **Not edge to edge** (operator, 7 Nov: the card sits near the display's extents with its border and surface still to
  be seen; later the same day: it did not "reach nearly close enough to the screen borders"). The Default card is the
  display's visible rect inset on every side by what its chrome needs plus 2 px (`expanded_card_inset`: border width,
  the shadow's displaced body, `EXPANDED_CARD_EDGE_GAP`), capped at a quarter of the shorter side. Border, radius,
  colours, shadow and surface are drawn as the card draws them; shadows are not magnified. The other styles are in §H
  (M3c, display styles).
- **Contained, never cropped or stretched:** the viewport extent grows on the long axis only and one uniform scale maps
  it onto the card. The logical runtime keeps the ordinary extent, with two inputs from the drawn card: its framed view
  and the drawn world extent (`set_drawn_world_extent`, read through `logical_world_extent`). A mode whose simulation
  world is the extent lives in the drawn world, or positions and wakes stretch (`tests/test_bubble_expanded_world.py`).
- **Cycling while expanded** (operator, 7 Nov): a double-click skips modes that cannot expand and stays expanded; with
  no other capable mode it stays on the current one. An explicit choice of an incapable mode collapses (§D3).
- **Clip policy stays the mode's.** `CARD_INTERIOR` modes keep the card interior scaled; `VIEWPORT_RECT` modes
  (Sphere, Extruded Spectrum) keep theirs.
- **Sphere and Extruded Spectrum** use a horizontally centred, audio-independent fit with their own turn and tilt, no
  position or size setting. Extruded Spectrum's reflected ground sits at 68.75 % from the top so that bars take
  priority over reflections (they can clip at their theoretical maximum); the sizes are the operator's (1 Dec).
  `Docs/Contracts.md`, Visualizer geometry, owns the fit and the return (`tests/test_expanded_3d_composition.py`).
- **2D modes:** the line halo scales with the square root of the visible area against 420x280; Bubble's radius unit is
  the canonical card times `world_scale` (R-170; 72 live heroes on a 4K card). No second compressor (R-69).
- **Framed 3D modes:** the shared framed camera resolves its frustum from the expanded aspect; poses, starting views,
  keys, drag, inertia and wrap behave as at the card.
- **Spectrum** draws round(1.2 x) the authored bars on a horizontal expanded card, at most 64 (operator, 8 Nov: "20%
  more if fullscreen and horizontal"; `spectrum_display_bar_count.py`). The same logical bars are resampled, so logical
  frames are identical. Rejected: a count by the width's ratio with the bands computed again (it changes how Spectrum
  reacts).
- One engine, one tick, one cadence: expansion changes no DSP, floor, smoothing or ramp.

### 0.7 Budgets, up to 3840x2160

Measured as [Proofs §7](../../Guides/Visualizer_Proofs.md#7-smoothness-and-cost) says, card against display, median and
p90, conditions recorded.

| Budget | Full display | If exceeded |
| --- | --- | --- |
| Logical tick median | 2.5 ms or less (independent of resolution except Bubble's density: measure) | optimise the tick first |
| Render-thread time | 8 ms or less | soft layers (mist, bloom, reflection blur) at lower resolution, at their quality floor |
| GPU time a frame, median / p90 | 8 / 11 ms or less with soft layers at the floor | record it as a budget failure |
| Publish to swap, median | 20 ms or less | find the owner before any knob |
| Late frames under load | not worse than at the card beyond what the GPU difference explains | not accepted |
| GPU memory | scene targets at display size, recorded by target (RGBA16F at 4K about 66 MB, 4x multisampled about 265 MB plus depth) | a lower multisample count at full display is an authored choice, recorded by mode |

### 0.8 Layout

Expansion is not a layout: it writes no geometry, moves no widget and collapses to the committed layout. The resting
place is the placement policy's (`docked_to`). Arrange never shows an expanded state.

## B. Product behaviour

1. **Expanded** is the selected Quick scene's visible display rect, inset as in §0.6, at that display's DPR and monitor
   identity. Not exclusive fullscreen, no new window.
2. **Entering:** by the glyph or V, a gentle fade-through to the display-wide card; ordinary widgets on that display
   fade out. Other displays go on. The volume OSD stays.
3. **Exiting:** the collapse glyph or V, loss of the capability, or a move. The authored presentation returns exactly.
4. **Modes:** double-click and context menu keep their meaning (§0.6, §D3). Middle click cycles presets only.
5. **Other displays:** no fades, audio change or queue change; shared providers live while any consumer needs them.
6. **Overlays:** §G.
7. **Intent:** per settings profile. It takes effect only if the current mode supports it, the owner is live, the
   monitor participates and no Settings or retirement is running. Losing eligibility does not write it off, except that
   choosing an incapable mode clears it (§D3).
8. **Restore:** startup, Settings and topology replacement judge the intent once at readiness. A missing explicit
   display stays unadmitted.
9. **Size:** viewport and frame are computed from the target display, never cached from another.
10. Themes, card chrome, opacity, OSD colours and user content are untouched.

### B1. Input and chrome

- The full-display glyphs are vector arrows on the card's bottom-right glyph row, relative to the display the card is
  on: **Up** (this display; **Down** to collapse while expanded), **up-left** and **up-right** to the display on that
  side. Only those that apply show; a single display or a vertical stack shows Up alone. Left and right come from the
  arrangement, never the index (`core/display_neighbours.py`; a display that overlaps horizontally is not beside).
  One row holds, left to right, preset steps, Rotate Widget Content (Edit), Reset Camera and the glyphs, on the card and
  the display (operator, 8 Nov; `tests/test_visualizer_glyph_row.py`). Tips are ALL CAPS and say what happens relative
  to the Visualizer, never a display number.
- V presses the glyph for this display (no repeat; refused under the context menu and Edit).
- A glyph consumes its own presses, a double-click's second included. No invisible hit areas, none under the menu.

### B2. Mode policy and authored state

Registered, enabled, active, capable and expanded are five different things. Expansion makes no disabled mode active,
keeps one intent, writes neither mode Custom nor layout CUSTOM, and changes no mode's clip or shell policy. A preset or
Custom replacement of the Visualizer section keeps the intent
(`tests/test_visualizer_expansion_persistence.py`).

## C. Invariants

- One scene and window a display; one controller, logical clock, audio lane and renderer; no second source or context.
- No per-frame GUI scans, Python timers, render-driven clocks, `frameSwapped` update loops or duplicate Media queries.
- No mode's look, reaction, preset data or user values change to buy time.
- No early retirement: the logical runtime's stop and join, item release, queued callbacks, GPU resources and display
  transfers keep their generation fences.
- A shared source or endpoint lives by its consumers; one display's visibility never makes a service dormant.
- Other displays keep their image order, accounting, authored transition, duration and stagger.
- A running transition finishes before anything that would detach its resources; nothing is cancelled or snapped to
  expand, and no missed wallpaper changes are replayed.
- A retained full-display viewport never leaks into the Settings dialog.

## D. State machine and transactions

States: `DORMANT` (no owner or capability), `ORDINARY`, `ENTER_PENDING`, `ENTERING`, `EXPANDED`, `EXITING`,
`TRANSFER_PENDING`, `RETIRING` (late callbacks ignored). Only the coordinator commits a transition; QML owns animation
and hit targets. A mode request or transfer arriving while an enter, exit or transfer runs is rejected, not queued; one
latest opposite glyph press is held to the running transition's end; a failed enter restores ordinary and waits for a
new edge. Tests: `tests/test_visualizer_expansion_reducer.py`, `..._coordinator.py`.

### D1. Entering

1. Read capability, enablement, routing, readiness, CUSTOM status and any running batch; reject without writing.
2. An Edit session is resolved by its own Save or Cancel, never silently.
3. A running transition is waited for on its own completion edge, not polled.
4. Keep a small transient record (display identity, ordinary rect, activation). No clones of settings or scenes.
5. Resolve the display-wide record through the presentation resolver (size and DPR checked first).
6. Cover the display's ordinary widgets (§F) and set its wallpaper policy (§E).
7. Fade through to the display-wide card on the existing publication edge.
8. Persist the intent once, when the user's enter commits. A failure restores ordinary.

The route swaps the publication sync's resolve and commit pair at the edge
(`VisualizerFullDisplay.set_expanded_display`, `set_presentation_route`), so the steady path has no per-frame branch and
a collapse restores the ordinary methods themselves. The controller always gets the ordinary record's metrics, so
CUSTOM, presets and Settings never see the display rect.

### D2. Exiting

1. Fence the expanded generation and its overlay animations.
2. Uncover widgets and re-admit what was suspended, with no duplicate shared owner.
3. Restore wallpaper eligibility with one coherent current source.
4. Fade through to the ordinary geometry, clip and shell.
5. Commit `ORDINARY`.

The intent is written False when the user's collapse is accepted (so a Settings visit during the exit cannot bring it
back). Settings, monitor loss and shutdown never write it.

### D3. Mode requests

- Capable to capable: stays expanded through the canonical activation; a failure keeps the old mode.
- Capable to incapable: the request is held until the collapse commits, then forwarded; if it is rejected, the still
  active source mode expands again.
- Incapable to capable: selects normally and never re-expands. The operator, 7 Nov: "Fullscreen is a special explicitly
  asked for function for the visualizer so a preset should not have the power to decide it." A switch to an incapable
  mode clears the intent once that mode is the Visualizer's (also when it was only held, and when a generation is ready
  on an incapable mode chosen in Settings).
- Middle click and preset steps never toggle expansion.

### D4. Moving to another display

A move retargets the live owner and never rebuilds it (operator, 11 Nov: "we do not want teardowns and rebuilds unless
absolutely needed. They are a last resort"). It binds the glyphs, Edit's display arrows and the hover transfer arrows.

- The generation (displays, widgets, wallpaper) and the logical owner (controller, runtime, engine or worker link,
  activation, mode state) survive. The GPU-held history (Extruded Bubble's drift) is captured as the fade-out starts and
  seeded on the target inside the core (one device a window, so it is a copy through host memory). Programs, targets and
  per-frame resources are rebuilt on the target, which is warmed before the swap (`begin_visualizer_prewarm`, bounded by
  the prepared reveal's deadline).
- One fade-through across both displays with the move at zero opacity: no ordinary card in between, nothing pops.
- **The ordinary placement stays the home** while the card is expanded elsewhere: collapsing warms the home display and
  fades back there; a refused return leaves it expanded where it is. A Settings return, reload or topology replacement
  in the same process brings the excursion back while its display lives (operator, 8 Dec); startup and a runtime rebuild
  resolve at the ordinary placement. An interrupted user collapse stands.
- A drag across the seam retargets at full opacity with the working card following; the drift history restarts there,
  by decision (operator, 7 Dec: capture only if cheap and without risk).
- A display added, removed or rearranged, or the owning display lost, rebuilds: the owner is generation-owned behind the
  destruction barrier ([Contracts](../../Contracts.md#physical-presentation)).
- Refused under Edit and for an incapable mode. Evidence: `tests/test_visualizer_display_move_retarget.py`,
  `tests/test_display_neighbours.py`; R-194.

### D5. Startup, Settings, Edit, shutdown

Mode and monitor are resolved first, then the intent; the reveal waits. Settings keeps the intent and the new generation
judges it once. Edit keeps the view (M3c): an unsaved draft is never discarded or saved implicitly, only the session's
own Save or Cancel ends it. Shutdown releases everything and keeps only settings.

## E. Wallpaper under the covered display

The expanded card is translucent, so the wallpaper under it shows. **The covered display stays a destination of every
image change and changes by a gentle Crossfade of the batch's own duration** (operator, 30 Nov); other displays run the
authored effect. Traced in [02_E0](02_E0_Covered_Display_Admission.md).

## F. Widgets under the expanded card

A display-local visual cover, not a disable (`set_ordinary_widgets_covered`, the one setter; `DisplayScene.qml`
`ordinaryWidgetsCovered`): the ordinary paint lane and its shadow lane fade out as ancestors, so family fades and the
startup gate are untouched; input stops at the edge; a root made while covered joins covered. The Visualizer card, its
shadow and the OSD lane are outside. Covering follows the takeover's edges, at most 0.25 s, no timer. Operator, 7 Nov:
widgets underneath had showed through as a double border.

Family services are **not** retired and re-admitted (Media keeps feeding the Visualizer's playback truth and volume
wheel, other backends are shared with other displays, and a rebuild could not return each widget as it was). What a
covered display still does beyond that is the operator's 11 Dec question, answered in
`Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`. The clock and the refresh edge already
stop. Tests: `tests/test_visualizer_expansion_widget_cover.py`, `..._covered_presentation.py`.

## G. Overlays

The operator's spec, 8 Nov. Two event-revealed overlays on the expanded display and nothing else. No volume rail (the
OSD owns volume), no permanent timer or poller, no second transport controller.

- **Preset name**, default top left, Title Case, fading on a preset change; the latest change wins.
- **Now playing**, default bottom left: artist, song, artwork, fading on a track change (the Media model's identity).
  Title, artist and the art swap together: never another track's art under the text. A pause is no event; resuming
  reveals it again.
- **Text** white (on its own card the theme's card text) with a soft shadow; a customisable font. Turning the text black
  over bright content without a per-frame read-back is an open item (Product.md).
- **Options** ([Fullscreen Mode](#settings-home)): any of four corners each, same-corner stacking with the newer nearer
  the edge; Always Show (content still crossfades; off by default); Media Controls (the Media card's one transport bar,
  `bar` or `floating` style; off); Seek Bar (off); Show On Hover, Now Playing (off) and System Stats (on), one
  non-blocking hover handler each, no timer; a theme card around an overlay (off).
- **Where they do not fit** (a very large text): what no longer fits in its corner's column, or would lie on an overlay
  of another corner, stands beside, a gap from what is in the way, beginning again at the corner's edge; where that is
  taken too, at the nearest free place of the display. The text keeps its size. Everything that fits stands in the one
  column, also a little nearer to its neighbour than the gap (down to half of it). The newest of each corner is placed
  first, then those behind them, so none waits for another. Only what has no free place on the whole display, the
  oldest, fades away until there is one; Fullscreen Edit shows it. No overlay travels across another: between the column
  and beside, and wherever the straight way would meet one (`wayMeets`), it fades out, they glide, it fades in at its
  new place. So does one whose corner or position is changed in Settings while it shows (`followPlacement`): it goes
  there once it is gone, and the others make room then. Places follow the size a card is going to have, and neighbours
  glide as it eases; a card whose new content sends somebody away keeps its size until that one has faded out. The
  preset's name gives back the width of a long name with the next one, and keeps the height of the highest until the
  song changes, so that names drawn larger and smaller in turn leave it standing. A moved overlay's offset counts from
  its place in the endless column as long as that puts it inside the safe area, so an arrangement made in Edit stays as
  it was made; else from its place beside, and there only while it leads onto nobody (`offsetFits`): meanwhile the
  overlay stands without it (`allPlaces` and `freePlace` in `ExpandedVisualizerOverlays.qml`).
- **Always Show** turned off fades an overlay at once; turned on, it comes to stand.
- **Fades** are one-shot QML animations from the event, never vanishing, never looping.
- **Priority:** the volume OSD over the overlay (which fades aside), then collapse, camera and preset controls, then the
  overlays; nothing steals focus, drag or wheel from the card. Overlays keep inside a safe area (border plus
  max(24, 2.5 % of the shorter side)), clear of the card's controls, at most 45 % of it in natural width.
- **Where:** `ExpandedVisualizerOverlays.qml` and `ExpandedOverlaySlot.qml`, loaded only while the display-wide card is
  drawn. Its optional card and transport bar fill composite over the live Visualizer (19 Nov), with their own saved fill
  opacity adjustments (-1..+1) that change fill alpha only.
- Text fits horizontally to the shared minimum and then elides (`MediaMetadataText.qml`).

### Settings home

A Visualizers pill, **Fullscreen Mode**, after Setup, holding every overlay option and the font, as one canonical value
`widgets.spotify_visualizer.fullscreen_overlays` (`core/settings/fullscreen_overlays.py`; defaults, one normaliser,
reset), a global Visualizer setting, never a preset value (`ui/tabs/visualizers_fullscreen_page.py`).

## H. Milestones

M0 (baseline), M1 (capability, intent, reducer; Gate 1), M2 (the display-wide viewport; Gate 2, §0.6), M2b (Spectrum's
bars), M3 (the widget cover, §F), M3b (overlays, §G) and M3c are built. The names stay because code cites them.

### M3c Fullscreen Edit

Operator, 8 Nov: Edit on the fullscreen Visualizer adjusts the overlays instead of going back to the full scene.

- Entering Edit on the expanded display keeps the view and opens the one `QuickCustomLayoutOwner` session
  (`start_fullscreen`) on the overlays and the volume OSD. Its Save writes only the overlays' value (and, after a
  content turn, the Visualizer's CUSTOM entry); the ordinary layout and layout slots stay byte-identical.
- **Edit beside the view:** Edit edits the display it was entered on (operator, 11 Nov): on another display it is an
  ordinary Edit of every display but the expanded one, which keeps running; moving Edit between the two displays goes
  through Cancel only when nothing is unsaved. Settings, a slot load or save, a transfer and an incapable mode are
  refused while a draft is open.
- Now Playing is one block whose parts (artwork, text group, controls, seek bar) are child items, moved and sized with
  ordinary Edit's child rules; the block's side handles give it room and artwork and text reflow as the Media card's do
  (operator, 11 Nov: it "should all behave the same as the media widget's edits do"). The artwork's border and shape
  are the Media widget's artwork settings. Its orientation is the display side its centre lies on; the text group's flip
  glyph overrides.
- Moves snap inside the safe area to its centre and the other items. The stored placement is offsets as fractions of the
  safe area from the corner, a scale and text extents in ems, so it reflows across displays. Changing the corner keeps a
  moved position as CUSTOM (15 Nov).
- The volume OSD is a part (offset and scale relative to its ordinary place, never changing it). Rotate Widget Content
  appears on the expanded card for modes that can turn their content.
- Tests: `tests/test_visualizer_expansion_fullscreen_edit.py`, `..._two_display_edit.py`, `..._overlay_settings.py`;
  `tools/now_playing_edit_sheet.py` compares with the Media card's Edit.

### M3c: Display styles of the expanded card

Operator, 12 Nov. `fullscreen_overlays.display_style`: **Default**, **Borders To Edge** (the frame on the display's
edges) and **Fullscreen (Hide Borders)**. A style changes only two inputs of the display-wide resolver, the margin and
the frame:

| | Default | Borders To Edge | Hide Borders |
| --- | --- | --- | --- |
| Margin | `expanded_card_inset` | 0 | 0 |
| Frame | the ordinary border and radius | border kept, square corners (rounded ones leave wallpaper wedges) | none |
| Shadow | as drawn | off | off |

The margin-0 styles use the scene's published visible rect (`visible_display_size`), never the window, so the card
keeps off the whole-logical overscan (R-63, R-192). Sphere and Extruded Spectrum overflow is held to the display rect
in the non-Default styles. A change while expanded is the same fade-through; nothing is rebuilt. Placements are never
rewritten by a style. On a monitor enclosed on an axis whose size is not whole at its DPR, Qt's stretch softens edges
(R-192, Watchlist). Default is bit-identical to the unstyled record
(`tests/fixtures/expanded_default_style_geometry.json`; `tests/test_expanded_display_styles.py`, `..._style_switch.py`,
`..._style_overlays.py`).

### M4 to M6

Open: the GPU and render-thread measurement with photo changes on the other display, the two-display checks, lifecycle
traces and resource counts across mode changes, Settings, hotplug and transfers, and the 4K figures against §0.7. The
boxes are in [Product.md item 3](../../Tasks/Product.md).
