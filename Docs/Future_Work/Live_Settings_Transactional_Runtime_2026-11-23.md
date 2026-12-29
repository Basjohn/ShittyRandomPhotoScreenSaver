# Live settings without global display teardown | cross-profile design

## Summary

The design for changing settings while the displays keep running, for the screensaver, the Dashboard and later the music
player. It is built for the first two; how it behaves today is in [Contracts](../Contracts.md), "Physical presentation",
and in `Spec.md`, Lifecycle, and where this page differs from them, they win. This page keeps the rules any further
rung must hold, the deferred player's among them, and the acceptance gates.

## Index

- [Scope and status](#scope-and-status)
- [1. Outcome, priority and non-negotiables](#1-outcome-priority-and-non-negotiables)
- [3. Session, change classes and revert](#3-session-change-classes-and-revert)
- [4. Dormancy, Studio, Visualizer, Media and source rules](#4-dormancy-studio-visualizer-media-and-source-rules)
- [4A. The frozen heap and garbage collection](#4a-the-frozen-heap-and-garbage-collection)
- [5. Secure desktop / Winlogon / screensaver admission](#5-secure-desktop--winlogon--screensaver-admission)
- [6A. Automated acceptance gates](#6a-automated-acceptance-gates)
- [7. Negative controls and failure criteria](#7-negative-controls-and-failure-criteria)
- [8. Scope exclusions](#8-scope-exclusions)

## Scope and status

**Built** for the screensaver and Dashboard (route: `engine/settings_session.py`, `use_session_route`). Settings opens
over the live, paused displays; edits of retained appearance apply live; every kept exit is the gentle partial rebuild
(operator, 6 December) and only the displays shown, an unnamed key or a failed renewal take the full rebuild. The full
behaviour is in Contracts. Stopped and restarted instead: a display not yet initialized; CONFIG, which has no display
generation. The player, audio-source and library work is not admitted by any of this. Where the player differs from
this page, the later design holds: its own settings are [a store of their own in the music's
process](ShittyMusicPlayer/Settings.md#140-one-settings-window-the-same-pages-one-owner-of-the-values-lead-23-dec-2026).

**Open acceptance:** `Docs/Tasks/Validation.md` (live Settings natively) and `Docs/Tasks/Watchlist.md` (L5-j, the
GitHub-built frozen build). The history of the stages is in
[Historical Work](../Historical_Work/Live_Settings_L2_Readiness.md). The browser hand-off and the retirement/rebuild
barrier rule: `Spec.md`, Lifecycle.

## 1. Outcome, priority and non-negotiables

Opening, browsing, editing and closing the existing QWidget Settings dialog never destroys a healthy running display
generation. A change touches **only its necessary owners**; unrelated displays, providers, scene graphs, GPU resources,
UI and, for the player, playback stay alive. The same architecture serves Standard, Dashboard, Diagnostic and the
player, with profile-specific admission, focus, input, security and dormancy policy: no second settings engine or saver
runtime, and no rewrite of the dialog in QML to get the lifecycle.

**Disruption order, binding:**

1. **No presentation interruption:** browse or close unchanged, or apply reversibly in the existing owner.
2. **Capability-local transaction:** quiesce, retire or replace only the affected owner.
3. **Coordinated fade out, stage, fade in,** only for a real discontinuity, over the narrowest region, on the existing
   animation clock and reveal guards; playback and unaffected displays go on.
4. **Full generation teardown**, only when a proved hardware, device, topology or ownership incompatibility, a failed
   local recovery or an explicit structural change prevents safe retention, through the engine-owned destruction
   barrier. Never a shortcut for a missing per-feature cleanup or the default result of visiting Settings. A failed
   barrier stays fatal.

Every key is classified by its **real owner**, never by its Settings page. Uncertainty means defer, reject or restart,
never an opportunistic live write. Ownership and resource use must never regress: one GUI event-loop authority, one
settings store, one application-service registry, one logical Visualizer and capture owner, one generation admission
controller. No hidden singleton, second compositor, duplicate QML engine per open, scene clone, extra audio lane,
poller, retry timer or resident temporary runtime. Dormancy is its own acceptance requirement.

## 3. Session, change classes and revert

- **One session per application**, engine-owned (`engine/settings_session.py`), not owned by the display generation and
  never caching a Qt GPU pointer or service instance across a retirement. A repeated request focuses it. Stale queued
  actions neither commit nor reopen after close. Closed, it leaves no thread, timer, subscriber or render resource.
- **The dialog is asynchronous** (`open()` / `show()`), never a new nested `exec()` loop; modality is chosen per
  profile.
- **A key's action** is its owner's decision and its measured capability: live and reversible, local rebuild, fade,
  generation rebuild, restart required (a process-global Qt or backend change), or external side effect (cache deletion,
  accounts, library edits, credentials: confirmed or applied at once, never promising rollback). Unknown keys are never
  live. The table of today's keys is `engine/settings_live_apply.py`.
- **A change is staged whole:** validate the dependency closure, take a revision and generation guard, release only the
  affected leases, publish the new projection atomically. Concurrent edits coalesce to the latest intent; no clone of
  the scene for preview.
- **Cancel / Revert uses a revert journal and nothing else:** for each key this session changed, its value when the
  session began. It is **not a settings model**: nothing reads settings from it and it holds no defaults or derived
  state. Every preview and apply writes through `SettingsManager`'s normal path; the journal is discarded at close.
  Revert restores only those keys. `SettingsUndo` stays 30 in-dialog gestures, not a restore point. Close and save are
  idempotent, atomic where the store supports it, and hidden tabs never mutate state.

## 4. Dormancy, Studio, Visualizer, Media and source rules

- **A suspended feature is not retired.** Parked means no logical tick, GPU render, capture or DSP lease, preview
  simulator or periodic hidden work; mode, preset, camera and geometry stay, and resume rebases clocks and publishes
  nothing old. Park reasons compose (Settings, display power, covered fullscreen, visibility, user pause): clearing one
  never unparks another.
- **A disabled feature is retired:** no heavy construction or import before admission, effect GPU objects released on
  their context, provider, SMTC, COM and lazy jobs unsubscribed, timers cancelled by owner, no leftover child.
  Re-enabling acquires exactly one owner and restores the canonical settings.
- **Media and playback:** Dashboard Media survives Settings. The player's decoder, output device and queue are
  process-scoped, never inherit a presentation generation's lifetime, and change device only in their own transaction.
  The player keeps the Visualizer parked while Settings is open, with media and audio visible and playing.

**Both Studios conceal Settings** (one session, the same QWidget, `ui/studio/presence.py`):

1. Settings stays visible and working until the Studio presents its **first frame**, then is concealed. No two editors.
2. While the Studio is up, Settings is concealed, non-interactive and not focusable; page, pill, scroll, selection,
   Custom state and undo stay. No parked production Visualizer resumes and no second capture source appears.
3. Between consecutive Studios Settings stays concealed; the earlier Studio retires before the next takes input.
4. Close, Esc, Alt+F4, Save, Cancel, a failed first present, surface loss or an exception restore the **same** Settings
   window, or retire the whole session if the application is exiting: reveal it under the still-covering Studio without
   activating, expose and repaint (the layered-window `WM_PAINT` trap), then activate only after the Studio has gone. A
   failed Studio first frame leaves Settings visible with an error.
5. Conceal natively, never minimize. Concealing a valid window is not R-49's hide-only half-stop: live, parked and
   retired owners are accounted separately.

**Never rewrite authored files** (runtime defaults, presets, themes, layouts) because Settings is open, and no real
preset is a test input. A scoped change on one display never mutates another's renderer. The dialog stays QWidget: no
`QQuickWidget`, no new QML engine for Settings.

## 4A. The frozen heap and garbage collection

The frozen heap and the close's GC sequence: Contracts, "Physical presentation" (the close). The requirements any change
of it keeps (operator, 30 November: "how will live settings change frozen GC?"):

- **Retire by reference counting.** The dialog and every live-retired owner prove their release by refcount (R-53,
  R-154); a cycle in a retiring owner fails the gate, not the collector's job.
- **No freeze while a Settings session is open**, and always after a collection, never before.
- **No collection hitches a visible frame:** it runs behind closed gates or where it cannot be seen. No unconditional
  `gc.collect()` at frame time.
- **Pinned cycles are visible:** retire tests count the retired owner's types in the heap, frozen and unfrozen
  (`heap_census`), and the frozen count never ratchets up with retired owners.
- **The full-generation fallback** is thaw, barrier, collect, freeze at the reveal.

## 5. Secure desktop / Winlogon / screensaver admission

**Settings opens over its live, paused displays on every desktop, and account setup is unrestricted** (operator, 16
December). Only the browser rule stays: none is started on the saver's desktop (R-02), and an unknown desktop counts as
secure for links (`core/windows/desktop_context.py`, `Docs/Contracts.md`; it decides where a browser may start, never
whether Settings opens). No credential, OAuth, shell open or helper child on Winlogon.

- Keep canonical saver input and exit rules; never hijack, delay or disturb login, lock or credential presentation. No
  extra top-level window, shield, mouse grab, modal event pump or foreground or taskbar promotion, and do not infer
  safety from `SESSIONNAME`, a present Explorer or elapsed time.
- The old "security placeholder" (A-01) was a window teardown on the destination monitor, not a Winlogon popup: never
  conflate them. No shields or blackout windows on untouched monitors.
- Proof: R-291's, on a private desktop; the real lock and unlock are a Watchlist entry.

## 6A. Automated acceptance gates

Acceptance belongs to self-driving tests and real window harnesses, not to the operator
(`tools/live_check_settings_session.py`, `analyse_settings_session`). Use synthetic test-owned settings and
preset-shaped files; a mock-only test is no evidence of native focus, exposure or GPU lifetime. A1 and A5 were written
for a close that kept every owner: today A1 means the compositor's identities are kept and families and Visualizer
replaced by fresh-start-equal owners, and A5 means no fade for live edits while open, the exit always fading.

| Gate | Automated acceptance assertion | Required negative control |
| --- | --- | --- |
| **A1: unchanged Settings** | repeated open/browse/close keeps the display, window and capture identities, settings revisions and image, with bounded CPU/GPU/heap and no extra subscriptions | a fake rebuild or publication fails it |
| **A2: conceal under a Studio** | both Studios: one Settings window and session, visible until the Studio's first frame, then concealed, non-focusable, non-interactive; no minimization, popup or second editor | left visible, hidden early or a second Studio fails |
| **A3: same-window restoration** | every close path and mode switch: no flash between Studios, one window, page/scroll/selection/Custom/undo continuity, repaint under, activation only after the Studio is gone | double focus swap, blank-but-clickable Settings or a stale callback fails |
| **A4: exact setting impact** | every canonical key has its class and owner; each update is scoped, cancellation semantics proven | an unknown key applying live or an inactive owner keeping work fails |
| **A5: fade/fallback** | no fade for seamless changes; affected-region fade for a real discontinuity; the full barrier last | a blanket fade, early fade-in, permanent black or fabricated release fails |
| **A6: resources and dormancy** | repeated Settings, Edit and mixed cycles show no per-open growth in GPU, heap, QObjects, handles, timers, subscriptions, workers or capture, and settled frame times hold | a leak, ticking parked Visualizer or duplicate renderer fails |
| **A7: first authoritative frame** | every mode family: source and activation fencing, rebase, no stale bar or geometry | an old frame forced through the fence fails |
| **A8: profile/security** | Standard RUN/CONFIG, Dashboard, Diagnostic, multi-display/DPR; a restricted or unknown desktop gains no new unauthorized window or account action | a prohibited window, focus theft or browser launch fails |
| **A9: frozen heap and GC** (4A) | no collection of 10 ms or more at frame time, unfrozen count back to baseline after a close, frozen count not growing, no freeze with a session open | an injected cycle, a freeze while open or a frame-time collection fails |

Only an aesthetic choice that cannot be scored, or a protected-desktop interaction that cannot be safely automated, is
left to human judgement, and it blocks no unrelated profile. An unproven secure path is reported unchanged, never green.
Nobody claims A2 or A3 from reading QML or a mock.

## 7. Negative controls and failure criteria

- A stale display manager or generation during an async apply is rejected: committed state kept, nothing published.
- A disable while a frame, transition or source callback is in flight releases only its capability; late callbacks fail
  closed.
- A release error, lost device or owner reentrancy never pretends the resource was freed: full barrier or explicit
  abort, never a second renderer.
- Repeated close/open, Studio surface failure, focus loss or a hidden-then-shown layered window never crashes, leaves a
  nested-loop ghost, focus ping-pong, repaint deadlock or an invisible Settings.
- A backend or process-global Qt attribute change while running is deferred to a restart, with the reason.
- Parked for Settings and for display power, closing Settings leaves it parked; no stale audio packet is the first
  visible frame and dt does not jump.
- A queued Settings action on a desktop that turns restricted revalidates the permitted route.

## 8. Scope exclusions

No Qt Quick Settings rewrite, no player library, no change to theme scope or skin authority, no background instance, no
now-playing interruption, no synthetic GPU test claimed as Winlogon proof. No relaxing of full-stop destruction or
device-loss guards where local retirement is unproven, no suppressed errors or zombie objects. **Running, parked and
retired** are always explicit and never conflated (R-49). The player's own live-setting classes (playback, output
device, library, SMTC) come with its own steps ([plan
02](ShittyMusicPlayer/02_ShittyMusicPlayer_Implementation_Plan.md#0a3-phase-ladder-with-entry-and-exit-gates)) on the
same controller, not a second one. Where an owner cannot update safely,
classify it and use defer, restart or destruction with a logged reason: a temporary limitation beats a leaked or
poisoned runtime. Windows-only desktop features stay explicitly inert on Linux; no environment-variable configuration.
