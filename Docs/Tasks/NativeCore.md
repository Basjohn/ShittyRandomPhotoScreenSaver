# Close worker and native substrate gaps through N3

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The open remainders of the native core (item 8b): one C++ core for everything drawn, Vulkan by default and OpenGL the
fallback. Left are remainders of the worker, N0's decisions and proofs, the end of the old OpenGL stage, leftovers of N2
and N2b, and the N3 3D substrate (capture cost, trigger handling, lifetime and device loss). The global order is the
live plan's.

## Index

- [Item 8b. The native core: one C++ core for everything we draw; Vulkan the default,
  OpenGL…](#item-8b-the-native-core-one-c-core-for-everything-we-draw-vulkan-the-default-opengl-selectable)
  - [Standing rules of this item (not boxes)](#standing-rules-of-this-item-not-boxes)
  - [P2 remainders (the worker is the default; none of these holds N0 to N2
    open)](#p2-remainders-the-worker-is-the-default-none-of-these-holds-n0-to-n2-open)
  - [N0. Decisions, contracts and proofs (design and harness only; can start
    now)](#n0-decisions-contracts-and-proofs-design-and-harness-only-can-start-now)
  - [N1. Every shader portable: done; what is left of the old
    stage](#n1-every-shader-portable-done-what-is-left-of-the-old-stage)
  - [N2. The substrate's 2D half and Spectrum (C++)](#n2-the-substrates-2d-half-and-spectrum-c)
  - [N2b. The background layer, natively, and the first full
    rehearsal](#n2b-the-background-layer-natively-and-the-first-full-rehearsal)
  - [N3. The 3D substrate core (C++; harness scenes, no mode
    yet)](#n3-the-3d-substrate-core-c-harness-scenes-no-mode-yet)

### Item 8b. The native core: one C++ core for everything we draw; Vulkan the default, OpenGL selectable

**Context**

- Decisions with their reasons: `Docs/Future_Work/Native_Core_P3_Decisions.md` (D1 to D11 decided) and
  `Docs/Historical_Work/Graphics_Backend_Decision_2026-11-05.md` (its 12 Nov addendum says what is superseded).
- Records: P1 `Docs/Historical_Work/Native_Core_P1_Spike.md`; P2 `Docs/Future_Work/Native_Core_P2_Engine_Design.md`;
  attribution baseline `tools/baselines/overhead/2026-11-11_4658981b.json`.
- N0 to N3 are done but for the leftovers below, in their tracks (modes, background, primitives); a track's own listing
  is not a schedule.

#### Standing rules of this item (not boxes)

- Owned elsewhere: `Docs/Reference/Primitives.md` section 1 (when a port is done, primitives proved on their own
  harness, dormancy at rest, the preset test ban) and `Docs/Guides/Native_Port_Playbook.md` (the checklist and the
  standard proof).
- The native module is compiled only by the GitHub workflow (operator, 12 Nov; handbook section 8): an agent commits,
  the lead pushes its branch and runs the build.
- The shared 3D architecture is built inside this item, never afterwards and never twice (operator, 12 Nov: "definitely
  put in the 3D work needed into the native work plan, in detail and order").

#### P2 remainders (the worker is the default; none of these holds N0 to N2 open)

- [ ] Make the framed-view negative control independent of presentation timing
  (`test_visualizer_owner_engine_worker.py::test_the_framed_view_the_worker_tick_reads_follows_the_owners_controller`).
- [ ] A target that never reveals: decide the bound (the existing loop can retry every six seconds), including
  stopping a failed owner's runtime on a refused reload.
  - [ ] Implement the bound at the owner.
  - [ ] Guard test with a negative control on today's loop.
- [ ] Bubble owner: define Random Group Drift's guarantee before retuning or asserting alignment
  (`test_bubble_reactivity.py::test_group_drift_aligns_non_swirl_bubble_motion[random-x]` depends on the draw).
- [ ] Neon Lake's driver memory at its first draw (`private_other`, about +280 MB committed, mostly not resident)
  is not attributed: read GPU allocations around the first draw.
- [ ] P2-C1 remainder (closeout section 2): a failed high-water admission preserves the last good frame without
  silently changing the worker path; the load part only after the operator's yes.
- [ ] P2-C2 remainder: leases and holds release exactly once across Settings, mode switches, worker death, a
  failed reload and a Visualizer-off run; one worker and mapping at most, no worker cost while disabled.
- [ ] M5 remainder: measure the Studios and the post-failure fallback separately (the in-process and worker laps
  show a first-visit GPU high-water step, not growth).
- [ ] L3 remainder: `collect_ms` with the displays on and under load (the one live reading, 13.5-21 ms over four
  processes, was taken with the displays asleep and the Visualizer parked).
- [ ] L4 residual: a blocked cadence thread fails its session closed at the worker's heartbeat, but the thread
  itself stays in the worker until it returns.
- [ ] **"Visualizer swaps are pretty bad into 3D modes (they fade back in long before they are ready to show frames)"**
  (operator, 22 Nov). Built since 30 Nov: the fade-in starts on the incoming mode's first drawn frame
  (`_reveal_waits_for_renderer`). Left: until then the outgoing mode holds (fade, never vanish); today it is hidden
  before the wait. The item holds one program and the engine changes over at once, so holding needs the incoming mode
  made ready before that change, and that comes first (plan audit, 27 Dec). Meanwhile the outgoing mode goes on living
  to the music: a last picture that stands still for ten seconds looks like a hang. The card's "Preparing" line shows
  over it. Proof on Display 1, no load: one frame-by-frame capture of a swap into the worst 3D mode (Neon Lake), no
  faded-in empty or partial frame; control: the old start-on-swap. The way there: N5.2g's field-job machinery (off-frame
  preparation with a ready edge).
- [ ] D5 device loss, point 5: the bound (a second loss within 3,600 presented frames parks the Visualizer on that
  window and remembers the failed start) is decided and not built; the core only counts losses
  (`native/core/src/host_adapter.cpp`, `device_losses`). Belongs with N3.6.
- [ ] D1 liveness: the reader keeps `copies_started` and `copies_finished`; no product code reads them, so a reader
  stalled inside a copy is not reported.
- [ ] D3 point 2: the frame slot is still sized with the drift geometry that now travels in the arena
  (`core/visualizer_engine/frame_capacity.py`). Shrink it, or say why it stays.
- [ ] D4: the drift pair check runs only in the harness (`eb_core_check.py --rounds readback`); the product program
  leaves it out (`rendering/native/extruded_bubble_program.py`), so a device whose compiler drops `precise` is not
  reported. Decide: run it once at warm-up, or accept it.

#### N0. Decisions, contracts and proofs (design and harness only; can start now)

- [ ] **First the lead decides whether this is still wanted** (plan audit, 27 Dec). D5.5 (12 Nov) moved the camera to
      take Python off the render thread; it has left that thread since, and stands cached in the value owner. A worker
      is always one step behind a card that is being resized, so the test "resize edge" below would hold the picture
      still during the drag. The lead leans to closing it but for its last box, one function for the renderer and the
      test.
- [ ] N0.4's remainder (D5.5 points 2 and 5): the worker's tick calls `widgets/spotify_visualizer/framed_view_camera.py`
  (today Waveform's native value owner calls it, `implementations/waveform_ribbon.py`) and publishes the finished camera
  in the mode's native schema; the renderer stops building one.
  - [ ] D5.5's test "one owner": no perspective or tangent construction in the native sources or schemas (negative
    control: `tan(fov / 2)` added to a core file).
  - [ ] D5.5's test "resize edge": the packet carries the extent its camera was built for; a frame whose stamp
    differs from the target holds the previous frame (negative control: ignore the stamp, a stretched frame).
  - [ ] Waveform's oracle in `tests/test_framed_view_camera.py` (`_renderer_waveform`) restates the renderer's
    expression: make the renderer and the test call one function, as Extruded Bubble's `parameter_camera` is.
- [ ] Offline Waveform hosts lost their pulse span with N0.4: a controller with no framed view gives `card_span`
  None and the fixed grid (`core/waveform_ribbon_dynamics.py:979,1057,1441`). The driver, the Studio and the foundry
  set one; these do not: `tools/visualizer_replay/waveform_ribbon_motion_audit.py`, `waveform_ribbon_signal_audit.py`,
  `waveform_ribbon_breathing_probe.py`, `tools/labs/waveform_ribbon_recorded_input.py`, `engine_worker_gate.py`,
  `live_engine_gate.py`, `live_engine_cost.py`. Before item 2's reactivity work uses them again:
  - [ ] One helper beside `configure_offline_controller` sets the framed view of the card a host models
    (`resolve_framed_view`); each host above calls it (the worker gates send it as `VIS_SET_VIEW`).
  - [ ] Guard: a Waveform tick in each of those hosts has a view span (negative control: today's hosts have none).
- [ ] N0.6 D6's proof (the record is in `Docs/Historical_Work/Native_Core_P3_Decisions_History.md`, "From D6"; evidence
  `.artifacts/evidence/native_core/n06/`). The validation layer (Khronos's Windows build) is given to the harness
  process alone with `--layer-path`: no registry entry, nothing persistent. Validation is clean apart from Qt's own
  defects B and D, each excused only by its id, text and Qt caller, and only where the harness cannot avoid it
  (`native/core/python/vk_validation.py`; owners in `Native_Core_N06_N07_Qt_Facts.md` section I); defect C is avoided by
  priming targets and never excused. Owed:
  - [ ] A Qt 6.12.1 native-mode check on Display 1 (1B.14's D1 session) with the explicit validation layer. Runtime
    pins, venv and module are upgraded; no bump or build is pending. Host/composite receipts:
    `.artifacts/evidence/native_core/n2_2/20261201_qt6121_host/`, `n2_4/20261201_qt6121_composite/`. Settings runs
    without the layer do not close it; compare reactivity through `Visualizer_Proofs.md` section 4, never
    restamp or recapture.

- [ ] N0.7 remaining Qt 6.12 checks (the rest of 6.12 is researched in `Docs/Future_Work/Qt_6_12_Gains.md`; qtbase and
  qtdeclarative `changes-6.12.0` were unreachable, so the threaded render loop, layers, D3D12/DirectComposition and the
  Windows platform plugin are unread there):
  - [ ] The handoff probe's inherited-state assertion was narrowed from Qt's whole sync to the item's
    `updatePaintNode` (its test, `test_qtquick_native_texture_handoff_gl.py`, is gone) on the statement that Qt 6.12's
    own sync resets the array-buffer binding; no control shows it. Add the control: a sync in which the adopting
    code does nothing, GL state read before and after. If the binding still changes, record it as Qt's; if not,
    restore the whole-sync assertion.
  - [ ] Text: DirectWrite now reads a font's GASP table to choose antialiasing. Compare text crops (a widget title
    and body text, the Settings dialog via the offscreen render route) before and after; a visible change in
    weight or crispness is recorded and judged by the lead.
  - [ ] QML required properties now fail instead of building silently: grep every run's log for "required
    property" and QML component errors (the next D1 run and the next hidden-window test run); each hit is fixed at
    its component.

#### N1. Every shader portable: done; what is left of the old stage

Every shader the product draws is the native core's. The Python OpenGL stage, now `tools/gl_reference/`, is drawn by no
product path: labs, reference tools and tests read it. **`rendering/quick/scene3d/` is not that stage:** it holds values
and shader texts the product imports, and nothing in it is deleted as old.

- [ ] The end of `tools/gl_reference/` is item 8 of the core's line in the live plan.

#### N2. The substrate's 2D half and Spectrum (C++)

**Context**

- Order inside N2 (the numbers stay stable for the documents that cite them): N2.1 to N2.4, N2.6, N2.7, N2.5, then N2.8.
- Leftovers (N2.2, N2.4, N2.5, N2.9, N2.8):
  [Parked](Parked.md#native-core-leftovers-n24-to-n57c-item-8b-keeps-one-verdict-line-each).

#### N2b. The background layer, natively, and the first full rehearsal

**Context**

- Leftovers (N3.8, N5.7b, N5.2a, N5.7c):
  [Parked](Parked.md#native-core-leftovers-n24-to-n57c-item-8b-keeps-one-verdict-line-each).

#### N3. The 3D substrate core (C++; harness scenes, no mode yet)

**Context**

- Numbering kept stable for the documents that cite it: N3.5 (per-pass GPU timing) moved to N2.6, and N3.8 (the job
  service) is built in N2b, where its first job (a photo's upload) is needed.

**Open work**

- [ ] N3.1b The four-sample capture cost on Vulkan (D14 point 13). At 4K Vulkan's 4x minus 1x is 0.58 ms against the
  Python path's 0.41 (OpenGL 0.45 is within noise, accepted); `cost_parts` puts about 0.5 ms of it in the capture step
  at four samples against 0.08 ms single-sampled, and cannot split it further. The load-op fast clear is rejected
  (D14 point 12): do not retry it.
  - [ ] Per-run GPU timing inside a content: the GPU timer's scopes around each run of passes on a scene target, each
    core resolve (nearest, and QRhi's resolve at a run's end) and each capture, opt-in with the timer (no queries and
    no work when it is off: `core/diagnostics` rule), reported per scope in the content's state and the frame trace;
    a GPU-free test of the scope list and a harness check that the scopes sum to the surface's time within 5%.
  - [ ] Locate the capture step's 4x cost on Vulkan at 4K on a quiet GPU (`nvidia-smi` recorded with the figures) by
    scope (the nearest pass reading the multisampled D32F, the depth's layout switch before the second run, the second
    run's load of the multisampled attachments, the second colour resolve), each candidate with a harness control that
    removes it, then fix what the scopes show: if Vulkan's 4K 4x minus 1x reaches the Python path's or below with exact
    parity and clean validation, done; otherwise the figure and cause go to the lead with the operator's look question
    (4K defaulting to fewer samples).
- [ ] N3.3 leftovers: checkpoint audit 5's findings left to the plan
  (`git show 66e64a363:Docs/Future_Work/Checkpoint_Audits_Nov15.md`, "Checkpoint audit 5") (still open in source):
  - [ ] L2, a trigger consumed by a record that dispatches nothing: `ModeContent::decideDispatches` advances
    `lastTrigger`, `dispatches` and the fresh key before `recordCompute` may skip the entry (no pipeline, a group count
    of 0, groups past the device's limit). Decide the groups and the pipeline in `decideDispatches` and advance only an
    entry that dispatches; proof: a field-triggered stateful entry whose named group count is 0 for one record keeps
    that record's step for the next, control on the pre-change module.
  - [ ] M3's draw-side form: one render pass reading a storage buffer two ways (as `storage` and as `instance_from` or
    `indirect`, in one draw or two draws of a run) is admitted, and QRhi keeps one access a resource a pass. Refuse it
    at admission with the reason (or split the run), proved under validation with shader accesses on.
- N3.4 Transparency and post-processing (D17) is built; what remains is non-blocking (operator, 16 Nov).
  - At Qt upgrades, recheck the private QRhi outside-pass `beginExternal`/`endExternal` contract against Qt source.
- [ ] N3.6 Lifetime: lazy creation on first use, release at retirement and at a mode switch, device loss rebuilt
  from the last packet, every state combination a pipeline built ahead and warmed gradually (Qt's pipeline cache
  file on Qt's pipelines; the core's own cache for raw ones); the working-set and GPU-memory readings of the P2
  audit rerun on it. On a lost device the Vulkan backend's `VK_EXT_device_fault` detail (vendor fault codes and
  addresses, Qt 6.12) is logged once, so a lost device on a user's machine is diagnosable. The pipeline cache,
  device-loss and release-timing designs are built (research N3 sections 10 to 12; R-268 for the `qqpc_vulkan` file).
  Open from checkpoint audits 11 and 12 (`git show 5aef6ee6d:Docs/Future_Work/Checkpoint_Audits_Nov21.md`):
  - [ ] Audit 12's one gap worth a check: Sphere's silhouettes after a resize and after a forced device loss. Only
        Sphere clears a target's depth between passes; the code reads right, but no hardware round covers it.
  - [ ] A real loss injection cannot reach: on a really lost device Qt's own renderer rebuild may fail and retry
    without the scene-graph invalidation the replacement listens for, so no replacement is made. Mesh readiness, M1, M2
    and L2 are proved at ABI 50 (`native_core/n3_6/20261129_order2_abi50/`).
  - [ ] The window record reads Qt's QRhi device as 0 right after a threaded-loop re-initialisation: read it at the next
    frame (C++, next ABI round), then restore `device_loss_check`'s `qrhi_rebuilt_on_the_new_device` check.
  - [ ] `host_check.py`'s window round puts its invisible window on the default screen: use a secondary screen or skip
    with that reason (never Display 0).
  - [ ] M3: one rebuild round crosses a loss on one mode (storage program, scene target, bloom, meshes); each frame
    after the loss equals the frame before it.
  - [ ] L1, L3, L5, L6: `device_loss_check.py` proves no core wrapper is live after `sceneGraphInvalidated` (wrappers
    retire before their QRhi); a failed cache-file commit is a reported skip ("some writer wins"), with the real-blob
    round trip once the job QRhi's first pipeline or the first raw `VkPipelineCache` exists; at each Qt upgrade recheck
    `QQuickRenderControlPrivate::resetRhi` against Qt source; the parent box's lazy creation, mode-switch release,
    gradual warm-up and P2 working-set rerun stay open. OpenGL windows get no `qqpc_opengl` cache file either (R-268's
    side finding; left for NF).
- [ ] N3.7 The orientation and quarter-turn contract (the scene frame's rotation in the composite) and the
  Expanded Visualizer's display-size targets at 4K (the M6 budget).
