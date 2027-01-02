# SMP full-player mock (operator, restored 11 Nov 2026)

## Summary

The design reference for the full-size ShittyMusicPlayer window, the operator's long-range goal. It transcribes the
annotated mock as requirements, sets out the approved visual direction and records
the product shape, the SMP Edit contract route and long-term audio and library goals. SMP is admitted; plan 02 owns the
order.

## Index

- [Scope and status](#scope-and-status)
- [1. Layout of the mock](#1-layout-of-the-mock)
- [2. The operator's annotations, as requirements](#2-the-operators-annotations-as-requirements)
- [3. Where each requirement lands in plan 02](#3-where-each-requirement-lands-in-plan-02)
  - [3.1 What the app already has for it (the lead's look through the code, 26
    December)](#31-what-the-app-already-has-for-it-the-leads-look-through-the-code-26-december)
- [4. Full view design](#4-full-view-design)
  - [Transport in every shape](#transport-in-every-shape)
  - [Lyrics and artist imagery](#lyrics-and-artist-imagery)
- [5. Material direction (against the example image)](#5-material-direction-against-the-example-image)
- [6. Navigation and scope](#6-navigation-and-scope)
- [7. Product shape (operator, 11 Nov 2026, evening)](#7-product-shape-operator-11-nov-2026-evening)
- [8. SMP Edit: the contract route (the lead's design; the operator left the route to
  the…](#8-smp-edit-the-contract-route-the-leads-design-the-operator-left-the-route-to-the-lead)
- [9. Long-term audio and library parity (P6)](#9-long-term-audio-and-library-parity-p6)

## Scope and status

**Status:** design reference for the full-size ShittyMusicPlayer window, the long-range goal ("far far ahead of us"). It
is a mock: one example of the layout, coloured by one theme. The lead may adjust it for better UX and functionality, and
adjust the plans with it. The order of work is plan 02 ([02 · Admission and
milestones](02_ShittyMusicPlayer_Implementation_Plan.md)), whose phase ladder and `--smp` gate still bind. Sections 7 to
9 record the operator's clarification of the same evening: the product's shape, the contract route for SMP Edit and the
long-term audio and library goals. All R1-R16, mock references and
future host guarantees remain binding design references; each is built in its step of plan 02.

**Files (in `references/`, which git ignores, so this document carries their content in words):**

- `references/ShittyMusicPlayer-Miami-Afterdark-Mock-DETAILS.png`: the annotated mock ("Miami Afterdark" colours:
  deep navy surfaces, pink accent). Every annotation is transcribed below.
- `references/SMP Material Surfaces And Vibrancy ONLY Example.png`: the same layout with translucent, blurred
  surfaces and a soft coloured glow behind them. It shows material and vibrancy only; the operator's note: "we can
  do better".

This supersedes the original untracked concept image `MusicBee_SRPSS_Concept_2026-09-24.png`.

**Reading by task.** Sections 1–3 record the annotations. Section 4 governs the presentation. Sections 7–9 carry the
later product clarification and Edit design, including the separate SMP tree and shared controls. Use
[Workspace](Workspace.md), [Library](Library.md), [Media](Media.md), [hosts and layouts](Hosts.md),
[Settings](Settings.md) and [appearance](05_Theme_Skin_Studio.md) for execution. [Visual
checks](Verification.md#full-view-visual-checks) cover the whole composition. The absence of local images on another
machine does not change the annotations.

## 1. Layout of the mock

A single window with a custom title bar, a navigation row, three columns and a transport bar.

| Region | Content in the mock |
|---|---|
| Title bar | Menu glyph, "ShittyMusicPlayer", minimise / maximise / close. |
| Navigation row | Back; tabs MUSIC (selected), NOW PLAYING, PLAYLISTS, MUSIC EXPLORER, PODCASTS; a "Search Playlist" field; a grid glyph at the far right. |
| Left column | A tall pane labelled VISUALIZER / LYRICS / ARTIST COLLAGE. |
| Centre column | "Tracks": a favourites heart, a search glyph, an All / A-Z index strip; a table with Artist, Title and Plays columns; the playing row is highlighted with a play mark, a heart and a three-dot menu. |
| Right column, top | "Playing Tracks": the queue as rows of artwork, title, artist, duration and a three-dot menu; the playing row highlighted. |
| Right column, bottom | "Track Information": large artwork, then title, artist, album, and a format line (MP3 320 kbps, 44.1 kHz, Stereo, 3:41). |
| Transport bar | Shuffle, previous, play/pause (large, ringed), next, repeat; volume glyph and slider; artwork thumbnail with "Artist - Title" and elapsed time; the seek bar with "elapsed / total"; then favourite, queue, visualizer, "CS" and settings glyphs. |

## 2. The operator's annotations, as requirements

Each line is the annotation's meaning; the quoted words are the operator's.

**Title bar**
- R1. The title bar "also needs swapping arrow glyphs": a down-left diagonal arrow that enters Mini / Normal Media
  (the reverse of the expand arrows the Visualizer card has, in the same glyph family as plan 01 M3c).

**Navigation row**
- R2. PODCASTS is replaced by AUDIOBOOKS: a Library special group with add/remove, saveable bookmarks at track
  points, chapter support and the like. Long-term goal.
- R3. The grid glyph is SMP Edit mode: "every element (except title bar) moveable, sizeable and swappable when
  space calculations can handle it".

**Left pane**
- R4. Its edges are fully adjustable in X, Y and XY.
- R5. It shows Visualizer, Lyrics or an Artist Collage.
- R6. As Visualizer it "has glyph parity" and "displays actual Visualizer widget": the real Visualizer card with
  its real glyph row, not a second renderer.

**Tracks pane**
- R7. The heart is "same as search but filters favourites".
- R8. The search glyph "opens drop down library filter"; the list "stays filtered until search unselected"; the
  glyph has a slight glow while a filter is active.
- R9. A row's three-dot menu is the library track menu: properties, metadata edit, quick tagging, delete, add to
  group.

**Right column**
- R10. "Playing Tracks" is the Playlist widget, integrated small (the same widget, a compact presentation).
- R11. "Track Information": its alignment is swappable, header included.

**Transport bar**
- R12. The volume control uses our existing sliders.
- R13. The seek bar is our existing seek bar, matched for length.
- R14. "Both bars and all controls should be properly horizontally aligned! Correct alignments are core to a good
  experience everywhere."

- Later: two quick clicks on Shuffle open ["Shuffle By"](Library.md#54-shuffle-by) (operator, 24 December).
- **NM and VB, two small lamps** (operator, 26 December): Night Mode and Voice Boost are each two letters with a small
  LED behind them, by the controls, likely near Shuffle. A click switches the effect and the LED lights up in the
  theme's own colour for "on". Whichever is disabled in the options is not drawn at all: "we like to keep the UI
  clean". Neither exists for users before it has earned it (operator, 2 January 2027): [Voice
  Boost](03_PCM_Source_and_Native_Core_Seams_2026-11-09.md#voice-boost-off), [Night
  Mode](03_PCM_Source_and_Native_Core_Seams_2026-11-09.md#night-mode-shown).
  - Off is a hollow ring and on a filled, softly glowing one, so it is never told by colour
    alone. It fades and never blinks. The tooltip says the whole name, on or off, and what it does; each has a key. The
    lamp acknowledges the click at once. Follow [Sound while listening](Settings.md#sound-while-listening)
    for pending measurement, control strength and bypass. Hide both for Spotify and browser playback.

**Whole window**
- R15. All backgrounds inherit the surface material and theme colours.
- R16. Semantic theme colours throughout; the mock is one example only.

## 3. Where each requirement lands in plan 02

| Requirement | Plan 02 section | Note |
|---|---|---|
| R1 swapping arrow glyphs | 7.1 UI modes and glyph semantics | Same arrow family as the Visualizer's fullscreen glyphs; down-left returns to Mini / Normal Media. |
| R2 Audiobooks | 5.1 groups and browse modes | A special group, not a separate product area; bookmarks and chapters are Library data (3.3 persistence). |
| R3 SMP Edit mode | 16 Full visual rearrangement, 8.2 pane geometry | Dedicated SMP Edit owner over the Full tree, sharing Edit handlers with ordinary Edit (§8.6). |
| R4-R6 left pane | 8.3 Visualizer Pop Out, 16 | The one canonical Visualizer; Lyrics and Artist Collage are further presentations of the same pane. |
| R7-R9 Tracks pane | 3 first visible deliverable, 5.1 favourites, 5.2 metadata | The library filter and the favourites filter are one filter owner with two entry glyphs. |
| R10 Playing Tracks | 3 (the Playlists pane), 4.1 queue contracts | A compact presentation of the Playlist pane; one widget entry. |
| R11 Track Information | 5.2 artwork and metadata, 16 | Alignment swap as in Now Playing (side flip and one text group). |
| R12-R14 transport bar | 4 playback phase, 14 Settings tab with pills | `MediaSeekBar.qml` is already one shared component. |
| R15-R16 materials and colours | 8.2, 15 icon and artwork rules | The widget material system (Card_Surface_Materials.md) and semantic theme tokens. |

### 3.1 What the app already has for it (the lead's look through the code, 26 December)

The player takes what is there before anything new is drawn. Read in the code, nothing was built or run for it.

**Ready to use as it is**

| For the player | What is there |
|---|---|
| Tabs and row actions that come with the pointer (A3, A11) | `HoverGlyphReveal.qml`, the one fade of all cards |
| Previous, play, next | `MediaTransportBar.qml` and `MediaTransportGlyph.qml`, drawn in two places already |
| Artwork that changes softly | `ArtworkFadeImage.qml` |
| Panes in the theme's material | `OverlayCard.qml`, `MaterialSurface.qml`, `ChildMaterialSurface.qml` |
| Right-click menu | `ContextMenu.qml`; it takes its entries and colours from outside |
| Snapping while a panel is moved or sized | `rendering/custom_layout_contract.py`; Edit and the Arrange page share it |
| The desktop window: frame, moving, sizing, Windows snap | `EditorShell.qml` and `EditorWindowSurface`, under both Studios |

**There, but it needs work first**

- **Seek bar** (`MediaSeekBar.qml`): it jumps where the button is let go. Nothing shows while dragging, no time is
  shown, and the keyboard does not reach it. Our own player also knows its place exactly, so the bar can move smoothly.
- **Volume:** it is written inside the Media card, upright only. It becomes a part of its own that also lies flat.
- **Track information** (`MediaMetadataColumn.qml`): title, artist and album, but no format line.
- **Small controls of the Studios** (button, chip, menu, icon, focus ring): they take only colours from their window, so
  the player's window can feed them the widget theme. The Studio's slider is tied to its edits and is not taken over.
  Its search field has the right behaviour (Esc empties it, a cross clears it) but is written inside one panel.
- **Lists:** Friend Pulse shows one set of rows as a list or a grid, which is what the Library needs. It is made for a
  few dozen rows; the Library needs rows that are reused and read page by page.
- **Snapping of the parts inside a card** is written inside `CustomLayoutOverlay.qml`, against section 8's rule that
  snapping stays reusable. A10 needs it, so it moves out beside the shared snapping, once, for both.

**Missing**

- The track table: columns that are sized, sorted and chosen, with several rows selected at once.
- Dragging songs: into another order, onto a playlist, from the desktop.
- The A to Z strip.
- The section tree itself, with edges that are dragged.
- **The keyboard.** No control on our cards can be reached with it, which suits a screensaver and not a player on the
  desktop. It goes into each shared part as the player takes it over, and the cards stay as they are.

**Order that follows from it:** the track table first, since it is the largest piece, everything else stands around it
and it decides whether a large library feels quick; then the section tree; then the parts above as each panel needs
them.

## 4. Full view design

Operator, 31 Dec. **Make one beautifully constructed piece whose innards can be rearranged.** A listener
should be able to organise a collection all day, then leave a listening arrangement on screen all evening.
Keep the density, precision and keyboard reach of a desktop library. Give the music, artwork and actual
Visualizer room to carry the atmosphere. Avoid a permanent promotional area, oversize headings and idle labels.

Every position and proportion in the mock is an example. Except for the title bar, the listener can move, resize, flip
and swap the parts in the [section
tree](Hosts.md#16a-smp-fullscreen-arrangement-operator-7-nov-2026-leads-design-proposal). The shape given to each part
determines its presentation. A visual design decision here does not advance a feature ahead of [its
step](02_ShittyMusicPlayer_Implementation_Plan.md).

- A1–A3. Use the [Library presentation](Workspace.md#reading-and-navigating-the-library) for scoped search,
  persistent filters, the sort-aware index and actions. The two different songs marked playing in the mock
  illustrate a failure. Use the [one playback identity](Workspace.md#queue-and-playback-identity).
- A4. Use the [transport alignment and forms](#transport-in-every-shape) below.
- A5. Leave the undefined CS control out.
- A6. The queue count, view menu and history belong to the Playlist pane.
- A7. **Edit mode affordance (R3).** All that can be done to a section works [without Edit](Hosts.md#live-geometry)
  (operator, 2 January 2027). SMP Edit shows every section's handles at once, with the same sizes, guides and swap
  targets as ordinary Edit, and has a "Reset Layout" in its bar. The Transport is a section like any other and can go to
  the top or a side (operator, P4 in section 7); only the order of previous, play/pause and next stays fixed, since
  muscle memory matters more than freedom there. Everything else in it can be shown, hidden and moved (A10). The
  contract route is section 8.
- A8. Use the [one folding rule](Hosts.md#fitting-the-given-space) for all arrangements.
- A9. **Keyboard and accessibility.** Every glyph-only control has a tooltip and a key; the Tracks table is fully
  keyboard-navigable (type-ahead jumps, Enter plays, Menu key opens the track menu).
- A10. **What stands inside a section is the user's choice, too** (operator, 26 December: the interface has to be very
  customizable, since we are to surpass MusicBee, and "layout/UX is the biggest challenge"). Until then only whole
  sections could be moved. Now each section names its parts in the registry of 8.4: for the Transport that is Shuffle,
  Repeat, volume, favourite, queue, time, artwork, NM, VB and what comes later. Every part can be shown or hidden, and
  moved to another place in its section, by drag once its lock is open and as a plain list in Arrange. Hidden means not
  drawn, and the others close up without a gap. The first layout shows few parts; "Reset Layout" brings it back.
- A11. **Tabs for a panel with several purposes come only with the pointer and fade in gently** (operator, 26 December,
  from a demo of three looks: "No one wants to read the word visualizer for half their lives"). The first such panel is
  the mock's Visualizer, Lyrics and Artist Collage.
  - *They are the hover controls the app already has* (operator, 26 December: "Most of our existing layout follows those
    principals"), so they behave as those do and use the same part, `rendering/quick/qml/HoverGlyphReveal.qml`: nothing
    at rest; when the pointer comes onto the panel all names fade in within .8 s, the one that is shown marked; after 3
    s without the pointer on one of them they fade out in 1.4 s; on one of them they stay. No second timing is made for
    the player.
  - A click on a name shows that content at once, [in Edit or not](Hosts.md#live-geometry).
  - They lie over the upper edge of what is shown, so no strip stands empty and nothing moves. The keyboard brings them
    out as well, and in SMP Edit they are always there.
  - A panel with one purpose has no tabs. What is not shown does no work: a hidden Visualizer draws nothing, and comes
    back where the music is.
  - This makes a section hold one content or several, of which one is shown ([the
    tree](Hosts.md#16a-smp-fullscreen-arrangement-operator-7-nov-2026-leads-design-proposal)). It is
    not the wide dock model with floating panels, which stays out.

- <a id="a12"></a>A12. **The parts inside a section can be sized as well as moved** (operator, 28 December, the full
  view should have rearrangeable children "like our widgets do", with live swaps and sizes, and a child edit mode for
  "the size, placement and proportions of each element"). A10 shows, hides and moves them. Prototype these interactions
  first on Transport and Track Information.
  - *Two levels, as in the widgets.* Whole sections come first, [with or without SMP Edit](Hosts.md#live-geometry). The
    lock glyph on a section opens its children, and only then do its parts take the pointer, so arranging the player
    never nudges a button.
  - *One child editor, not a second.* A part is declared as a widget's child is ([Custom Child
    Geometry](../../Guides/Custom_Child_Geometry.md)): the axes it may be sized on, its smallest and largest size,
    whether it keeps its shape, what it may not cover. Handles, snapping, alignment lines, undo and text fit are the
    ones that exist. What the player adds is where the result is kept.
  - *Kept as shares of the section, never as pixels.* A widget's card has one size; a section has a new one with every
    drag of a window's edge. A part's place and size are shares of its section, held between its own smallest and
    largest size, so a small window never squeezes a button below what a finger or the eye needs.
  - *One arrangement for each form of a section.* A Transport laid out as a bar says nothing about the same Transport as
    a rail. Each content keeps one arrangement for each of its forms (8.4), and it travels with the content: swapped to
    the other side and back, it is as it was left. A form nobody has touched uses the built-in one.
  - *Two parts swap live* when one is dragged onto another that may stand there, with the same preview as two sections.
  - *What the user has not touched stays laid out by rule.* Only a part that was moved or sized has a record; the others
    close up round it. That keeps new parts of later releases from landing on top of an old arrangement.
  - *Resets for a part, a section and the whole layout.* A slot holds the sections and their children together.
  - *Free placement is not offered in lists.* In the Library and the queue the columns are the parts: order and width.

### Transport in every shape

- [ ] **[Player Source](Media.md#player-drawer)** travels, swaps and hides as one transport part.
  Its active logo opens the chooser directly. No separate switch button. Offer **Logo** by default,
  **Logo and name** for generous space and **Glyph** for monochrome layouts. **Hidden** removes the part
  and its gap while the player and card menus retain the same action. Keep the selected provider, not
  a cached logo, as the source of identity. If a name will not fit, fold to Logo until space returns.
- [ ] Seat the logo in a shallow circular inset using the transport's glass or metal. Preserve its colours
  and optical centre. Keep the edge light quieter than Play. Use a small notch towards the opening side
  that brightens on hover or keyboard focus. The themed glyph suggests a choice of players without copying
  Refresh or Repeat. Test the SMP mark against bright and dark covers at the smallest supported size.
- [ ] Extend the same rim and surface into a capsule, sliding down a rail or along a row and reversing
  near an edge. On tiny players temporarily cover the title inside the window. Restore it without moving
  the transport or resizing a panel. Scroll excess items and show session names when logos coincide.
  Arrow keys move focus, Enter selects, Escape or outside click dismisses. Restore focus and consume the
  click so it cannot seek, drag or refresh.
- [ ] On confirmed selection, slide the chosen logo into the original seat as the pill retracts. Clip the
  others behind the rim and soften their exit with the usual fade. With Glyph, retain the glyph and update
  its accessible label. Dismissal leaves the old mark in place. On rejection, interruption or a second
  choice, settle on the latest confirmed source. Never hold transport commands for an animation, replay
  a selection on completion or run an idle animation. Honour reduced motion with an immediate change.

- [ ] In a wide bar group Shuffle, Previous, Play/Pause, Next and Repeat, then volume, cover and track,
  seek and times, then favourite, queue, audio, Player Source and settings. This is an initial arrangement. The central
  three stay in sequence. Let the rest travel or hide under A10. Play/Pause has the strongest ring. Its
  neighbours have equal weight and distance. Keep the outer pair quieter. Align optical centres across the
  bar even when the ring is taller. Align title and artist with the usable seek span. A title change must
  never move the playback controls.
- [ ] On either side rotate the **arrangement** into a rail. Keep icons and labels upright, centre the
  trio on one axis, keep their order top to bottom and give seek the long axis where useful. Show elapsed
  at the start and total at the end, once each, with tabular figures. Keep the shorter volume control
  distinct by its speaker glyph. Indicate the start and direction unambiguously. A flip must not reverse
  Previous and Next or mirror text. Keep ordinary seek and volume semantics, including keyboard operation.
- [ ] At tiny sizes keep the centred trio and the useful stretch of seek first. Remove optional text and
  secondary actions in order of value, with the same actions reachable from the compact menu if folded.
  Respect intentional hiding. Shrink decoration before hit targets. Never hide a manipulated control mid-drag.
  Keep each form's edits when it returns. Small mode remains recognisably the existing Media widget.
- [ ] Use the shared seek and volume controls. Show precise proposed time on hover or focus and distinguish
  the drag target from the audible position. Keep the time label inside the window at both ends, including
  hours on long books. Give chapters and personal bookmarks distinct marks when available. Start with the
  plain seek bar. An optional quiet waveform overview may later use the stored peaks for navigation only,
  never for hit timing. Keep the [sound controls](Settings.md#sound-while-listening) close to the transport.

### Lyrics and artist imagery

- [ ] When [Lyrics](Track_Data.md#lyrics-in-playback) arrives, set a comfortable reading width even in an ultrawide
  space. Keep line positions stable when emphasis changes. Highlight the current line through ink and weight, leaving
  its neighbours readable. Use gentle movement and honour reduced motion. Manual scrolling suspends following until the
  listener returns to the current line. Give untimed lyrics a normal readable scroll. A narrow panel wraps cleanly.
  Avoid compulsory word effects and permanent mode labels.
- [ ] For Artist Collage use one strong picture when only one is suitable. Compose two or three distinct
  pictures where space and quality allow, choosing splits around the subjects. Adapt to tall and wide frames
  with [smart fill](Library.md#smart-fill-and-track-details). Never tile duplicate low-resolution images
  to fill a quota. Use a steady placeholder for absent art and a gentle change when imagery arrives. Share
  A11's reveals. Hidden presentations do no work.

## 5. Material direction (against the example image)

What the example does: translucent panes over a blurred, softly coloured backdrop, a brighter rim on each pane, a
pink glow under the selected tab and the playing row.

Use the [card material contract](../../Architecture/Card_Surface_Materials.md) to assess these improvements.

- Real backdrop materials (Glass, Acrylic, Frosted, Mica, Smoked) chosen by the theme, the same shader and
  parameters as the widget cards; no painted fake blur.
- Legibility by the one ink rule: text that misses its ratio corrects its own ink; panes never go opaque to save
  text and never grow an inset panel.
- Borders shaded from the same backdrop as the face (the border material, M3/M4), with the window's rounded
  corners truly see-through.
- Vibrancy as a theme token, not baked colour: the accent glow under selected and playing items comes from the
  semantic accent, so every theme, light themes included, gets a correct one.
- **16 Nov clarification:** the mock does not prescribe fixed radii, spacing, materials or motion. The first SMP QML
  panes use the typed semantic roles of [05 section 8.2A](05_Theme_Skin_Studio.md): shape/surface/typography/state
  roles, including sharp-to-pill outer and inner radii and split-corner treatments. Use the [shared slide and fade
  rules](05_Theme_Skin_Studio.md#82a-theme-shape-and-motion-skeleton-built-with-m1-edited-richly-later-operator-16-nov)
  for position changes, reveals and reduced motion.
- The Visualizer pane is the live Visualizer on the same material, so the window's most vivid element is real.
- Cost: one backdrop capture shared by all panes of the window, no per-pane blur passes; dormant when the window
  is hidden or minimised.
- What the material shows: chosen per host, the wallpaper by default, album artwork, the theme or the live desktop
  behind a window ([Hosts §8.6](Hosts.md#86-environment-source-for-backgrounds-and-reflections), operator, 13 Dec; newer
  than the 12 Nov words "Material is meant to show what is behind"). In the Dashboard it is the picture on display.

## 6. Navigation and scope

- [ ] Keep Back, the familiar glyph family, explicit active destination and clear paths to Music, Playlists
  and Edit. A narrow rail keeps keyboard names and tooltips. The diagonal mode arrow, window maximise,
  Visualizer expansion and Pop Out have different actions and distinct glyphs.
- [ ] Follow [Media](Media.md#7-expanded-media-the-layout-of-the-full-mode). Now Playing is a toast.
  Use Listening for the arrangement, with no duplicate Now Playing tab. Give Music Explorer a permanent
  place only if it offers a distinct destination beyond Library browsing. Omit inactive placeholders.
  Audiobooks replaces Podcasts at the admitted step. Its chapters and bookmarks share the transport.
  Later Lyrics and Artist Collage use the same section. Floating stacks remain outside this design.

## 7. Product shape (operator, 11 Nov 2026, evening)

The operator's clarification, in their order. What comes first is [plan 02's
order](02_ShittyMusicPlayer_Implementation_Plan.md#0a3-phase-ladder-with-entry-and-exit-gates).

- P1. **Three builds from profiles.** The Dashboard build carries the full player *along with* the compositor (images,
  transitions, every widget). An SMP build has the player without it: no transitions, no image presenter, no widgets
  that are not the Visualizer or media related. The screensaver build is a remote control and never a player (operator,
  23 Dec; [Reentry 2B](Reentry.md#2b-the-screensaver-a-remote-control-never-a-player-lead-23-dec-2026)). At least two of
  the player's media widgets do not exist yet (the Library and the Playlist / Queue of plan 02 section 3).
- P2. **Small mode** is the Media widget as it is now, on the live user's desktop: proper snapping, its outer
  geometry adjustable at all times, and its children adjustable behind the lock glyph.
- P3. **The Up arrow switches Small mode to Full mode**, which is what the mock shows. (The mock's down-left arrow,
  R1, is the way back.)
- P4. **Full mode defaults to full screen but can be adjusted like a normal window**; the sections inside scale
  their spacing and sizing with it. Full mode's edit, SMP Edit, rearranges as much as possible, "especially with
  swaps and x/y adjustments": the controls on top or at the side, the Visualizer as a thin wide strip along the
  bottom, the artwork and artist information top left. "Every 'child' should be intelligently moveable as an
  adjustable 'section'."
- P5. **Existing Edit modes must not break**, and in the Dashboard build SMP Edit lives side by side with them.
- P7. **SMP has its own section in Arrange**, "where this can be more easily carried out"; on SMP builds it is
  the main section of Arrange.
- P8. **On the Dashboard build, Full mode and Small mode do not need to leave the compositor.** Only the SMP profile
  build puts them on the desktop as windows. *Since 2 January 2027* the switch to full view opens [a normal
  window](Hosts.md#a-normal-window) in the Dashboard too. `[~]` Asked of the operator: does a full view inside one
  display stay beside it (8.3, 8.7, step 8, the [second glyph](Media.md#71-ui-modes-and-glyph-semantics))? The lead
  would drop it: then Full mode has one host, and is built once. Nothing of it is built before the answer.
- P6. **Audio and library, eventually:** an equalizer; high-end audio support ("everything from upmixing,
  downmixing to replay gain, device select and so on, audio crossfade too"); "a well indexed growable library
  database"; "full modern music player parity without sacrificing our unique features".

## 8. SMP Edit: the contract route (the lead's design; the operator left the route to the lead)

Operator: "It's a lot like Fullscreen Visualizer Edit but you can figure out the best contract route yourself."

**8.1 Two presentations, one application state.** Small mode and Full mode are two presentations of the same
live services (playback, queue, library, the one Visualizer owner). Switching between them is a retarget of live
owners, never a teardown and rebuild: audio, queue position, the system media session and the Visualizer's clock
and history carry across (see [host transfer](Hosts.md)).

**8.2 Small mode is the Media widget's own contract; the host differs by build (P8).** On the Dashboard build Small mode
*is* the Media widget on the compositor, exactly as today, and never leaves it. On the SMP profile build the same
component sits in a desktop window, where its outer geometry is always live (edge and corner drags, snapping to screen
edges, to the work area and to its own last positions) with no Edit mode to enter. In both hosts its children (artwork,
text group, transport, volume, seek bar) keep the Media widget's Edit rules and are adjustable only while the lock glyph
is open, so an ordinary drag can never disturb them.

**8.3 Full mode is one tree of sections at every window size.** Plan 02 section 16A's tiling tree (the operator's "no
dead/empty sections and sections must connect", 7 Nov) is the layout model for Full mode whether the window is full
screen, maximised or dragged to any size: an internal node is a horizontal or vertical split with a normalised ratio; a
leaf is a section holding one content. Because the tree stores ratios and never pixels, resizing the window scales every
section's size and spacing with no reauthoring (P4). Full screen is the default window state and is remembered; it is a
state of the window, not a different layout system. On the Dashboard build Full mode stays inside the compositor (P8):
it is a display-wide presentation on one display, the same kind of takeover the fullscreen Visualizer is (plan 01), and
its rectangle is that display; the tree, the sections and every rule below are the same. Only the host of the rectangle
differs.

**8.4 A section is the unit, and it adapts to its shape.** Every "child" of Full mode is a section: Navigation,
Library (Tracks), Queue (Playing Tracks), Track Information, Artwork, Visualizer (or Lyrics or Artist Collage in
its place), Transport, Search / Filter, Status. Each content declares, as data and in one registry:

- its minimum usable dimensions per form. Artwork fills whatever shape it receives, including a thin strip;
- the orientations it supports and how it presents in each: Transport as a horizontal bar (top or bottom) or a
  vertical rail (left or right); the Visualizer as a tall pane, a wide strip or any rectangle (it is the real
  Visualizer card, which already renders at any aspect); Track Information stacked or side by side, with its
  alignment swap (R11); Navigation as a row or a rail;
- its fold priority when the window is too small ([Hosts](Hosts.md#fitting-the-given-space)), and what it folds into;
- its parts (A10): each with a name, whether it is shown at first, the places it may stand in, its smallest width, and
  the option or the source without which it is not drawn.

A section chooses its presentation from the rectangle it is given, by rule, so "controls on top or the side" and
"the Visualizer thin and wide along the bottom" are ordinary results of moving a section, not special layouts.

**8.5 The edit vocabulary.** Section 16A's four operations stand (Choose, Swap, Resize, Split or Remove), and the
operator's P4 adds two that the tree supports without becoming free-form. All six work [without
Edit](Hosts.md#live-geometry) as well, through the same owner and record:

- **Move to an edge:** drag a section to the top, bottom, left or right edge of the window, or of another section,
  to re-split the tree there (a live preview shows the resulting split). This is how the Transport goes to the
  top or the side and how the Visualizer becomes a strip along the bottom.
- **X, Y and XY resize:** dragging a shared edge changes one split's ratio (X or Y); dragging a corner where two
  splits meet changes both (XY). Snap stops and per-content minimums are 16A's.

Nothing floats and nothing overlaps in Full mode; the only detached surface is the Visualizer's Pop Out (plan 02
section 8.3). Plan 02 section 16's wider dock model (tabbed stacks, floating panels on other monitors) is not
needed to meet P4 and stays unadmitted unless the operator asks for it.

**8.6 SMP Edit is its own owner beside the existing Edit modes, built from the same parts.** This is what keeps
P5 true.

- *Separate owner and record.* SMP Edit edits one thing: the section tree of a Full mode layout, stored in SMP's own
  layout record (profile scoped, with [ten slots of its own](Hosts.md#full-slots)), which is part of [the player's own
  settings store](Settings.md#140-one-settings-window-the-same-pages-one-owner-of-the-values-lead-23-dec-2026): a
  gesture writes once, when it is committed. It never reads or writes the widget layout record that ordinary Edit,
  Arrange and Fullscreen Visualizer Edit own, and those never touch the tree. Neither owner knows the other exists;
  there is no mode flag inside the existing Edit owner.
- *Shared parts, not shared state.* The handles, guides, snap rules, lock glyph, keyboard nudging, the
  commit / cancel transaction and the "one undo per gesture" rule are the components and helpers the existing
  Edit modes already use (the route Fullscreen Visualizer Edit took: its own surface, ordinary Edit's handlers).
  So the three feel the same in the hand, and a fix to a handle fixes all three.
- *One edit session per surface.* A surface (a compositor display, or the SMP build's window) is in at most
  one edit mode at a time. On the Dashboard build Full mode is a display-wide presentation inside the
  compositor, so SMP Edit stands to it exactly as Fullscreen Visualizer Edit stands to the expanded Visualizer:
  entered from that presentation, editing only that presentation's record, with ordinary Edit unavailable on
  that display until the presentation collapses and available as ever on the other displays. Entering either
  never changes the other's record.
- *Arrange has an SMP section (P7).* Arrange gains one section for SMP that shows the Full mode section tree
  (and Small mode's children) and offers the same operations with the precision Arrange gives the widget layout
  today. It edits the same record through the same owner as SMP Edit, never a copy: the Edit / Arrange parity
  rule applies, so the same gesture made in SMP Edit and in Arrange's SMP section leaves the same stored tree
  (the parity harness pattern, extended). Arrange's existing sections are unchanged. On the SMP profile build,
  where the compositor's sections have nothing to show, the SMP section is Arrange's main section.
- *Inside a section, the section's own rules.* The Visualizer section keeps its glyph row and its own view gestures;
  Track Information keeps its alignment swap. SMP Edit moves and sizes sections; of what is inside them it shows, hides
  and moves the parts a section has named (A10). It sizes them behind the
  section's lock ([A12](#a12)).
- *Proof owed when built:* the existing Edit suites (ordinary Edit, Arrange parity, Fullscreen Edit) run unchanged
  and green with SMP present and with SMP Edit entered; the widget layout record is byte-identical before and
  after any SMP Edit or SMP Arrange session, the section tree is byte-identical after any ordinary Edit or
  Arrange session, and SMP Edit and Arrange's SMP section agree gesture for gesture.

**8.7 Profiles decide what is built in, by capability, and so which host SMP uses.** The SMP profile build has no
compositor capability: the image presenter, transitions, image sources and the non-media widget families are absent, and
the SMP runtime never imports them (plan 02 section 8.1 already has this; an import-closure test like the engine
worker's proves it); there Small and Full mode are desktop windows. The Dashboard build has the compositor capability
and the SMP capability together; there Small and Full mode are presentations inside the compositor and need no desktop
window (P8). The section tree, the section registry, SMP Edit and Arrange's SMP section are written once against a small
host interface ("give me a rectangle, tell me when it changes, take focus, leave"), with two hosts: a compositor display
and a desktop window. SMP code never assumes which one it has.

**What must not be closed off before SMP starts** (rules for work done now):

- Media widget, Now Playing and seek bar components stay host-agnostic (no reach into the display compositor).
- The Visualizer stays one owner that can be retargeted between hosts and rendered at any aspect, strips included
  with the same viewport and border rules.
- Edit handles, guides and snapping stay reusable components, not code welded to the widget layout owner.
- The native core ([native host contract](03_PCM_Source_and_Native_Core_Seams_2026-11-09.md)) renders the Visualizer
  into whatever surface its host provides, with no dependency on the image compositor.

## 9. Long-term audio and library parity (P6)

Plan 02 section 13 already sets the audio bar (shared and exclusive output, device selection with hot-unplug
recovery, gapless, crossfade, ReplayGain, an equalizer in a bypassable DSP chain, a high-quality resampler) and
section 5 sets the library's. P6 adds or sharpens:

- **Upmixing and downmixing:** explicit channel-layout handling in the DSP chain (stereo to multichannel and
  multichannel to stereo with stated coefficients, bit-transparent when source and device layouts match).
- **The equalizer is a first-class feature** with presets and per-device memory, not only a stage in a list.
- **A well indexed, growable library database:** schema versioned with migrations, mandatory shipped SQLite FTS5,
  search/browse/sort indexes, stable paged read models, one-writer WAL transactions, resilient metadata edit/file
  tag journal, incremental scan and measured 50k/250k-track behaviour (plan 02 section 3.3 and its budgets).
- **Full modern music-player parity without giving up what is ours:** the live Visualizer as a section, the
  theme and material system, Edit-grade rearrangement. Parity is a checklist to be written against named players
  when SMP is scheduled, not before.
