# Project Overview

SRPSS is a Windows screensaver, a Dashboard and, in work, a music player: multi-display image presentation, accelerated
transitions, a high-fidelity multi-mode visualizer, configurable runtime overlays and durable settings. Linux runs the
same source (`Spec.md` → Platforms; `Linux_Plan.md`).

## Accepted architecture

```text
one selected physical display
-> one QuickDisplayRuntime
-> one standalone threaded QQuickWindow
-> one retained Quick scene
-> the native core's inline items for the background, transitions and visualizer (Vulkan; OpenGL selectable)
-> retained Quick ordinary widgets / CUSTOM / auxiliary pixels
```

Settings, providers, persistence, media/business orchestration and logical runtimes remain Python/QWidget where
appropriate.

The old `DisplayWidget` / QRhiWidget / `GLCompositorWidget` physical path was removed after caller proof. It is not
rollback architecture, a supported fallback, or something agents should reconstruct to satisfy stale tests.

## Current project position

The Qt Quick runtime is operator-accepted and is the sole production presentation authority.

- Active product/bug work lives only in `Current_Plan.md`.
- Persisted-input compatibility/schema-migration bridges are documented as architecture in
  `Docs/Architecture/Persisted_Input_Compatibility.md` (user-data protection, horizon-gated). Caller-dead residue is
  deleted outright, not parked in a register.
- Deferred product experiments live in `Future_Work.md`.
- Durable failed-method and regression history lives in `Docs/Historical_Bugs/`.
- Superseded implementation decompositions are source-control history, not live documentation.

Python 3.14 source and focused migration/audio/cache repair gates are accepted. Builds run only on GitHub
(`Docs/Guides/GitHub_Remote_Build.md`) and only by the lead, never a subagent: native core modules as often as useful, a
full frozen product or installer build only when the operator calls for one or the proof cannot be had otherwise. No
local frozen builds. Performance/freshness changes are evidence-gated and symptom-driven. Measure a change against its
own parent commit and use `Docs/Guardrails/Performance_Optimization_Contract.md` for the current admission criteria;
checkpoint sequencing belongs in the active plan.

## Current feature-extension boundary

FEEDS is an active product family whose retained cards are owned by the canonical feed catalog and share one bounded
transport/parser/cache/runtime path. CUSTOM cards accept feed or website addresses; NEWS categories merge vetted
no-signup publisher feeds. The implemented contract, invariants and remaining physical acceptance live in
`Docs/Reference/Feeds.md`.

Games You Follow and the independently enabled master-volume/mute OSD are implemented ordinary retained Quick widgets.
Their current source, cache, presentation and lifecycle requirements live in `Docs/Reference/Steam_Games_You_Follow.md`
and `Docs/Reference/System_Volume_OSD.md`; they do not need a new presentation stack, Settings authority or
implementation queue. `Current_Plan.md` contains only currently active work. New transitions instead enter the canonical
transition registry/host with lazy, self-contained implementations rather than a second experimental runtime.

## Visualizer geometry

Visualizer identity is registry-driven. Each descriptor declares shell/clip policy, viewport-resize capability and lazy
runtime/renderer/Settings wiring; membership is not duplicated here as a fixed count. Carded and frameless modes share
the current scale/extent ownership model through their declared policies. Experimental admission is a descriptor/default
state, not a second renderer architecture.

```text
wheel/corners -> uniform scale
left/right    -> viewport width
top/bottom    -> viewport height
```

Bubble is included and its capability policy is no longer an accepted place to hide a reflow defect. Committed runtime
viewport truth is distinct from the temporary CUSTOM working override. Viewport changes reconfigure the spatial domain
while preserving the stored Bubble references (`Docs/Guides/Fast_Reactivity_Baselines.md`); they never stretch finished
pixels or redefine simulation cadence.

**Visualizer preservation rule:** wide/tall adaptation may not globally compress Bubble renderer-facing head radius,
already-normalized Ghost/history displacement, or another mode's authored musical response/freshness. If an extreme
full-expansion visual tail is too large, fix only that proven tail. Audio analysis remains one persistent newest-source
serial lane with retained DSP state; performance work may not lower authored cadence or increase visible staleness.

Visualizer modes with a registered Studio adapter are authored in the reusable in-process Qt Quick Studio opened from
their Settings Custom body; it previews the production path and saves through Settings
(`Docs/Reference/Visualizer_Studio.md`).

## Ordinary widget pattern

Ordinary family QML owns painted internal reflow. The selected Edit overlay reads retained semantic targets and their
actual mapped paint; the single CUSTOM owner owns geometry, Undo and persistence. Repeated-content families may use one
semantic block (System Stats metric stack) or representative painted targets (Friend Pulse rows/grid). A role list never
observes changing dimensions, visibility or provider data just to describe an unchanged role: the selected delegate
reads live bindable normalization and transform state. This prevents delegate retirement mid-drag without creating a
normal-runtime observer or second layout authority.

```text
canonical settings/capability
-> neutral runtime/backend owner
-> coherent accepted state
-> stable presentation model
-> retained family QML
-> OrdinaryWidgetPresentationHost
-> one shared CUSTOM/session geometry authority
```

Uniform whole-card scaling remains the default normalization contract for new ordinary widgets. Families that genuinely
benefit from presentation reflow may opt into the shared `content_extent` side-axis contract instead of inventing local
resize persistence: side handles change a logical content box, corners/wheel keep one uniform outer transform, family
policy may supply bounded logical side-drag floors, and Restore Size returns to separately retained authored geometry
without changing CUSTOM X/Y/display or waking non-CUSTOM stacking. Admission is descriptor-owned per family; consult the
current widget runtime descriptors rather than maintaining a fragile exhaustive consumer list here. Every FEEDS card is
a current two-axis consumer through the shared family descriptor. This is an extension of the same normalization/session
architecture, not a second layout system.

Provider/runtime lifetime remains independent from pixels. Shared owners use real consumer cardinality; lazy Settings
family bodies and retained presentation wrappers must invalidate queued UI work and clear retained QObject references
before retirement. Dormant families must not keep provider/backend/sampler work alive merely because Settings metadata
or common Quick infrastructure is imported.

Successful caches are last-good evidence, not leases. Freshness decides whether refresh is due and whether presentation
is labelled cached/stale; age alone never makes a coherent cache unusable. Refresh failure therefore preserves the last
accepted cached experience until explicit user/account/cache reset, schema rejection/corruption, or a proven identity
change invalidates it.

## Retired-path policy

Do not rebuild caller-dead QWidget/compositor presentation for compatibility or test convenience. The retained Qt Quick
scene is production authority; any surviving old-path residue must have an explicit current caller or be deleted. Real
persisted-data compatibility is described in `Docs/Architecture/Persisted_Input_Compatibility.md` and may remain only as
a one-way input migration into current authority.
