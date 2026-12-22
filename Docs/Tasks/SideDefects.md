# Investigate tooling, Studio replay and layout defects

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist of side defects: a lab check owed at reuse, the onboarding media mismatch and stepped edges on
Waveform's ribbons are open, and two of the native core await their build: hosting a window held the GUI thread for
about 0.7 s, and a process that ended with the core's objects open hung or crashed. Glow that shone through Extruded
Bubble's glass is closed. The watches with no work owed (a Studio tooltip failure, a rehearsal probe failure, an
Extruded Bubble P repeat frame, an 18 Dec stall pair) are in the [Watchlist](Watchlist.md).

## Index

- [3. Side defects](#3-side-defects)

## 3. Side defects

- [ ] Before reusing `tools/labs/waveform_ribbon_recorded_input.py`, compare it with current production inputs; the
  historical lab mismatch has no demonstrated product effect and admits no reactivity work. Investigated 18 Dec: a check
  owed at reuse, not a live defect (no product path reads the lab); it stays until someone reuses the lab.
- [ ] **Onboarding media disagree with their generator (20 Dec, box 4 batch 4).** The committed source PNGs are smaller
      than what the generator makes (weather 828x515 against 1324x624; the old GL generator made 1324x624 too), and
      `borderless_on` differs at 0.06 % of its edge pixels between the GL and native hosts. The shipped `manifest.json`
      generation labels name the old host. Owner: the next onboarding media regeneration, proposed to the operator
      first.
- [ ] **Stair-stepped sheet edges on Waveform's ribbons (22 Dec, Visual Auditor, seen on Bead Me Up at 1600x900).** The
      lower edge of a steep sheet shows steps under the rim where a bright strand crosses it. Old and new builds alike.
      Owner: Waveform's ribbon shader, with the bead's next pass.
- [x] **What glows behind an Extruded Bubble shone through it unbent (found and closed 22 Dec).** The glass only added
      its own glow to the scene's, so nothing it covered was dimmed: the bloom of a glint or ember straight behind a
      bubble lay over it as a soft blue or orange patch, where the glass itself shows that glint bent and elsewhere. It
      was older than the lens change of 21 Dec, which took away the sharp glint that hid it. Every glass pass and the
      near layer now cover the glow by the share they cover of the scene, in whatever order the bubbles are drawn; the
      glass's own glow stays whole (`rendering/native/extruded_bubble_shaders.py`, `_glow_files`). No core change. Ember
      Drift changes most, then Abyss, Deep Water and Deep Red Ocean; Kelp Cathedral and Canopy Cut hardly at all. Test
      `tests/test_native_eb_glow_behind_glass.py`; evidence
      `visualizers/extruded_bubble/glow_behind_glass/20261222_fix/`, the cause in
      `visualizers/extruded_bubble/reactivity_rebaseline/20261222_pixels_cause/`.
- [~] **Hosting a window on the native core held the GUI thread for about 0.7 s (22 Dec, Theme Studio).** On the click
      of OPEN STUDIO the first opening held Settings for 1.3 s, 0.8 s of it in `attach_host`; the second took 0.6 s,
      later ones 0.15 s. Every hosted window goes the same way. The parts, on the RTX 4090 with nothing else in the
      process: of the first window's 734 ms, 630 are NVIDIA's NGX loading itself to say which device extensions DLSS
      needs, 99 are `vkCreateDevice`, 4 the rest; the second window's 719 ms are 634 and 79, because the DLSS
      availability check that starts with the first device makes NGX load again; from the third on the question takes 1
      ms and a window 80 ms. The answer never changes for a graphics card. The core now asks once, on a thread of its
      own from the start of the Vulkan instance, and keeps it ([how](../Guides/Upscalers_DLSS_FSR.md)); it also held no
      NGX lock while it asked, so it could run into the availability check, which NGX does not allow. What stays is
      `vkCreateDevice` (75 to 100 ms a window, the driver's). Same source on Linux; cards that are not NVIDIA's are
      never asked. Test `tests/test_native_core_process_gpu.py`. Owed: the figures of the next build.
- [~] **A process that ended with the core's objects open hung or crashed (22 Dec, Theme Studio).** `os._exit(0)` with a
      hidden host open never ended; with a hosted window open it crashed (0xC0000005). Both are the module's static
      destructors: Windows ends every other thread first and then runs them inside the module's `DllMain` detach, where
      the host's close waited for its render thread and the window's device was destroyed in a driver without its
      threads. With the module's static destructors skipped, the same two processes end in 76 and 71 ms with code 0. The
      core's module state is now never destroyed (`native/core/README.md`), on Linux too, where `exit()` would run the
      destructors while those threads still work. No wait was added. Stack:
      `settings/theme_studio/20261222_exit_hang/stack_of_the_last_thread.txt`. Tests:
      `tests/test_native_core_process_gpu.py`, the source guard in `tests/test_native_core_host.py`. Owed: the same
      tests on the next build.
- [~] **What the Theme Studio's coverage found and fixed in the product (22 Dec).** Every entry was a role a theme sets
      and the surface did not show, or something unreadable in some themes:
  - A theme that differs only in a card's lines or small text (`clock.separator`, `weather.separator`, `reddit.age`,
    `reddit.separator`, Gmail's sender, read and time colours) never reached a live card: those colours are in neither
    its config nor its style, and the card was told only of those. Now `ReadsThemeColours`
    (`rendering/quick/widgets/theme_projection.py`); test in `tests/test_settings_live_theme_l4.py`.
  - The Volume display could stay hidden when it was asked to show in the instant its fade-out began: the host compared
    with where the fade was, not with where it was going (`rendering/quick/widgets/host.py`). Its speaker also kept the
    old colour after a theme change. Test in `tests/test_qtquick_system_audio_osd.py`.
  - What a click target brightens to under the pointer was white on every card, invisible on a light one. Now one
    `hoverColor` on `OverlayWidget.qml` (black on a light theme). The action menus of Gmail and Friend Pulse light a row
    with their own text's colour, and Friend Pulse's stands on the Steam cards' opaque tooltip surface instead of the
    header's fill, through which the names under it showed.
  - A bucket opened or closed by code (its peer was opened, or a page came back as it was left) kept the shadow of the
    state it had left until something restyled it: its signals are blocked then, and the shadow follows them. Now
    `follow_checked_state` (`ui/widgets/control_shadow.py`); test in
    `tests/test_settings_bucket_single_open_contract.py`.
  - The three shared colour swatches of Widgets, General (surface, border, header fill) were read from the profile when
    their page was built and from the active theme afterwards, so the two could differ. They now read the active theme.
  - In Settings: the chosen row of an open list was drawn as any other; an open bucket's title ignored its own colour; a
    popup's shadow was cut off at its window's edge; the warning icon of a popup was a coloured emoji.
- [ ] **Roles a theme can hold and nothing draws (22 Dec, Theme Studio).** The list is `WITHOUT_EFFECT` in
      `ui/studio/appearance/parts.py`. In Settings: the size grip, disabled helper text, group title text, the slider's
      recommended mark, the ghost action's own colours, the check box's four edge colours twice, the popup's own
      container, button and input colours, two popup icons, the context submenu and the colour dialog's own palette. In
      the widgets: `gmail.action.hover`, `media.mute.border`, `media.mute.inner_border`, `media.transport.separator`,
      `steam.panel.alt_surface`, `steam.artwork.surface`, `steam.artwork.stripe`, `system_audio_osd.icon`,
      `context.menu.disabled_text`. Each control takes another role today (the mute button the transport bar's border,
      the Volume display's speaker the accent). They stay in the format because shipped themes author them. Owner: the
      format's next version drops them, with the themes rewritten by the converter.
- [ ] **The colour dialog has no outline and a see-through title bar (22 Dec, Theme Studio).** Every other popup of
      Settings stands in `StyledPopup`'s bordered body; `_ColorPickerDialog` (`ui/styled_popup.py`) puts a title frame
      and an opaque content frame together itself, so on a bright picture its edge is lost and its title crosses what is
      behind it. Fix: give it the same body and `popup.border`.
- [ ] **Two icons vanish on light themes (22 Dec, Theme Studio).** Archive in Gmail's action menu is a white picture and
      the gear of Settings in the display's context menu a pale emoji: both ignore the menu's text colour. Fix: draw
      them in the menu's text colour like the other rows' signs (`GmailPresentationModel.actionIconSource`,
      `rendering/quick/context_menu.py`).
