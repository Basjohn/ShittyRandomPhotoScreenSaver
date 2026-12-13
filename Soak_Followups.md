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

- [ ] **PAUSED moves (burn-in).** The PAUSED label and border sit outside the pixel-shift layer
  (`rendering/quick/qml/DisplayScene.qml`), so they stayed in one place for the soak's 8 h 50 min pause. Pixel Shift
  is off by default and moves 4 px at most, so tying PAUSED to it would protect nobody by default. Instead (the
  operator's first idea, 13 Dec): about every 10 minutes while a pause holds, PAUSED fades out, moves to the next
  position (centre, then the four quadrant centres in turn) and fades in. The dim stays. One single-shot deadline,
  armed only while PAUSED shows, and not while Float (below) is on. Tests: the position cycle and the deadline's arm
  and disarm; a contact sheet of the positions.
- [~] **Float (operator, 13 Dec; built 14 Dec, awaiting the operator).** Decision 15 in
  `Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`: a Float check with Float Speed and Motion Trail spinboxes
  (1-10), PAUSED easing edge to edge on both axes, one native `FrameAnimation` gated to moves of one 1080p pixel. Tests:
  the motion and trail functions (start at the centre, reach each edge, a speed change keeps the position), the gate (no
  move without a pixel change, at most the rate cap), the tick stopped with Float off, hidden or displays off; copies
  that fade in and out and a glide home when Float is switched off; the rows, defaults and live group
  (`tests/test_paused_float.py`). Measured on the 4K TV (decision 15): Float off unchanged (0.4 % CPU, 18 frames a
  minute); on, 4-5 % CPU at speed 1 and 9-11 % at speed 10, one frame per 1080p-pixel move. Contact sheet of the trail
  over the three PERSONALSET wallpapers in the default, a light and a low-contrast look:
  `.artifacts/evidence/pause_float/contact_sheet/`.
- [ ] **Clicking PAUSED resumes.** The bordered PAUSED box takes a click while a user or AUTO-PAUSE reason holds and
  calls the one manual resume (`PauseOwner.manual_resume`, the same as Space). It does nothing during the Settings
  pause, the click is consumed, and the cursor is a pointing hand while it can resume. No per-frame work. Test:
  through the hidden harness, a click resumes a user and an auto pause and leaves the Settings pause.

## 3. Idle pause

- [ ] **Idle counts activity anywhere on the PC.** At the existing idle deadline, ask the platform for the user's
  last activity: on Windows the last keyboard or mouse input (`GetLastInputInfo`, 0.8 us) and whether any app holds
  the display on (`CallNtPowerInformation(SystemExecutionState)` display flag, 7.5 us; games and video players hold
  it, which covers controller play). If either is newer, re-arm from it. Other platforms keep the saver-window
  movement stamp until they get their own probe. SRPSS must never hold a display request itself (the
  `tools/visualizer_live_check.py` tool does, so runs under it never idle-pause). Tests: unit tests with an injected
  probe; nothing runs between deadlines.
- [ ] **Idle pause holds until a manual resume (operator, 13 Dec).** Movement no longer clears it (revises decision
  12 in `Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`). Space, a click on PAUSED, and later the context menu
  resume it; the idle clock restarts at the resume. A "Resume On Movement" option is not built unless the operator
  asks. Test: movement leaves the idle pause; a manual resume clears it and re-arms.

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

- [ ] **Only displays SRPSS is shown on count.** An unselected display's loss (the MSI at 05:12, which paused the TV
  for 8 h 50 min) never pauses. Test: reconcile with an unselected display removed.
- [ ] **The same display returning resumes (operator, 13 Dec).** `auto_display` clears when the display it fired for
  comes back (matched by identity), with the resume glow; a different display does not clear it; other reasons stay.
  Revises decision 12. Test: remove then add the same identity, and a different one.
- [ ] **A short drop and return is a power-on, not a loss.** A selected display's removal arms one single-shot grace
  of about 15 s; the same display back within it gives no pause. Test: remove and add within and past the grace.
- [ ] **No rebuild for a power-on or for an unselected display's change (preflight first).** The handshake and the
  MSI's add or remove each rebuilt the TV's whole generation. Retarget the live window instead
  (`Docs/Guardrails/Presentation_Change_Preflight.md`); a written preflight comes before any code. Test: the
  generation number survives both cases in the hidden harness.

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
