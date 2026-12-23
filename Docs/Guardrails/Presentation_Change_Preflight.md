# Presentation / Cadence Change Preflight

Read before changing physical presentation, visualizer delivery, cadence or render-state ownership.

## Accepted architecture

```text
one display
-> one standalone threaded QQuickWindow
-> one retained scene

VisualizerLogicalRuntime
-> sole authored visualizer cadence
-> latest bounded state
-> Quick presentation
```

Legacy `DisplayWidget`/QRhiWidget/`GLCompositorWidget` physical presentation is retired and absent from production. It
is not rollback architecture, a test convenience fallback or a continuity path. Do not rebuild old pixels to satisfy
stale harnesses.

## Rejected

- producer display-rate divisor;
- pending-until-paint admission;
- paint/swap acknowledgement;
- catch-up replay;
- source/event decimation;
- per-frame generic Future/task submission for Visualizer audio analysis;
- separate visualizer presentation surface;
- GUI recurring timer as visualizer simulation owner;
- per-mode visualizer logical clocks;
- `QQuickWidget` runtime presenter;
- old compositor/software presenter fallback;
- broad second native/C++ physical-presenter architecture;
- anisotropic stretching in place of visualizer viewport reflow.

## Visualizer geometry preflight

Do not collapse these operations:

```text
wheel / corner handles -> uniform_visual_scale
left/right edge        -> viewport width
 top/bottom edge       -> viewport height
```

Every registered mode must remain viewport-resize-capable through its declared policy. CARD + CARD_INTERIOR modes use
the shared card geometry contract; FRAMELESS + VIEWPORT_RECT modes use their frameless viewport policy. Bubble viewport
changes are spatial configuration and remain subordinate to the stored Bubble references
(`Docs/Guides/Fast_Reactivity_Baselines.md`); they are not grounds for algorithm/cadence retuning.

R-69 is a hard preflight veto: do not make wide/tall geometry look tidier by globally shrinking authored response
amplitude, Bubble head radius, motion or already-normalized Ghost/history displacement. Apply the same principle to
every mode. Extreme-tail polish must target only the proven visual tail.

## Before changing a renderer

Ask:

1. Is the defect renderer cost, scheduling, logical cadence, geometry or resource ownership?
2. Is the current Quick primitive measured as the limiting factor?
3. Can the change remain inside the one `QQuickWindow`?
4. Does it preserve authored fidelity?
5. Does it preserve one logical clock and latest-state semantics?
6. Are you accidentally preserving an old pixel owner that is caller-dead?
7. If source contradicts a durable destination contract, is this actually missing implementation rather than a doc to
   delete?

## QML traps

Known QML authoring traps that fail without an error. There is no separate QML authoring guide; add a trap here when
one is found.

- **A property named `left` on a `Text`** collides with Item's built-in `left` (its anchor line) instead of declaring
  a new property. The hidden scene's load then **hangs silently** instead of raising: no QML warning, no exception, no
  `Component.Error`. Recognise it by a test or probe that never returns from loading the scene (a hidden/offscreen
  load that stalls where it used to take seconds). Name the property for what it holds (`leftText`, `leftValue`); do
  not reuse a built-in Item property name for your own state.

## What the music player will need from presentation code (operator, 11 and 23 Nov 2026)

**SMP is step 15 of the live plan since 23 Dec 2026:** its audio core is built now, its panels and windows after the
other steps. Until then these bind every change to presentation code as interfaces only; none asks for a player
service, a library, a skin system, a second host or a profile switch today.

The player ([plan 02](../Future_Work/ShittyMusicPlayer/02_ShittyMusicPlayer_Implementation_Plan.md)) will run in two
hosts: inside the compositor on the screensaver and Dashboard builds, and in desktop windows on an SMP profile build
that has no compositor. A change to presentation code must not close that off:

1. The Media widget, Now Playing and the seek bar stay host-agnostic: no reach into the display compositor, the
   image presenter or transition state from inside those components.
2. The Visualizer stays one owner that can be retargeted between hosts and surfaces without a teardown and
   rebuild, and renders correctly at any aspect, thin wide strips included, never outside its border.
3. Edit's handles, guides, snapping, lock glyph and commit / cancel transaction stay reusable components and
   helpers, not code welded to the widget layout owner; a new edit mode is a new owner over its own record that
   uses them, never a flag inside an existing Edit owner ([the hand and the
   record](../Future_Work/ShittyMusicPlayer/Hosts.md#qt-quick-and-the-native-core-only-and-a-drag-that-feels-live)).
4. Custom drawing (the native core included) renders into whatever surface its host provides, with no dependency
   on the image compositor being present.

## Retarget before rebuild (operator, 11 Nov 2026; Current_Plan 1C.2, R-194)

"We do not want teardowns and rebuilds unless absolutely needed. They are a last resort." A change that moves or
re-admits something live (the Visualizer between displays, a widget between hosts, a later SMP surface) answers, before
any code:

1. **Which owner survives?** The logical owner and its state (controller, session, simulation, history, adaptive
   levels, revision counter) are retargeted, never retired and reconstructed. A test pins their identity across the
   move, in both directions.
2. **Which GPU resources really cannot cross?** On Vulkan, the default, none can: every window has a device of its own
   (`native/core/src/vulkan_context.h`). On the OpenGL fallback the windows share one share group
   (`AA_ShareOpenGLContexts`): buffers, textures and programs are valid in every window; VAOs and framebuffers are not.
   History held on the GPU is handed over, never restarted: the core captures it as the source fades out and seeds the
   target with it (`capture_held_history`, `carry_held_history`; N3.9). Everything else is made in the target and
   prepared before the swap (`begin_visualizer_prewarm`), never on its first visible frame.
3. **How does it look?** One fade-through whose midpoint is the move: out where it is, the move at zero opacity, in
   where it lands. No intermediate state shown, nothing vanishes or pops, no empty card.
4. **Can it still end in a rebuild?** A seam that may fall back to a reload or a reconstruction says so in its result
   and is never counted as success; its caller does not report a move that was a rebuild. Never stub the commit a move
   test is about (R-194 hid behind a stubbed `commit_live_custom_layout`).

A teardown remains only where the owning context itself is replaced (a topology change, Settings, classified
corruption), and the change names that case and why.

## Acceptance

Use the relevant subset:

- deterministic/source contract tests;
- visual fidelity/goldens;
- authored scheduler health;
- source freshness/state age;
- physical p95/p99/max gaps;
- 60 Hz + high-refresh behavior;
- multi-display/DPR;
- startup/reveal;
- Settings/recreate/topology;
- CUSTOM Save/Cancel and scale/viewport round-trip;
- the stored Bubble references (L/P) and the T layer whenever Bubble is affected
  (`Docs/Guides/Fast_Reactivity_Baselines.md`, `Docs/Guides/Native_Parity_And_Timing_Proof.md`).

Average FPS alone never closes a presentation gate.

## Additional binding safeguards by subject
These requirements belong to this subsystem. They are not a second global guardrail or a work queue.

### Stop-and-reassess triggers


Stop/reassess when:

- Bubble/Spectrum/another mode loses authored fidelity/reactivity or a stored Bubble reference fails;
- visualizer wide/tall viewport support is replaced by final-pixel anisotropic stretch;
- Bubble is re-gated/exempted from viewport reflow to avoid fixing a viewport ownership or spatial-domain defect;
- source age rises while visuals continue;
- physical p99/max worsens despite prettier averages;
- producer waits for paint/present or second visualizer logical clock appears;
- logical worker mutates GUI/Quick/GPU state;
- valid generation 0 is lost or stale generation/request can publish/reveal;
- resource ownership cannot be explained;
- fallback silently changes presenter/renderer/capability/authored behavior;
- a second accelerated runtime surface appears or `QQuickWidget` is introduced as a presentation shortcut;
- common Quick imports eagerly resolve inactive family backend/runtime trees;
- family port duplicates provider/controller/timer/cache/action authority;
- architecture cleanup casually redesigns working family interaction/visual behavior without product intent.


### Validation and fallback discipline

**Work is to at most be marked `[~] AWAITING VALIDATION` until a log, the operator, or an extremely high-confidence test
proves the required behavior.** Authored code, compilation, source inspection or a plausible mechanism is not `[x]`
product closure by itself. If acceptance depends on physical Windows/Qt/GL/provider behavior, keep the item awaiting
validation until that evidence exists.

Prefer event-owned state and explicit lifecycle edges over polling, debounce timers, periodic probes or speculative
safety fallbacks. Polling is a last resort only when the source genuinely exposes no usable event/notification contract;
even then it must be low-cadence, bounded, observable, and documented as reconciliation rather than primary truth. Never
add a silent fallback that can become the de-facto owner while logs continue to suggest the intended path is healthy.
Any mechanism likely to increase `dt_max`, input latency, main-thread stalls, hidden wakeups, poison/stale ownership or
cadence contention requires explicit evidence before admission.

Programming defects are not reconciliation policy. A broad ``except Exception`` must never turn ``TypeError``,
``AttributeError``, bad call signatures, or other coding defects into an apparently legitimate
teardown/rebuild/fallback. Expected stale/dead/incoherent-owner recovery must use an explicit classified
exception/result owned by that seam. Unexpected defects must be surfaced loudly after any required terminal cleanup so
they cannot silently train the runtime to depend on expensive recovery.
