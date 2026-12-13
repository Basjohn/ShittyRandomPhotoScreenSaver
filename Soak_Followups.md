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

## 1. Image decode

Measured 13 Dec, each run in a fresh process, final derivative 3840x2160 fill:

| File | Full decode (1 GB limit) | Reduced decode (1/2) |
|---|---|---|
| 769085.jpg 9919x6985 | 383-447 ms, 309 MB peak | 242-248 ms, 173 MB |
| 789452.jpg 15000x10800 | 1110-1159 ms, 664 MB | 634-636 ms, 200 MB |
| 839766.png 8186x5788 | 390-420 ms, 406 MB | 472 ms, 410 MB (no gain: Qt decodes a PNG whole) |

Cause of the soak's failures: `main.py:1221` raises Qt's decode limit to 1 GB in the main process only; the image
worker (`core/process/workers/image_worker.py`) keeps Qt's 256 MB default, and 769085.jpg needs 264 MB.

- [ ] **One decode-limit owner, 512 MB (operator, 13 Dec: refuse an image whose decode would take more than
  512 MB).** One shared function sets Qt's limit and the Pillow ceiling; `main.py` and every image worker call it.
  History (checked 13 Dec, operator recalled a move to 256 MB for performance): no commit ever set 256 MB. The worker
  never set a limit, so it always had Qt's 256 MB default; the main process has had 1 GB since `b1a0bbc91` (Nov 2025).
  The limit is a ceiling checked per decode, not a reservation: no image that decodes today costs more. Derivatives
  reach the main process display-sized, so its memory does not change. Proof: the worker's working set before, at
  peak and after the largest accepted decode returns to its baseline; the main process's steady state is unchanged.
  Test: a unit test that each process entry calls it; a synthetic over-cap file is refused in both paths.
- [ ] **Reduced JPEG decode.** Pick the largest libjpeg factor (1/2, 1/4, 1/8) whose output still covers every
  requested derivative for its mode (fill covers, fit and shrink contain), and decode at that size: Qt path through
  `QImageReader.setScaledSize`, Pillow path through `Image.draft` (as `core/feeds/artwork.py` already does). Factor
  1 decodes exactly as today. The cap applies to the reduced decode, so both soak files load. Tests: factor choice
  for each mode and for several derivatives; pixel comparison of the final derivative, full versus reduced, on the
  six JPEGs of the library that reach factor 2 (PSNR floor recorded in the test); before and after time and peak
  memory on the two failing files.
- [ ] **EXIF orientation (side defect).** Neither wallpaper path applies it (`QImage(path)` ignores it; Pillow's
  `decode_image` too), so a rotated phone photo shows sideways. Apply it in both paths, with the factor chosen from
  the rotated size. None of the operator's 326 JPEGs carry a rotation, so nothing changes for this library. Test: a
  synthetic orientation-6 JPEG through both paths.
- [ ] **Remember undecodable files.** A refused or failed decode is logged once at WARNING and remembered for the
  session (path, size, modification time); prefetch and the queue skip it. In the soak the worker decoded 769085.jpg
  seven times in twelve minutes. Test: a failing path is requested once.

## 2. PAUSED

- [ ] **PAUSED moves (burn-in).** The PAUSED label and border sit outside the pixel-shift layer
  (`rendering/quick/qml/DisplayScene.qml`), so they stayed in one place for the soak's 8 h 50 min pause. Pixel Shift
  is off by default and moves 4 px at most, so tying PAUSED to it would protect nobody by default. Instead (the
  operator's first idea, 13 Dec): about every 10 minutes while a pause holds, PAUSED fades out, moves to the next
  position (centre, then the four quadrant centres in turn) and fades in. The dim stays. One single-shot deadline,
  armed only while PAUSED shows. Tests: the position cycle and the deadline's arm and disarm; a contact sheet of the
  positions.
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
