# SRPSS | Linux Plan

Live, ordered Linux work. [`Current_Plan.md` §1 / 8.20](Current_Plan.md#1-order-of-work-strict) owns the global
remaining sequence: **8.20 Linux**, then Settings persistence (retaining its Studio prerequisite and L0-L7 contract). Spectrum and the admitted
reactivity reference sets are accepted; do not reopen them. No other Linux backlog displaces that sequence.
`[ ]` open, `[~]` candidate awaiting validation, `[x]` landed (one line, pruned once validated). Not a changelog.
Durable rules: [`Docs/Guardrails/Linux_Compatibility.md`](Docs/Guardrails/Linux_Compatibility.md); how-to:
[`Docs/Guides/Linux_Guide.md`](Docs/Guides/Linux_Guide.md).

**Operator, 1 Dec:** Debian WSL2 is installed on the Windows development machine and is available for agent-led
Linux testing. A real Linux desktop is still not available. Use WSL for what it can prove; do not make physical
Linux hardware, manual operator tests or unlimited extra work a prerequisite for continuing the Current Plan.
The admitted work includes conventional dependency-aware DEB and portable AppImage packaging for both current
profiles from their existing frozen payloads, retaining the tarball, plus bounded Flatpak assessment/implementation
where justified. No publication, new product, unrelated Linux backlog or SMP implementation is admitted by this.

**Operator, 2 Dec:** once the application is built, agents may install and uninstall it in Debian WSL for
application testing without further permission. Use test-owned installation/profile data and preserve unrelated
operator installations and settings. This authorizes installation testing, not additional privileged dependency
provisioning, release publication or a change to the existing product-build/visible-run holds.

**Non-negotiable:** Windows remains the reference product, buildable and runnable at every merged checkpoint even
if all agent usage stops at that instant. The guardrail owns the full continuity and isolation rules. No local
Windows/native product rebuild to accommodate Linux, no second renderer, no shared-artifact overwrite, no
unrequested visible/frozen/load runs. Cross-platform defects genuinely found and proved may be fixed at their
existing owner. Use the established worktrees, journals and the lead's GitHub build/merge authority.

## 0. How to run, use and build

[`Docs/Guides/Linux_Guide.md`](Docs/Guides/Linux_Guide.md) owns installation, data locations, product builds
(including from Windows), the Debian WSL2 procedure and the Linux test route. The plan is the work checklist;
the guardrail owns policy. Start with the admitted §2 sequence, not the historical branch or the backlog.

## 1. Status by area

| Area | Linux status |
| --- | --- |
| Import graph | all app modules import (only a deliberately Windows-only utility refuses) |
| Settings (`/c`), Guided Setup, themes | renders; Glass/Acrylic use the opaque theme material underlay |
| Saver (`/s`): sources, transitions, widgets, visualizer | Historical GL route was checked; this does not validate the current native renderer on Linux |
| Current native core | Loader explicitly rejects non-Windows; admitted port in §2; Linux runtime unverified |
| Monitor hotplug (RandR add/remove) | generations reveal (churn harness) |
| Media widget (now playing + transport + seek + artwork) | MPRIS controller (jeepney) |
| Visualizer audio | default-sink monitor via `parec` sidecar |
| System volume / mute / OSD, app volume slider | `pactl` probe, sink-input controller and live listener |
| Links, Gmail setup, Open App Data | direct `QDesktopServices`; Gmail desktop check passes |
| Held-left orbit | Qt mouse grab (no cursor confinement) |
| Credentials | IMAP password `plain::` 0600; OAuth tokens and Steam not persisted (see §2) |
| `/p` preview, `.scr`, Reddit secure-desktop helper, Inno installer | Windows-only by nature |
| Product build | Historical standalone Screensaver smoke; Dashboard 5.1.4 tarball installed/run in Debian WSL2 by operator, exposing absent native core; updated native-capable products and package smoke unverified |
| Background texture adoption (PR-04), Qt image-pool retention (R-97) | bound on Linux (Itanium exports) |
| Distribution | Existing tarball and per-user installer only; DEB / AppImage and Flatpak assessment admitted below, not shipped |

## 2. Ordered checklist

### 8.20: admitted native-core compatibility, Debian testing and packaging (first, before Settings)

Source findings and environment limits: [`Linux_Native_Core_Investigation.md`](Docs/Future_Work/Linux_Native_Core_Investigation.md).

Run A → B → C → D → E. Independent read-only packaging research may use an otherwise free slot, but must not
interrupt the port, and no frozen format is admitted as functional until the native payload is proved.
The lead owns checkpoints and evidence; actual local agent access and backend capability must be probed, not
assumed. Existing live/visible/load holds and GitHub native-module standing authorization apply. A frozen product
build, installer or release publication still needs the operator's explicit request; stage and validate scripts
without it, retain the corresponding validation hold, and carry on. Bounded best effort is an evidence limit,
not permission to ship a silently degraded renderer or skip Linux tests that the installed Debian can run.

#### A. Establish isolated Debian WSL2 verification and Windows continuity

- [ ] Reuse `scripts/linux/setup.sh` and `tools/linux_pytest.py`/`linux_headless.py`; identify missing distro
  packages and obtain operator approval for privileged provisioning rather than silently changing the machine.
  Lead coordinates private Xvfb displays/IPC and a bounded single Debian testing lane initially; agents do not
  start competing GUI/GPU/build/load jobs. Close test children, archive receipts, and terminate **only Debian**
  once no operator/other agent is using it. A usage cut-off leaves the next lead an actionable journal and
  cleanup instruction. No global WSL shutdown, no `.wslconfig`, VM resource tuning, Hyper-V or emulator changes.

#### B. Port the existing native module; shared renderer, separate platform mechanisms

Expected reuse, subject to source/build verification: shaders and QSB packs, QRhi targets, compute passes,
mesh buffers, visualizer arithmetic, bloom, defocus and compositing. These remain one shared implementation.

- [ ] Verify the landed PacketReader/geometry transport in the actual Linux module once build/loading is admitted,
  including RW acknowledgement, malformed-bank refusal and last-pin lifetime; the investigation owns Windows
  checkpoint evidence. Source/venv loading now has ELF/origin refusal gates; actual native Linux runtime acceptance
  remains held until the built-module controls below pass. Port remaining frame/geometry gaps through existing mailbox/arena/session owners with POSIX primitives
  (e.g. `shm_open`/`mmap`/`munmap`, where compatible with Python `SharedMemory` names, permissions and ownership).
  Keep packet/arena ABI, atomic publication and seqlock acquire/release semantics, bounds and overflow checks,
  generation fencing, wake/stop semantics, and cleanup; review cross-process atomic/compiler guarantees rather
  than replacing a Win32 call with a nominal POSIX equivalent. Reuse the existing POSIX worker path; check
  read/write permissions, single unlink owner, mapping sizes, attach races, stale names, resource tracking and
  producer death. No duplicate engine, clock, mailbox or renderer.
- [~] Prove the Vulkan library/device and presentation candidate through the existing owner: Linux loader discovery,
  follow the admitted exact-Qt WindowRecord surface/recovery design in the native-core investigation,
  correct Qt/QRhi platform surface and queue capabilities (X11/XWayland and Wayland as applicable), resource
  lifetime and device-loss teardown. Preserve Windows Win32 path, API selection and capability checks. Vulkan
  stays default; explicitly selected OpenGL 4.6 Core remains supported. Missing GPU/features refuse loudly;
  no implicit API switch, photo-only/hard-cut degradation masquerading as native success, or restored Python
  renderer. Separate a WSLg/driver limit from a product defect.
- [~] Prove the module discovery/diagnostics candidate with the actual GitHub Linux module: platform extension suffixes and dependencies, ELF/Linux compiler and
  runtime metadata instead of PE/MSVC-only checks; retain exact CPython ABI, native ABI, Qt/PySide6/private-header
  compatibility, build identity and refusal-before-use validation. Verify loader/Qt library origins and missing
  dependency diagnostics; do not weaken Windows's existing MSVC contract. Process/thread/memory counters have
  Linux equivalents where meaningful; unavailable data is explicit, never fabricated zero/success.
- [x] Linux artifact admission: run `46872168542`, source `ccffcb62c`, passes compilation, canonical import,
  Ubuntu22.04/glibc2.35 dependency floor, manifest, download validation and separate publication. The optional target,
  exact-discovery integration, strict import/ELF/manifest validator, source payload selection and nested publication
  rollback are implemented. Continue runtime and bundle integration below. Use the existing
  CMake/build/staging owners and the landed SDK fetcher's
  explicit Linux target and separate prefix (Linux Guide §6), with
  the exact Qt/PySide6 pin and matching private headers, CPython stable ABI contract where applicable, compatible
  Linux compiler/libstdc++/glibc baseline and Vulkan headers. Pin and verify platform-specific SDK inputs;
  include the `.so`, QSB pack and per-file hashes/compiler/Qt/ABI/commit metadata. Build on the authorized
  GitHub runner, download/validate to a Linux-specific staging path, and preserve the Windows `.pyd`, shaders,
  manifest, job keys and cache. No incompatible module or partial shader set may replace an accepted one.
  Prove the minimum Ubuntu 22.04/glibc 2.35 release baseline from the actual linked payload; Debian WSL alone
  is not that baseline. No ad hoc local native compilation by agents.
- [~] Prove the Linux native product integration candidate: explicit native-run acquisition, compiled-input
  compatibility, original manifest and per-profile packaging are implemented and source-audited. Next admit the
  measured Nuitka frozen Qt/module layout and execute frozen import/product smoke before accepting bundles.
  Keep the established build declarations and one requirements authority, version/commit and profile identity.
  Explicitly fail incomplete/wrong-ABI/wrong-Qt/missing-shader native payloads before publication. On Windows,
  every shared slice passes focused §4 controls and the native-module build when C++/ABI/SDK changes require it;
  preserve compatibility with the accepted Windows artifact until a validated replacement is staged. A change
  that needs source plus a replacement Windows artifact is one admitted checkpoint, not two broken merges.

#### C. Prove runtime in Debian and CI, not just a successful import

- [~] Finish platform-service probes in Debian after the sparse worker checks passed (focused investigation,
  3 Dec): FIFO/shared mapping, abrupt child/parent death, Qt-free activation, cross-process wakes and first-owner/
  last-owner lifetime. Next exercise test-owned Pulse/MPRIS services and any uncovered worker recovery boundaries.
  Use the existing probes/tests (see Phase 4 below): actual FIFO
  and framed wake delivery, forkserver, shared mapping/seqlock, resource-tracker behaviour, close/stop and
  parent/worker failure recovery, generation changes, no lingering descriptor/process or duplicated capture.
  Test Pulse monitor capture with a test-owned sink/session where available; MPRIS against a session-bus test
  player, never the operator's desktop/session data. The bounded in-process **engine** fallback remains a
  separate, logged diagnostic/recovery contract; it must not hide a broken default during acceptance.
- [~] Finish runtime breadth after the accepted GitHub module's Debian import, packet table/D1/D2, hidden Vulkan
  drawing and lost/retry recovery passed (focused investigation holds receipts). Next run the remaining negative
  runtime controls and product-route/background/transition/lifecycle checks below; do not repeat completed rounds
  without a changed boundary. Check the native module's exact version/ABI/Qt identity with the GitHub-built module;
  run positive and negative controls (absent/wrong module, missing/incompatible dependency, missing shader,
  unsupported backend). Exercise a native frame/geometry record in hidden hosts on the available API(s).
  Prove actual native route, visualizer output and background/transition drawing, plus Settings and lifecycle/
  retirement; use synthetic settings/inputs and the accepted affected L/P proof stores as appropriate. No
  all-mode replay or full suite by default. Record unsupported capabilities and genuine residuals separately.
- [ ] Repair the Linux product smoke contract at `tools/linux_smoke_dist.py`: current Xvfb check establishes
  a detailed framebuffer, `/s` exit and `/c` liveness, not that the native renderer/selected API really loaded.
  Add observable native identity/route and meaningful drawn visualizer + transition checks, with deliberate
  missing-core/degraded-path negative controls. Keep existing installation, framebuffer and Settings checks.
  Use a private profile and the existing diagnostic/receipt owner; do not enable persistent release logging
  or infer renderer success from `glxinfo` alone. Admit both profiles on each supported API/test environment
  where possible, and label any capability-bound skip honestly. Preserve production fail-loud policy.
- [ ] Record per take the commit, module hash, exact backend/device/driver (including Mesa/WSLg/llvmpipe),
  environment, commands, stdout/stderr/log paths, exit status and what actually drew. WSLg can supply additional
  accelerated execution evidence if admitted, but never substitute it for native-desktop, monitor/DPI, real
  hardware audio, power/idle or native GPU/pacing proof. Use private invisible runs; real WSLg windows on the
  operator's desktop remain visible runs and need existing authorization.

#### D. Distribution: one frozen Linux payload per profile, multiple wrappers

- [ ] Make existing canonical tarball upgrades preserve/restore the prior application payload when copying or
  later catalogue/launcher installation fails. The current installer still removes that canonical payload before
  copying; the bounded Dashboard legacy-ID migration retains its old directory on failure, but does not solve
  this existing all-profile upgrade transaction gap. Prove failure/rollback on temporary homes before package smoke.

- [ ] **Build Runner integration and UX** (operator, 2 Dec): when extending `tools/build_runner.py` for Linux,
  improve spacing, grouping and task order, including the existing short-work-area sizing issue in
  `Current_Plan.md`. Trace the internal batch dispatch and reproduce the reported GitHub failures when an
  entire batch starts together; use bounded, observable sequencing/pacing through the existing dispatch owner,
  preserving exact commit/token, cancellation, recovery, independent-job failure reporting and Windows defaults.
  Focused orchestration tests should falsify simultaneous-start races without real bulk dispatches. Verify the
  layout offscreen; document actual launch order and timing rather than adding unexplained sleeps.
- [ ] **Build payload/dependency audit** (operator, 2 Dec): trace current import and dynamic-load consumers before
  changing requirements or freeze declarations. Remove unused build payloads, specifically verify whether
  PyOpenGL is still needed after the native port (it remains pinned today), and include every useful required
  runtime/feature dependency. Share the dependency inventory with the ELF/package audit below so DEB dependency
  declarations and AppImage bundling cover Qt plugins, sidecars and optional features as appropriate. Validate
  deliberate missing-dependency controls and installed/frozen boundaries within existing authorization;
  avoid speculative dependency removal or bundling host graphics drivers/libc.
  **PyOpenGL migration direction** (operator follow-up, 2 Dec): move remaining product GL driver/version/entry-point
  queries and capability diagnostics from Python bootstrap into the existing native/Qt backend owners, alongside
  Vulkan's native facts. Keep Python's before-window Qt configuration, backend selection and failure routing;
  do not remove supported native OpenGL. Remove unconditional Vulkan-start GL policy/import work, audit reachable
  legacy GL helpers, then prove both profiles/backends with PyOpenGL absent before excluding it from shipped
  bundles. Retain independent diagnostic/reference-tool needs explicitly in the development/tooling contract.
- [ ] Establish one Linux package/staging inventory from `tools/linux_build.py` and its profile declaration:
  compile each profile once, then fan out the validated immutable payload to the existing `.tar.gz`, DEB and
  AppImage. Do not compile separate copies for each format; keep one renderer, settings/runtime/data-path
  authority and version/commit identity. Both Screensaver (`srpss-screensaver`) and Dashboard
  (`srpss-dashboard`) retain distinct package IDs, launchers, settings roots and co-installability; no SMP
  work. Keep GitHub Linux jobs/output separate from Windows and optional in Build Runner; existing Windows
  defaults, commands, artifact retrieval and installation remain unchanged.
- [ ] Audit actual dependencies of executable, native module, Qt plugins and sidecars (ELF dynamic imports,
  dynamic plugin loads, audio/DBus, GL/Vulkan loader/ICD, fonts, glibc floor). Separate bundled libraries from
  host driver/OS dependencies and required vs feature-optional tools. Use versioned host dependency
  declarations, not a copy of the development apt list. Preserve redistribution notices/licenses; avoid
  bundling a conflicting libc, host graphics driver or second incompatible Qt. Test missing-library negative
  controls on a clean minimal baseline, not just the already provisioned Debian.
- [ ] **DEB first:** package both profiles using the existing staged payload and deterministic metadata
  (`amd64`, valid Debian version, unique package/desktop IDs, accurate Depends/Recommends, checksums). APT
  installation (`sudo apt install ./<package>.deb`) resolves dependencies; no user-facing prerequisite list
  of Qt libraries. Install immutable package files and desktop entries/icons in package-owned system paths,
  not a root copy of the user's home. Reconcile shared curated assets through one owner (shared package or
  equivalent non-conflicting design); user data remains XDG-owned, initialized per user through the product's
  existing curated-data policy. Never run the tarball's per-user installer as root; no root writes to home,
  destructive overwrite of authored presets/themes or peer profile removal. Verify clean install, launch
  `/s` and `/c`, upgrade, both install orders, uninstall one while retaining the other, user Settings preservation,
  migration/coexistence with the old per-user install and launcher resolution. Document optional idle activation
  for the Screensaver; no new lock screen or unauthorized desktop autostart.
- [ ] **AppImage second:** generate an AppDir per profile from the same payload, with relocatable AppRun,
  desktop entry/icon and pinned packaging tools. Bundle portable runtime dependencies without overriding the
  host graphics stack. Resolve all writes, logs, settings and curated-data initialization outside the read-only
  mounted image through the existing platform path owner; no working-directory assumptions, no automatic
  destructive import on every launch. Test moving/renaming the image, normal executable launch, upgrade by
  replacing the file, side-by-side profile/data safety and optional user-controlled desktop integration.
  Test actual FUSE mount/launch where available; `--appimage-extract-and-run` or extraction is a separately
  labelled fallback check if WSL/CI lacks FUSE, not proof that mounting works on native desktops. Explicitly
  document remaining host prerequisites. Screensaver idle integration may need a stable user-managed path;
  Dashboard must remain usable without installation or privileged operations.
- [ ] **Flatpak third, bounded:** assess a local package for Dashboard first (Flathub discoverability and updates
  are its strongest benefit) and Screensaver separately. Start with the same validated payload; verify runtime
  ABI/glibc/Qt compatibility, graphics extensions and sidecars instead of assuming host binaries are visible.
  A runtime-specific rebuild is not the default or a second codebase; if necessary, report its exact cause,
  cost and shared build route for operator admission. Use narrowly scoped permissions/portals for wallpaper
  sources, D-Bus/MPRIS, Pulse/PipeWire, network, persistent profile data and graphics. Check input/idle,
  display power and screensaver launch under the actual sandbox. Do not bypass confinement with unrestricted
  filesystem/bus/host-spawn permissions, or silently drop functionality. Build/test a local prototype if
  feasible under current authorization; otherwise record precise blockers, an explicit feature matrix and
  remaining work. Flathub submission, public publishing, repository registration or broad permissions need
  a separate operator decision. This assessment is not a gate that postpones Settings indefinitely.
- [ ] Add Linux-only packaging stages, artifact naming, verified commit/profile/platform manifests/hashes,
  atomic retrieval/staging and per-format smoke in the existing release/remote-build owners. Keep the tarball
  working. Reuse the native identity and drawn-route smoke checks for installed DEB and AppImage (and a
  feasible Flatpak prototype). Exercise clean minimal Debian/Ubuntu baseline plus a non-DEB distribution
  runner/container if feasible; distinguish container package/layout checks from WSLg/native GPU execution.
  Do not touch the operator's real Linux installation or Windows releases in package smoke; privileged clean
  install/uninstall tests use a disposable CI environment or an explicitly approved isolated test instance.
  Update `Linux_Guide.md` and remote-build/Tooling references with **actually implemented** commands and
  limitations. No unrequested frozen run, installer dispatch or published release.

#### E. Checkpoint, disposition and handoff

- [ ] Lead: audit each slice against the Linux guardrail, §4/§5 and affected tests; prove Windows `.venv`,
  Runner/Foundry/script and both profile build paths remain independently usable without Linux installed or
  running. If a shared dependency/ABI change must land together, keep it unmerged until coherent and validated;
  a Linux failure or usage exhaustion must never require Windows recovery or force a degraded Windows route.
  Record each exact commit, receipts, accepted artifact and next bounded step in the journal. At the existing
  95% usage checkpoint merge only coherent proved slices and document the rest in this plan; don't spend the
  last allowance on cleanup-dependent or long-running work.
- [ ] Lead: close all owned Linux test processes, retain cited evidence and terminate Debian only when idle and
  exclusively safe to do so. Distinguish source, compile/import, headless software, WSLg, installed/frozen and
  physical-desktop gates; record skipped/awaiting validation with reason. The absence of a native Linux PC,
  Flathub publication or unauthorized frozen/visible test must not hold the Current Plan's next Settings step.
  Keep remaining unrelated Linux work in the backlog below, not as another global prerequisite.

### Existing Linux backlog (not promoted as a new global gate)

### Phase 1: boot

- [x] rcc from the interpreter's wheel layout; `core/platform_paths.py` owns per-OS roots.
- [x] Marked `requirements.txt`, `scripts/linux/setup.sh`, `.venv-linux`; headless env/runner/pytest wrapper; conftest isolates XDG.

### Phase 2: runtime correctness

- [x] Links open directly; Windows helper never scheduled/written; Gmail desktop check; Qt folder opening.
- [x] Theme material underlay for Glass/Acrylic; orbit Qt grab; folder spelling follows OS rules.
- [x] Owner-only `plain::` credential files; no-plaintext tests are strict xfail off Windows.
- [ ] **Operator decision: Linux credential encryption.** Secret Service via `secretstorage` (needs a keyring
  daemon; GNOME/KDE have one) would let Gmail OAuth tokens and Steam persist like DPAPI. Until decided,
  Gmail OAuth re-authorises each session and Steam stays unavailable on Linux.
- [x] Texture adoption and image-pool retention bound on Linux; app-volume live listener.
- [ ] Optional: KWin/picom blur-behind for Glass on desktops that offer it (refines the opaque underlay).

### Phase 3: test suite on Linux

- [x] Collection error fixed (live-check harness); `test_s_hotkey_workflow.py` abort was a stale stub on every OS (fixed).
- [x] Whole suite run on Linux (841 files): 765 pass; the 76 failing files all fail on pure `main` under Linux too.
  Fixed from the triage: Extruded Bubble vertex shaders used fragment-only `fwidth` (real cross-driver bug,
  66 tests), custom combo popups showed Fusion scroller strips, raw threads in sidecar readers, and
  Windows-only test assumptions (Steam storage, Task Scheduler harness, ClipCursor, Ctrl+Y redo, QFontInfo
  weight reporting).
- [ ] Remaining Linux failures, all also failing on `main` under Linux, none a known product defect:
  - software GL (llvmpipe) pixel bounds / missing GL functions (~30 tests: Waveform floor and infinite floor,
    Scene3D reflection/target/trails/stream/compute, Neon Lake, native image lifetime, burn, shockwave):
    judge on a real GPU, never loosen;
  - container environment: proxy variables and no IPv6 (`test_network_*`, `test_feed_dns_stall`), PID 1 does
    not reap zombies (`test_worker_parent_death`);
  - a failed real-window test followed by another real window can segfault under llvmpipe
    (`test_visualizer_plain_orbit.py`, `test_extruded_bubble_tiny_temporal.py`; reproduces on `main`).
  At an admitted milestone, rerun the balanced two-worker suite (`tools/linux_pytest.py --chunked --jobs 2`)
  and compare with the same baseline; `--isolated` is opt-in diagnosis, not a routine gate.

### Phase 4: Linux backends

- [x] MPRIS media controller; parec monitor capture; pactl system/app volume.
- [~] **Visualizer engine worker (native core P2) is the default on Linux too: source landed 11 Nov (H3), Linux
  runtime UNVERIFIED.** The 8 Nov waiver of Linux proving reflected the then-unavailable environment. Operator,
  1 Dec: Debian WSL2 is available; §2 C now owns actual POSIX runtime verification. This box supplies the
  detailed starting facts, not a second dispatch or a physical Linux requirement.
  `visualizer_engine_worker_platform_default` answers the worker on every platform; `--viz-in-process` chooses
  the in-process path.
  - **What the source does on Linux.** The session's wake pipe is the POSIX wake pipe (a named pipe the session
    opens): the main process makes a FIFO in a private directory, `VIS_CONFIGURE` carries its name, and the worker
    opens its own writer end (`core/visualizer_engine/wake_channel.py`). Nothing crosses through the
    multiprocessing resource sharer, so a worker that dies before decoding its configure leaves no descriptor
    behind. The frame mapping is a `SharedMemory` the main process creates and unlinks and the worker attaches by
    name; capture in the worker goes through the ordinary Linux backend (`parec`).
  - **Unverified as of this handoff.** No recorded actual FIFO wake, forkserver spawn of this worker, Pulse
    capture inside it or Linux worker execution: the recorded worker tests and gates are Windows-only. The POSIX branch of the wake pipe is covered
    by unit tests of its ordering and rollback with the system calls injected, which is all Windows can run. The
    attached mapping's resource-tracker behaviour and the non-blocking framed wake write are likewise unexercised.
  - **Known Linux behaviour to expect, unconfirmed.** The wake listener thread blocks in a read; closing its
    descriptor does not wake it on Linux, so it ends only when the worker's writer end closes (the session's stop
    or the worker's exit). It is a daemon thread holding one descriptor until then.
  - **The safety net.** A wake pipe that cannot be made, a worker that does not start, or a configure the worker
    refuses or never answers (six seconds) leaves that activation in process, logged at WARNING/ERROR with its
    reason; a session that fails later is replaced once and then the run stays in process. So a Linux worker path
    that does not work should show as a logged fallback and a working Visualizer, not as a missing one. That
    outcome is itself unverified.
  - **First evidence:** run the affected worker tests through the Debian lane in §2 C
    (`tests/test_visualizer_owner_production_path.py` is no longer gated to Windows; the owner, link and session
    tests never were), then inspect the source-run or authorized installed-run log: look for `[ENGINE_WORKER]`
    lines and any "runs in process" reason. Record the result here before this box is ticked.

### Phase 5: build and desktop integration

- [x] `tools/linux_build.py` / `scripts/linux/build.sh` product + `install.sh`; local build and `tools/linux_smoke_dist.py` pass.
- [~] `.github/workflows/linux-build.yml`: screensaver and Dashboard selectable (`profile` input or `linux-build/dashboard-*` tag); neither profile's updated workflow has yet received a GitHub acceptance run.
- [~] **Dashboard Linux build:** `tools/linux_build.py --profile dashboard` compiles `main_dashboard.py` as
  `srpss-dashboard`; per-profile tarball, desktop entry, installed settings isolation and shared curated-data
  ownership. Source-contract tests passed; operator's 5.1.4 WSL2 install exposed the absent Linux native core.
  Updated GitHub payload identity and installed native `/s` and `/c` smoke are owned by §2 C/D; do not infer
  native acceptance from the old standalone smoke.
- [~] `scripts/linux/build_from_windows.ps1` (parses; guards verified). Verify the exact dispatch/retrieval receipt
  when an authorized updated Linux product run occurs; the existence of the 5.1.4 archive alone is not that receipt.
- [x] Idle activation documented (guide §3); exit-on-input verified on Linux.

### Phase 6: keep up with the default branch

- [ ] Keep current shared source and Linux selection/owners coherent as main moves. Use the lead's normal
  worktree synchronization, affected import/branch checks and focused Linux tests when touched; no whole-suite
  or repeated full headless run on every unrelated Windows merge. Port new Windows-only couplings under the guardrail.

## 3. Awaiting validation (physical Linux desktop; not a gate for 8.20)

- [ ] Real GPU (NVIDIA/AMD/Intel) performance, vsync and pacing; X11 vs Wayland (XWayland) behaviour.
- [ ] Physical multi-monitor and mixed DPI; real players (Spotify, Firefox) over MPRIS; PipeWire desktops.
- [ ] Settings look on a real desktop (underlay vs. taste); fonts available on common distros.
- [ ] Display power (`core/display_power.py`): on GNOME, a real blank (`PowerSaveMode` != 0) parks the Visualizer and
  stops rotation, and unblank resumes it; on KDE/other desktops or without a session bus the inert backend logs
  `[PLATFORM]` once and everything keeps running. Only the selection is tested (`tests/test_linux_display_power.py`).

## 4. Windows regression gates

Shared files touched for Linux and the focused Windows tests that cover them. Select affected files from this
historical inventory (and any current owners/tests discovered by the change); run on Windows using the accepted
repo `.venv` before merging. No automatic whole-inventory rerun at every slice. A new regression blocks the merge;
pre-existing reds are reproduced on the same baseline and never hidden. Native C++/ABI/SDK changes also require
the authorized Windows native build and affected native/loader/route/retirement proof. Preserve build scripts,
Foundry, Runner, remote job names and accepted Windows artifacts. Native source and a required validated
Windows artifact form one coherent checkpoint.

```text
tests/test_platform_selection.py tests/test_platform_paths.py tests/test_storage_paths.py
tests/test_storage_root_isolation.py tests/test_logging_config.py tests/test_notification_sound_paths.py
tests/test_settings_theme_system.py tests/test_steam_credentials.py tests/test_widget_theme_link_and_asset_contract.py
tests/test_visualizer_presets.py tests/test_qrc_regeneration.py tests/test_python314_migration_contract.py
tests/test_build_layout.py tests/test_build_runner.py tests/test_clock_timezone_resolution.py
tests/test_secure_url_launcher.py tests/test_main_reddit_helper_preload.py tests/test_reddit_helper_runtime.py
tests/test_desktop_context.py tests/test_onboarding_flow.py tests/test_settings_polish_round.py
tests/test_visualizer_plain_orbit.py tests/test_gmail_oauth.py tests/test_audio_event_session.py
tests/test_media_volume_runtime.py tests/test_native_thread_pools.py tests/test_qtquick_native_texture_handoff.py
tests/test_s_hotkey_workflow.py tests/test_visualizer_live_check.py tests/test_core_audio_callback_probe.py
tests/test_scene3d_spheres.py tests/test_scene3d_spheres_mirrors.py tests/test_extruded_bubble_renderer.py
tests/test_extruded_bubble_world_gpu.py tests/test_qt611_shader_admission.py tests/test_combo_popup_single_outline.py
tests/test_theme_typography.py tests/test_neon_lake_camera_editor.py tests/test_account_setup_controllers.py
tests/test_reddit_helper_task_harness.py tests/test_waveform_studio_lifecycle.py
```

Windows visual checks for the shared fixes: Extruded Bubble presets look unchanged (vertex shaders only lost an
unused fragment-only overload); custom combo popups still open as the same rounded list; Studio open/close still
hides and restores Settings.

`tests/test_linux_*.py` never run on Windows (selection, directory collection and explicit runs all skip them).

Also on Windows where affected: `tools/regen_qrc.py` reports current; `/c` and `/s` in existing invisible
harnesses; Settings Glass/Acrylic, media widget, app volume slider, mute/OSD and visualizer audio unchanged.
Do not require an unauthorized visible or frozen product launch to progress. Existing test fixture/preset,
live/load and build holds apply; deferred physical proof is labelled, not silently accepted.

## 5. Verification (Linux)

- Import sweep: import every module under `core engine rendering sources ui widgets utils weather helpers`
  in the isolated Debian source tree; distinguish platform-only utilities and actual import failures.
- Focused tests through `tools/linux_pytest.py`; `tools/linux_run_headless.py --shots …` and
  `tools/linux_xvfb_hotplug_churn.py --cycles 1` where affected; inspect actual native identity/drawn evidence.
  Private Xvfb and Mesa software GL prove correctness and pixels only. Probe available Vulkan separately.
- Real services when touched: MPRIS against a session-bus player, capture/volume against a test-owned PulseAudio
  null sink. No operator audio or personal profiles as fixtures.
- Product: `tools/linux_smoke_dist.py <product dir>` after §2 C's native smoke upgrade; per-format install/
  upgrade/co-install/removal and launch checks after §2 D. Use authorized frozen artifacts only; CI clean
  baseline and Debian WSL execution are distinct receipts. WSLg is not physical Linux acceptance.
- Record commit, environment, route/backend identity, test selection, controls and evidence with each slice.
  The balanced two-worker suite is lead-only at an admitted milestone; isolated mode is diagnostic only.

## 6. Merge / checkpoint / rebase

The original separate Linux branch was deleted and archived as `archive/linux-branch-2026-11-05` (13 Nov;
Current Plan 1D.9). Use it only as a read-only historical source for the admitted credential backlog; do not
resurrect a parallel long-lived branch, reset main or rewrite history.

- Current native Linux work uses normal lead-assigned worktrees, narrow coherent commits and the handover
  journal (`Docs/Guardrails/Agent_Worktree_Rules.md`, `Docs/Guides/Orchestrator_Handbook.md`). Agents never
  push/build; lead coordinates authorized GitHub jobs and merge. Linux test staging is disposable, not another
  source authority. Keep operator changes and work of other agents intact.
- A new direct `%APPDATA%`/`%PROGRAMDATA%` read, `ctypes.windll` at import, `explorer`/`os.startfile`, or a new
  Windows-only dependency without a marker is ported at its owner (guardrail §2-§5).
- Before a merge: affected §4 Windows contracts and feasible §5 Linux controls are checked; Linux-specific
  failures remain isolated, and main does not depend on completion of the next slice. Journal the exact
  Windows artifact/ABI pairing, Linux stage, outstanding test processes and cleanup state before long commands.
  The existing 95% usage checkpoint remains; do not wait for a complete port to commit a safe slice. If stopped
  mid-slice, leave main usable and report the unmerged work rather than weaken a gate.
- Any real Linux physical-desktop or operator-controlled frozen/visible gate remaining after bounded §2 work
  stays explicit. Proceed to the next global task without making the Linux backlog a new priority.

## 7. Unrelated findings (not Linux work)

- `tests/test_visualizer_presets.py`: 3 failures on HEAD (Waveform preset JSON lacks `mode`; Sine pill disabled — Sine since retired).
- Stale tests failing on every OS (seen in the Linux suite, not Linux work): authored preset/content drift
  (`test_visualizer_preset_completeness` 13, `test_defaults_schema_authority`, `test_onboarding_selection` missing
  `visualizer_waveform_ribbon.png`, Sine-disabled dormancy/enable/technical-sync tests, Waveform/Shockwave pose and
  range tests, missing frozen-settings fixture for newer modes in `test_qt611_shader_admission`); stale stubs
  (`test_input_gain`, `test_monitor_replay_admission`, `test_transition_distribution` 3,
  `test_startup_source_onboarding_resume`, `test_settings_theme_lifetime_contract`,
  `test_qtquick_custom_layout_owner` 8 raw musical replay); source-text assertions (`test_feed_f2_contract`,
  `test_frame_trace`, `test_bubble_ambient_glow_contract`, `test_test_suite_durability`, `test_release_media`).
- `tests/test_build_runner.py::test_preflight_passes_a_complete_release_tree`: missing Waveform floor textures.
- Reddit cards display raw `requests` exception text (proxy/connection errors) to the user.
- Headless churn: main-process RSS ~490 → 780 MB over three hotplug generations under llvmpipe; not investigated.
