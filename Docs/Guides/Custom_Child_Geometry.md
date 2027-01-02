# CUSTOM Editable Child Geometry

The child editor of ordinary widgets in `CUSTOM`: roles, containment, movement, snapping, columns, edit chrome, text
fit, persistence and admission. It is the one shared, role-declared visual editor, never a second layout engine or
family-local drag code. The Visualizer is excluded from ordinary child editing.

## Outer scale

`CUSTOM` resize persists one absolute scale relative to the preferred (unscaled) family size, never to the last reopened
rectangle, so Edit and reopen cannot compound a shrink. The shared floor is 40% unless a family's content minimum
refuses earlier. Gmail's model `contentWidth` is already the outer preferred width, while its content-derived height
needs the shell inset; do not shrink its shell beneath retained rows. Clock stores digital and analogue geometry
separately, and the per-display face override stays distinct from the global `display_mode`: a layout-slot restore
replays the matching face and rectangle together.

## 1. Ownership

```text
widget descriptor / family role declaration
  -> global CUSTOM session
  -> one shared pointer gesture owner
  -> size_payload.child_geometry
  -> shared Save / Cancel / slots / reset / hydration
```

The edit layer owns drag affordances and transient child geometry. The family owns only its normal response to the
resolved size. No family adds a Settings-backed `CUSTOM` width or height, a second persistence file or root, a QML-owned
committed rectangle, a timer, a poller, a layout solver or per-frame Python/QML synchronisation.

Outside an active edit or a real geometry or state change there is **no recurring work**: no timer, polling, provider or
runtime wake, per-frame chatter, collision or snap scan, normalisation pass or layout scheduler. Saved geometry is
retained state that ordinary bindings consume.

## 2. Settings authority

In `CUSTOM` the presentation layer is the geometry authority for every admitted child role, even while the role still
equals its authored baseline, so the matching authored Settings controls are disabled with the shared **"Disable Custom
To Adjust!"** notice.

- Authored values stay preserved underneath as the non-CUSTOM and reset baseline. Leaving `CUSTOM` makes Settings the
  authority again.
- For artwork roles disable every control that determines the rectangle, size **and shape**. The image keeps its source
  aspect through the family's fill/zoom/crop policy. Media's former "Allow Landscape Artwork" option is retired: do not
  bring it back as a competing authority.
- Only controls that author the same property are disabled. Lock notices are widget scoped: reverting one must not
  dismantle another widget's. Achievement Pulse, Abandonment Issues and Friend Pulse have independent lock descriptors
  although they share a Settings section. Removing `CUSTOM` never re-enables a control another family rule disables.
- Lock metadata lives in the widget descriptor and Settings layer, never in the rendering role descriptor: rendering
  does not learn Qt Widgets attribute names.

## 3. Roles

Visual roles opt in through shared descriptors. The catalogue may grow; the boundary is architectural, not a count.
Never expose arbitrary QML children or give a family its own geometry owner. A family declares its stable widget and
Settings-section ids, role ids, axes, movement and handle policy, painted occupancy, layout rails, downstream reflow
exemptions, fixed obstacles, text fit and any flip or header anchor. A repeated category (rows, friends, metrics) has
one role and one record, never one per data item: friend, article and metric identities are not persistence keys.

A role declares at least:

- a stable id and its constraint (freeform X/Y for artwork frames, uniform for intrinsic shapes such as circles and
  square badges, axis-limited for bars and groups);
- allowed axes, authored baseline, bounded minimum and maximum, one item or a whole repeated group;
- the painted containment surface inside the committed parent.

Editable roles offer all four corners (left/top resize preserves the opposite edge) and, only where non-uniform axes
permit, invisible one-axis side zones; a descriptor may restrict corners for a concrete reason. A size-only role cannot
advertise left/top resize. Current roles and axes are the family descriptor's, not this guide's prose. What the
descriptors must keep:

- **Media:** header, the title and album block, the artist line (a role of its own; both crossfade together), optional
  playback-state text, artwork, seek bar, app-volume bar, one grouped `transport_controls` and a separate uniform
  `mute_button` (so the non-uniform bar cannot squash it). Previous, play-pause and next are never persisted
  individually. Transport and mute bypass only hard peer collision with each other.
- **Achievement Pulse:** artwork (freeform X/Y), status, name, list and grouped badge/shelf; badge and progress circle
  stay uniform.
- **Abandonment Issues:** `artwork`, `backlog_block`, `game_name`, `flavour_text`, `last_visit`, `shelf_group` and
  `header`. Shelves are one group, never one record per shelf. The block roles are layout frames whose authored internal
  layout answers the new frame; future Steam cards reuse these descriptors.
- **Friend Pulse:** Header, Online Count, Separator and three repeated roles (friend frames, avatars, usernames). Frame
  size stays family-positioned.
- **Weather:** condition art, location text and other painted semantic targets.
- **FEEDS:** `header`, `refresh`, `articles`, one repeated `artwork` for List and Grid (the Edit proxy follows the first
  painted image) and `overflow`; Grid text reflows round the artwork.
- **Clock analogue:** `clock_face` is one centred uniform child of ring, markers, numerals and hands (independent
  numeral geometry was rejected). Separator, calendar and timezone are optional roles. Digital mode has only its visible
  text and footer roles, no dormant analogue target.
- Reddit/Reddit2 and Gmail have semantic columns (section 7); System Stats has its metric stack as one role.

Freeform artwork uses `freeform_artwork_child_role(...)`, so families share the X/Y frame semantics without sharing or
waking their image owners.

## 4. Selection and edit chrome

Global Edit mode shows only the parent frame. Selecting a parent reveals that widget's child handles; another parent
takes the focus; leaving Edit clears it. The selection is session-owned, so two displays cannot show two focused
parents. Child handles are drawn smaller than outer handles with a practical transparent hit target. One child-handle
layer or Loader serves the selected parent; no hidden handles per widget, no hover scan. Chrome is neutral graphite, not
the blue theme accents, and may fade in once with a short event-triggered opacity animation.

- A session-local HIDE / SHOW wedge hides the parent glyphs with a short finite fade; controls start visible on a newly
  selected widget. Child handles and guides stay active. No automatic fade, delayed return, timer or persisted flag.
- The Visualizer's Orbit, on every mode that can be turned, is an arrows-only 22 px glyph at a fixed place in the
  bottom-left glyph row beside Restore, never following the projected envelope.
- Edit-only QML blockers stop normal family actions under editable cards; the Quick display window suppresses runtime
  pointer actions while still delivering pointer events to the editor. A runtime-recreation guard must not preempt
  `CUSTOM` pointer ownership.
- Right-click keeps the editor context menu. Double-click on the empty background commits through the canonical Save
  route and does not cycle the slideshow.
- Save, Cancel, slot changes, role disappearance, selection transfer and loader teardown retire gesture and containment
  state before a stale delegate can commit.

**Outer two-axis reflow.** The square outer corners stay uniform whole-widget scale and the side strips one-axis
`content_extent`. A lighter-blue **diagonal** corner adjusts both axes of `content_extent` at constant uniform scale
through the same Python geometry owner. It is an inside-corner bridge joining the two 20 px-inset strip endpoints (the
slash mirrors per corner), with line and hit wedge inside the card's corner breathing room. It exists only for the
selected parent when both content axes are available, and is suppressed where the wedge would overlap another widget,
glyph, handle, child control or declared exclusion (non-interactive headers are not exclusions). Admission follows
selection and geometry changes only, never a scan at render cadence.

## 5. Containment, movement and collision

**Containment is hard.** Every child move and resize clamps inside the actual painted card (or an explicitly declared
accessory surface), with peer collision on or off, and clamps after snapping. A child gesture never changes the parent's
size, publishes outer `content_extent` or requests growth, not even as a temporary selected-Edit requirement. Only the
outer side and corner handles change the parent; parent resizing keeps painted children contained and keeps explicit
child geometry without treating an authored width as a second live minimum. A too-large legacy child is bounded at the
existing owner, never by repeated growth, hidden clipping or resetting user settings. Padding and margins are mild snap
hints, not movement bounds. Achievement Pulse and Abandonment Issues expose
`customEditableChildRequirementTarget: null`; their retired child-driven requirement object must not be restored. Commit
unchanged results without churn.

A saved size is a factor of an authored size, so changing the authored size changes every saved one with it (Media's
progress line growing to the card's whole width pushed a line saved a third longer past the margin). The drawn rectangle
is therefore bounded by the surface that bounds the gesture (Media's line by its band, Achievement Pulse's placed latest
icon by the card's content rectangle), nothing saved is rewritten, and the target hands Edit what the bound took away
(`customEditPlacementCompensationX/Y`, `customEditSizeCompensationWidth` and `Height`), so the first real drag starts
from what is seen.

A child moved into another's text lane keeps its place and the text gives way: `ShadowedText`'s `laneInsetLeft` and
`laneInsetRight` keep that part of the box free without moving the box, its alignment or what Edit maps. Achievement
Pulse's title and achievements keep to the free side of a moved cover, and the title shrinks up to three tenths before
it is cut off.

**Movement.** A selected role has a move surface besides its resize handles. QML reports retained geometry and maps
coordinates; the Python session owns the normalised offset. Only pointer events drive it.

**Collision** applies only to the selected parent's declared roles and fixed obstacles, only during Edit, and must not
create new committed overlap while it is enabled; existing overlap can always be reduced or escaped. It is one global
preference, **Enable Child Widget Collisions** (`widgets.global.child_collision_enabled`, default **OFF**, in Widgets ->
General -> Layout only; never in `child_geometry` or a layout slot). OFF lets editable children overlap and pass through
each other; containment, fixed obstacles, snapping, guides, header anchors and Edit input ownership stay. A running Edit
session takes changes from the Settings notification. New multi-role families inherit it and add no setting of their
own.

With collision on, a moved child can cross another editable child: first contact is hard; after 14 logical px of further
pressure it snaps to the far side only if its whole rectangle fits inside the parent and deepens no other overlap. The
gesture rebases on that coordinate, and the bias ends with the gesture. The other child never moves. Fixed obstacles and
all resize collisions stay hard. This is not a swap or reorder engine.

**Family reflow exemptions.** A family may exempt a downstream sibling from collision during resize only while both the
source's reflow gate and that peer are on their authored rails, and only on the declared axis. The editor predicts that
peer's secondary translation before commit, clamps it against off-rail peers, obstacles and the parent, and never
accepts a one-turn overlap to repair it afterwards.

**Snapping.** Ordinary roles snag gently (small acquisition distance with hysteresis) on the authored anchor, parent
safe margins and centres, and the edges and centres of siblings the selected parent already retains, through the
existing `CUSTOM` guide publication.

**Header role.** `BrandedHeader.qml` stays the single header presentation; never fork per-family headers. A widget may
expose a `header` role on its instance: placement and uniform scale only, theme and text unchanged, no ghost target when
the header is off. Headers snap strongly to the four margined corners (larger acquisition zone, hysteresis, a visible
guide) and save a semantic anchor, so they stay margined when the parent is resized; a decisive drag clears the anchor.
The margin comes from the family's header-safe inset.

**Flip.** A declared left/right flip is stored in the same role entry; no override means the authored alignment. Centred
roles have none unless they mirror asymmetric decoration. FEEDS may mirror header, content order and rails as one
family-level state; image and text pixels are never mirrored.

## 6. Reflow

A child keeps the family's live row and column reflow on every axis it was not edited on: an X edit never disables Y
reflow, nor Y disables X, including after flip, Save and reopen. Do not use a combined `x+y` change test,
offset-dependent all-axis `onAuthoredRail` gates or subtraction of later parent Column movement. The first real move
preserves the authored-rail compensation on the edited axis only; press and release without motion creates no state.
Flip exchanges placement, not pixels; choose the text scaling origin that is right in either orientation.

Achievement Pulse's authored capsule rails count the enabled rows retained by `SteamCardFieldListModel`; disabled
provider fields reserve no rail and do not move the baseline when data arrives. Replaying a committed payload on entry
to Edit leaves the painted layout unchanged. The editor reads child targets for mapping and containment, but no
child-size listener or preferred-width binding writes the parent extent.

A family's `customEditableChildRoles` model depends on stable role identity only. No content-driven baseline,
visibility, row count, sample or moving geometry goes into its construction, or Qt may rebuild the Repeater and retire a
live drag. Bindable normalisation and applied transforms are read inside the selected Edit delegate; verify that the
same delegate survives repeated changes and matches the painted target. Never substitute a per-frame scan or timer for a
missing dependency.

## 7. Repeated list columns

Gmail's `timestamp`/`sender`/`subject` and Reddit/Reddit2's `age`/`ago`/`title` are widget-wide columns, not per-row
items. While a parent is selected and child editing is unlocked, each visible first-row target has:

- a small top grip that reorders: dragging it across another column commits **one swap on release**, rendered across
  every row;
- a solid span below with separate left and right endpoints: the left one moves the text's start keeping its right edge,
  the right one changes width. The middle of the span moves nothing. The mapper allows for the retained content
  transform, so the opposite painted edge does not move.

`QuickCustomLayoutOwner` alone owns the change and a three-step Undo (Ctrl+Z). Order is a validated permutation in
`size_payload.column_rails`, widths in `size_payload.child_geometry`; never in provider data, per-row records, Settings
defaults or another schema. With no saved order the header orientation gives the default; a saved order stays through
later header flips, and Restore Size clears it.

One record applies to every row, including rows that arrive later. Text elides inside its own column and never bleeds
into the next. A Gmail column with a record of its own shows every word its width has room for; Settings' Max Sender
Words and Max Subject Words cut only a column that stands as authored. AGE and AGO keep their 2 logical px gap when
adjacent; a title-adjacent rail uses Reddit's scale-aware legibility gap. Gmail keeps the configured sender/subject
width ratio and the fixed menu and envelope controls. A swap mirrors no glyphs, does not change the parent size,
rebuilds no provider model and no row delegate.

A column that Settings switches off gives up its room and the others close up (`openColumns`; Gmail's date, sender and
subject, where the sender goes only while the subject can carry a conversation's count); it has no grip or span. One
with a saved record of its own keeps its room, so an arranged row stays as arranged.

Endpoint gestures use the same containment and collision policy as other children; at a reorder release the candidate
rectangles are checked the same way, and a malformed projection is logged and refused.

## 8. Text fit

Narrowing an editable title, name or metadata role must not turn a readable string into `...`. Keep the authored point
size while it fits, shrink toward a family-declared readable minimum, add a line where the role allows it, use
`Text.Fit` on both axes for multi-line roles and `Text.ElideNone` by default. Elide only text the product treats as
preview. Apply this at the admitting role's binding, not in `ShadowedText`'s defaults.

## 9. Persistence, Save, Cancel and reset

Geometry is normalised against stable authored parent geometry, never device pixels or screen coordinates, so it
survives display, DPI and outer-size changes. It lives in the canonical `widgets.custom_layout` root in the profile's
settings file (`settings_v3.json`; the Dashboard profile uses its `SRPSS_Dashboard` sibling), in each
display/widget/variant entry's `size_payload`. No new file, database or family key. `custom_layout_restore` keeps owning
authored route restoration.

```text
size_payload.child_geometry.<role_id> = {
    width_scale, height_scale,     # authored-relative
    x_offset, y_offset,            # optional, authored-relative
    anchor                         # optional semantic anchor
}
```

Entries are additive: a size-only payload means zero offset and no anchor, unknown role data is preserved, and saved
user state is never rewritten to adopt a new field.

- Save commits size, placement, anchor and column order together; Cancel restores the session-entry baseline; layout
  slots round-trip the same snapshot.
- The bottom-left **Restore Size** glyph is the one authored-state reset for the whole widget: authored outer size and
  shape, every child size, placement, anchor, flip and column override cleared, current X/Y and display kept. It does
  not unlock Settings controls while the widget stays in `CUSTOM`. There is no per-child reset.
- An interrupted gesture retires only its transient pointer origins.
- Reverting the widget from `CUSTOM` returns to the authored Settings layout.

## 10. Artwork quality

On **Save** (never per drag tick) an artwork role whose committed rectangle grew may ask the existing image owner for a
larger source, using the committed rectangle and aspect as the hint and the family's fallback order, and crossfade from
the retained image when it is ready: no blank frame or downgrade flash, no second downloader or cache, nothing if the
current source suffices. Only where an owner can really supply better pixels (do not invent a Media refetch).

## 11. Cost and admission

Edit mode may be rich; outside it the feature is boring. Pointer samples stay on the Qt GUI thread: selected-parent
admission, a bounded Python preview and commit, a narrow session notification; other displays do not receive every
sample, and Settings I/O happens only at Save, reset and slot boundaries. A static saved offset is data, not a cadence:
no repeated allocation of descriptors or role models because it exists. A family with many independently editable roles
needs measured admission before the selected-parent scan grows.

Admitting a family or changing roles is proved with focused native Qt tests of the affected behaviour; the operator
looks only at pixel and interaction properties that tests cannot observe. The proof works on **saved customised**
records:

- corners and side zones; move, resize, move; X-only and Y-only resize; parent resize after child movement;
- Reset, flip, Save, Edit, shrink, checking painted bounds rather than model visibility;
- guides, sibling crossing with collision on and off, fixed obstacles, header anchor release and parent resize, text
  fit;
- Save and re-entry, Cancel, Restore Size, slot replay, visibility and Settings changes, dual-display transfer and exit,
  HIDE / SHOW, background double-click Save, right-click menu, attempts to trigger widget actions while editing;
- for columns, painted rows (all of them, both header orientations, compact X/Y), a real drag and reverse, Ctrl+Z and a
  fresh display generation; a changed Python payload or a guide without changed rows proves nothing;
- parent extent stability and retained delegate identity; with Edit off, no added CPU/GPU allocation, signal rate,
  delegate churn, provider wake or render nodes.

If a test passes and a physical flipped widget fails, the test is insufficient: fix it, look for the same off-rail, clip
or churn fault in other families, and rewrite no QML across families without paint and owner-lifecycle proof for each.
The Visualizer's viewport handles are retested after any shared input-gate change. Do not hide a shared geometry fault
with a family-local reset or padding workaround.
