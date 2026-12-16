# Close worker and native substrate gaps through N3

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist for the native core (item 8b): one C++ core for everything drawn, Vulkan by default and OpenGL
selectable. Its context lists the decisions and records, and its standing rules say the native module is built only by
the GitHub workflow. The open work is the remainders of the worker, N0 decisions and proofs, N1 portable shaders, N2 and
N2b, and the N3 3D substrate (capture cost, trigger handling, lifetime and device loss). Section 1's Order is the only
global order.

## Index

- [Item 8b. The native core: one C++ core for everything we draw; Vulkan the default,
  OpenGL…](#item-8b-the-native-core-one-c-core-for-everything-we-draw-vulkan-the-default-opengl-selectable)
  - [Standing rules of this item (not boxes)](#standing-rules-of-this-item-not-boxes)
  - [P2 remainders (the worker is the default; none of these holds N0 to N2
    open)](#p2-remainders-the-worker-is-the-default-none-of-these-holds-n0-to-n2-open)
  - [N0. Decisions, contracts and proofs (design and harness only; can start
    now)](#n0-decisions-contracts-and-proofs-design-and-harness-only-can-start-now)
  - [N1. Every shader portable, in the existing OpenGL renderer (no C++; can start
    now)](#n1-every-shader-portable-in-the-existing-opengl-renderer-no-c-can-start-now)
  - [N2. The substrate's 2D half and Spectrum (C++; `native/spike_p1` stays evidence, never
    a…](#n2-the-substrates-2d-half-and-spectrum-c-nativespike_p1-stays-evidence-never-a-shipped-renderer)
  - [N2b. The background layer, natively, and the first full
    rehearsal](#n2b-the-background-layer-natively-and-the-first-full-rehearsal)
  - [N3. The 3D substrate core (C++; harness scenes, no mode
    yet)](#n3-the-3d-substrate-core-c-harness-scenes-no-mode-yet)

### Item 8b. The native core: one C++ core for everything we draw; Vulkan the default, OpenGL selectable

**Context**

- Decisions with their reasons: `Docs/Future_Work/Native_Core_P3_Decisions.md` (D1 to D11 decided) and
  `Docs/Future_Work/Graphics_Backend_Decision_2026-11-05.md` (its 12 Nov addendum says what is superseded).
- Records: P1 `Docs/Historical_Work/Native_Core_P1_Spike.md`; P2 `Docs/Future_Work/Native_Core_P2_Engine_Design.md` (its
  audits and closeout are in git history); attribution baseline `tools/baselines/overhead/2026-11-11_4658981b.json`.
- Research outside the repository: `D:\Temp\Scratch\SRPSS\research\20261112\native_core_capability_matrix.md` (which
  mode uses what) and `native_core_qrhi_gaps_and_conventions.md` (every OpenGL dependency with its routes; the
  conventions).
- Order: section 1's Order is the only global order. N0 to N3 are done but for their leftovers; the boxes below sit in
  their tracks (modes, background, primitives), and a track's own listing is not a schedule.

#### Standing rules of this item (not boxes)

- Owned elsewhere: `Docs/Reference/Primitives.md` section 1, rules 1 to 8 (when a port is done, primitives proved on
  their own harness, high and low potential, no new 3D primitive in the Python renderer, the preset test ban, dormancy
  at rest, the OpenGL-twin rule, the old S3D ids) and `Docs/Guides/Native_Port_Playbook.md` (the port checklist and the
  standard proof).
- The protected clip and background commits (ce07b991, 07486d83, 985b9d53) are not retuned while the Python path
  lives; the native background must measure no worse than them before it replaces them.
- The native module is compiled only by the GitHub workflow (operator, 12 Nov; handbook section 8; N0.9): an agent
  commits, the lead pushes its branch and runs the build, the agent never starts one. Frozen builds stay the lead's.
- The shared 3D architecture is decided and built inside this item, never afterwards and never twice (operator,
  12 Nov: "definitely put in the 3D work needed into the native work plan, in detail and order"); the Python substrate
  it ports is inventoried in `Docs/Reference/Scene3D_Resources.md` ("Shared Scene3D capability inventory").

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
  (operator, 22 Nov). Obey the fade: the incoming mode's fade-in starts on its first drawn frame (a completion edge from
  the renderer, Python and native alike), never on the swap; until then the outgoing mode holds (fade, never vanish).
  Proof on Display 1, no load: one frame-by-frame capture of a swap into the worst 3D mode (Neon Lake), no
  faded-in empty or partial frame; control: the old start-on-swap. Later helper:
  N5.2g's field-job machinery (off-frame preparation with a ready edge) to warm the incoming mode before the swap.

#### N0. Decisions, contracts and proofs (design and harness only; can start now)

- [ ] N0.4's remainder (D5.5 points 2 and 5): the worker's tick calls `widgets/spotify_visualizer/framed_view_camera.py`
  (today only its test calls it) and publishes the finished camera in the mode's native schema; the renderer stops
  building one.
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
- [ ] N0.6 D6's proof (the record is D6's "As proved" in the decisions document; evidence
  `.artifacts/evidence/native_core/n06/`). The validation layer (Khronos's Windows build) is given to the harness
  process alone with `--layer-path`: no registry entry, nothing persistent. Validation is clean apart from Qt 6.12.0's
  own defects A, B and D, each excused only by its id, text and Qt caller (`native/core/python/vk_validation.py`; owners
  in `Native_Core_N06_N07_Qt_Facts.md` section I); defect C is avoided by priming targets and never excused. Owed:
  - [ ] A Qt 6.12.1 native-mode check on Display 1 (1B.14's D1 session) with the explicit validation layer. Runtime
    pins, venv and module are upgraded; no bump or build is pending. Host/composite receipts:
    `.artifacts/evidence/native_core/n2_2/20261201_qt6121_host/`, `n2_4/20261201_qt6121_composite/`. Settings runs
    without the layer do not close it; compare reactivity through `Fast_Reactivity_Baselines.md` section 11, never
    restamp or recapture.

- [ ] N0.7 remaining Qt 6.12 checks (the rest of 6.12 is researched in `Docs/Future_Work/Qt_6_12_Gains.md`; qtbase and
  qtdeclarative `changes-6.12.0` were unreachable, so the threaded render loop, layers, D3D12/DirectComposition and the
  Windows platform plugin are unread there):
  - [ ] The handoff probe's inherited-state assertion was narrowed from Qt's whole sync to the item's
    `updatePaintNode` (`tests/test_qtquick_native_texture_handoff_gl.py:114-129`) on the statement that Qt 6.12's
    own sync resets the array-buffer binding; no control shows it. Add the control: a sync in which the adopting
    code does nothing, GL state read before and after. If the binding still changes, record it as Qt's; if not,
    restore the whole-sync assertion.
  - [ ] Text: DirectWrite now reads a font's GASP table to choose antialiasing. Compare text crops (a widget title
    and body text, the Settings dialog via the offscreen render route) before and after; a visible change in
    weight or crispness is recorded and judged by the lead.
  - [ ] QML required properties now fail instead of building silently: grep every run's log for "required
    property" and QML component errors (the next D1 run and the next hidden-window test run); each hit is fixed at
    its component.

#### N1. Every shader portable, in the existing OpenGL renderer (no C++; can start now)

- Before any N1 box: list which of these shaders still ship; drop boxes for shaders the native core replaced.
- [ ] The beads at the near plane: D4.4's 1.4 px bound is geometric; check the bead shader's near culling and the
  near layer's defocus before the bound is quoted as visible error.
- [ ] Verify the drift programs through fxc/dxc and the Vulkan backend when the native core first runs them
  (D4.7's self-check reports a compiler that breaks the pairs). Other vendors are best effort, never tested.
- [ ] Side defect: `tools/gl_object_ledger.py:84` records only names a create call returns; objects created through
  out-parameters (`glCreateBuffers(1, arr)` in `scene3d/stream.py`, `population.py`, the defocus targets) are
  invisible to the lifecycle tests: record those too, with a test.
- [ ] Side defect: `waveform_ribbon.py:54` (`0.5*(clip.z/clip.w+1.0)`) and `scene3d_spheres.py:197` assume OpenGL's
  -1..1 depth: route both through `viewDepthFromDepthTexture`/the include before matrices are corrected at upload.
- [ ] Side defect (low): `tests/test_qrhi_texture_formats.py` scans `rendering/` only, by the enum's text, so a format
  QRhi lacks under `widgets/` (its shaders included) or reached through an alias passes. Scan `widgets/` too, with a
  control that plants an `rg16f` image layout there.

- [ ] N1.4's remainder: the eight scene composites in `scene3d/target.py:125-286` (and their oriented forms) keep raw
  `gl_FragCoord` and are never converted: D5.2 replaces them with a texture node.

- [ ] N1.6 Loose uniforms into blocks across the renderer (`qsb` needs blocks), each group pixel-identical in OpenGL
  before and after and with GL calls per frame recorded before and after (fewer calls is a gain today); `.qsb` baked
  for every backend, not `--glsl 460` only; each group leaves the readiness ratchet in the same change. A group whose
  conversion is not pixel-identical inside one dispatch is converted at its port instead. Order: by first consumer on
  the ladder, not N5's order. Remainder (ratchet 12):
  - [ ] Prove new conversions and ports at the widened run set (variants `a` and `b` and, with `--offers`, every Choice
    offer: `tools/conventions_identity.py`, `tests/test_conventions_identity_runs.py`), first parent against merge.
  - [ ] Convert at its port, not here: Extruded Bubble's traced glass.
  - `rendering/gl_programs/lighting.py` belongs to N4.m: it is not a product shader (no `#version`; only its test
    draws it), and a program that includes it converts it (a 3088-byte block, about 3 KB of resources).
- [ ] D5.3's formats service, its one listed use: the scene target's multisampled velocity attachment
  (`scene3d/target.py`; RGBA16F would add 127.5 MiB per 4K display at 4x). Built with the substrate when the scene
  target ports (N3), or reconsidered if N1.8's resolve-first rule removes the multisampled velocity. Lead's ruling
  (RG16F does not exist in QRhi: two R16F attachments, a nearest per-sample velocity resolve on both backends): moved to
  `Docs/Future_Work/Native_Core_QRhi_Research_N3.md`, "Lead rulings moved from `Current_Plan.md`".
- [ ] D5.6 row 13's control was not run: fill the widened targets' unused channels with non-zero values in a test, so
  a consumer that reads them fails (the scan and source checks show only `.rg`/`.xy`/`.rgb` reads today).
- [ ] N1.8 Per-sample multisample reads (`sampler2DMS`, `gl_SampleID`): each use resolves first and reads the
  resolve, with stills before and after; a use that cannot is listed for D5.3's per-sample service with the
  reason. The uses (D5.6 rows 7 and 15), one step each:
  - [ ] The composites' shader average over samples (`scene3d/target.py`, `_RESOLVE_GLSL`).
  - [ ] The per-sample OIT composite (`_OIT_RESOLVE_SAMPLES_FRAGMENT`, `gl_SampleID`).
  - [ ] The shaft source (`scene3d/shafts.py`, `_DOWNSAMPLE_SAMPLES_FRAGMENT`).
  - [ ] The background capture's nearest depth over samples (`_BACKGROUND_SAMPLES_FRAGMENT`; Extruded Bubble's
    refraction: the A/B of D5.6 answer 3).
- [ ] Waveform Ribbon hard-codes 4 samples (`rendering/quick/scene3d/waveform.py:381`) and the Oscilloscope 1:
  route both through the scene's sampling owner (N3.1 ports one owner, not three sources).

#### N2. The substrate's 2D half and Spectrum (C++; `native/spike_p1` stays evidence, never a shipped renderer)

**Context**

- Order inside N2 (the numbers stay stable for the documents that cite them): N2.1 to N2.4, N2.6, N2.7, N2.5, then N2.8.
- Leftovers (N2.2, N2.4, N2.5, N2.9, N2.8): Backlog section, "Native core leftovers".

#### N2b. The background layer, natively, and the first full rehearsal

**Context**

- Leftovers (N3.8, N5.7b, N5.2a, N5.7c): Backlog section, "Native core leftovers".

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
- [ ] N3.3 leftovers: checkpoint audit 5's findings that D16's "As built after checkpoint audit 5" leaves to the plan
  (still open in source):
  - [ ] L2, a trigger consumed by a record that dispatches nothing: `ModeContent::decideDispatches` advances
    `lastTrigger`, `dispatches` and the fresh key before `recordCompute` may skip the entry (no pipeline, a group count
    of 0, groups past the device's limit). Decide the groups and the pipeline in `decideDispatches` and advance only an
    entry that dispatches; proof: a field-triggered stateful entry whose named group count is 0 for one record keeps
    that record's step for the next, control on the pre-change module.
  - [ ] M3's draw-side form: one render pass reading a storage buffer two ways (as `storage` and as `instance_from` or
    `indirect`, in one draw or two draws of a run) is admitted, and QRhi keeps one access a resource a pass. Refuse it
    at admission with the reason (or split the run), proved under validation with shader accesses on.
- [ ] N3.4 Transparency and post-processing (D17): source/proof complete; remaining investigation is non-blocking
  (operator, 16 Nov). Consumers retain their own parity, lifecycle and measured-cost requirements.
  - At Qt upgrades, recheck the private QRhi outside-pass `beginExternal`/`endExternal` contract against Qt source.
- [ ] N3.6 Lifetime: lazy creation on first use, release at retirement and at a mode switch, device loss rebuilt
  from the last packet, every state combination a pipeline built ahead and warmed gradually (Qt's pipeline cache
  file on Qt's pipelines; the core's own cache for raw ones); the working-set and GPU-memory readings of the P2
  audit rerun on it. On a lost device the Vulkan backend's `VK_EXT_device_fault` detail (vendor fault codes and
  addresses, Qt 6.12) is logged once, so a lost device on a user's machine is diagnosable. The pipeline cache,
  device-loss and release-timing designs are built (research N3 sections 10 to 12; R-268 for the `qqpc_vulkan` file).
  Open from checkpoint audits 11 and 12 (`git show 5aef6ee6d:Docs/Future_Work/Checkpoint_Audits_Nov21.md`):
  - [ ] Audit 12, small and none failing today: no hardware round covers a resize or a device loss on a target that
        clears its depth between runs; that clear and the load prime share one counter, so the depth-prime control
        cannot tell them apart; a missing `depthClearTarget` falls back to a plain run without a reason
        (`mode_content.cpp`); a swap that differs only by such a clear rebuilds the whole target. Take them with the
        next ABI round.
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
