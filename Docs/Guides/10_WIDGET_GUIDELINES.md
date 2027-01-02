# Ordinary Widget Authoring Guide

Canonical guide for adding or deeply refactoring a **non-Visualizer runtime widget** in the Qt Quick architecture. The
child editor of `CUSTOM` is [CUSTOM Child Geometry](Custom_Child_Geometry.md). `Current_Plan.md` owns which family may
be changed now.

## 1. Start with ownership, not pixels

Classify the concern first:

```text
application capability
ordinary instance enabled state
provider/backend/runtime state
presentation model/state
retained pixels
```

Family activation is application-level. Ordinary `enabled=False` is the casual per-instance off state inside an
activated family. Do not collapse them.

Before adding `FooRuntimeService`, answer:

1. Does meaningful non-pixel lifetime or state need a new owner?
2. Is there already a correct neutral owner?
3. What is the real cardinality: process, runtime generation, per display or per instance?
4. What recurring work, provider, cache and action authority exists before and after?
5. What retires it and fences stale completion?

Do not add a service for naming symmetry. A runtime-generation shared one is an owner and a lease on
`widgets/runtime_lease.py`; do not write its attach, start, stop and retire again. One that must go on while displays
are replaced says `per_generation = False`, and then none of its work may carry a display generation.

### Edit child roles

A new family declares its child roles as [CUSTOM Child Geometry](Custom_Child_Geometry.md) says (stable identity,
painted mapping, containment, flow, proof). On the card side:

- choose a purposeful editable unit (System Stats has header, top separator and one metric stack, no per-metric
  handles; Games You Follow has one story-tile group, never one record per story);
- the shared selected mapper projects the actual painted target through ancestor geometry, transforms and clip. For a
  QML `Scale` or `Translate` expose `customEditMappingDependency` from the applied transform object's own properties;
  never read the non-bindable `QQuickItem.transform` in a binding;
- never point a saved role at status or placeholder text while its real target is unavailable;
- snap guides are one retained item per axis with no-op updates; no per-pointer Settings writes, warnings, binding
  loops or repeated equal publications, and no throttling away of live drag or snap;
- a Qt test compares painted `QQuickItem` identity and clipped bounds through Save and reopen, not role names; never
  inspect a retired item or convert a `QQuickTranslate` to Python.

History: [R-88](../Historical_Bugs/R-88_QtQuick_Custom_Edit_Paint_Role_Churn_And_False_Test_Oracles.md).

### Icons, hidden sections and audio sessions

- Prefer retained wireframe vector icons to emoji for new navigation and chrome, inheriting the parent control's
  resting, selected, disabled and bright-white hover colours. Keep the existing shadow and interaction owners, with no
  icon timer or theme cache.
- A family that cannot paint a whole repeated section at a small Y extent hides whole trailing sections from
  family-owned paint readiness, without changing the monitored data, shrinking the saved `CUSTOM` block or feeding the
  visible row count into preferred parent size. The Edit target stays bounded to the card and keeps its identity.
- Windows endpoint (master) volume is not one application's mixer session. Only the shared system owner registers
  endpoint callbacks for Media and OSD; the Media application-session observer exists only with a live volume consumer
  and retires on source or endpoint change and dormancy. Its callback is read-only, coalesced to one GUI wake and never
  synchronises an unrelated tab or remote device. `GetAllSessions()` and COM registration run synchronously on the
  owning GUI apartment: accepted for Media until a stall is shown. Do not move COM interfaces across apartments, do not
  poll session volume and do not register per display.

## 2. Destination chain

```text
canonical capability/settings
-> WidgetRuntimeManager or existing neutral owner
-> coherent accepted runtime state
-> stable presentation model / bounded list model
-> Retained<Family>Presentation wrapper
-> OrdinaryWidgetPresentationHost
-> family QML
-> OverlayWidget / OverlayCard / ShadowedText
-> display's one QQuickWindow
```

The presentation host creates and retires retained items and applies outer geometry, root fade and card style. It is not
a provider, `SettingsManager`, cache owner or business controller.

What every card does alike is in `rendering/quick/widgets/card_scaffold.py`; do not write it again. The wrapper inherits
`RetainedCard`, or `InteractiveCard` when the card takes clicks, keeps its actions, calls `_place` and connects its
item's signals. The model inherits `CustomChildren` beside `QObject` for its editable children and declares
`customGeometryChanged` and `customChildGeometry` itself: PySide silently drops the notify of a Property whose signal
belongs to a base class. The family's adapter in `family_binder.py` inherits `FamilyAdapter`: its capability, its cards,
its component and its four classes; more only where the card does differ. Its service is one line in
`rendering/widget_runtime_services.py`: how it is built and which method of the model takes it. What is stored for it is
read through its [spec](#its-settings-declared-once). Bar: `tests/test_card_scaffold.py`,
`tests/test_family_adapters.py`; a new card gets its line there.

No extra accelerated widget window. No `QQuickWidget`.

### Its settings: declared once

A widget's stored settings are one `WidgetSettings` in `core/settings/widget_settings.py` (the Feed cards:
`feed_settings.py`), with one control for each key, beside one canonical default for each in
`core/settings/default_settings.py`. The rules behind it are the [Settings
architecture](../Architecture/Settings_Architecture.md)'s, read before a setting is touched. Out of the spec come:

- **the page** (`ui/tabs/widget_page.py`): its rows, headings that fold, tooltips, what is greyed and why, and the write
  of the one key a control stands for. A new widget gets no page file. A kind of row the page lacks is added for
  everybody, in `core/settings/section_spec.py` and `ui/tabs/spec_page.py`, which know no widget; one that only cards
  can have, beside `Place`;
- **what the card and its service read:** `SPEC.read(widgets)`, every value admitted, the default where one is missing
  or damaged. Neither reads the stored section by itself. Where a card has always taken more than the page's box offers,
  the control says so (`reads`);
- **what the close of Settings renews** (`renewed_keys`, `engine/settings_live_apply.py`);
- **its tests:** `tests/test_widget_specs.py` tries every spec there is. A file of the widget's own holds what only it
  has.

Rows that one control hides or greys stand together in `Rows` (`when`, `enabled_when`; `or_when` shows them all the
same); one control that another one greys says so itself (`enabled_when`), and Edit's own greying of a size is never
undone by it. `Strength` is a colour and its percent on one row, `Margin` the distance from the edge, two controls in
brackets stand side by side. What is in brackets behind a colour follows its swatch at once, up to three colours on a
row, and a colour behind a switch stands beside it: a swatch is too small for the columns of the drop-downs. `Text` is a
line the user writes, `Note` words that stand on the page (`look`: `info`, `good`, `aside`; `wraps`), and `Explained` a
control with its words behind it. A `Text` can fill its row (`wide`) and end at so many letters (`longest`), and
`Several` is any number of names out of a list. `Place` takes the tooltips of its two boxes. A heading (`Folded`) stands
while the page's own section is on; on a page of several sections `while_on` names those any one of which keeps it
there, and an empty one keeps it always: what is on a display must never be out of reach. Rows under no heading say it
themselves (`Rows(while_on=...)`). Headings can stand under a heading, and a section among the rows of another one can
have headings of its own, which go with its switch (each Feed card). `Own` is a place the widget's own code fills, for
what no other widget has (Media's player, `ui/tabs/media_player_row.py`); it names the controls whose words that code
says (`words`). What is no setting at all has no control there (the accounts, `ui/tabs/gmail_account.py` and
`ui/tabs/steam_account.py`): the page places it, and asks it anew whenever it is loaded. `words` of a heading say what
stands beside it closed, where the names of its rows would say it badly. A whole number with `tick` stands on a slider,
one with `lowest` says that word at its lowest (Off), and a `Margin` can stand beside another control. A key that a
running card takes as it is changed stays with its owner in `engine/settings_live_apply.py` and is not renewed at the
close.

A colour or opacity that a page does not show stands in the spec without a row (`offpage`): the Theme Studio edits it. A
card that stands in line with the others of its corner says `Place(stacks=("font_size", ...))`, the keys that change its
size, and gets its size in `ui/widget_stack_predictor.py`, for the line that says what it runs into.

Every widget has a spec, and every card, service and the close of Settings read it. What Steam's cards share beside it,
their words, frame and header, is `card_frame` and `themed_card_frame` in `rendering/quick/widgets/steam_common.py`.

## 3. Ownership patterns to copy

| Card | Owner | Reference |
| --- | --- | --- |
| Clock | neutral `GlobalClockTicker`, stable `ClockPresentationModel` per instance; no runtime service was invented | |
| Weather | `WeatherRuntimeService` under `WidgetRuntimeManager` owns provider, network, cache, cadence, retry, generation | |
| Media | the app's one shared owner, per-display `MediaRuntimeService` lease; separate app-volume and mute owners | |
| Reddit / Reddit2 | `RedditRuntimeService` per member over shared family rate-limit and policy; not a second provider | [Reddit](../Reference/Reddit.md) |
| Gmail | runtime-generation shared owner and process `GmailBackend.instance()` (cache, cadence, actions, sound) | |
| Steam cards | neutral Steam models, runtime, cache, privacy and provenance seams; `steam_progress` is Games You Follow | [Games You Follow](../Reference/Steam_Games_You_Follow.md) |
| System Stats | one runtime-generation shared sampler only while a consumer lease exists; no per-metric timers | [System Stats](../Reference/System_Stats_Widget.md) |
| System audio OSD | the shared GUI-apartment Core Audio source; no endpoint poll or per-display callback | [OSD](../Reference/System_Volume_OSD.md) |
| FEEDS | the shared source owner for all cards | [Feeds](../Reference/Feeds.md) |

Media artwork uses one process-engine image provider with stable runtime-owned identity and bounded retention;
presentation never becomes playback truth. Product sampling in System Stats stays apart from diagnostic `--usage`.

## 4. Import dormancy is architecture

Importing the common Quick scene or host must not import every family presentation module, let alone an inactive
family's runtime, backend or provider tree, nor construct any provider or controller singleton.

- common `rendering.quick.widgets` infrastructure stays light;
- family implementations import at the family's activation boundary; static metadata may sit in a light registry;
- annotation-only runtime types use `TYPE_CHECKING`.

Fresh-process dormancy tests cover the Quick host.

## 5. Presentation model design

Prefer explicit Python models: bounded immutable config and style records, a coherent accepted runtime revision,
explicit scalar properties, a stable `QAbstractListModel` with stable row ids, stable image identities and explicit
action capability flags.

Do not expose to QML: `SettingsManager`, QWidgets, provider or backend objects, mutable backend dicts, raw `CUSTOM`
persistence or provider refresh timers. Identical state is a no-op; a setting, style or state change mutates the
existing item and model and recreates no item, model, runtime, engine or window.

## 6. Coherent state and stale fencing

Publish one coherent accepted revision: never new metadata with old artwork, or a new provider with old capability
flags. A worker completion is legal only if runtime generation, owner generation, request generation and account,
location, feed, provider or activation identity still match. Stale work may finish; it becomes a no-op.

Retirement fences the callbacks that arrive after it, not the ones Qt emits synchronously during it:
`setParentItem(None)` emits the item's size signals while its own geometry binding is still connected, and they reach
the owner's observers, sinks and reflow (R-276). An owner fences the retiring identity for the length of the retirement,
then disconnects (`QuickDisplayPresenter.retire_live_custom_layout_item`).

**Last-good cache.** A provider cache's freshness window is not a TTL. Cache-first presentation may use a coherent
successful record of any age; age only decides whether a refresh is due and whether it is marked cached. Failed,
private, rate-limited or malformed responses never overwrite or delete it. Only an explicit user, account or cache
reset, a schema rejection or corruption, or a proven identity change delete. Never blank useful stale data to look
fresh, and never substitute another semantic source (owned games for a followed-games feature).

## 7. Lists

Rows use bounded stable ids and coherent update transactions; a bounded reset is fine when correct. Delegate index is
position, not identity. Popups and menus are not row geometry authority.

**Semantic columns** are not free child placement. A list with reorderable columns declares them in
`rendering/quick/column_rails.py` (Reddit/Reddit2 `age`, `ago`, `title`; Gmail `timestamp`, `sender`, `subject`; `01HR`
and `AGO` are separate columns although one cell shows them). The model projects the order through its own discrete
signal and every retained row derives column X and width from it. Edit behaviour and persistence:
[CUSTOM Child Geometry](Custom_Child_Geometry.md#7-repeated-list-columns).

## 8. Actions

```text
QML semantic signal -> Python action admission -> neutral runtime/business owner
-> side effect -> accepted state -> presentation update
```

QML does not persist settings, own auth, do network I/O, decide cache policy, call backend APIs as business authority or
mutate accepted playback, message or provider truth. Purely visual press, flash and menu-open state may be QML-owned.
Interaction admission is the shared runtime input policy.

**Tooltips** are retained, event-driven presentation: a hidden one creates no polling, worker or animation; a show-delay
timer exists only while a hover candidate does; construct it only when needed (a Reddit title actually elided). A
tooltip is never geometry authority, provider cadence or a reason to keep a family alive.

## 9. Dynamic images

```text
runtime owns decoded QImage + stable key -> process-engine image provider -> image:// identity -> retained Image
```

No QPixmap transport from workers, base64 churn, temp file per update, re-upload of an unchanged image or per-widget
provider copy.

Changing artwork uses the shared `ArtworkFadeImage` unless a better common primitive is approved: the old texture stays
until the new one is ready, which fades over it for 520 ms (`InOutSine`), then the old is released; an empty source
fades out over 280 ms; the inactive source is cleared at idle. Family QML may own mask, clip, aspect and directional
shadow, never a second swap timer. A metadata crossfade is presentation only: source truth changes at once and the text
layer keeps deterministic alignment.

**Asset ownership.** Immutable widget imagery belongs to the Qt resource tree:

- source assets in the matching `ui/assets/` family with a stable alias in `ui/resources/assets.qrc`;
- `ui.resources.assets.resource_path()` for Qt image APIs, `resource_url()` for QML;
- bytes, dimensions, alpha and DPR behaviour preserved; no extraction and no loose package copies;
- user or downloaded artwork, editable themes and presets, and replaceable sounds stay on the filesystem.

Build Runner regenerates stale bindings with the selected toolchain and fails if it cannot. Guided Setup alone owns its
lazy preview bundle; ordinary widgets never import it. Durable rule: `Spec.md` → Settings themes / native backdrop.

## 10. Geometry, height and stacking

Outer geometry is Python/session owned; QML lays out inside the assigned rect. A family reports a stable preferred size
when content materially changes and is never its own placement solver. Content-driven height comes from accepted state;
transient overlays stay apart (opening Gmail's menu does not rewrite its committed height).

Materially different shapes may have stable variants, `(widget_id, display_identity, geometry_variant)`. Clock
digital/analogue is the case: never derive one saved variant from the other. The active face is separate persisted state
(`display_mode` plus per-display `display_mode_overrides`), and a layout slot that restores Clock geometry restores it
in the same transaction, never through the geometry payload.

### Whole-card CUSTOM resize (default)

New ordinary widgets use one shared transform. Author a truthful **outer** baseline per axis (check whether model
dimensions already include the shell inset). No local content scale, no resize-driven Settings updates.

```qml
OverlayWidget {
    required property var cardModel
    uniformScaleTransform: true
    preferredContentWidth: cardModel.authoredOuterWidth
    preferredContentHeight: cardModel.authoredOuterHeight
    // Authored children use this baseline coordinate space.
}
```

Set `custom_layout_resize_mode="ordinary_uniform"` and `supports_layout_resize_edit=True` in the runtime descriptor. The
mode already belongs to `UNIFORM_TRANSFORM_RESIZE_MODES`: no new branch, payload handler, minimum entry or Settings key.
Geometry carries the scale; letterboxing, shadow and glow bounds and the shared 40% floor follow the same root. Use
`scaleAwareStrokeWidthForScale(width, presentationScale)` for thin strokes. Prove stale payload replay, Save/Cancel and
reconstruction keep the baseline, then inspect the [capture matrix](Ordinary_Widget_Resize_Capture.md).

Clock's `clock_font` and the Visualizer's `visualizer_rect` are the explicit exceptions; the descriptor bar rejects new
per-value families. Family font and artwork Settings stay active; `CUSTOM` geometry is not their authority.

### Optional side-axis content reflow

Opt into `content_extent_axes` only where width or height playroom clearly helps. The families that do
(`git grep content_extent_axes rendering/widget_descriptors.py`) use the shared path; no family-local resize mode or
Settings width. Clock is variant-aware and the Visualizer has its own viewport contract.

- A side handle changes one logical axis at the current uniform scale; the selected parent's [diagonal
  corner](Custom_Child_Geometry.md#4-selection-and-edit-chrome) changes both; the square corner and wheel scale the
  whole card.
- Model and QML reflow presentation only. A family declares axes and may give logical side-drag floors through the
  shared policy (they do not replace the 40% floor; dense cards may ask the owner to resolve the floor against the live
  authored reference at Edit admission, so persistence, handles and QML agree). Do not copy another family's arithmetic.
- `content_extent` is `CUSTOM` state, not a preference. Save and slots use the shared payload, Cancel restores, Restore
  Size clears it and keeps X/Y/display.
- Side resize redefines no authored geometry, runs no stacking or auto-fit and schedules no timer. Richer content uses
  the existing provider cadence (Weather's one request carries today and five days; QML reveals the band when there is
  room).

Restore Size uses separately retained authored geometry and never learns its target from a committed extent.

### Authored stacking and auto-fit

Ordinary placement belongs to the display presentation layer. With global `CUSTOM` inactive the smart stacker may
project a card away from its authored slot. A widget needs a correct authored rectangle and preferred outer size, size
signals at real event boundaries, and no private overlap avoidance or geometry timer. Never persist the projected
position.

`ordinary_uniform` with `uniformScaleTransform: true` opts into both `CUSTOM` sizing and non-CUSTOM auto-fit. The
presenter first stacks at full size; only unresolved placement gets bounded shrink and re-stack trials (40% limit, 10 px
outer clearance), and cards grow back when space allows. Provider refreshes that keep the dimensions must not request
layout. Clock and the fixed Media/Visualizer pair are exceptions a new card does not join for convenience. The presenter
reuses an identical solve and skips identical writes; crowded changes still solve synchronously, so measure those tails.

`tests/test_widget_auto_shrink.py` is the packing contract, `tests/test_qtquick_resize_normalization.py` the presenter
and Edit pattern. The capture harness gets the new family's fixed snapshots; inspect normal, reduced, crowded and
restored appearances with hit, shadow and glow bounds.

### Global CUSTOM hard boundary

`CUSTOM` is a global layout mode. Authored stacking and Media↔Visualizer adjacency are dormant when persisted `CUSTOM`
exists or live Edit Layout begins, and a dormant widget does not register as obstacle or participant. A layout slot's
load derives the mode from the slot (`engine/layout_load.py`); old cards keep their places until they have faded out.

## 11. Shared edit-mode X

Every adjustable card gets X in Edit mode. It is session behaviour, not a family command: a duplicate is removed from
the working layout; a singleton becomes ordinary widget OFF (its Settings checkbox), never family deactivation; no
provider or runtime state is touched on click. Context-menu Save or Enter commits; Cancel restores geometry, duplicates
and enabled state.

## 12. Card, text, header and Widget Theme

The card is `OverlayCard` with the shared shadow projection and semantic RGBA surface and border. Text is a shadow glyph
at a signed offset plus the visible glyph: no text blur or private `MultiEffect` capture. Direction resolves in Python;
base distances live in the widget host. Card/frame **Extra Offset** grows only the selected far edge(s); Text Extra
Offset is glyph displacement.

### Widget Theme ownership

Widgets consume the one shared semantic resolver, never a family cascade. Precedence:

```text
intentional family/widget override
-> exact Widget Theme semantic role
-> shared semantic parent role
-> local semantic context (`local.*`, never serialized)
-> current fallback pixel
```

`Themes -> Style Overrides` owns the shared colours of Cards, Card Borders and Headers, their surfaces and opacities,
**Reset All Colours to Theme** and **Card Border Width**, once for all ordinary families
([Custom Style](Custom_Style_Implementation.md)). Every card reads the width through `resolve_card_border_width_px`
(`core/settings/default_contract.py`), never a local clamp. Do not add family card or header palette controls.

- A family swatch exists only for a durable family contract (Media Seek and Volume) and then is an explicit override;
  canonical or default stored values mean Inherit where the adapter says so. Editing it does not make the theme Custom.
  Header colours use shared `header.*`.
- Semantic roles are product meaning, not every literal: editor chrome, diagnostics, scrims and `local.*` stay local.
- Legibility text may stay near neutral and still be semantic: Clock's canonical colour is `card.text` (dark themes keep
  it near white, light themes switch to dark type over a stronger card floor). Do not call that unthemed, and do not
  repurpose `widget.accent` for numerals. Product accents inherit explicitly
  (`abandonment_issues.accent -> widget.accent`, the family accent staying higher).
- Choosing a theme is not a family's business: one Appearance Theme sets the Settings window and every widget, with one
  stored choice `appearance.selected_id` changed through `ui/appearance_selection.py`. A widget stores no theme, offers
  no theme choice and activates none.

### Header reuse

Use the shared branded header when the family fits it. Geometry and logo identity are family-authored; colours, opacity
and shadows come from the shared authority. Do not copy a Media or Steam layout just to reuse the header.

### Card surface contract

Normal cards use the retained RGBA surface, border and shadow path. Widget Themes give semantic colours; explicit family
overrides win. The abandoned Sep 2026 Glass/Acrylic backdrop experiments must not return: no `ShaderEffectSource`,
`MultiEffect` or layer-backed background, no per-card material mask tree or capture FBO, no material cadence callback,
worker, timer or poller. The wallpaper and its transitions (the native core's background layer) stay directly
composited. The ban is on capturing the background or the cards: the PAUSED indicator's Motion Trail captures only its
own blurred border and text (`DisplayScene.qml`: `pausedTrailImage` over `pausedTrailBlur` of `pausedTrailArt`), once,
for its trail copies to share, and the guards (`tests/_display_scene_captures.py`) admit that one capture by name and
nothing else.

Non-Normal surface materials exist only through [Card Surface Materials](../Architecture/Card_Surface_Materials.md): a
card gains one inactive `Loader` (`overlayCardSurfaceMaterial`) that loads `MaterialSurface.qml` while its material is
not Normal and the display's shared backdrop is bound; the Rectangle keeps its border and drops its fill. Families never
add their own material, blur or capture. Settings-window Glass/Acrylic is a separate native facility that runtime cards
never reuse.

A family owns a visual exception only if it authored that relationship itself; retired `shadowtuning.json` values are
not family-authored because a widget once consumed them.

## 13. Fade and animation

```text
OverlayWidget.fadeOpacity -> root Item.opacity -> whole subtree
```

No `ShadowFadeProfile`, `QGraphicsOpacityEffect` choreography, effect carriers or separate shadow fades. A retained
intermediate `Item` needs a layout, transform, clip, z, input or lifecycle purpose. Presentation animation never becomes
provider cadence or simulation authority.

## 14. Family fidelity

A refactor keeps the family's working behaviour (hierarchy, layout relationships, interaction and menu semantics,
geometry, animation, visual relationships) unless a product change is asked for, and does not keep obsolete QPainter
caches, QWidget hit rectangles or global tuning for mechanical parity. A retained replacement is no excuse for
unrelated redesign.

## 15. Lifecycle and retirement

```text
construct inert model/wrapper -> inject service/lease -> activate after admission -> consume accepted state
-> retire presentation -> detach/stop lease by real cardinality -> fence stale completion
```

**Work stops when nobody can see it.** Every card's model has `set_presentation_covered`
(`rendering/quick/widgets/work_suspension.py`): while its display is paused, off or covered by the Expanded Visualizer,
its provider and its own cadence rest, and they catch up once. A card without such work says None; the scaffold refuses
one that says nothing. Presentation destruction is not backend destruction; a shared owner retires only when no consumer
is left. Lazy Settings-family retirement is part of the contract: invalidate queued and coalesced UI work of the old
body generation, close admission, clear retained labels, combos, anchors and child references before `deleteLater()`,
validate the C++ object before generic follow-up refresh dereferences it, and reject stale wrappers and completions.
Never keep a hidden section alive or add a retry timer to mask a stale-wrapper bug. A new widget extends this contract,
with no widget-named unload exception.

After a family is green and its callers are proven gone, delete the old pixels and presentation-only tests; keep no old
fallback presenter.

## 16. Performance

Static retained widgets create no Python callback per frame, run no provider refresh from a QML `Timer`, rebuild no
stable tree for unchanged state, keep no hidden animation, multiply no provider, controller, timer, thread or
subscription, keep no continuous frame demand by existing and load no inactive backend through common imports. New
cross-family infrastructure has an explicit inactive state instead of a permanent polling owner. Measure the whole scene
with several real widgets, and add no accelerated or offscreen surface for a cosmetic card treatment without a measured
architectural benefit.

## 17. Validation

- **Model:** default and style projection, stable ids, coherent revisions, stale rejection, action admission, no-op
  mutation.
- **Ownership:** real `WidgetRuntimeManager` or neutral owner, cardinality, activation versus enabled, one consumer's
  retirement leaves the others, stale async fenced, import dormancy.
- **Retained Quick:** one engine and window path, stable item and model identity, geometry, fade and style in place, no
  QWidget or business object in QML, no extra surface.
- **Pictures** (the builder judges captures; the operator only what a capture cannot show): normal, empty, loading,
  error and cached states, card on and off, long and short content, DPRs and sizes, menus and tooltips, busy
  backgrounds, non-CUSTOM collisions with several families, `CUSTOM` entry and exit without stacking leakage, Default
  Dark and a contrasting theme, override precedence, Card Surface/Border/Header Fill inheritance and Reset All Colours.

Theme coverage uses a literal and semantic-role inventory too (a diagnostic theme with distinct role colours exposes
unowned pixels).

## 18. Visualizer exception

The Spotify Visualizer is not an ordinary family: its logical runtime and the native core's drawing are governed by the
visualizer documents. Do not force it through these abstractions.
