# Line up Settings and take out its wasted space

[Return to the live plan](../../Current_Plan.md) · [Quality of life](QoL.md) · Temporary checklist · Repository paths
start at the root.

## Summary

The operator, 23 Dec: "should also check for alignment issues and wasted space (where two related settings could sit
side by side instead of making the boxes even longer)". It is built on every Settings page, Guided Setup and the modes'
Studios and waits to be judged (the plan, the lead's own). This page keeps the rules a page follows, the decisions and
what is left to see. Pictures and measurements: `.artifacts/evidence/settings/alignment/`.

## Index

- [How a row is built](#how-a-row-is-built)
- [Decisions of the lead (23 Dec)](#decisions-of-the-lead-23-dec)
- [Built, to be judged](#built-to-be-judged)

## How a row is built

- A pair is two settings one sets together. The only ways a page puts two on one row are `add_pair_row`,
  `add_colour_strength_row`, `add_check_columns`, `add_switch_row`, `add_font_row`, `add_row_note` and
  `fit_group_layout` (`ui/tabs/shared_styles.py`); column widths are `ui/settings_control_columns.py`'s.
- The second half starts at the same place on every page and its label is as wide as the first's. A hidden partner
  leaves its half empty and moves nothing; a row with both hidden takes no height.
- Each control stays the same object with the same signal, so what is stored and when does not change; keyboard order
  and screen reader names hold.
- A row stays alone when it needs the width (free text, long lists, drop-downs with their own buttons), when it comes
  and goes by itself (it pairs only with the switch that shows it), or when a partner would be too coarse (slider beside
  slider).
- A box shorter than 70 % of its column's edge is short on purpose; one wider than the column has room for stands by
  itself and widens nothing (`equalise_columns`). One height for drop-downs, number and text fields.
- A column is not measured again when a spin box's range or unit changes without a style pass. No page does that after
  it is built; whoever adds one handles it.
- A page is wrapped round its empty box (`page_around`), and the column passes of one turn of the event loop are handed
  over together (`_SettingsShadowWatcher._defer_columns`): without these, pages open visibly later.

Tests are of behaviour, never pixel counts: the tree rail never crosses a word, no page is wider than its window even
with a conflict shown, a pair's halves start at one place, a hidden partner moves nothing
(`tests/test_control_alignment.py`, `tests/test_transitions_tab_setup.py`, `tests/test_widgets_tab_current.py`).

## Decisions of the lead (23 Dec)

- Every pair two people would set together, on every page. Page Curl's Curl Size and Gloss stay alone, as do Particle's
  Gloss Size and Light Direction and Steam's Custom App ID.
- The Studio's hex field shows where the slider keeps 80 px, and always in the colour picker.
- Transitions → Setup is one list, "Transitions and Random", with two dots a row ("Available", "In random"), each column
  with its heading, All and None above the whole list, each over its own end of it, a line from every name to its dot;
  both halves are alike and share the box. The second dot of an unavailable name is off and grey; what was chosen there
  comes back with it. Nothing stored changes shape.
- A Studio panel of a feature that is off ends under its switch and only grows or shrinks where it stands. One shared
  part does it for every mode, so a mode declares nothing.
- A dot stays white under the pointer and its ring gets stronger. One typeface for check box texts and labels.
- "Authored Width" and "Authored Height" read "Card Width" and "Card Height" (stored names stay): the number holds until
  a side is dragged in Edit Widget Layout; corner drags scale the card and leave it.
- Units stand inside the spin box; Margin is under Layout wherever there is a Layout bucket.
- A font is a pair, family then size; a family longer than its half is shortened and named whole in the tooltip.
- Status words reach 4.5 to 1 in every theme; what is switched off keeps a quiet frame and readable text
  (`Docs/Architecture/Settings_Theme_Architecture.md`).

## Built, to be judged

- [~] The rail no longer crosses a label; "Conflicts with ..." wraps below its row; drop-down labels are centred; check
  boxes start where everything else starts; box edges and row spacing are one.
- [~] Pairs, colour-and-strength rows and check boxes in columns: Gmail, Feeds, Transitions, Clocks, Weather, Media,
  Reddit, Steam, System Stats, Volume OSD, General, Visualizers, Display, Accessibility, 3D Quality, Guided Setup.
- [~] Transitions → Setup's one list.
- [~] Widgets, Setup: a dot that is on stays white under the pointer and its ring gets stronger, on every check box;
  Enable All stands under the dots. The theme list and Guided Setup's lists in columns end at a whole row at every
  height.
- [~] The Studio: colour rows, panels of a feature that is off, two columns in a wide panel, and the leftovers in
  [Quality of life](QoL.md).
- [~] Looked at in a dark, a light and two borderless themes, in a 1900 window, with every list open, by Tab and by
  screen reader names; older faults found on the way are in [SideDefects.md](SideDefects.md).
- [~] Opening times are as before (all pages together 5.1 s both ways; the Studio's 98 pages about 2 ms more a page,
  cause not looked for).
