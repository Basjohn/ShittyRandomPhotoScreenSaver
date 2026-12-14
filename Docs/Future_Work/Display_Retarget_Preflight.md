# Display retarget preflight: no rebuild for a power-on or an unselected display's change (lead, 14 Dec 2026)

The written preflight that `Soak_Followups.md` (section 4, "No rebuild for a power-on or for an unselected display's
change") requires before any code, under `Docs/Guardrails/Presentation_Change_Preflight.md` ("Retarget before
rebuild"). Nothing here is built yet. Each phase lands as its own boxed change and stays `[~]` until its proof passes.

## 1. Evidence (13 Dec soak, `logs/screensaver.log`)

- The MSI G321Q is Qt index 0 and primary; the LG TV is index 1. Both keys are serial-backed (`get_screen_signature`;
  the TV reports serial 16843009).
- **The TV's power-on handshake.** At 14:07:52 the reconcile saw the TV gone (`old_count=2 new_count=1`,
  `binding_loss_screens=(1,)`), and at 14:07:57 back with identical facts (index 1, geometry `(2560, 0, 2560, 1440)`,
  DPR 1.5). Each edge rebuilt the whole runtime (`ScreensaverEngine._on_monitors_changed`: `stop()`, then
  `_construct_and_start_replacement_runtime`), so one power-on cost two generations.
- **The MSI's power-off (unselected).** It changes the signature without touching the TV's window, but the TV shifts
  from index 1 to 0 and becomes primary. Today that is one more whole rebuild, and one more at its return.
- Rebuilds are not free: three in 82 s once froze a replacement runtime (R-96). Identical facts do not restore a lost
  `QScreen` binding (R-79), which is why a binding loss is sent through a replacement today.

## 2. Today's path, and what it assumes

- `DisplayManager._reconcile_monitor_topology` (250 ms coalesced) emits `monitors_changed` for any signature change or
  any live binding loss, and the engine rebuilds every display for it.
- A window whose `QScreen` goes away records a binding loss (`QuickDisplayWindow._on_window_screen_changed`): it queues
  a hide and the runtime quiesces (`QuickDisplayRuntime._on_window_binding_lost`: transition cancelled, pacer paused,
  context menu, auxiliary, cursor and input closed). That quiesce was designed as the run-up to retirement: the closes
  are not reversible today.
- `Docs/Contracts.md` → Runtime replacement and monitor topology: "Adding a monitor still rebuilds the whole
  generation, because screen indices shift and routing, Visualizer ownership and CUSTOM layout are generation-wide."
- After construction no live path looks a screen up by Qt index (no `QGuiApplication.screens()[i]` outside tests); live
  work goes through each window's bound `QScreen`. A unit's `screen_index` is a label fixed when the generation is
  built. Display selection is identity-bound (`core.settings.display_selection`: "numbers are authoring labels bound to
  physical screens"), but authored numbers are resolved to the current Qt index (`resolve_monitor_numbers`,
  `bound_monitor_index`) at build. Whether any live path does the same is the B2 audit's question (section 5).

## 3. The cases

- **A. The same selected display's drop and return** (the power-on handshake): a binding loss, then a screen with the
  same key, at the same index, with the same geometry, DPR and refresh rate, inside the grace.
- **B1. An unselected display's change that leaves every live display's facts alone**: each live display keeps its key,
  index, primary flag, geometry, DPR and refresh rate.
- **B2. An unselected display's change that shifts a live display's index or primary flag** (the operator's MSI case).
- Everything else (a live display's geometry, DPR or refresh rate changes, a selected display gone past the grace, a
  new display that the selection admits) stays a whole replacement: the owning context really changes.

## 4. The four questions (Presentation_Change_Preflight.md, "Retarget before rebuild")

1. **Which owner survives?** In A and B the whole generation: the `DisplayManager` and its generation number, every
   `QuickDisplayRuntime` and window, the retained scenes and their items, the widget hosts, the Visualizer owner and
   its logical runtime, the transition controller, the image queue and the frame pacers. Tests pin their identities
   across the drop and return (A) and across the unselected change (B).
2. **Which GPU resources cannot cross?** In B1 and B2 nothing moves: no window changes screen. In A the window is hidden
   while its screen is gone. The windows are not persistent (`setPersistentGraphics(False)`,
   `setPersistentSceneGraph(False)`), so the hide releases the scene graph and the window's graphics. The show on the
   returned screen rebuilds them from the surviving item tree. The native core recovers from
  scene-graph invalidation on the hidden host (`tests/test_native_core_device_loss.py`); a live window's hide and show
  is not yet proven, so phase 1 proves it before anything else. History that lives in Python or in the
   logical runtime survives. The first visible frame waits for the rebuilt resources: the window shows at zero
   opacity, and the retained reveal (`QuickStartupRevealCoordinator`) fades it in once a frame has rendered. Same
   adapter, same share group: nothing crosses contexts.
3. **How does it look?** A: the TV is dark or showing its own logo during the handshake, so the hide is invisible. The
   return is one fade-in where it was, with nothing popping and no empty card. Other displays are untouched (today they
   fade through a rebuild too). B1 and B2: nothing visible happens on any SRPSS display.
4. **Can it still end in a rebuild?** Yes, and it says so. A return past the grace, a return with any changed fact,
   or a refused rebind take today's replacement path. The log names it (`[DISPLAY][REBUILD] reason=...`), never as a
   retarget, and a test asserts which path ran. A rebind failure is a classified result (`RetargetRefused(reason)`),
   never a broad `except` that turns a coding defect into a rebuild (the guardrail's validation discipline).

## 5. Decisions (lead, 14 Dec)

- **One grace, one classification.** The loss grace is decision 19's `DISPLAY_LOSS_GRACE_S` (15 s), owned once. Inside
  it a selected display's drop is neither a pause nor a rebuild. Past it, it is both: AUTO-PAUSE's `auto_display`
  (when enabled) and the replacement.
- **A reversible quiesce.** At a binding loss the runtime pauses (pacer paused, transition cancelled, input, cursor,
  context menu and auxiliary suspended) without retiring anything. The terminal closes run only when the grace ends in
  a rebuild. Each suspended part gains a resume that a test drives both ways.
- **The rebind.** On the same key's return with identical facts, the window binds to the returned `QScreen`
  (`setScreen`, its screen-metric signals reconnected, geometry applied, identity refreshed) and clears its binding
  loss. The runtime then resumes what the loss suspended, and the window shows through the retained reveal. One owner:
  `DisplayManager` decides; the window and runtime only execute.
- **Cadence is untouched** (the core rule: never the refresh rate, vsync, swap interval, the pacer's configuration or
  the Visualizer's 90 Hz). The rebind requires the same refresh rate, so the pacer is only paused and resumed, never
  reconfigured. The display-power suspension (`QuickFramePacer.power_suspended`) stays its own owner's: the rebind
  clears only what the loss set.
- **B1: no rebuild.** The reconcile records the new signature and emits no `monitors_changed` when no live display's
  facts changed. AUTO-PAUSE's return check (decision 19) moves from `monitors_changed` to a new edge the reconcile
  emits on every settled change, rebuild or not (`screens_settled`), so a display back without a rebuild is still
  seen.
- **B2: identity first, not a relabel.** The generation keeps its labels. Every live path that resolves an authored
  monitor number does so through the binding's identity to the live unit with that screen key, never through the
  current Qt index. Then B2 is B1. This needs an audit of every live number-to-display path (live Settings apply,
  widget and Visualizer routing, CUSTOM bindings, context menu labels, and the primary flag's readers). Each converted
  path gets a test that routes correctly after a shift. Until the audit is done, B2 keeps the rebuild.
- **Linux**: Qt's own screen edges drive every case, so the same path serves Linux (no platform probe).

## 6. Phases and proof

Each phase is its own box in `Soak_Followups.md` and its own narrow commit, `[~]` until its proof passes. Proof runs
in the hidden harness (never a visible window; `tests/_invisible_windows.py` where a shown window is unavoidable).

1. **Reversible quiesce and rebind (A).**
   - The generation number and the identities of the manager, runtime, window, scene root, widget hosts and Visualizer
     owner survive a binding loss and the same key's return inside the grace, in both directions.
   - A return past the grace, or with a changed geometry, DPR, refresh rate or index, runs the replacement, and the log
     says rebuild.
   - Another display's frames keep flowing through the drop (frame counter, hidden host).
   - A hidden-host capture after the return matches one before, through the reveal's fade.
   - The pacer's configuration is unchanged and its resume is the loss's own.
   - Decision 19's pause and return still hold.
2. **B1.** An unselected display added or removed after the live ones leaves the generation number and every owner's
   identity alone, and AUTO-PAUSE still sees a return.
3. **B2 audit, then B2.** The audit's list first (a static test pins that no live path maps a number through a Qt
   index), then the conversions, then the MSI-before-TV removal leaving the generation alone with a live Settings edit
   routed to the TV.

At each landing, `Docs/Contracts.md` → Runtime replacement and monitor topology is rewritten to the new rule ("a
selected display's drop and return inside the grace, and an unselected display's change, keep the generation"), and
`Docs/Architecture/Compositor_Architecture.md`'s topology passage with it.

**Physical evidence**: the TV's nightly power-on and the MSI's power-off happen on this machine every day. The next
soak's log must show `[DISPLAY][RETARGET]` for them and no `[DISPLAY][REBUILD]`; until it does, each phase stays `[~]`.

## 7. Stop and reassess

The guardrail's triggers that bear here:

- a stale generation able to publish or reveal;
- resource ownership that cannot be explained after the hide and show;
- a fallback that silently becomes the owner.

Also stop if the rebind needs any change to pacer configuration, swap interval or refresh: that case is a rebuild by
definition.
