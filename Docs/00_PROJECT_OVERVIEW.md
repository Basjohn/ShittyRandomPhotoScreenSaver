# Project Overview

SRPSS is a Windows screensaver, a Dashboard and, in work, a music player: multi-display image presentation, accelerated
transitions, a multi-mode visualizer, configurable runtime overlays and durable settings. Linux runs the same source
([Spec](../Spec.md), Platforms). This page is a map only: each subject has one owner.

```text
one selected physical display -> one standalone threaded QQuickWindow -> one retained Quick scene
-> the native core's inline items (background, transitions, visualizer) + retained Quick widgets
```

Settings, providers, persistence, orchestration and logical runtimes are Python.

## Where to go

- What the product does and promises: [Spec](../Spec.md). Owners and mechanics: [Contracts](Contracts.md).
- Presentation architecture: [Compositor](Architecture/Compositor_Architecture.md). Rules before work:
  [Guardrails](Guardrails.md).
- Active work: [Current Plan](../Current_Plan.md). Deferred ideas: [Future Work](../Future_Work.md). Failures and
  regressions: [Historical Bugs](Historical_Bugs.md).
- Settings: [Settings architecture](Architecture/Settings_Architecture.md). Old saved data:
  [Persisted input](Architecture/Persisted_Input_Compatibility.md).
- Building: GitHub only ([remote build](Guides/GitHub_Remote_Build.md)).

## Features with their own page

- FEEDS (cards from the canonical feed catalog, one bounded transport and cache): [Feeds](Reference/Feeds.md), which
  also holds the remaining physical acceptance.
- [Games You Follow](Reference/Steam_Games_You_Follow.md) and the [system volume OSD](Reference/System_Volume_OSD.md).
- [Visualizer Studio](Reference/Visualizer_Studio.md) and the [visualizer proofs](Guides/Visualizer_Proofs.md).
