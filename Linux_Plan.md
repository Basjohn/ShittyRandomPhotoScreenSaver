# SRPSS | Linux Plan

## Summary

What is left for Linux: release and distribution integration (DEB, AppImage, a bounded Flatpak assessment), packaged
credential checks, the Linux test-suite defects and a watch list for a physical desktop that cannot be tested. The port
itself is done and holds up nothing on Windows, which stays the reference product.

## Index

- [Scope and status](#scope-and-status)
- [1. Status by area](#1-status-by-area)
- [2. Open work](#2-open-work)
  - [B. The native module](#b-the-native-module)
  - [D. Distribution: one frozen Linux payload, several
    wrappers](#d-distribution-one-frozen-linux-payload-several-wrappers)
  - [E. Checkpoint and handoff](#e-checkpoint-and-handoff)
  - [Phase 2: runtime correctness](#phase-2-runtime-correctness)
  - [Phase 3: test suite on Linux](#phase-3-test-suite-on-linux)
  - [Phase 4: Linux backends](#phase-4-linux-backends)
  - [Phase 6: keep up with the default branch](#phase-6-keep-up-with-the-default-branch)
- [3. Physical Linux desktop: watch list, no boxes](#3-physical-linux-desktop-watch-list-no-boxes)
- [4. Windows regression gates](#4-windows-regression-gates)
- [5. Verification (Linux)](#5-verification-linux)
- [6. Merge / checkpoint / rebase](#6-merge--checkpoint--rebase)
- [Bounded packaging follow-ups](#bounded-packaging-follow-ups)

## Scope and status

`Current_Plan.md` owns global priority; Linux is not a prerequisite for any Windows work. This file is the Linux work
list. `[ ]` open, `[~]` candidate awaiting validation. Rules:
[Linux Compatibility](Docs/Guardrails/Linux_Compatibility.md); commands and testing:
[Linux Guide](Docs/Guides/Linux_Guide.md).

The operator's words:

- 1 Dec: Debian WSL2 is on the Windows machine for agent-led Linux testing; there is no real Linux desktop. Use WSL for
  what it can prove, and make no physical hardware, manual operator test or unlimited extra work a prerequisite. The
  admitted work is DEB and AppImage packaging for the Dashboard from its frozen payload, retaining the tarball, plus
  bounded Flatpak work where justified. No publication, new product, unrelated backlog or SMP work with it.
- 2 Dec: agents may install and uninstall a built application in Debian WSL for testing, with test-owned data,
  preserving unrelated installations and settings. Not more privileged provisioning, publication, or a change to the
  product-build and visible-run holds.
- 3 Dec: the Linux frozen product builds are authorized, with their packaged native probes and invisible Debian smoke.
- 20 Dec: the Linux Screensaver is never built (screensavers cannot work properly on Wayland); the Dashboard is the only
  Linux product.

## 1. Status by area

| Area | Linux status |
| --- | --- |
| Import graph | all app modules import (only a deliberately Windows-only utility refuses) |
| Settings (`/c`), Guided Setup, themes | renders; Glass/Acrylic use the opaque theme material underlay |
| Saver (`/s`): sources, transitions, widgets, visualizer | the native core draws; the packaged smoke draws the visualizer and a transition on hidden Vulkan (rows below) |
| Current native core | GitHub Linux module admitted; Debian import, transport, hidden Vulkan drawing and loss/retry pass; the Dashboard passes hidden installed Vulkan smoke |
| Monitor hotplug (RandR add/remove) | generations reveal (churn harness) |
| Media widget (now playing, transport, seek, artwork) | MPRIS controller (jeepney) |
| Visualizer audio | default-sink monitor via `parec` sidecar |
| System volume, mute, OSD, app volume slider | `pactl` probe, sink-input controller and live listener |
| Links, Gmail setup, Open App Data | `QDesktopServices`; Gmail desktop check passes |
| Held-left orbit | Qt mouse grab (no cursor confinement) |
| Credentials | Secret Service AES-GCM ([Steam source contracts](Docs/Reference/Steam_Source_Contracts.md), [persisted input](Docs/Architecture/Persisted_Input_Compatibility.md)), proven against gnome-keyring 48 in Debian 13; the packaged check is open (Phase 2) |
| `/p` preview, `.scr`, Reddit secure-desktop helper, Inno installer | Windows-only by nature |
| Product build | the Dashboard: tarball, DEB and AppImage ([Linux guide](Docs/Guides/Linux_Guide.md)) |
| Background texture adoption (PR-04), Qt image-pool retention (R-97) | bound on Linux (Itanium exports) |
| Distribution | tarball retained; DEBs pass Debian install, coexist and remove; AppImages assemble and pass hidden extracted-launch checks; FUSE, release integration and Flatpak remain; nothing published |

## 2. Open work

The port and its first builds are done. Source findings and environment limits: [the
investigation](Docs/Historical_Work/Linux_Native_Core_Investigation.md). The native core was ported and both former
products built, installed and exercised in Debian WSL2 through the packaged native route on software Vulkan (4 Dec); its
receipts stand in the investigation and under `.artifacts/evidence/build/linux_products/20261203_final/`. Do not repeat
them without a changed boundary. Vulkan stays the default and explicitly selected OpenGL 4.6 Core remains supported; a
missing GPU or feature refuses loudly, never an implicit API switch or a photo-only route passing as native success.

### B. The native module

- [~] Prove the Vulkan library, device and presentation candidate through the existing owner: Linux loader discovery,
  the admitted exact-Qt WindowRecord surface and recovery design in the investigation, Qt/QRhi platform surface and
  queue capabilities (X11/XWayland and Wayland), resource lifetime and device-loss teardown. Preserve the Win32 path,
  API selection and capability checks. Separate a WSLg or driver limit from a product defect.

### D. Distribution: one frozen Linux payload, several wrappers

- [ ] **Freeze validated runtime and tool versions after both platforms clear** (operator, 3 Dec): inventory Python,
  Qt/PySide/Shiboken and the wheel and build-tool version authorities and workflow selectors; pin the validated versions
  consistently, with explicit platform-specific Python patch versions where needed. One requirements authority and a
  matching native SDK. A later bump only for a documented bug that needs an external correction, with proof on the
  affected platform. An unverified combination is not frozen, and a source check is not product acceptance.
- [ ] **Build payload and dependency audit** (operator, 2 Dec): trace current import and dynamic-load consumers before
  changing requirements or freeze declarations; remove unused build payloads (is PyOpenGL still needed?) and include
  every required runtime dependency, sharing the inventory with the ELF audit below. No speculative removal, no bundled
  host graphics driver or libc; test deliberate missing-dependency controls. PyOpenGL (operator, 2 Dec): move the
  remaining GL driver, version and entry-point queries from the Python bootstrap into the native/Qt backend owners, keep
  Python's before-window Qt configuration, backend selection and failure routing, keep native OpenGL, remove the
  unconditional Vulkan-start GL policy and import work, audit legacy GL helpers, then prove the product with PyOpenGL
  absent before excluding it from shipped bundles. Diagnostic and reference tools keep their needs in the tooling
  contract.
- [ ] Wire the remaining AppImage and release automation to the entries `tools/linux_package_stage.py` selects (its
  audit-only receipts are kept separately). Compile the Dashboard once, then fan out the validated payload to the
  tarball, DEB and AppImage: one renderer, one settings and data-path authority, one version identity. The package is
  `srpss-dashboard` (an old Screensaver install keeps its own identity and settings beside it, Linux Guide §3). No SMP
  work. Linux jobs and output stay separate from Windows and optional in Build Runner; Windows defaults, commands and
  retrieval unchanged.
- [ ] Audit the actual dependencies of the executable, native module, Qt plugins and sidecars (ELF imports, plugin
  loads, audio and D-Bus, GL/Vulkan loader and ICD, fonts, glibc floor). Bundled libraries against host driver and OS
  dependencies, required against feature-optional tools; versioned host declarations, not the development apt list;
  redistribution notices kept; no conflicting libc, host graphics driver or second Qt. Missing-library negative controls
  on a clean minimal baseline. `tools/linux_payload_inventory.py` on each finished payload (an audit input, not
  dependency-closure acceptance); `tools/linux_deb_dependencies.py --stage <verified-deb-stage> --output
  <new-receipt.json>` on the target Debian baseline (needs `dpkg-shlibdeps` and binutils; the original incomplete
  payload stays as a negative control).
- [ ] **Finish DEB release integration.** The Linux job builds the DEB from the compiled payload and installs it on a
  clean Debian 13 (`linux-build.yml` job `deb-install`); local installs passed `/s`, `/c`, reinstall, both orders of
  install and removal, tar coexistence and authored-data preservation. Left: a version-changing upgrade in that job.
  Debian 13 dependency names do not establish Ubuntu support. Use `tools/linux_deb_package.py` (the guide has its CLI);
  never rerun the tar installer as root or replace authored data; no lock-screen or autostart feature.
- [ ] **Finish AppImage release integration** (`linux_appimage_package.py`, `linux_appimage_extract.py`, the guide's
  commands and toolchain pins; images pass extraction, inventory, hidden Vulkan AppRun `/s` and `/c`, relocated paths
  and test-owned shared data; the Linux job assembles, unpacks and smokes). Left: replacement by a later-version image
  in the clean-baseline release check. No installer or initializer, no automatic desktop writes. A normal FUSE mount is
  a watch-list item (Debian WSL has no fusermount); extraction is separate evidence, not a FUSE pass.
- [ ] **Flatpak third, bounded:** assess a local package for the Dashboard (Flathub discovery and updates are its
  strongest benefit) from the same validated payload: runtime ABI, glibc and Qt compatibility, graphics extensions and
  sidecars. A runtime-specific rebuild is not the default; if needed, report its cause, cost and shared build route for
  the operator. Narrow permissions and portals (wallpaper sources, D-Bus/MPRIS, Pulse/PipeWire, network, profile data,
  graphics); check input, idle, display power and screensaver launch under the real sandbox; no unrestricted filesystem,
  bus or host-spawn permissions, no silently dropped function. A local prototype if feasible, else the blockers, a
  feature matrix and what remains. Flathub submission, publishing, repository registration or broad permissions are the
  operator's decision. It does not postpone other work.
- [ ] Add Linux-only packaging stages, artifact names, verified commit/profile/platform manifests and hashes, atomic
  retrieval and staging, and per-format smoke in the existing release and remote-build owners, tarball kept working.
  Reuse the native identity and drawn-route smoke for installed DEB and AppImage (and a Flatpak prototype); a clean
  minimal Debian/Ubuntu baseline and, if feasible, a non-DEB distribution. Never touch the operator's Linux install or
  Windows releases in package smoke; privileged install tests use a disposable CI or approved isolated instance. Update
  the guide and remote-build pages with implemented commands and limits. No unrequested frozen run, installer dispatch
  or release.

### E. Checkpoint and handoff

- [ ] Lead: audit each slice against the guardrail, sections 4 and 5 and the affected tests; prove the Windows `.venv`,
  Runner, Foundry, script and both build paths stay usable without Linux installed or running. A shared dependency or
  ABI change that must land together stays unmerged until validated. Record each commit, receipts, accepted artifact and
  next step in the journal.
- [ ] Lead: close all owned Linux processes, keep the cited evidence and end Debian only when idle and safe. Keep
  source, compile/import, headless software, WSLg and installed/frozen gates apart, and record what was skipped and why.
  No publication or unauthorized run holds up the plan, and no native Linux PC is ever asked for ([the
  rule](Docs/Guardrails.md#hardware-we-never-have)).

### Phase 2: runtime correctness

- [ ] Packaged credential dependencies: the native gate (`tests/test_linux_secret_service_real.py`, Linux only, its own
  bus and gnome-keyring) runs from source with the pinned venv. No frozen Linux product has loaded secretstorage,
  jeepney and cryptography or held a key. Proof: a credential leg in the packaged probe (`tools/linux_product_proof.py`)
  that round-trips one test key against a private gnome-keyring, at the next Linux build.
- [ ] Pause When Idle and Auto-Resume have no idle time of the PC on Linux: `core/user_activity.py` gives no answer
  there and only the saver's own window counts. A probe of its own (Mutter's IdleMonitor, or the compositor's idle
  notice) gives the same behaviour as on Windows.
- [ ] Optional: KWin/picom blur-behind for Glass on desktops that offer it (refines the opaque underlay).
- [ ] Window Motion (Spec.md "Window Motion"): on WSL2 (WSLg, Wayland) at the next Linux boundary, on the operator's
  yes: the Studio's content-ready reveal and fades run in-scene; Settings fades where the compositor honours window
  opacity, else shows and closes at once; no slide and no slide controls. Each branch is unit-tested on Windows
  (`test_settings_window_motion.py`, `test_window_motion_settings.py`).

### Phase 3: test suite on Linux

- [ ] Remaining failures of the whole suite on Vulkan in Debian (20 Dec; everything else from 7 Dec is fixed):
  - batch-only reds that pass alone and with their own file (`test_native_record_identity` Shockwave Grid, the Studio
    composition and glyph round trips): cross-file state in a shared process, Hygiene's state-leak box;
  - container environment, unverified since: proxy variables and no IPv6 (`test_network_*`, `test_feed_dns_stall`),
    PID 1 not reaping zombies (`test_worker_parent_death`).
  At an admitted milestone run only the files that failed (`tools/linux_pytest.py --chunked ... <files>`); `--isolated`
  is opt-in diagnosis.

Last health check (`ab4c720de`, 20 Dec; Linux Guide §10): the Linux-only tests 123 pass, the saver ran 25 s on
Xvfb and Settings 15 s with no log finding.

### Phase 4: Linux backends

MPRIS, parec capture and pactl volume are built. The Visualizer worker is the default on Linux; `--viz-in-process` picks
the in-process route. POSIX FIFO, shared-memory and worker-recovery evidence is in the investigation; runtime and frozen
checks are §2's. WSLg evidence does not establish physical desktop or PipeWire behaviour.

### Phase 6: keep up with the default branch

- [ ] Keep shared source and the Linux selection and owners coherent as main moves: affected import and branch checks
  and focused Linux tests when touched, no repeated full headless run per unrelated Windows merge. Port new Windows-only
  couplings under the guardrail.

## 3. Physical Linux desktop: watch list, no boxes

No machine here has a physical Linux desktop and none will (operator, 8 Dec: "we will never ever have the hardware to
test that"), so nothing below is a box or a gate. Each line says where to start when a user reports it.

- GPU performance, vsync and pacing; X11 against Wayland (XWayland). Users run natively, where the driver presents
  without a copy; WSL's frame rate is WSL's presentation, not SRPSS (Linux_Guide §10, GPU route). Start from
  `[VULKAN_DEVICE]` in `screensaver_qml.log` and the scene_fps of `screensaver_perf.log`.
- Multi-monitor and mixed DPI; real players (Spotify, Firefox) over MPRIS; PipeWire desktops.
- Settings' look on a real desktop (the underlay against taste); fonts on common distros.
- Settings over the topmost saver (R-279). Linux has only the fallback: Settings and the Studio take the display
  window's stays-on-top hint (`ui/settings_owner.own_window`). Start there if Settings stays behind the displays,
  or a browser it opens (Gmail's Authorize) does. On Windows, `core/windows/window_band.py` moves the displays out
  of the topmost band; it does nothing elsewhere.
- Display power (`core/display_power.py`). On GNOME a real blank (`PowerSaveMode` != 0) parks the Visualizer and
  stops rotation, and unblank resumes them. On other desktops, or without a session bus, the inert backend logs
  `[PLATFORM]` once and everything keeps running. Only the selection is tested (`tests/test_linux_display_power.py`).

## 4. Windows regression gates

Shared files touched for Linux and the focused Windows tests that cover them. Select affected files from this
historical inventory (and any current owners/tests discovered by the change); run on Windows using the accepted
repo `.venv` before merging. No automatic whole-inventory rerun at every slice. A new regression blocks the merge;
pre-existing reds are reproduced on the same baseline and never hidden. Native C++/ABI/SDK changes also require
the authorized Windows native build and affected native/loader/route/retirement proof. Preserve build scripts,
Foundry, Runner, remote job names and accepted Windows artifacts. Native source and a required validated
Windows artifact form one coherent checkpoint.

```text
tests/test_platform_selection.py tests/test_platform_paths.py tests/test_storage_paths.py
tests/test_storage_root_isolation.py tests/test_logging_config.py tests/test_notification_sound_paths.py
tests/test_settings_theme_system.py tests/test_steam_credentials.py tests/test_widget_theme_link_and_asset_contract.py
tests/test_visualizer_presets.py tests/test_qrc_regeneration.py tests/test_python314_migration_contract.py
tests/test_build_layout.py tests/test_build_runner.py tests/test_clock_timezone_resolution.py
tests/test_secure_url_launcher.py tests/test_main_reddit_helper_preload.py tests/test_reddit_helper_runtime.py
tests/test_desktop_context.py tests/test_onboarding_flow.py tests/test_settings_polish_round.py
tests/test_visualizer_plain_orbit.py tests/test_gmail_oauth.py tests/test_audio_event_session.py
tests/test_media_volume_runtime.py tests/test_native_thread_pools.py
tests/test_s_hotkey_workflow.py tests/test_visualizer_live_check.py tests/test_core_audio_callback_probe.py
tests/test_scene3d_spheres.py tests/test_scene3d_spheres_mirrors.py tests/test_extruded_bubble_renderer.py
tests/test_extruded_bubble_world_gpu.py tests/test_qt611_shader_admission.py tests/test_combo_popup_single_outline.py
tests/test_theme_typography.py tests/test_account_setup_controllers.py
tests/test_reddit_helper_task_harness.py tests/test_waveform_studio_lifecycle.py
```

`tests/test_linux_*.py` never run on Windows (selection, directory collection and explicit runs all skip them).

Also on Windows where affected: `tools/regen_qrc.py` reports current; `/c` and `/s` in existing invisible
harnesses; Settings Glass/Acrylic, media widget, app volume slider, mute/OSD and visualizer audio unchanged.
Do not require an unauthorized visible or frozen product launch to progress. Existing test fixture/preset,
live/load and build holds apply; deferred physical proof is labelled, not silently accepted.

## 5. Verification (Linux)

- Import sweep: import every module under `core engine rendering sources ui widgets utils weather helpers`
  in the isolated Debian source tree; distinguish platform-only utilities and actual import failures.
- Focused tests through `tools/linux_pytest.py`; `tools/linux_run_headless.py --shots …` and
  `tools/linux_xvfb_hotplug_churn.py --cycles 1` where affected; inspect actual native identity/drawn evidence.
  Private Xvfb and Mesa software GL prove correctness and pixels only. Probe available Vulkan separately.
- Real services when touched: MPRIS against a session-bus player, capture/volume against a test-owned PulseAudio
  null sink. No operator audio or personal profiles as fixtures.
- Product: `tools/linux_smoke_dist.py <product dir>` with its hidden native smoke; per-format install/
  upgrade/co-install/removal and launch checks after §2 D. Use authorized frozen artifacts only; CI clean
  baseline and Debian WSL execution are distinct receipts. WSLg is not physical Linux acceptance.
- Record commit, environment, route/backend identity, test selection, controls and evidence with each slice.
  The balanced two-worker suite is lead-only at an admitted milestone; isolated mode is diagnostic only.

## 6. Merge / checkpoint / rebase

- Linux work uses normal lead-assigned worktrees, narrow commits and the handover journal
  (`Docs/Guardrails/Agent_Worktree_Rules.md`, `Docs/Guides/Orchestrator_Handbook.md`); test staging is disposable. The
  old Linux branch is archived as `archive/linux-branch-2026-11-05`: read-only history.
- A new direct `%APPDATA%`/`%PROGRAMDATA%` read, `ctypes.windll` at import, `explorer`/`os.startfile`, or a Windows-only
  dependency without a marker is ported at its owner (guardrail §2-§5).
- Before a merge: the affected section 4 contracts and feasible section 5 controls are checked; a Linux failure stays
  isolated and main never depends on the next slice. Journal the Windows artifact and ABI pairing, the Linux stage and
  outstanding processes before long commands.

## Bounded packaging follow-ups

- [ ] Investigate the nonfatal GitHub Screensaver cache-save failure on run `47136801008` at the next Runner maintenance
  slice; the build and smoke succeeded. Do not rebuild for the annotation alone.
- [ ] Sign the Linux release files (GPG signing is not configured; the images and DEBs proved so far are unsigned).
