# Live Settings without global display teardown | cross-profile implementation plan

## Summary

The target design for changing settings while the displays keep running, for the screensaver, the Dashboard and later
the music player. Its stages are built for the first two, and Settings' exit became a gentle partial rebuild instead of
the resume described here. It stays because the deferred player chapters build on it; where it differs from Contracts or
Spec, those win.

## Index

- [Scope and status](#scope-and-status)
- [1. Outcome, priority and non-negotiables](#1-outcome-priority-and-non-negotiables)
- [2. Existing code and proof the architect MUST read first](#2-existing-code-and-proof-the-architect-must-read-first)
- [3. Architecture: one explicit SettingsSession and owner-classified change
  plan](#3-architecture-one-explicit-settingssession-and-owner-classified-change-plan)
- [4. Dormancy, Visualizer, Media and source rules](#4-dormancy-visualizer-media-and-source-rules)
- [4A. The frozen heap and garbage collection (operator, 30 Nov: "how will live
  settings…](#4a-the-frozen-heap-and-garbage-collection-operator-30-nov-how-will-live-settings-change-frozen-gc)
- [5. Secure desktop / Winlogon / screensaver admission](#5-secure-desktop--winlogon--screensaver-admission)
- [6. Staged implementation, measurable gates and backout](#6-staged-implementation-measurable-gates-and-backout)
- [6A. AUTOMATED acceptance gates (do not create routine operator
  checks)](#6a-automated-acceptance-gates-do-not-create-routine-operator-checks)
- [7. Negative controls and failure criteria](#7-negative-controls-and-failure-criteria)
- [8. Scope exclusions and unmodified commitments](#8-scope-exclusions-and-unmodified-commitments)

## Scope and status

**Superseded for the close (operator, 6 Dec):** Settings exit is a gentle partial rebuild that reinitializes everything
but the compositor with a fade-in (no warm Visualizer resume); live edits while open stay teardown-free and the full
teardown is only the critical fallback. Where this document says a close keeps the generation's owners, read
`Spec.md`, Lifecycle; the closed boxes are in
[Live_Settings_L2_Readiness](Live_Settings_L2_Readiness.md) ("Live settings plan boxes closed through 7 Dec").

**Current implementation (source reviewed 7 Dec 2026; L1 to L7 built):** the Dashboard and the
ordinary saver with an initialized display generation, on any desktop (R-291), use the engine-owned
asynchronous session in `engine/settings_session.py` (`use_session_route`). Canonical SettingsManager remains the value
authority. While Settings is open every display shows PAUSED; edits apply live through the owner each key names, and
what the close must carry is held for it. Every kept exit is the gentle partial rebuild: the compositor (windows,
wallpaper, transitions, the image sources, rebuilt in place only when they changed, and the data services) stays,
every family instance and the Visualizer are retired and admitted fresh from the store, and one coordinated reveal
fades them in behind the held PAUSED dim. Every default leaf is classified (`engine/settings_live_apply.py`, held by
`tests/test_settings_live_every_leaf_l7a.py`): only which displays are shown, a key the classifier does not name or a
failed renewal take the full rebuild, each logged, through the destruction barrier. Keys read only at the start keep
the generation and the dialog says so (L7-c).

**Not admitted (the existing stop-and-restart route):** a display not yet initialized; CONFIG has no display generation.
Until 16 Dec Diagnostic builds and every desktop but the user's were refused too, and showed black (R-291). SMP remains
deferred: no player/audio-source/library work is admitted by these foundations.

**Evidence limits:** hidden, focused tests on the real owners (offscreen displays, a real store, the real session), each
against a fresh start's result with negative controls. No physical-display, native-lifetime or frozen-build acceptance
yet: `Docs/Tasks/Validation.md` owns the native opening-before-first-reveal check and the lead's real-window pass, and
`Docs/Tasks/Watchlist.md` owns L5-j's GitHub-built frozen build. As built, route inventory and evidence:
`Docs/Future_Work/Live_Settings_L2_Readiness.md`. The browser hand-off and the retirement/rebuild barrier rule remain
binding: `Spec.md`, Lifecycle (the one owner).

**Reading rule:** sections below retain the original target design and baseline inventory. Verify every
"currently" statement against the live owner before implementation; the November destructive route is no longer
the Dashboard's only route. The live plan owns sequencing and narrower profile admission. Completed inventories,
phase labels and old line numbers must not create duplicate owners or speculative SMP prerequisites.

## 1. Outcome, priority and non-negotiables

Opening, browsing, editing and closing the EXISTING QWidget Settings dialog should not destroy a healthy running display
generation. A settings change should touch **only its necessary owner(s)**, while all unrelated displays, providers, Qt
Quick scene graphs, native GPU resources, UI and, where present, audio playback remain alive. The exact same
architecture serves Standard, Dashboard, diagnostic and future SMP, with profile-specific admission,
focus/input/security and dormancy policy. Do not fork an independent settings engine or screen-saver runtime for SMP; do
not rewrite the complete Settings dialog in QML to get the lifecycle change.

**Disruption hierarchy, in binding order:**

1. **No presentation interruption:** browse/close unchanged, or live apply reversible semantics in the existing owner
   with no recreation and no fade.
2. **Precise capability-local transaction:** quiesce, retire or replace only affected service(s), widget subtree,
   Visualizer simulation/render content, render targets, display binding or provider lease. Unrelated owners survive.
   Any affected content retains its normal stable presentation where legal; no extra fade just to conceal implementation
   flaws.
3. **Second-last resort: coordinated fade OUT, stage the substantial but valid reconfiguration, then fade IN.** Use this
   when an otherwise safe change cannot produce a smooth continuous image, or has a first-authoritative-frame
   discontinuity. Fade the narrowest affected screen/region, use the existing compositor animation/clock and
   generation-scoped reveal guards, and do not stop playback or other unaffected displays.
4. **Absolute LAST resort: full generation teardown and replacement**, only when a proved
   hardware/device/backend/topology/ownership incompatibility, failed local recovery or explicit structural change truly
   prevents safe retention. Invoke the existing strict engine-owned, non-reentrant destruction barrier and recreate from
   committed state. Do not use teardown as a blanket safety blanket, a shortcut for missing per-feature cleanup, or the
   default result of visiting Settings. A failed destruction barrier remains fail-closed/fatal under the current
   contract; no "hide-and-hope" fallback.

**The ordering is a policy, not an assertion that any particular setting is already hot-applicable.** Every key /
capability is audited and assigned a decision class by its **real owner**, not classified by its Settings page or UI
control. Uncertainty means defer / reject / require restart, not an opportunistic unsafe live write. Nothing silently
promotes a destructive setting to live because a GUI was rewritten.

**Ownership and resource management must measurably IMPROVE or at minimum never regress.** One GUI/event-loop authority,
canonical SettingsManager/store, one active application-service registry, one logical Visualizer and capture/analysis
owner, one display-generation admission controller, lawful Qt/QRhi GPU-thread owners, and deterministic
subscription/resource lifetime. No new global hidden singleton, second compositor, duplicate QML engine per open,
scenegraph clone, audio lane, polling owner, periodic retry timer or shadow "temporary runtime" may be left resident.
Dormancy is an independent acceptance requirement, not a trade-off for convenience.

## 2. Existing code and proof the architect MUST read first

- `engine/engine_handlers.py`: `on_settings_requested` currently calls `engine.stop(exit_app=False, reason="settings")`,
  waits for `continue_after_runtime_destruction`, creates a `SettingsDialog` with an own dialog generation/barrier and
  blocks at `dialog.exec()` before replacement. The direct substitution of `show()` for `exec()` is WRONG: callers
  presently depend on return/cleanup sequencing.
- `engine/engine_lifecycle.py` and `engine/runtime_destruction.py`: non-reentrant engine-owned retirement, exact
  display-manager and runtime generation identities, GUI/render-thread cleanup, Qt deferred deletion, fail-closed
  barrier. `core/application_services.py`: one process-scoped registry with generation-*leased* services, lazy factories
  and once-only terminal retirement. Reuse; do not add an independent service tier.
- `widgets/spotify_visualizer/runtime_controller.py` and `widgets/spotify_visualizer/logical_edges.py`:
  `set_logical_parked`, sole logical runtime and existing re-entry policy;
  `Docs/Architecture/Compositor_Architecture.md`, Display power: explicit park, capture release, fresh-frame fence,
  logical-clock rebase, warm resume. Settings suspension must compose with display-power, visibility, full-display
  coverage and user pausing; lifting **one** reason cannot undo another.
- `ui/settings_dialog.py`, `ui/settings_tabs.py`, `ui/settings_undo.py`,
  `Docs/Architecture/Settings_Bucket_Persistence_Contract.md`: existing QWidget shell, lazy Settings tab registry,
  mode-owned Settings values, 30-gesture Undo (not a durable Save/Cancel transaction). Keep visual/current-theme
  functions, source permissions, Save To Preset semantics and canonical model. A QML rewrite is out of scope.
- `ui/studio/presence.py` and `Docs/Reference/Visualizer_Studio.md`: the current Studio-over-Settings conceal/reveal
  uses native hide without ending `QDialog.exec()`; the layered QWidget's expose/WM_PAINT and application-modal
  transition were historically fragile. Re-architect this seam explicitly for an asynchronous dialog lifecycle (no
  nested `exec()` loop); a mere `hide()`/`show()` substitution would regress or close the session. Preserve same live
  Settings page/scroll/preset slider, focus, tab position and exactly one transition.
- `Spec.md` Lifecycle; `Docs/Contracts.md` current owner map; `Docs/Guardrails/Presentation_Change_Preflight.md`;
  `Docs/Guardrails/Performance_Optimization_Contract.md`; `Docs/Guardrails/Agent_Worktree_Rules.md`. Required historical
  hazards:
  - **R-49** `Docs/Historical_Bugs/R-49_Settings_Edit_Hide_Only_Runtime_Retention.md`: old hide-only Settings hid but
    retained unfenced GL objects, callbacks and contexts, and didn't prove cleanup. **Do not restore that path.** Live
    retention is permitted only as a new, explicit **valid RUNNING owner**, never a partially stopped owner masquerading
    as retired.
  - **R-53/R-56/R-59** runtime ownership, deleted QWidget wrappers, and destruction during an owned input/callback
    frame. No synchronous retirement inside a GUI/input/manager frame it destroys; later-turn immutable intent, identity
    revalidation, guarded wrapper liveness.
  - **R-175** ~20 MB per Settings round trip from retired Python cycles; bounded post-barrier GC fixed major leak, but
    ~2–6 MB residual native growth remained to attribute in Current Plan. Non-teardown must demonstrably flatten
    per-open resource retention; do not dismiss a cumulative slope as "Qt cache".
  - **R-22**, **U-09** first-authoritative-frame stale bars / CUSTOM geometry authority; **R-80** a false "persistent
    poison" conclusion caused by rolling timing samples crossing the scoring window. Retain source/generation fences,
    compare stable measurement windows and distinguish one-off cold costs from real settled poison.
  - **A-01 Settings placeholder investigation:** Fullscreen-window destruction in the Dashboard predecessor once caused
    unrelated Windows placeholder/flicker. Do not revive window-shield overlays, blank extra monitors or force
    taskbar/foreground reactivation.
- `core/windows/desktop_context.py`: `is_interactive_user_desktop` uses current **thread desktop**, returns false for
  Winlogon/unknown; it decides only where a browser may be started (`Docs/Contracts.md`). `main.py` /
  `main_dashboard.py` and `core/dashboard.py` decide launch/profile; no environment-variable feature gates.
- `Docs/Future_Work/ShittyMusicPlayer/02_ShittyMusicPlayer_Implementation_Plan.md`: the former "SMP alone gets live
  Settings at M8" implementation order is superseded by the shared cross-profile QoL foundation **when accepted**;
  future M8 still owns SMP-specific playback/audio/library/SMTC/queue live-setting classes and full player proof.
  Existing SMP requirement to park the Visualizer while keeping playback and Media alive is retained.

## 3. Architecture: one explicit SettingsSession and owner-classified change plan

**Keep the existing SettingsManager as SSOT.** Add one engine-owned `SettingsSessionController` (name illustrative, no
second settings database) holding the *session identity*, application/profile and permitted desktop, Settings dialog
generation, original committed settings revision, the changed-key set and its revert journal (below), lifecycle state,
and cancellation/admission tokens. It is not owned by the display generation; it never caches a Qt GPU pointer or a
service instance across generation retirement. Its only strong window references exist during its bounded session and
are cleared after closure; late signals are fenced by both session identity and the relevant affected-owner identity.

**State machine:** `CLOSED -> OPENING -> OPEN -> APPLY_PREPARING -> APPLY_COMMITTING -> OPEN`, with
`CANCELLING / CLOSING / CLOSED`, a separate `FAILED` that triggers an explicitly classified recovery. Exactly one
Settings session per application; a repeated request focuses the existing session if its desktop/profile policy permits,
otherwise is ignored with a log. A stale queued action can neither commit nor re-open after session close. Idle closed
state has no extra threads, timers, subscribers or render resources.

**Studio is an explicit sub-state of the SAME Settings session, not a second session:**
`OPEN -> STUDIO_STARTING -> STUDIO_ACTIVE -> STUDIO_RETURNING -> OPEN`. This is a **window visibility handoff**:
Settings is visible until Studio's first presented frame, then **Settings is concealed for the entire Studio session**,
and restored as the same Settings QWidget afterward. Live Settings does not mean Settings stays visible beside Studio.
See `4 and automated gates A2/A3.

**Seams:**
- **UI** retains current lazily constructed tabs and Settings style. Its events submit typed
  read/edit/preview/apply/cancel intents to the controller; it cannot claim a GPU/device change is safe. Use an
  **asynchronous** Qt lifecycle (`open()`/`show()` with normal top-level widget paint), with **modality chosen per
  profile**: window- or application-modal where that profile's focus, input or secure-desktop policy needs it, non-modal
  only where it is proved safe, and the saver's exit-on-input semantics unchanged. Do not install another
  `QEventLoop`/`QDialog.exec()`-style nested loop as the new Settings owner. (Reworded 30 Nov: the requirement is the
  asynchronous lifecycle, not non-modality.) Preserve CONFIG/startup route deliberately until its separate acceptance
  passes.
- **Planner/classifier** maps exact canonical keys and capability metadata to owners, dependencies, side effects and one
  of `LIVE_REVERSIBLE`, `LOCAL_REBUILD`, `FADE_TRANSACTION`, `GENERATION_REBUILD`, `RESTART_REQUIRED`,
  `EXTERNAL_SIDE_EFFECT`, or `INVALID`. The safe action is a decision of the backend owner and its measured capability,
  **never** UI location alone. Unknown keys are rejected/deferred, not treated as LIVE.
- **Owner adapters** are bounded services on existing per-feature boundaries (appearance, ordinary card, media, provider
  sources, animation, Visualizer, scene geometry, display/topology and process-scoped service). Reuse canonical
  descriptor and setting declarations. No per-tab reimplementation of resource management.
- **Transaction** validates the complete affected dependency closure, obtains a revision/generation guard, stages the
  new state and fresh resources without publishing incompatible half-updates, fences and releases only affected old
  leases/owners, atomically publishes the new canonical projection, then releases its admitted old resources. Concurrent
  edits coalesce to the latest intent; unrelated provider updates still run. **No cloning of the full Qt scene** for
  preview.
- **Commit/Cancel:** existing `SettingsUndo` remains 30 in-dialog user gestures; it is *not* a transactional restore
  point. Cancel uses a **revert journal and nothing else**: for each key this session changed, its committed value when
  the session began. It is **not a settings model**. Nothing reads settings from it, and it holds no projection,
  defaults or derived state. Every preview and Apply writes through SettingsManager's normal path, and the journal is
  discarded when the session closes. Cancel restores only those keys' reversible values, without rolling back unrelated
  SettingsManager changes. Whether a preview persists through a crash is decided at L0 from the store's semantics, not
  by adding a second store. (Tightened 30 Nov, so the session cannot grow a shadow settings model.) Account/network
  actions, file deletion, cache clear, folder scan, device reinitialisation and credential changes are explicit side
  effects with confirmation, cancellation or "applies immediately" semantics; never falsely promise rollback. Settings
  close/save must be idempotent, atomic where the existing store supports it, and unaffected hidden tabs must not mutate
  state.

**Per-setting impact plan (initial admission targets, subject to real preflight):**

| Class | Representative setting | Expected action / rollback |
|---|---|---|
| NO_CHANGE | open, browse, close, switch Settings tab | Do nothing to displays, frames, services or data; no fake publisher signals |
| LIVE_REVERSIBLE | semantic theme, typography, colours, opacity, material/border, safe Visualizer Studio parameters, HUD presentation | Project once on existing owners, maintain fresh per-surface contrast/material; rollback only affected projection |
| LOCAL_REBUILD | enable/disable one widget family, provider source or Visualizer mode; reconfigure capture/audio analysis or card render content | Quiesce affected owner; release only its resources/subscriptions; re-admit same host if legal, validate first authoritative frame |
| FADE_TRANSACTION | major visual/layout/geometry change with real discontinuity even though owners can stay valid | Stage change, fade affected content out, commit at invisible boundary, validate, fade in; unrelated displays/Media needn't fade |
| GENERATION_REBUILD | irreconcilable QRhi window/graphics device/topology, unrecoverable render-owner invalidity, backend change where restart not mandatory | Engine owns full barrier, later-turn admission, full release before replacement, exact identity and safe rebuild; not a default |
| RESTART_REQUIRED | process-global Qt application/graphics backend change or packaging-level change not safely re-creatable | Persist request with clear restart notice; do not attempt a half-migrated device |
| EXTERNAL_SIDE_EFFECT | deleting caches, network account operations, library edits, credential/browser handoff | Explicit confirmation/durable semantics; cannot pretend Save/Cancel undoes external effects |

The exact final matrix MUST be derived by scanning all existing settings keys and each live consumer at implementation
time, including unusual Custom layout, per-mode technical profiles, fullscreen, widget family disable, display routing,
sources and data-pool membership, theme/profile migration and archive/onboarding commands. No generic "all keys under
widgets are live" fallthrough. Classify setting dependencies and *ability to undo* separately. Prove the
affected-subgraph minimum using negative controls that detect unnecessary re-instantiation of other owners.

## 4. Dormancy, Visualizer, Media and source rules

- **A temporarily suspended feature is NOT retired.** Retained paused state is deliberate and bounded; no logical tick,
  GPU render, capture/DSP lease, new preview simulator or periodic hidden work may survive when the relevant dormancy
  owner says parked. Existing mode/preset/camera/authored geometry stays stable. Resume re-acquires leases, rebases
  clocks and disallows old audio/geometry/render publications until a current admitted frame is ready. Parking reasons
  compose (Settings, display power, covered fullscreen, visibility, user pause): clearing Settings cannot silently
  unpark a display still off or covered.
- **A disabled capability IS retired**: zero heavy constructors/imports before admission, release effect-specific GPU
  objects on proper context, unsubscribe provider/SMTC/COM/lazy jobs, cancel timers by owner identity, and leave no
  retained child/bridge or glib timers. Re-enabling acquires exactly one owner and restores canonical settings, not
  leaked hidden objects. A family that becomes unavailable must not leave a silently ticking orphan.
- **Media/SMTC/playback:** Dashboard Media survives ordinary Settings access wherever source/network policies permit.
  Future SMP decoder, WASAPI device and queue are process-scoped and NEVER inherit presentation generation lifetime;
  change the exact output device only in its explicit service transaction, not every Settings open. Keep one logical
  Visualizer and one beat engine; SMP continues to require the Visualizer parked while Settings is open and media/audio
  visible and playing. For Standard/Dashboard define equivalent power/visibility/interaction policy explicitly and prove
  idle cost, without changing the screensaver's exit-on-input semantics.
**Both Visualizer Studio and Theme Studio MUST conceal Settings rather than coexist visibly with it. Binding
lifecycle:**

1. **Launch/handoff:** keep one live Settings session and its exact same QWidget. Construct the Studio using its
   approved top-level Qt Quick host. Keep Settings on screen and working until the Studio confirms its **first
   authoritative presented frame**, then conceal Settings, preserving its QWidget and session. No overlapping two-editor
   user experience; no Settings taskbar minimization, replacement window or full runtime teardown. The approved native
   `ui/studio/presence.py` conceal path may be adapted to the asynchronous Settings lifecycle, but must preserve its
   visible result, not blindly change `exec()` to `show()` or `hide()`.
2. **Active Studio:** Settings is **fully concealed, non-interactive, not keyboard focusable and not drawing behind
   Studio**; no Settings popup, tooltip, focus, Alt+Tab/minimize or input capture interferes with Studio. Its tab,
   nested page/pill, scroll, selected visualizer/preset, Custom state, undo and active session remain retained. One
   Studio/editor input owner, one Settings session, and no duplicate live Visualizer/beat engine. The authorized Studio
   preview renderer may run on its own recorded/synthetic inputs as before; hiding Settings must not inadvertently
   resume a parked production Visualizer or introduce a second capture source.
3. **Studio-to-Studio/mode switch:** Settings stays concealed between consecutive Studio hosts; do not flash/activate it
   during a mode switch. The prior Studio retires before a successor gains input; do not proliferate
   QQuickWindow/QQmlEngine owners.
4. **Close/return:** normal Close, Esc, X/Alt+F4, Save, Cancel, first-present failure, surface loss, exception or
   cancellation must either restore the *same* Settings QWidget or, if the entire application is legitimately exiting,
   retire the entire session cleanly. Preserve the existing **one-transition** exit: reveal Settings underneath the
   still-covering Studio **without activating it**, perform needed HWND expose/Qt repaint (layered-window `WM_PAINT`
   trap), then foreground/activate Settings **only after the Studio window has disappeared**. Prevent the documented
   double-focus swap, missing paint/frozen window and late use of deleted Shiboken wrappers. Idempotent finally/cleanup
   must not resurrect a destroyed Settings window. Studio first-frame failure leaves Settings visible and displays an
   appropriate error.
5. **Conceal, not ordinary OS minimization:** minimizing can introduce taskbar/Alt+Tab icons, extra activation and
   window-state surprises. Prefer proven native conceal. Platform-specific implementations can differ only with
   equivalent hidden/restore and focus behaviour.
6. **R-49 is NOT a precedent for forbidding UI concealment:** hiding a valid Settings window while Studio is active is
   not hiding a partially retired GPU display runtime. Live, parked and retired owners are explicitly distinguished,
   separately accounted and fenced. Do not recreate hide-only half-stop or confuse Settings visibility with GPU resource
   ownership.
- **Configuration/Save policy:** don't rewrite runtime defaults, curated visualizer presets or user-authored
  theme/layout files just because Settings is open. No actual preset may be used as a test input or golden, including a
  Settings round-trip. Synthetic temporary fixtures test the roundtrip; real authored files remain freely editable.
  Respect existing source refresh and one source of Settings/capability truth.
- **Multiple displays/DPR:** unchanged display generation identity remains stable across no-change Settings; a scoped
  display reconfigure cannot mutate another display's renderer or compositor. Test 100/125/150/200% DPI, moved Settings
  window, monitor disconnect/reconnect, DirectX/Vulkan/GL fallback if applicable, fullscreen overlays, transitions,
  mixed-refresh monitors, and no extra work on an unused GPU.
- **No extra UI rewrite requirement:** QWidget Settings already uses software QPainter + native Windows material
  composition. Do not introduce `QQuickWidget`, another raster/video capture layer, new QQmlEngine just for Settings or
  SMP-only Settings renderer. Only consider replacing presentation technology on separately measured visual/product
  grounds.

## 4A. The frozen heap and garbage collection (operator, 30 Nov: "how will live settings change frozen GC?")

**Today (implemented, `core/performance/gc_policy.py`).** Every Settings visit retires the display generation, and that
teardown is also the GC policy's whole upkeep cycle:

1. `thaw_for_runtime_retirement` runs (`gc.unfreeze()`).
2. The destruction barrier judges the retiring owners by reference counting alone (R-53/R-154).
3. The Settings dialog runs with no display generation alive.
4. After its own barrier, `collect_retired_generations` runs one full `gc.collect()` while no frame can hitch. In the
   operator's 04:49 session (30 Nov) that took 81.1 ms (`event=settings`).
5. The replacement is built. At its coordinated reveal, `_freeze_revealed_generation` freezes the stable heap: 190k
   objects in 7.5 ms. After the freeze, gen2 never rescans that heap. The rescans it replaces cost 28-142 ms and
   stalled the Visualizer (2026-09-03).

**Live Settings removes all five moments.** The policy cannot be inherited; it has to be designed. What changes:

- **The dialog's objects are allocated after the freeze.** They sit in the scanned generations while the display is
  visible, so every gen2 scan grows with the dialog's heap. The theme `Rgba` objects alone are ~28.5k; see
  `Current_Plan.md`'s accepted QoL box. This is the very cost the freeze exists to remove.
- **At close, the dialog's cycles have no display-free moment to be collected in.** These are wrappers of destroyed
  QWidgets, closures and the native buffers they hold. Under the RUN thresholds a deep collection practically never
  runs on its own, so R-175's ~11 MB per round trip comes back unless something collects them.
- **A live retirement of an owner frozen at reveal pins its cycles** (L3: a widget family, a mode's resources, a
  provider). `gc.unfreeze()` is all-or-nothing, and the collector never examines a cycle that runs through a frozen
  object. Reference counting still frees what has no cycle. The cycles stay until the next thaw, which may be the
  end of the run.
- **Owners built live after the reveal stay in the scanned generations.** These are a re-admitted widget or a new
  mode's resources. Over a long run of live edits the unfrozen heap grows, and gen2's cost creeps back.
- **The freeze's guard no longer excludes Settings.** It freezes only a RUNNING engine. A live session keeps the
  engine RUNNING, so a reveal or re-admission during an open session would freeze the dialog itself.

**Requirements:**

- **Retire by reference counting.** The dialog and every live-retired owner keep a watched-owner barrier that proves
  their release by reference counting alone (the existing R-53/R-154 rule). A cycle in a retiring owner fails the
  gate rather than being left to the collector.
- **No freeze while a Settings session is open.** The freeze points are settled moments with no session, and the
  freeze is always after a collection, never before. Before 7 Nov, each reveal re-froze earlier generations' garbage.
- **Measure "collect while frozen" at L0 before relying on it.** With the stable heap frozen, a full collection
  should examine only the unfrozen objects, so its cost should scale with the post-freeze heap (the dialog and the
  live-built owners), not with the frozen ~190k objects. Prove that on the interpreter the app ships, including how
  that version's collector schedules its generations. Use the `tests/test_gc_freeze_lifetime.py` and
  `tests/test_gc_freeze_per_generation.py` patterns, and time it at the operator's heap size. If it holds, a
  session's close is: the barrier, then one bounded collection, then `gc.freeze()` to fold the surviving live-built
  owners into the permanent generation.
- **The collection may never hitch a visible frame.** If the measured close collection is not small enough to be
  invisible, it runs where it cannot be seen: while the affected display is parked or covered under the session's
  dormancy policy (section 4), or inside an L4 fade. Its leftover cycles are bounded and measured instead. L0's
  numbers make this choice, not an assumption. No unconditional `gc.collect()` at frame time.
- **Pinned cycles must be visible.** L3's retire tests count the retired owner's types in the heap after retirement,
  frozen and unfrozen (`heap_census`), not only the watched owners' refcounts. The frozen count must not ratchet up
  with each retired owner.
- **The fallback keeps today's cycle exactly.** L4's full-generation fallback is thaw, barrier, collect, then freeze
  at the reveal.
- **Fix the dialog's retained theme objects at or before L1** (the QoL box). Under the current route they are frozen
  at the next reveal. Under a live session they would be rescanned by every gen2.

## 5. Secure desktop / Winlogon / screensaver admission

**Revised by the operator, 16 Dec:** Settings opens over its live, paused displays on every desktop, and account setup
is unrestricted. Only the browser rule stays: none is started on the saver's desktop (R-02). Where the text below says
otherwise, this paragraph and `Docs/Contracts.md` win. The proof is R-291's, on a private desktop; the real lock and
unlock are a Watchlist entry.

The screensaver may run in a Winlogon/secure or other restricted desktop context.
The new live Settings architecture must **preserve the current saver input, Settings
request and secure-desktop behaviour exactly**; it must never hijack, block, delay
or visibly disturb Windows login/lock/credential presentation. **Do not
invent a new restriction saying all secure-desktop Settings requests are
forbidden:** first inspect the real old `/s`, `/c`, preview and keyboard
routes, because a previously supported, explicitly admitted Settings
interaction must not be silently removed. Equally, a healthy retained
renderer is **not** permission to create any *additional* interactive
Settings/Studio HWND or perform an action that the original secure route
did not permit. If the old route uses stop/exit and an interactive-user
handoff, retain it there until a safe replacement is independently proven.

- Distinguish Standard `/s` saver, `/c` configuration, `/p` preview, Dashboard, diagnostic and future SMP **AND** the
  actual desktop separately. `is_interactive_user_desktop` (`core/windows/desktop_context.py`) answers whether a
  **browser** may be started here; Winlogon and unknown hand links to the helper. **It is never a reason to
  refuse Settings.** Audit the current allowed saver Settings route and
  retain precisely its pre-existing admission/exit behavior under real secure desktop conditions. New live dialog
  behavior on such a desktop requires *additional* real validation, and if it cannot be proved, follow the old safe
  route. No env/process-name inference, extra top-level HWND, shield, mouse grab, modal event pump or foreground/taskbar
  promotion that could disturb Winlogon.
- Preserve canonical saver input/exit rules, secure URL handoff, Gmail/Steam account/browsers, credentials, system
  lock/unlock and session changes. Do not run a browser, OAuth, shell open, helper child or credential flow on Winlogon.
  An unknown desktop counts as secure for links. Do not trust `SESSIONNAME`, presence of Explorer or elapsed time as
  evidence of safe foreground access.
- **No Windows display flicker regression:** the historical A-01 "security-style placeholder" was caused by HWND
  teardown on the destination monitor, not by a Winlogon popup. Never conflate the two. Measure Dashboard window
  identity and Settings-window focus/placement before/after. No extra shields or blackout windows on untouched monitors.
- Acceptance matrix: secured saver active/on lock screen and unlock, preview and `/c` config, interactive saver test,
  interactive Dashboard, multiple desktop sessions, monitor/DPR/refresh changes, RDP/remote session where supported,
  denied/unknown desktop, app stop while Settings-opening callback is queued. Prefer **automated real-Windows
  GUI/HWND/Qt focus and desktop checks** wherever safe, with fake restricted-desktop negative controls. Those tests
  reject **newly unauthorized** Settings UI/actions, without removing existing saver Settings interaction. Tests cannot
  circumvent a real lock screen. Changing the secure route needs separately proved actual Windows behaviour; retain the
  existing secure route when this cannot safely be automated, without delaying verified interactive profiles.
- **Security wins over convenience:** if secure-desktop lifetime cannot be demonstrated, leave the existing safe `.scr`
  route unchanged until validated; Dashboard/interactive modes may still acquire the shared live policy. A global "all
  profiles" checkbox is NOT proof that a secure route can accept it.

## 6. Staged implementation, measurable gates and backout

**Audited against the renewal (lead, 6 Dec, operator's request):** L4-L7 and gates A1, A5 and A6 below were written for
a close that kept every owner. The readiness document's L4-L7 records (`Live_Settings_L2_Readiness.md`, L6-r for the
gates) own their current reading (A1: the compositor's identities kept, families and Visualizer replaced by
fresh-start-equal owners; A5: no fade for live edits while open, the exit always fades; L6's kept-close resource
attribution superseded by one renewal trend).

**L0 | Baseline/impact audit (no behaviour change).** Enumerate canonical settings keys, actual backend consumers,
current SettingDialog/Studio/show/conceal callbacks, QObject parents, worker leases, per-display GPU lifetime and
S-hotkey/Winlogon rules. Record live vs full-rebuild choices, startup/no-change Settings costs, Settings-open/close 20+
repeated resource census, the GC baseline per round trip (freeze ms, frozen count, post-barrier collection ms, the
unfrozen tracked count, gen2 collections and every collection of 10 ms or more; section 4A), settled frame p50/p90/p99,
measured first-authoritative frames, Settings screenshot/visibility, idle work. Preserve current strict path and
evidence. Use existing test harnesses with synthetic configs: `tools/live_check_settings_roundtrip.py`,
`tests/test_s_hotkey_workflow.py`, `tests/test_application_services.py`,
`tests/test_settings_roundtrip_retired_generations.py`, `tests/test_display_power.py` plus Studio presence/Theme checks.
**No load runs started by agents without the operator's authorization.** Verify the test harness truly exercises the
intended live path, not only the older destroy path.

**L1 | Session state/ownership, no-change open-close, interactive Dashboard first.** Create engine-owned asynchronous
session and dialog-generation scoped callbacks; keep normal Qt event loop responsive, no `exec()`; retain native
display/window identity exactly. Repeated opening re-focuses the same dialog; closing cancels and retires only its
QObject tree. Assert no scenegraph/driver/device/repaint worker re-creation from mere opening, no stale HWND wrappers,
no dialog generation handles left after close, no new persistent Qt objects/timers. User's saved settings/Custom/Studio
scroll do not change. Instrument all identity and resource changes for field proof.

**L2 | Reversible appearance and presentation.** After **M4 and Theme Studio**, apply selected theme
materials/colours/shapes and safe widget/Visualizer parameters via the existing canonical one-owner projection. Preserve
every theme's source baseline and one change notification per real edit, no forced render of dormant content.
Save/Cancel/Undo/session transaction semantics must be explicit, not guessed from widgets. Keep old Settings/QWidget and
unified Appearance Theme architecture; do not de-scope existing M4/Studio tests.

**L3 | Targeted capability retire/re-admit; reversible configuration matrix.** For each admitted setting type build
preflight, atomic commit and rollback (or clearly labelled commit-only external effect). Disable/re-enable ordinary
family and visualizer capability; provider source switch; mode switch; fullscreen overlay; display placement;
edit-layout commit; microphone/WASAPI source and future SMP output where authorised. Prove only affected owners retire,
clean resource ledgers and refcounts, one capture/analysis authority, no retained paint in a disabled feature, no
provider work while disabled, no stale first frame and no duplicate workers or services. Invalid/unknown key fails
closed and never silently triggers global destruction.

**L4 | Rare visual fades and explicit generation fallback.** Implement a bounded, existing-compositor-owned fade OUT ->
staged change -> authoritative new frame -> fade IN for the subset genuinely requiring it. Detect and reject
out-of-order/repeated requests, target loss mid-fade, scene loss, Settings close during change and device loss; never
hang black or double-fade. If targeted recovery cannot prove correctness, fall back only through the existing
full-engine destruction barrier on a later GUI turn. Keep the old full-rebuild implementation separately testable; do
not create hide-only partial teardown.

**L5 | Standard secure, CONFIG, Dashboard and Diagnostic profiles.** Admit the same transactional controller across all
applicable profiles, retaining existing saver/Winlogon Settings input semantics and the proven `/s` exit or handoff
where used; **forbid new unproved secure-desktop interactions** rather than blanket-denying old requests. Prove
Studio-over-Settings, guided setup / no-sources, Settings window native materials, multi-DPI, secure URL restrictions,
start/exit, PowerToys/media key requests, remote/lock and focus behavior with actual hardware and compiled builds where
needed. Add future SMP as a planned consumer without starting it: M8 expands setting-specific playback, output device,
library and SMTC admission, not a second controller.

**L6 | Soaks, resource accounting, promotion.** Extended Dashboard/Standard/CONFIG repeated no-change, partial change,
mode/producer/capability and destructive fallback sequences (minimum baseline-comparable 50 Settings, 50 Edit and 50
mixed interleavings, plus 20+ no-change Settings cycles; long-run soak with sessions and device/display changes).
Compare p50/p90/p99 of GUI and render delivery (clean window-local scoring, R-80), GPU VRAM, native heap/private bytes,
Python/cyclic wrappers, QObject count, QML components, GL/Vulkan handles, descriptor pools, threads, timers, request
queues, source workers, leases, subscriptions, COM connections, display roots and capture instances. **Success means no
linear growth beyond bounded, explained caches; no regression from the same-profile original runtime in settled
performance or dormancy; no worse ownership certainty.** First frame must be accepted current generation/activation or
remain covered; no stale-image flash. Failure cases must emit exact owner/reason, never suppress exceptions and continue
with silently corrupted state.

**L7 | Automated evidence gate and scoped promotion, NOT routine operator sign-off.** Agents and lead run the executable
A1-A8 checks in
`6A and publish machine-verifiable PASS/FAIL traces. Do not add an operator review card, manual checklist, visual eyeballing requirement or sign-off for facts a harness can prove. A representative reproducible green set of applicable automated tests is sufficient to approve a profile's technically verifiable behaviour; do not equate a missing test with a pass. Use human judgement only for **genuinely subjective** appearance or **a real protected-desktop hardware interaction that cannot safely be automated**. If such physical proof is unavailable, retain the known-safe **secure profile route only** while separately proven interactive profiles may advance. The existing permission requirement for agent-started heavy game-load testing remains unchanged. Retire superseded Settings restart glue safely, retaining the strict destruction barrier for recovery. Update `Spec.md`, `Docs/Contracts.md`, Studio and theme docs from planned to implemented only after promotion, and adapt old tests to prove fallback rather than delete them. No-change Settings opening alone is insufficient.

## 6A. AUTOMATED acceptance gates (do not create routine operator checks)

All mechanically testable acceptance is owned by **self-driving deterministic tests and real Qt/window harnesses**, not
the operator. Maintain a machine-readable record of assertions, profile/backend, QObject/HWND IDs, creation/retirement
counts, provenance, timing and negative controls. Use synthetic test-owned settings and ephemeral preset-shaped files;
**NEVER use any real operator-authored preset** as input or golden. A mock-only test is not evidence of native HWND
focus/exposure or actual GPU lifetime.

| Gate | Automated acceptance assertion | Required negative control |
| --- | --- | --- |
| **A1: unchanged Settings** | 50+ open/browse/close cycles preserve original display/window/render/capture owner identities, SettingsManager revisions and healthy image, with bounded CPU/GPU/heap and no extra subscriptions | Force a fake rebuild or publication; the test fails |
| **A2: conceal while Studio is visible** | Drive both Visualizer and Theme Studio: one Settings QWidget and one SettingsSession; Settings stays visible until Studio's **first presented frame**, then is **concealed, non-focusable and non-interactive** for the entire Studio lifetime; no taskbar minimization, popup or second editor | Leave Settings visible, hide it before first present, or create a second Studio; tests fail |
| **A3: same-window restoration** | Drive Close/Esc/X/Alt+F4/Save/Cancel, Studio-to-Studio/mode switch, pre-first-present failure, surface loss, queued close and app exit; assert no Settings flash between Studios, exactly one underlying HWND/QObject, page/pill/scroll/selected visualizer/Custom/undo continuity, underlying reveal + Qt expose/repaint, then foreground activation only **after** Studio disappearance | Inject double focus swap, blank-but-clickable Settings, stale wrapper callback or missing return; tests fail |
| **A4: exact setting impact** | Enumerate canonical keys and declared owners; confirm reversible, local-retire, rare fade, full-recreate, restart and irreversible classes; scope each update to affected owners and prove cancellation semantics | Unknown key accidentally hot-applies or inactive capability retains work; tests fail |
| **A5: fade/fallback** | Instrument existing compositor: seamless changes have no fade; real discontinuity uses affected-region fade-out/commit/authoritative-frame/fade-in; invalid local recovery uses existing full generation barrier **last** | Fade blanket on harmless edits, premature fade-in, permanent black, fabricated resource deletion or unrelated screen fade; tests fail |
| **A6: resources + dormancy** | Measured no-load 50 Settings, 50 Edit and 50 mixed cycles plus steady controls; track GPU/VRAM, QObject/QQmlEngine, native/Python heap, handles, COM, timers, subscriptions, worker tasks, one capture/beat engine and settled p50/p90/p99 | Per-open leak, still-ticking parked Visualizer, duplicate renderer or unexplained memory slope; tests fail |
| **A7: first authoritative frame** | Synthetic/recorded test-controlled inputs and generation changes across every supported mode family; verify source/activation fencing, rebase, surviving current image and no stale bar/geometry publication | Force old frame or mode state through fence; tests fail |
| **A9: frozen heap and GC** (section 4A) | Over 50 no-change and 50 mixed cycles: no collection of 10 ms or more at frame time beyond the current route's baseline; each close's collection within its L0 budget or scheduled where it cannot be seen; the unfrozen tracked count back at its baseline after each close; the frozen count does not grow with retired owners; no freeze while a session is open | Inject a cycle in a retired owner, a freeze during an open session, or a full collection at frame time; tests fail |
| **A8: profile/security** | Automated Standard interactive RUN/CONFIG, Dashboard, diagnostic, multi-display/DPR/window focus, desktop permission fakes and Windows real-window checks where safe. Unknown/restricted desktop may not gain a **new** unauthorized UI or browser/account operation; existing saver Settings route stays unchanged | Simulated prohibited HWND, foreground theft or credential/browser launch; tests fail |

**What still needs human judgment?** Only an aesthetic choice that cannot be scored responsibly, or a protected-desktop
interaction requiring controlled real Windows access and not safely automatable. Do not turn those into a blocker for
unrelated green profiles. Report unproven secure paths as **unchanged legacy**, not falsely green. Automated real
Qt/Win32 window visibility, opacity, focus, z-order, event sequencing, expose/repaint and memory measurements replace
routine operator screenshot reviews. Honor existing project-level permission for agents to initiate heavy game-load
runs; this does **not** apply to ordinary non-load automated proofs. No agent should claim A2/A3 green solely by reading
QML source or checking a mock.

## 7. Negative controls and failure criteria

- Fake a stale old display manager/generation during async Apply: **must reject**, preserve existing committed state and
  perform no stale UI publication.
- Submit an enable/disable while a provider frame, a transition and a late source callback are in flight: disable must
  release only its capability, and late callbacks must fail closed.
- Inject GL/QRhi release error, lost context/device or owner reentrancy: **never** pretend the resource was freed or
  clear a raw handle; full barrier or explicit abort after safe owner fencing; never allow second renderer/engine.
- Repeated close/open, Studio surface failure, asynchronous Settings focus loss (under each profile's modality),
  Settings disappearance, invalid Shiboken wrapper, layered HWND hidden->shown: no crash, no nested-loop ghost, no
  app-modal focus ping-pong, no repaint deadlock, no permanently invisible settings. The **A2/A3 automated negative
  controls** also reject a visible/interactable Settings while Studio is active, premature concealment before first
  frame, minimizing instead of concealing, a Settings flash between Studios, and returning to a different Settings
  QWidget.
- Change a backend- or process-global Qt attribute while running: defer/restart and state why; no partial swap to an
  incompatible API.
- Park on Settings, also park for display power, then close Settings: still parked until display power resumes. A stale
  pre-park audio packet cannot become first visible frame; no dt jump.
- Enqueue a valid Settings action, then switch to Winlogon/unknown before
  dispatch: revalidate the **actual permitted original route**; never
  open an extra unauthorized GUI or silently change the original secure
  Settings input/exit behavior. Fail any cross-desktop ShellExecute,
  browser/OAuth or unauthorized new foreground window.
- Force malformed/unsupported setting or an irreversible side effect then Cancel: refuse unsafe apply, and do not claim
  rollback of network/disk changes.
- Collect and compare **synthetic, test-owned** settings snapshots and configuration manifests; no actual authored
  visualizer preset is an automated test input, pinned key, filename expectation, pixel/screenshot golden, or forced
  reset.
- Verify no-change GUI display identity survives 50+ opens; targeted Visualizer family retirement changes exactly its
  related identity, all siblings remain; fallback destroys old owners once, seals barrier, then constructs replacements
  once. Check both real GPU backends in the supported matrix.
- If Winlogon tests cannot be completed, promote only proven interactive
  policies and keep the existing secure saver Settings route/exit contract
  unchanged. Never silently weaken account/desktop gates to score green,
  and never disable a previously supported saver Settings action by
  assuming it was a security problem without evidence.

## 8. Scope exclusions and unmodified commitments

- No Settings UI rewrite to Qt Quick, no SMP library/player, no change to theme-scope or skin authority, no alternate
  process-wide "background instance", no now-playing interruption, no synthetic GPU test pretending to prove real
  Winlogon behavior.
- No relaxing **existing** full-stop destruction and device-loss guards while new local retirement is unproven; no
  suppression of errors and no zombie QObject/GL state to keep an animation smooth.
- No return to hide-only R-49; **running**, **parked** and **retired** must each be explicit, accurately accounted, and
  cannot be conflated.
- Do not delay native parity, native Studio N5.8, NF, first new Vulkan modes, M4 or Theme Studio. Do not change the
  operator's deferred-SMP decision, and do not silently satisfy SMP's later M8 audio/library-specific live-setting
  obligations.
- Keep Windows secure desktop requirements first-class and provide existing Linux GUI adaptation or explicit inert/no-op
  behavior for Windows-specific HWND/desktop features. Do not add environment-variable configuration.
- If a particular owner cannot yet support a safe local update, **classify it** and use an existing accepted
  defer/restart/last-resort destruction path with an explicit reason. A temporary limitation is preferable to a leaked
  or poisoned runtime.
