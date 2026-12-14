# Soak follow-ups (temporary plan)

A side plan for what the operator's 10.7-hour soak (13 Dec, `logs/evidence_chest/logs65ceb852ed.zip`, source
`65ceb852ed`) found. It runs apart from [Current_Plan.md](Current_Plan.md) (operator, 13 Dec: "I'd rather not derail
the whole project"). When every box is done, fold each durable rule into its owner doc and delete this file.

**Resume here:** the first box with `[ ]` or `[~]`. The lead works alone, slowly, one box per commit.

## Rules for every box

- No new recurring work: no polling, no loops, no raw timers. A single-shot deadline only where it is armed by an
  event and exists only while its state holds.
- RAM stays where it is (steady state about 720 MB private while paused, 1.58 GB active). Image quality does not drop.
- Before and after figures for anything on a shared path, relative and with conditions written down.
- Docs first: the owner doc changes before the code. Focused tests, then the relevant set
  (`python tests/run_chunked.py --chunks 8 --jobs 2 --log <paths>`); the full chunked suite only once these boxes are
  all done (operator, 13 Dec: it "should almost never be run"). Narrow commit and push per box.
- Cadence, vsync, pacer and reactivity are untouched.

## 2. PAUSED

- [~] **PAUSED moves (burn-in).** Landed 14 Dec as decision 16 of `Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`,
  opt-in (Accessibility, Pause, Indicator, "Move Every 10 Minutes", off by default). Awaiting the operator's acceptance;
  on it, this box leaves.
- [~] **Clicking PAUSED resumes.** Landed 14 Dec as decision 17 of `Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`,
  in interaction mode or with Ctrl held (elsewhere a click exits the saver, as before). Awaiting the operator's
  acceptance; on it, this box leaves.

## 3. Idle pause

- [~] **Idle counts activity anywhere on the PC.** Landed 14 Dec as decision 18 of
  `Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`. Awaiting the operator's acceptance; on it, this box leaves.
- [~] **Idle pause holds until a manual resume (operator, 13 Dec).** Landed 14 Dec as decision 12's revision (the
  same doc); the idle clock restarts at the resume. Awaiting the operator's acceptance; on it, this box leaves.

## 4. Display loss

SRPSS (`screenRemoved`) and the D1 runner (`tools/d1_run.py`, `len(displays) < 2`) both read Windows' display list.
The Kernel-PnP log (`Microsoft-Windows-Kernel-PnP/Device Management`, read 13 Dec for the eight nights from 6 Dec)
shows what that list sees on this machine:

- The MSI G321Q on DisplayPort leaves the list at power-off and returns at power-on (8-9 h each night). The runs that
  reported "Display 1 off" saw this: the count fell to one.
- The LG TV on HDMI stays listed in standby. `QueryDisplayConfig` `targetAvailable`, WMI `WmiMonitorBasicDisplayParams`
  `Active` and its HDMI audio endpoint are unchanged, the GPU kept presenting (steady 90 fps), and it rejects DDC/CI
  (Watchlist, 6 Nov). Its only HDMI event is a removal and return 3-6 s apart at power-on. The soak's three "display
  losses" were these (04:35:20 and 14:07:52 ended off-and-on cycles of 7 s and 22 s; 14:00:42 was the morning's
  power-on), so the pause landed as the operator came back.
- The TV's network presence does change. Windows' own DLNA device for it ("[LG] webOS TV UK6300PVB", class
  `DigitalMediaDevices`, Model "LG TV", the same as the monitor's EDID name) is removed at standby, 2-6 s before the
  MSI every night, and returns at power-on.

The idle pause covers a display that gives no signal.

- [~] **Only displays SRPSS is shown on count; the same display returning resumes (operator, 13 Dec); a short drop
  and return is a power-on, not a loss.** Landed 14 Dec as decision 19 of
  `Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`. Awaiting the operator's acceptance; on it, this box leaves.
- **No rebuild for a power-on or for an unselected display's change.** The handshake and the MSI's add or remove
  each rebuilt the TV's whole generation. The preflight is written (`Docs/Future_Work/Display_Retarget_Preflight.md`,
  14 Dec); its phases, in order, each `[~]` until its proof passes and the next soak's log shows the retarget:
  - [ ] **Phase 1: a reversible quiesce and the rebind.** A selected display's drop and return with identical facts
    inside decision 19's grace keeps the generation. Test: the preflight's section 6, phase 1, starting with a live
    window's hide and show in the hidden harness.
    - Resume here (14 Dec): the harness for the hide-and-show proof is
      `tests/test_qtquick_runtime_reality.py::test_successive_visualizer_revisions_reach_retained_sync_item`: a real
      `QuickDisplayRuntime` on the primary screen, `keep_off_screen` and `keep_on_own_screen` on `runtime.window`, then
      `show()`, `qtbot.waitUntil(runtime.window.isVisible)`, and `runtime.close_runtime()` at the end. A probe that
      showed the `frig` rig's own display window (`keep_off_screen`, `resize`, `show`, waiting on `isExposed`) hung past
      its timeout, so build the proof on the runtime-reality pattern, not on `frig`. Next: hide and show that runtime's
      window, then check that the scene root, items and generation survive and a frame renders again.
  - [ ] **Phase 2: an unselected change that leaves the live displays' facts alone keeps the generation.** AUTO-PAUSE's
    return check moves to the reconcile's `screens_settled` edge. Test: section 6, phase 2.
  - [ ] **Phase 3: the B2 audit, then identity-first routing.** An index shift (the MSI's power-off) keeps the
    generation. Test: section 6, phase 3.

- [ ] **A networked TV's standby is its loss (Decided, lead, 13 Dec).** A selected display whose monitor name matches
  exactly one present Windows network media renderer (`DigitalMediaDevices`, Model or friendly name equal to the
  EDID friendly name) is lost when that device is removed and returns with it; the two boxes above then apply. The
  edge comes from the existing display-power notifier window (`core/windows/display_power_notifier.py`, a top-level
  window, so it receives `WM_DEVICECHANGE`), one devnode lookup per matched display per change, no polling. No match
  (network discovery off, a TV without DLNA, two candidates) keeps today's behaviour. Linux: an explicit inert path
  (Current_Plan, Linux compatibility). No pairing: the webOS control API is not needed. Test: an injected devnode
  probe drives loss and return for a matched display, and an unmatched or ambiguous one is ignored.

## 5. Feeds

Feeds fetches one source at a time, 2.5 s apart, off the GUI thread. Each source's next refresh is 15 minutes after
its last, so all 14 stay in lockstep: a 45-second train every 15 minutes (03:45:40-03:46:28), and after a resume
everything is due at once (36 refreshes at 14:02-14:03; the 41 ms commit at 14:03:35 was one of them).

- [ ] **Each source keeps its own slot.** Slots spread across the interval (about 64 s apart for 14 sources at 15
  minutes); a late refresh lands on its next slot, so a catch-up train dissolves within one interval. Same single
  deadline, one request per feed per interval. Fix the comment at `widgets/feed_runtime.py:949`. Test: due times of
  14 sources after startup and after a resume.
- [ ] **One commit after a catch-up.** After a resume, cards commit once when the catch-up settles, as startup
  already does (`_maybe_complete_initial_admission`). Test: commit count after a resume.
- [ ] **R-267's leftover.** No delegate shells for rows past a card's capacity (0.2-0.4 ms each). Test: the R-267
  shell count.
- [ ] **One log line per refresh.** Source, new items and commit time in one line; the anonymous `[REFRESH_GATE]`
  lines go to DEBUG.

## 6. Logs, diagnostics and small fixes

- [ ] Handled conditions are not ERROR: `[QUICK_SCREEN_BINDING_LOST]` (`rendering/quick/window.py:949`) and the
  retired-runtime prefetch rejection go to WARNING or INFO.
- [ ] Pillow's logger to INFO (1,033 of 13,859 verbose lines were its PNG chunk messages).
- [ ] Usage log and frame trace keep the run's first file as well as the newest, so the active start of a long run
  survives rotation (the soak kept only the last 5.6 h of each).
- [ ] Extruded Bubble's first draw imports its modules on the GUI thread (59.6 ms stall at 03:40:34, the R-287
  pattern): import them in the idle warm-up.
- [ ] `Current_Plan.md` line 41's "5% remaining" stop rule contradicts the 75 % / 85 % usage rule: align it.
