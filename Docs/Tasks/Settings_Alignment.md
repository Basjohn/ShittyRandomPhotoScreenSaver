# Line up Settings and take out its wasted space

[Return to the live plan](../../Current_Plan.md) · [Quality of life](QoL.md) · Temporary checklist · Repository paths
start at the root.

## Summary

The operator, 23 Dec: "should also check for alignment issues and wasted space (where two related settings could sit
side by side instead of making the boxes even longer)". Every Settings page with every bucket opened (189 pictures), the
twelve steps of Guided Setup and every page of the ten modes' Studios (98 pictures) were gone through. This is the list;
the lead's decisions (23 Dec) are in section 9. Built since 23 Dec, waiting for the operator's look ([section
10](#10-how-far-it-is-built-23-dec)). Most of it has few causes: one tree rail, one combo margin, one check box padding,
and rows each page builds by hand. Drawn on 47 long pages, the proposals take 9446 of 54985 px away (17 %).

## Index

- [1. The ten best, by what the operator would notice first](#1-the-ten-best-by-what-the-operator-would-notice-first)
- [2. Out of line, by cause](#2-out-of-line-by-cause)
  - [2.1 The rail goes through the label](#21-the-rail-goes-through-the-label)
  - [2.2 The conflict line widens the page](#22-the-conflict-line-widens-the-page)
  - [2.3 Drop-down rows](#23-drop-down-rows)
  - [2.4 Check boxes stand 6 px right of everything](#24-check-boxes-stand-6-px-right-of-everything)
  - [2.5 The same kind of row, different heights](#25-the-same-kind-of-row-different-heights)
  - [2.6 Box edges](#26-box-edges)
  - [2.7 Smaller ones](#27-smaller-ones)
- [3. Rows that belong side by side](#3-rows-that-belong-side-by-side)
  - [3.1 Lists of check boxes](#31-lists-of-check-boxes)
  - [3.2 Colour and strength](#32-colour-and-strength)
  - [3.3 Layout](#33-layout)
  - [3.4 Transitions](#34-transitions)
  - [3.5 On, and how much or which](#35-on-and-how-much-or-which)
  - [3.6 Two of one thing](#36-two-of-one-thing)
  - [3.7 The Studio](#37-the-studio)
- [4. Other wasted space](#4-other-wasted-space)
- [5. Rows that stay alone, and why](#5-rows-that-stay-alone-and-why)
- [6. How much shorter each long page gets](#6-how-much-shorter-each-long-page-gets)
- [7. How it would be built](#7-how-it-would-be-built)
- [8. What was looked at](#8-what-was-looked-at)
- [9. What the lead decided (23 Dec)](#9-what-the-lead-decided-23-dec)
- [10. How far it is built (23 Dec)](#10-how-far-it-is-built-23-dec)

## 1. The ten best, by what the operator would notice first

Pictures: `.artifacts/evidence/settings/alignment/20261223_proposals/`. All figures are logical pixels at the default
window (1280x760), where a page shows about 634 px at once. "Now" and "proposed" stand side by side in each drawing; the
drawings are the real pictures with rows moved, not a build.

- [~] **1. The tree's rail strikes through words** (2.1). Guided Setup → Clocks, Gmail, Steam; Widgets → General → Cache
  Maintenance. `a1_rail_gmail.png`, `a1_rail_cache.png`.
- [~] **2. "Conflicts with ..." makes the page wider than the window** (2.2). It never wraps; the end is cut off and
  nothing scrolls sideways. `a3_conflict.png`; goes below the row in `feeds_layout.png`.
- [~] **3. Every drop-down's label sits 5 px too low, and its row is 10 px too tall** (2.3). `a2_combo_label.png`.
- [~] **4. Long lists of check boxes in columns** (3.1). `vis_setup.png` (999 → 681: nearly one window),
  `abandonment_content.png`, `gmail_appearance.png`.
- [~] **5. A colour and its strength on one row** (3.2). Background, Border, Paused Text, Glow. `clocks_appearance.png`,
  `reddit_appearance.png`, `pause_indicator.png`.
- [~] **6. The Layout block in pairs** (3.3). Position + Display, Font + Font Size, Width + Height; on every widget.
  `feeds_layout.png`, `osd.png`.
- [~] **7. Timing and Direction in one box** (3.4) on every transition with a direction; the boxes then also end at the
  same place (2.6). `tr_glass.png`, `tr_beam.png`, `a7_boxes.png`.
- [~] **8. A switch with how much of it on one row** (3.5). `tr_burn.png`, `pause_indicator.png`, `media_seek.png`.
- [~] **9. 3D Quality's captions in a column left of the bars** (4.1), about 296 of 1334.
- [~] **10. The Studio: a colour with its opacity** (3.7), 37 pairs in ten modes. `studio_sphere_colours.png`.

## 2. Out of line, by cause

### 2.1 The rail goes through the label

`ui/widgets/bucket_tree.py`: `_first_visible_widget` and `_row_widgets` skip every label marked `settingsAnnotation`. In
a row whose own label has a description style (Guided Setup's form rows), the rail therefore runs on to the control,
straight through the words. Proposed: in a horizontal row the first visible widget counts even when it is an annotation;
only whole lines of text are skipped. About five lines, one cause for all of them. The same rail runs 700 px to Reset
Widget Positions (General → Layout), which sits at the right edge: the button goes to the left.

### 2.2 The conflict line widens the page

`ui/tabs/widgets_tab.py::_update_stack_status` puts the line beside Position, unwrapped. Cut off at the right: Anime
News 24, World News 25, Tech News 33, Custom 1 97 px. Proposed: on its own line below the row, wrapping; it takes 20 px
only while there is something to say. Position + Display (3.3) needs this first.

### 2.3 Drop-down rows

`ui/tabs/shared_styles.py::_build_combobox_style` gives the box a lower margin of 10 px (12 in the compact kinds). The
box draws in the upper 50 of its 61 px and the label centres on all 61: 2.6 to 3.6 px below the frame's middle, where
every other row's label is 1 to 2.7 px above. About 197 rows. Proposed: no lower margin. Every such row gets 10 px
shorter too. To check when building: where the list opens, the control's shadow, and the borderless continuity test that
quotes the compact margin. Display → Interaction has the opposite fault (label 6.7 px too high): the same cause does not
explain it, it is looked at with this step.

### 2.4 Check boxes stand 6 px right of everything

`padding: 4px 16px 4px 6px` in the circle check box style. The dot starts 6 px right of the labels, swatches and
drop-downs above and below it; Enable All on Widgets → Setup looks 6 px too far left for the same reason (the auditor
measured 4). Proposed: no left padding. `a4_dots.png`.

### 2.5 The same kind of row, different heights

Each page sets its own spacing. Steps from row to row: check boxes 44 to 70, spin boxes 70 (Widgets), 72 (Transitions),
76 (Volume OSD), 78 (Steam), drop-downs 78 to 89, swatch to slider 56 against 64 (Weather, Media), bucket buttons 41
against
63. Proposed: one spacing, the bucket body's 4 px, from the shared builder; Steam alone loses 8 px a row.

### 2.6 Box edges

- Transitions: Timing and Direction end at 964, the settings box at 956; sliders end at 840 and 846.
- Widgets: what is in the box starts at 59 to 60 (Clocks, Weather, Media, Reddit, Gmail), 66 to 67 (Feeds, Steam, System
  Stats, Volume OSD) or 68 and 86 (General), and the box starts 20 px higher on Steam and General. Changing pills makes
  the page jump.
- 3D Quality: captions at 43, the Variable Rate Shading switch at 40. Sources → Online: 42, 49 and 48.

### 2.7 Smaller ones

- Burn's and Beam's swatches are 57 px wide, all others 74.
- The unit stands inside the spin box on some pages and behind it on others (Font Size "14" against "78 px"). Proposed:
  inside, everywhere; it also frees the 30 px a pair needs most.
- Gmail's Layout has Display before Position. System Stats has Surface Material under Layout, all others under
  Appearance. Feeds sets card opacity with spin boxes, all others with sliders.
- Guided Setup: the two border choices start 55 px left of their pictures; the Visualizer step has three left edges
  (324, 330, 345).
- Studio: a label with an icon starts 22 px right of one without, so a panel's left edge is ragged. That is the mock's
  design; a fixed icon column would settle it. The Response Editor needs 820 px and gets 808 in a 1280 window: a
  sideways bar. Not at the default size of 1500.
- The theme list ends in a sliver of a cut-off row.

## 3. Rows that belong side by side

A pair is two settings one sets together. The second half of a row starts at the same place on every page (412 px
from the first, `shared_styles.add_pair_row`); its label is 170 px like the first, and both boxes are as wide as each
other. In a wide window the two stay together. Checked for each: a longer language or font name, a
hidden or greyed partner, keyboard order. A page is 988 px wide at the smallest window and never narrower, also at 150
%, so a pair that fits there fits always. Three need something first: Font (3.3), Steam's spin boxes (281 px wide
because of "2 cached unlocks"; a shorter unit brings them to 209 or less) and Position (2.2). Tab order follows the
order of making and stays left to right. Settings has no search box over its pages, so nothing is found less well.

### 3.1 Lists of check boxes

Three columns where all names are at most 230 px, otherwise two.

- Visualizers → Setup, ten modes: 10 rows → 4. Abandonment Issues' eight ledger fields, Achievement Pulse's five.
- Gmail's seven Show boxes in two columns (in three they fit too, but read as a wall); Auto Title-Case + Clean Up.
- Two and two: Clocks Day + Date, Face Shadow + Hour Numerals (only while analogue is on); Weather Forecast Line +
  5-Day; Media Album + Playback State; Reddit Separator Lines + Refresh Spiral; System Stats' four; Feeds Cached Images
  + Subtitle; Particle's four; Fullscreen Always Show + On Hover; Accessibility Float + Move Every 10 Minutes, Show
  Border + Scale Border.
- Feeds → Sources, 2 → 3 columns (22 names: 11 rows → 8, about 138 px). Not drawn; one long publisher name decides it.

### 3.2 Colour and strength

One label, the swatch, the slider behind it: Background and Border on Clocks, Weather, Media, Reddit and Gmail; Paused
Text and Paused Border; Burn's Glow. Colour and size as an ordinary pair: Gmail Separator and Boundary, Media Volume's
Outline, Beam Colour + Glow. The label loses "Colour" and "Opacity"; tooltips and names for screen readers keep both.
Show Background Frame + Surface Material goes with it.

### 3.3 Layout

Position + Display, Width + Height, and Font: its size and its family on one row, the size first. (Not as a pair: a
font's box is as wide as its name and never cuts it, so nothing may stand behind it.) Margin stays alone. Clocks,
Weather, Media, Reddit, Feeds (10 pages), Gmail, Steam (4), System Stats, Volume OSD.

### 3.4 Transitions

- Timing and Direction become one box "Timing and Direction": about 98 px on each directional transition.
- Motion Blur + Motion Trails in every Advanced bucket; Bloom + Bloom Strength.
- Glass: Thickness + Transparency, Refraction + Colour Dispersion, Collide + Break Again. Tiles: Columns + Thickness,
  Depth + Explosion Force. Particle: Mode + Direction, Gloss Size + Light Direction. Beam: Scorch + Cure Time. Crumble:
  Piece Count + Crack Complexity. Edge Bloom: Colour Source + Colour. Liquid Lens: Refraction + Dispersion. Particle:
  Swirl Turns + Build Order. Alone (see 9): Page Curl's Curl Size and Gloss.

### 3.5 On, and how much or which

- With a slider: Burn Sparks + Intensity, Ash + Density (these two move together, today two other switches stand between
  them); Pause Glow + Strength; Fullscreen Card + Card Fill Opacity.
- With a box or a swatch: Media Seek Bar Shadow + colour, Glow + colour; Fullscreen Media Controls + Style; Slide
  Settings + Slide In From; Clocks Format + Show Seconds; Gmail Show Time + Date Style; Abandonment Desaturate +
  Maximum; Friend Pulse Names + their Font Size.

### 3.6 Two of one thing

Media Track + Fill (Seek Bar and Volume); Artwork Size + Rounded Border; Weather Icon Position + Size; Steam Artwork
Shape + Size, Capsule Fill + Border, Pulse + Material Circle, the two ring materials, Headline Alignment + Limit, View +
Visible Friends, Minimum Inactivity + Prefer Inactive For; General Shadow Darkness + Blur, Text Shadow Darkness +
Offset; Gmail Max Emails + Refresh; Reddit Subreddit + Items (the name field gets shorter: 234 px); Feeds Display Type +
Max Items; Display Glow on Hover +
on Click.

### 3.7 The Studio

The panels already stand side by side, so a pair must fit 383 px (at 1280; about 470 at the default 1500).

- Colour + its opacity: 37 pairs, 36 px each. Growth & Trace 554 → 458, Bubble's Outline 290 → 182, Water Colour 374 →
  266, Sphere's Colours 160 → 88. The labels that need two lines today ("... Colour Opacity") are gone. **To decide:**
  the hex field does not fit beside a usable slider in a 1280 window. Either it shows only where the slider keeps 80 px
  (from about 1400), or it moves into the colour picker, which has one. I would take the first.
- 28 choices that fit beside their label instead of below it: 24 px each.
- Seven panels whose first group repeats the panel's title: the group's header goes, 36 px each.

## 4. Other wasted space

- **4.1 3D Quality.** Each of eight cards spends a line on "Quality" and its like (37 px), and a switch sits 870 px from
  its words. Captions in a 170 px column left of the bar. `c1_quality.png`.
- **4.2 Fullscreen Mode's** four explanations stand below their closed buckets, 32 px each, and read as if they belonged
  to the next one. Beside the button instead. `c2_fullscreen.png`.
- **4.3 Transitions → Setup (1630 px)** lists the 28 names twice: once to make one available, once for the random pool.
  One list with two dots a row, "Available" and "In random", is half as long. A bigger step: its own decision. The names
  do not fit four columns (the longest, "Directional Pixel Accretion").
- **4.4 Studio panels of a feature that is off** kept a full column (Peak Caps: half the window). Drawn first, then
  built (section 9): they end under their switch, in their own place and width.
- **4.5 Guided Setup → Transitions:** one column with 4 of 28 names visible, while the preview pictures are cut by the
  window's lower edge. Two columns. Its Pause step has an 83 px gap.
- **4.6 Empty strips:** about 90 px in Display → Quality's box, 60 below Steam's last bucket, 40 between pills and box
  in Widgets.

## 5. Rows that stay alone, and why

- Free text (Location, Feed Name and URL, Never Show App IDs, the mail fields): needs the width.
- Drop-downs with long lists or their own buttons (Provider, Timezone with Auto-Detect, Pinned Game).
- Direction, beside its compass. Margin: nothing is set together with it.
- Rows that come and go by themselves (Day / Date Layout, Border Thickness, Float Speed, Auto-Pause's times, Ripple
  Count): a neighbour would move. They pair only with the switch that shows them.
- Pairs that would only be short: Privacy Mode + Refresh. (Shard Count + Depth and Wall Thickness + Debris stood here
  too; the lead wants them side by side, section 9.)
- Sliders beside sliders in Settings: half a slider is too coarse.
- Good already: Additional Clocks, Gmail's Text Limits, General's pairs of switches, Latest Unlocks, the Style Overrides
  table, Guided Setup's last page, the Theme Studio's list of parts.

## 6. How much shorter each long page gets

From the drawings; the building will differ by a few pixels. Includes 2.3; not 2.5, which takes 8 px more off each Steam
row.

| Page | Now | Proposed | Less |
| --- | ---: | ---: | ---: |
| Widgets → Gmail → Appearance | 1983 | 1476 | 507 |
| Transitions → Exploding Tiles → Advanced | 1493 | 1059 | 434 |
| Transitions → Glass Shatter → Advanced | 1689 | 1266 | 423 |
| Widgets → Steam → Achievement Pulse → Appearance | 1870 | 1479 | 391 |
| Transitions → Particle | 1354 | 977 | 377 |
| Visualizers → Setup | 999 | 681 | 318 |
| Widgets → Steam → Abandonment Issues → Content | 1984 | 1672 | 312 |
| Accessibility → Pause → Indicator | 1135 | 858 | 277 |
| Transitions → Beam | 1114 | 848 | 266 |
| Widgets → Volume OSD | 1090 | 827 | 263 |
| Widgets → Steam → Abandonment Issues → Appearance | 1483 | 1222 | 261 |
| Transitions → Burn | 1300 | 1042 | 258 |
| Widgets → Reddit → Shared Appearance | 1163 | 928 | 235 |
| Widgets → Media → Appearance | 1197 | 966 | 231 |
| Widgets → Feeds → News → each of 6 categories → Layout | 1507 | 1289 | 218 |
| Widgets → Feeds → Custom → each of 4 feeds → Layout | 1429 | 1212 | 217 |
| Widgets → Steam → Games You Follow → Appearance | 1358 | 1149 | 209 |
| Transitions → Page Curl → Advanced | 1045 | 845 | 200 |
| Widgets → Steam → Achievement Pulse → Content | 1392 | 1198 | 194 |
| Visualizers → Fullscreen Mode → Now Playing | 1227 | 1037 | 190 |
| Widgets → Weather → Appearance | 936 | 749 | 187 |
| Widgets → Clocks → Time Content | 1186 | 1001 | 185 |
| Widgets → Steam → Friend Pulse → Layout | 1080 | 897 | 183 |
| Widgets → Clocks → Appearance | 941 | 762 | 179 |
| Transitions → Crumble → Advanced | 1345 | 1170 | 175 |
| Display → Interaction | 1104 | 937 | 167 |
| Widgets → Media → Provider & Layout | 1080 | 921 | 159 |
| Widgets → Media → Seek Bar | 1063 | 905 | 158 |
| Widgets → System Stats → Layout | 897 | 739 | 158 |
| Widgets → Gmail → Layout | 1083 | 945 | 138 |
| Widgets → Weather → Location & Layout | 962 | 813 | 149 |
| Widgets → Clocks → Layout | 917 | 769 | 148 |
| Widgets → Steam → Friend Pulse → Appearance | 1180 | 1032 | 148 |
| Widgets → Feeds → News → each of 6 categories → Appearance | 1254 | 1113 | 141 |
| Widgets → General → Appearance | 1126 | 986 | 140 |
| Transitions → Slide | 858 | 726 | 132 |
| Widgets → Weather → Forecast Content | 848 | 717 | 131 |
| Widgets → Feeds → News → each of 6 categories → Content | 1230 | 1100 | 130 |
| Transitions → 3D Block Spins → Advanced | 1002 | 888 | 114 |
| Widgets → Media → Volume Control | 900 | 790 | 110 |
| Widgets → Gmail → Separators | 874 | 768 | 106 |
| Widgets → Reddit → Reddit 1 | 962 | 861 | 101 |
| Widgets → System Stats → Metrics | 716 | 616 | 100 |
| Widgets → Steam → Achievement Pulse → Layout | 954 | 858 | 96 |
| Widgets → Reddit → Shared Layout | 888 | 798 | 90 |
| Widgets → Reddit → Reddit 2 | 1052 | 970 | 82 |
| Widgets → Media → Artwork | 735 | 677 | 58 |

Not drawn: 3D Visualizers 1334 → about 1038; Feeds → Sources 1396 to 1534 → about 138 less; Transitions → Setup 1630 →
about 850 (4.3); every other transition with a direction about 98 to 130 less.

## 7. How it would be built

- [~] **Step 1, the causes (2.1 to 2.4, 2.6).** Bucket tree, combo style, check box padding, conflict line, box edges.
  No page file changes except where the conflict line goes.
- [~] **Step 2, one shared builder.** `add_pair_row` and `add_colour_strength_row` beside
  `add_aligned_row_widget` in `ui/tabs/shared_styles.py`, and a check list in columns on the existing `FlowContainer`
  (`uniform_cells`). A hidden partner leaves its half empty and keeps the other in place; a row with both hidden takes
  no height.
- [~] **Step 3, the pages,** in the order of section 1. Each control stays the same object with the same signal; only
  the layout it is put into changes, so what is stored and when stays as it is. Page opening is timed before and after.
- [~] **Step 4, the Studio** (3.7), then the leftovers in [Quality of life](QoL.md).

Behaviour tests, no numbers of pixels: the rail never crosses a word; no page is wider than its window, with a conflict
shown; a pair's halves start at the same place on every page; a hidden partner moves nothing.

## 8. What was looked at

- Settings: `20261223_pages/` (189 pictures and `walk.json`, every row's place). Guided Setup: `20261223_setup/`.
  Studios: `20261223_studio/`, and with the real renderer `20261223_studio_real/`. All under
  `.artifacts/evidence/settings/alignment/`.
- At 1280x760 and 150 %, dark theme. Not looked at: light themes, a wide window, how wide lists open.
- **Grey dots on Widgets → Setup, explained:** there is no third state. White is on, empty is off, and grey is "on, with
  the pointer over it" (`circle_checkbox_checked_hover.svg` paints the dot `#999999`). A dot that dims when pointed at
  reads as switched off. Proposed: the dot stays white and the ring gets stronger instead; one picture, every check box.
- **A column is not measured again** when a spin box's range or unit changes without a style pass: no page does that
  today after it is built; it stays a note for whoever adds one.

## 9. What the lead decided (23 Dec)

- **All ten, in the order of section 7,** and all pairs of section 3 that two people would set together. Page Curl's
  Curl Size and Gloss stay alone. Particle's Swirl Turns and Build Order were left alone at first and are a pair since
  the second round. Kept: Particle's Gloss Size and Light Direction (both shape the one highlight on a ball).
- **Hex field in the Studio:** shown where the slider keeps 80 px, always in the colour picker.
- **Transitions → Setup:** one list with two dots, "Available" and "In random", each column with its heading and its own
  all and none. The second dot of a name that is not available is off and grey; what was chosen there comes back with
  it. Nothing stored changes shape.
- **Studio panels of a feature that is off:** a drawing first, for Extruded Spectrum and one other mode; no building. No
  panel changes its place when a switch is flipped; it may only get lower or higher where it stands.
- **Dots:** white stays white under the pointer, the ring gets stronger.
- **Check box texts** were in another typeface than the labels beside them. The base sheet asked for it:
  `_build_base_structural_styles` in `ui/settings_theme.py` had
  `QCheckBox { font-family: 'Segoe UI'; font-size: 13px }`, carried over unchanged when `themes/dark.qss` was retired
  (bb672397d, 14 Sep 2026) from the first dark sheet (3f31cc322, 5 Nov 2025), whose comment said the circle check box
  "handles its own styling". The circle style never named a font, so the old rule came through. No document asks for it:
  a leftover. One typeface now, named at the shared circle style, and the old rule is gone.
- **"Authored Width" and "Authored Height"** get words a user would use, and true ones; stored names stay.
- Units inside the spin box everywhere; Gmail's Position before Display; System Stats' Surface Material under
  Appearance; Feeds' card opacity as a slider with exactly the stored value it had.
- **Conditions:** no page opens slower (the five longest timed before and after in one quiet turn); each control stays
  the same object with the same signal; keyboard order and screen reader names hold; no stored value, default or guard
  changes. Looked at as well: a light theme, a borderless theme, a wide window (1900) and the open lists.

**Second round (23 Dec), after the first six pages were audited:**

- **Transitions → Setup:** the box is "Transitions and Random". All and None of both columns stand on one line above
  the whole list, in the words of the headings. The second dot stands right behind the longest name of its block, a
  thin line leads to it from a shorter name, and an upright line in the theme's rail colour parts the two blocks. (The
  leading lines are an addition: without them a short name and its dot still had to be paired by eye.)
- **More pairs, on every page:** Swirl Turns with Build Order; Shard Count with Depth; Tile Size with Travel; Melt
  Drip's Depth with Gloss; Mist with Depth; Bleed with Noise; Glow with Detail; Slices with Spread; Depth Cascade's
  Gloss with Shadows; Sources with Fibres; Grain Size with Wind; Crumble's Collisions with Depth and Wall Thickness with
  Debris; Show Header Border with Desaturate Logo; Label Filter with Account Slot; Prefer Playtime Under with Prefer
  Unlocks Up To; Show Latest Unlocks with how many; Double Capsules with Capsule Font Size; Show Playback Progress Bar
  with Bar Height; the mute button beside the transport controls; both drop shadow switches; Weather's four parts in two
  columns; Preset Name's two switches. (Steam's Custom App ID stays alone: a ten-digit box is wider than half a page.)
- **Branches** end 7 px before the words they lead to (10 px on a 150 % screen; `BRANCH_CLEARANCE`).
- **A font is a pair:** which, then how large, on the page's two columns. A family longer than its half is shortened
  and named whole in the tooltip; its list opens as wide as it needs.
- **One height for drop-downs, number and text fields,** their text starts at one place, and the boxes of a column end
  at one edge (`equalise_columns`). A box shorter than 70 % of the edge is short on purpose and stays; one wider than
  the column's pairs have room for stands by itself and widens nothing.
- **A note stands right under its own row** (`add_row_note`), and status words reach 4.5 to 1 in every theme.
- **Switched off:** quiet frame, readable text, derived per theme (`Settings_Theme_Architecture.md`).
- **Margin** is under Layout on every page that has a Layout bucket; no key or stored value moved.

**Found while checking the whole (23 Dec), and mended:** in a 1900 window the second dots of Transitions → Setup drifted
300 px off their names; the bucket headers inside a Steam card had moved together (`BUCKET_HEADER_SPACING` is the one
distance on every level now); Tab reached Volume OSD's Bar Height before the row above it. Each has a guard in
`tests/test_control_alignment.py` or `tests/test_transitions_tab_setup.py`.

**Two faults in opening times (23 Dec), found by timing and mended:** Steam opened 240 ms later than before and Feeds
150 ms. Each widget of a page that is built into the styled window gets a style pass of its own, and each pass worked
out the columns around it, for every member again; the passes of one turn of the event loop now hand their columns over
together (`_SettingsShadowWatcher._defer_columns`). And Steam's Position and Display were filled after they were wired,
so each made a stacking forecast over every widget's settings: eight before the page was seen. Clocks, Gmail, Media,
Reddit and Weather had always done so; now each page makes one. A last 30 ms on Steam: the finished box was moved into
its page, which styles every widget again; every page is wrapped round its empty box now (`page_around`). Guards:
`tests/test_control_alignment.py` (columns), `tests/test_widgets_tab_current.py` (forecasts). All 191 pictures in both
themes are the same before and after these three.

**Studio panels (23 Dec), after the drawing** (`.artifacts/evidence/settings/alignment/20261223_studio_off/`):

- Built as one shared part for every mode, so a mode declares nothing. A panel of a feature that is off ends under its
  switch and grows where it stands. In Spectrum's Render panel, Render Mode, Border Radius and Bar Gap stand left,
  Visual Smoothing with its two values right.
- All 49 pages were measured before and now, with every switch off and on. What lies hidden below the panels' edges
  became 12 % less in a 1280 window, 18 % in the default one and 30 % at 1920. Two columns also stand in the wide
  panels of Bubble, Extruded Bubble, Oscilloscope and Concrete Rain.
- Left as they are: pages with four panels (their panels are too narrow for two columns), Bubble's Gradient and
  Spectrum's Ghost (a wider share there made the neighbours scroll, or gained nothing).

## 10. How far it is built (23 Dec)

- [~] Causes 2.1 to 2.7 at their shared owners (`ui/tabs/shared_styles.py`, `ui/widgets/bucket_tree.py`,
  `ui/settings_control_columns.py`, `ui/settings_theme.py`, `ui/styled_popup.py`), with `add_pair_row`,
  `add_check_columns`, `add_switch_row`, `add_font_row`, `add_row_note` and `fit_group_layout` as the only ways a page
  puts two settings on one row.
- [~] Gmail, Feeds and Transitions. "Authored Width" and "Authored Height" are "Card Width" and "Card Height": the
  number is how wide or tall the card is until one of its sides is dragged in Edit Widget Layout; the square corners
  scale the whole card and leave the number alone (`rendering/quick/custom_layout_owner.py`). The tooltip says so.
- [~] Clocks, Weather, Media, Reddit, Steam, System Stats, Volume OSD, General; Visualizers, Display, Accessibility, 3D
  Quality, Guided Setup.
- [~] The second round's ten points (section 9).
- [~] The Studio's colour rows, its panels of a feature that is off, and two columns of rows in a wide panel.
- [~] The Studio leftovers ([QoL.md](QoL.md)).
- [~] Looked at in a dark, a light and two borderless themes, in a 1900 window, with every list open once, by Tab and by
  the names a screen reader says. What that found is in section 9 or, where it is older, in
  [SideDefects.md](SideDefects.md).
- [~] Opening times, every page and pill opened for the first time, before and now in turns: all of them together 5114
  ms before and 5066 ms now. The five longest (nine turns, medians): Feeds 709 and 702 ms, Steam 337 and 342 (best turn
  322 and 312), Gmail 282 and 225, Layout 264 and 262, Clocks 154 and 133. Media lies between 100 and 280 ms in both
  states, because Settings builds another tab in the background meanwhile. The Studio's 98 pages: 3628 and 3795 ms, so
  about 2 ms more a page (the same share in two series; its cause was not looked for), and none above 85.
