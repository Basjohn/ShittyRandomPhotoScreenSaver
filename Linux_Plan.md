# SRPSS | Linux Plan

## Summary

The Linux follow-up plan. The native-core port and the Debian WSL2 software-Vulkan product route have cleared the old
gate, and Linux is not a prerequisite for Windows work. What remains is Linux release and distribution integration (DEB,
AppImage, a bounded Flatpak assessment), packaged credential checks, the Linux test-suite defects, and a watch list for
a physical desktop that cannot be tested. Windows stays the reference product.

## Index

- [Scope and status](#scope-and-status)
- [0. How to run, use and build](#0-how-to-run-use-and-build)
- [1. Status by area](#1-status-by-area)
- [2. Completed 8.20 milestone and residual follow-up](#2-completed-820-milestone-and-residual-follow-up)
  - [8.20 closeout: native-core compatibility, Debian testing and packaged
    execution](#820-closeout-native-core-compatibility-debian-testing-and-packaged-execution)
  - [Existing Linux backlog (not promoted as a new global
    gate)](#existing-linux-backlog-not-promoted-as-a-new-global-gate)
  - [Phase 1: boot](#phase-1-boot)
  - [Phase 2: runtime correctness](#phase-2-runtime-correctness)
  - [Phase 3: test suite on Linux](#phase-3-test-suite-on-linux)
  - [Phase 4: Linux backends](#phase-4-linux-backends)
  - [Phase 5: build and desktop integration](#phase-5-build-and-desktop-integration)
  - [Phase 6: keep up with the default branch](#phase-6-keep-up-with-the-default-branch)
- [3. Physical Linux desktop: watch list, no boxes](#3-physical-linux-desktop-watch-list-no-boxes)
- [4. Windows regression gates](#4-windows-regression-gates)
- [5. Verification (Linux)](#5-verification-linux)
- [6. Merge / checkpoint / rebase](#6-merge--checkpoint--rebase)
- [7. Unrelated findings (not Linux work)](#7-unrelated-findings-not-linux-work)
- [Bounded packaging follow-ups](#bounded-packaging-follow-ups)

## Scope and status

Linux compatibility and distribution follow-up. The native-core port and the WSL2 software-Vulkan product route
have cleared the former 8.20 gate; Linux is **not** a global prerequisite for Settings or the Windows work queue.
`Current_Plan.md` owns global priority. This file now owns residual Linux distribution/release integration,
physical-desktop evidence and feature-specific validation only.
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

**Operator, 3 Dec:** both Linux frozen product builds are authorized, including their packaged native probes and
invisible Debian smoke. Keep exact run/source receipts and check the long-running builds sparingly while doing
independent packaging work. Other product-build/visible/load holds remain.

**Closeout, 4 Dec:** both current Linux products have been built, installed and exercised successfully in Debian
WSL2 through the packaged native route with software Vulkan. DEB and AppImage assembly/hidden execution are proved.
That closes the native-port/global-sequencing milestone. Remaining work here must be independently valuable Linux
release/feature work; it may not reappear as a prerequisite for Settings merely because physical Linux hardware,
FUSE, Flathub or a specific optional service has not been exercised.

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
| Current native core | GitHub Linux module admitted; Debian import, transport, hidden Vulkan drawing and loss/retry pass. Both frozen products pass hidden installed Vulkan smoke (§2). |
| Monitor hotplug (RandR add/remove) | generations reveal (churn harness) |
| Media widget (now playing + transport + seek + artwork) | MPRIS controller (jeepney) |
| Visualizer audio | default-sink monitor via `parec` sidecar |
| System volume / mute / OSD, app volume slider | `pactl` probe, sink-input controller and live listener |
| Links, Gmail setup, Open App Data | direct `QDesktopServices`; Gmail desktop check passes |
| Held-left orbit | Qt mouse grab (no cursor confinement) |
| Credentials | Secret Service AES-GCM port, proven against gnome-keyring 48 in Debian 13; packaged dependency validation remains in §2 |
| `/p` preview, `.scr`, Reddit secure-desktop helper, Inno installer | Windows-only by nature |
| Product build | Both final 5.1.5 native-capable products built; tar and actual installed DEB hidden smoke pass in Debian WSL2 |
| Background texture adoption (PR-04), Qt image-pool retention (R-97) | bound on Linux (Itanium exports) |
| Distribution | Tarball retained; DEBs pass Debian install/coexist/remove; AppImages assembled and hidden extracted-launch checks pass; FUSE/release integration and bounded Flatpak assessment remain; no release publication |

## 2. Completed 8.20 milestone and residual follow-up

### 8.20 closeout: native-core compatibility, Debian testing and packaged execution

Source findings and environment limits:
[`Linux_Native_Core_Investigation.md`](Docs/Future_Work/Linux_Native_Core_Investigation.md).

A-C below are retained as the evidence map for the completed port/product route and are not a dispatch queue.
Do not replay them unless a changed boundary needs revalidation. Remaining live Linux work begins with the
independently useful release/distribution items in D/E and the backlog. None of those items may postpone Settings
or restore Linux as a global gate. Existing live/visible/load and publication permissions still apply.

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

- [~] Prove the Vulkan library/device and presentation candidate through the existing owner: Linux loader discovery,
  follow the admitted exact-Qt WindowRecord surface/recovery design in the native-core investigation,
  correct Qt/QRhi platform surface and queue capabilities (X11/XWayland and Wayland as applicable), resource
  lifetime and device-loss teardown. Preserve Windows Win32 path, API selection and capability checks. Vulkan
  stays default; explicitly selected OpenGL 4.6 Core remains supported. Missing GPU/features refuse loudly;
  no implicit API switch, photo-only/hard-cut degradation masquerading as native success, or restored Python
  renderer. Separate a WSLg/driver limit from a product defect.
Frozen Linux module discovery, origin validation and per-profile native integration have now been exercised in
the products described in §2C. Retain exact ABI, Qt, shader and build identity checks, the original native
manifest and the existing Windows contract; unavailable process measurements remain explicit.

- [ ] **Upscaler parity: FSR on Linux (found 20 Dec 2026; built 20 Dec, open: the GitHub Linux build and its
  `upscaler_facts`).** Windows loads AMD's signed `amd_fidelityfx_loader_vk.dll` and `amd_fidelityfx_upscaler_vk.dll`;
  Linux now builds the same FFX API from AMD's FidelityFX SDK v2.4.0 source into one `libamd_fidelityfx_loader_vk.so`
  (the loader and the FSR 3.1.6 upscaler), staged beside the module with FSR's licence, and the core loads it with
  `dlopen` from its own folder (`native/core/src/upscalers.cpp`, the same FFX calls as Windows; Windows unchanged).
  - Built: `tools/native_sdk_fetch.py` pins the 66 SDK source and HLSL files the library and the generator read (Linux
    only; FSR's four API headers and licence are now shared by both targets). `tools/ffx_shader_permutations.py` fetches
    Microsoft's DXC v1.10.2611 (pinned, Linux tarball or Windows zip), compiles the ten passes' 64 option values in
    AMD's arguments (1280 compiles, about 30 s), keeps identical SPIR-V once, reflects each module's resources in Python
    and writes the 40 headers `ffx_fsr3upscaler_shaderblobs.cpp` includes (160 distinct modules, about 30 MB of header)
    into the SDK prefix. `native/core/ffx_loader` builds the library (C++20, hidden visibility, the five FFX entry
    points its only exports, static libstdc++, needs only libvulkan, libm and libc); its CMake is added on Linux where
    the sources and headers are, which defines `SRPSS_HAS_FSR`. The Linux workflow runs the generator after the SDK
    fetch (its cache key covers it) and installs `libvulkan-dev`.
  - Matches AMD's own Vulkan blobs, read from the signed DLL (its FFXZ blobs inflate with zlib): SPIR-V 1.3, no 16-bit
    type in any FSR 3 module (its `16bit` tables hold 32-bit code, so ours do too), SRVs from binding 0, UAVs from 128,
    constant buffers from 256, samplers from 320; for one permutation of each pass the resource names, kinds, bindings
    and storage-image formats equal an AMD module's (`.artifacts/evidence/performance/upscalers/20261220_linux_fsr/`).
  - What the published source omits, supplied without editing AMD's files (`native/core/ffx_loader`): the driver-side
    provider `ffxProviderExternal` (never valid on Linux), the provider list, miniz (no blob is compressed),
    `git_hash_branch.h` (unused), the MSVC string functions and `ui64` suffix; and the opaque context storage, sized for
    Windows' 2-byte `wchar_t`, doubled (AMD's own static assert refused the 837,824-byte private context). FSR 2.3.4
    is not built on Linux: the core never asks for it (FFX creates with its newest provider, 3.1.6) and building it
    would add its own 40-odd permutation headers for code nothing runs; Windows keeps it only because it lives inside
    AMD's one signed `amd_fidelityfx_upscaler_vk.dll`, which cannot be trimmed without losing the signature, so only
    `upscaler_facts`' version list differs (Windows lists 3.1.6 and 2.3.4, Linux 3.1.6).
  - WSL2 proof (Debian, dozen on the RTX 4090, `scripts/linux/ffx_loader_smoke.sh`, no CMake in the lane): built from
    the pinned prefix in 13 s, 3.9 MB; `ffxQuery` GET_VERSIONS gives `3.1.6`; an FSR upscale context 2560x1440 to
    3840x2160 is made (all 11 compute pipelines, 1.06 s) and destroyed; Quality's render size 2560x1440. True 16-bit
    SPIR-V compiled and passed DXC's validator but dozen refused its accumulate pipeline (VK_ERROR_OUT_OF_HOST_MEMORY,
    the device's limit; the 32-bit one builds), another reason to keep AMD's 32-bit tables.
  - Open: the GitHub Linux native build (the lead), then the Linux module's `upscaler_facts` reporting FSR available and
    the packaged probe shipping what the manifest lists. Guide: [Upscalers_DLSS_FSR](Docs/Guides/Upscalers_DLSS_FSR.md).

#### C. Prove runtime in Debian and CI, not just a successful import

The mapped-header correction and real suspended/killed-worker recovery controls passed; detailed evidence is in
`Docs/Future_Work/Linux_Native_Core_Investigation.md`. Preserve data-only ELF providers and strict image provenance.
Source Debian import, packet table/D1/D2, hidden Vulkan drawing, lost/retry recovery and the selected product-route,
background/transition and lifecycle checks have retained receipts in the focused investigation. Do not repeat them
without a changed boundary. Use the accepted final compiled products from source
`274fa12e11d9b567632ebe643d639174b08e5fe1` for the remaining format work; both passed native identity, private Qt
closure and invisible installed Vulkan CI checks. Retain the receipts under
`.artifacts/evidence/build/linux_products/20261203_final/` and the focused investigation. These observations do not
establish source emission or freshness, physical desktop behavior, hardware audio, power/idle or native GPU pacing.
Use selected profile/API cases with explicit capability limits and separately attribute runtime repack additions.

#### D. Distribution: one frozen Linux payload per profile, multiple wrappers

- [ ] **Freeze validated runtime/tool versions after both platforms clear** (operator, 3 Dec): inventory Python,
  Qt/PySide/Shiboken and wheel/build-tool version authorities and workflow selectors. Pin the validated versions
  consistently, including explicit platform-specific Python patch versions where necessary; preserve the one
  requirements authority and matching native SDK. Admit a later bump only for a documented bug needing an external
  correction, with affected-platform proof. Do not freeze an unverified combination or treat source checks as
  frozen-product acceptance.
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
- [ ] Wire the format builders to the selected runtime entries in the proven common
  `tools/linux_package_stage.py` layout and retain its audit-only receipts separately. Both current frozen
  payloads passed staging with 215 inventoried ELFs each; actual DEBs also passed installed smoke and
  coexistence/removal. Receipts: `.artifacts/evidence/build/linux_products/20261203_final/`.
  Wire the remaining AppImage and release automation; do not repeat the completed local DEB path.
  Compile each profile once, then fan out the validated immutable payload to the existing `.tar.gz`, DEB and
  AppImage. Do not compile separate copies for each format; keep one renderer, settings/runtime/data-path
  authority and version/commit identity. Both Screensaver (`srpss-screensaver`) and Dashboard
  (`srpss-dashboard`) retain distinct package IDs, launchers, settings roots and co-installability; no SMP
  work. Keep GitHub Linux jobs/output separate from Windows and optional in Build Runner; existing Windows
  defaults, commands, artifact retrieval and installation remain unchanged.
- [ ] Audit actual dependencies of executable, native module, Qt plugins and sidecars (ELF dynamic imports, dynamic
  plugin loads, audio/DBus, GL/Vulkan loader/ICD, fonts, glibc floor). Separate bundled libraries from host driver/OS
  dependencies and required vs feature-optional tools. Use versioned host dependency declarations, not a copy of the
  development apt list. Preserve redistribution notices/licenses; avoid bundling a conflicting libc, host graphics
  driver or second incompatible Qt. Test missing-library negative controls on a clean minimal baseline, not just the
  already provisioned Debian. Use `tools/linux_payload_inventory.py` on each finished payload; its recursive
  ELF/name/version receipt is an audit input, not loaded-origin or dependency-closure acceptance. Use
  `tools/linux_deb_dependencies.py --stage <verified-deb-stage> --output <new-receipt.json>` on the target Debian
  baseline for versioned linked Depends. Both final stages passed real owner analysis after the licensed bzip2
  alias/provider correction; the original incomplete payload remains a negative control. Debian
  `dpkg-shlibdeps`/binutils must be available explicitly; private package downloads alone do not establish a working
  toolchain or dependency closure.
- [ ] **Finish DEB release integration:** local assembly, actual installed launchers (`/s` native Vulkan
  drawing/transition and `/c`), same-version reinstall, both installation/removal orders, tar coexistence with
  explicit keep-data flags and three authored-data preservation markers passed for both profiles in Debian 13.
  Completed evidence belongs in `Linux_Native_Core_Investigation.md`, not another replay checklist.
  The Build Runner's Linux job builds the DEB from the compiled payload and installs it on a clean Debian 13
  (`linux-build.yml` job `deb-install`, Linux_Guide §7; 5.1.51 proved in run 48179791209). Its dependency receipt is
  bound and kept in `.artifacts/evidence/build/linux_packages/`. Remaining: a version-changing upgrade in that job.
  Debian 13 dependency names do not establish Ubuntu support. No publication is implied.
  Use `tools/linux_deb_package.py`; the guide owns its CLI. Do not rerun the tar installer as root or replace
  authored data. Optional Screensaver idle activation stays user-controlled; no lock-screen/autostart feature.
- [ ] **Finish AppImage release integration:** use the implemented `linux_appimage_package.py` and
  `linux_appimage_extract.py` with the guide's selected-profile commands and central toolchain pins. Both images
  assembled from the existing payloads and passed exact extraction/inventory, hidden Vulkan AppRun `/s` and `/c`,
  relocated-path and test-owned shared-data checks. Do not repeat these as source-only preparation. The Build Runner's
  Linux job assembles, unpacks and smokes the image (Linux_Guide §7; 5.1.51 proved in run 48179791209). Remaining:
  replacement by a later-version image in the clean-baseline release check. Retain host prerequisites and
  user-controlled idle/desktop integration; do not add an installer/initializer or automatic desktop writes. Normal FUSE
  mount/launch is an environment watchlist item: Debian WSL has no suitable fusermount executable. Extraction is
  explicitly separate evidence, not a FUSE pass; this unavailable environment check does not require operator
  intervention or postpone Settings indefinitely.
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
- [x] Marked `requirements.txt`, `scripts/linux/setup.sh`, `.venv-linux`; headless env/runner/pytest wrapper; conftest
      isolates XDG.

### Phase 2: runtime correctness

- [x] Links open directly; Windows helper never scheduled/written; Gmail desktop check; Qt folder opening.
- [x] Theme material underlay for Glass/Acrylic; orbit Qt grab; folder spelling follows OS rules.
- [x] Linux credential protection source port: `core/secret_service_key.py` supplies one per-user key from
  Secret Service; `core/windows/dpapi.py` seals `sskey::` files with AES-256-GCM. Steam save/load/availability,
  Gmail OAuth, legacy-token migration and IMAP use the protected platform format. Linux rejects `plain::`
  protected-file payloads; legacy OAuth JSON migration encrypts before replacement. Missing/locked/cancelled/
  malformed keyrings fail closed; an encrypted Secret Service transport session is required before key I/O.
  Locked collections/items are unavailable: SRPSS never unlocks or executes creation/deletion prompts.
  Keys use `application/octet-stream`; failed readback attempts bounded deletion of only the new item.
  The pinned Jeepney adapter supplies finite connect/auth/Hello/send/reply timeouts; its auth-stage NUL
  write may retain the connect timeout, so the overall budget is rechecked before Hello rather than
  claimed as a strict whole-operation wall-clock SLA. Mutex/flock contention fails closed.
  Steam/IMAP/OAuth have distinct authenticated purposes; pre-release global-AAD Linux blobs require
  explicit reauthentication (no insecure universal-AAD retry). Historical Linux `plain::` IMAP JSON
  is atomically encrypted once when possible; otherwise it stays unused and byte-identical and the next load
  retries, under the canonical IMAP migration/save/delete lock. IMAP verification/storage runs on existing I/O
  workers; only prepared state/signals commit on GUI after request/lifetime checks. Cancelled publication
  restores prior bytes while still locked. Signout cancels pending saves and immediately tries the file
  lock without waiting; busy/unlink failure preserves GUI connection state and asks for retry. No queued
  delete can be lost at shutdown or remove a newer save. Linux Steam GUI status is explicitly unchecked;
  input syntax can admit an explicit worker Test and Save, which verifies the keyring during persistence.
  Availability is explicitly `None` (unchecked), distinct from known unavailable: controllers and onboarding
  keep saved-file presence without claiming keyring readiness. Terminal/cancelled requests release their
  extra plaintext references; UI destruction callbacks use weak references and are disconnected on completion.
  If cancellation rollback itself fails, the worker logs the failure and tries to unlink only its exact new
  payload; if the OS denies cleanup too, it emits a critical diagnostic requiring file removal. Filesystem
  refusal cannot be presented as successful cancellation/signout. Writer serialization covers cooperating
  SRPSS processes; the extra content comparison is best effort against uncooperative external writers.
  A missing default collection is refused, never implicitly created. Windows DPAPI bodies, file
  paths/write behavior and legacy `plain::` reads remain unchanged. Dependencies are Linux-marked only.
  Keys are looked up per operation rather than cached. Deleting/replacing a key makes existing files
  unreadable and requires reauthentication; reads never create a replacement, a later save may do so.
  Native gate: `tests/test_linux_secret_service_real.py` (Linux only; skips without gnome-keyring, dbus-daemon
  and dbus-monitor). Each test owns a private D-Bus session bus with no service activation and its own
  gnome-keyring, whose login collection the test unlocks outside SRPSS with a generated password; dbus-monitor
  records every method call. It proves:
  - the pinned jeepney, SecretStorage and cryptography are the versions under test;
  - with no service, or a keyring nobody has unlocked, the operation is refused and nothing is created;
  - a collection locked outside SRPSS fails closed and stays locked, and a legacy IMAP file stays unused and
    byte-identical until the collection is unlocked;
  - SRPSS never sends Unlock, Prompt, Dismiss, CreateCollection or SetAlias;
  - a stalled daemon fails closed at the 5 s bound and a killed one at once;
  - four first-use processes make one key;
  - Steam, IMAP and lock files are 0600 under umask 022.
  gnome-keyring stores no content type (every secret reads back as `text/plain`); the wire carries
  `application/octet-stream` and the key's bytes come back intact. Passed in Debian 13 with gnome-keyring 48.0,
  installed on the operator's yes (7 Dec). Controls: first use without the creation lock and an `Unlock` call
  on the bus each fail it.
- [ ] Packaged credential dependencies: the native gate runs from source with the pinned venv. No frozen Linux
  product has yet loaded secretstorage, jeepney and cryptography or held a key. Proof: a credential leg in the
  packaged probe (`tools/linux_product_proof.py`) that round-trips one test key against a private gnome-keyring,
  run at the next Linux build.
- [x] Texture adoption and image-pool retention bound on Linux; app-volume live listener.
- [ ] Optional: KWin/picom blur-behind for Glass on desktops that offer it (refines the opaque underlay).
- [ ] Window Motion (main's step 7, accepted on Windows 8 Dec; Spec.md "Window Motion"): on WSL2 (WSLg, Wayland) at
  the next Linux boundary, on the operator's yes: the Studio's content-ready reveal and fades run in-scene; Settings
  fades where the compositor honours window opacity, else shows and closes at once; no slide and no slide controls.
  Each branch is unit-tested on Windows (`test_settings_window_motion.py`, `test_window_motion_settings.py`).

### Phase 3: test suite on Linux

- [x] Collection error fixed (live-check harness); `test_s_hotkey_workflow.py` abort was a stale stub on every OS
      (fixed).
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
    not reap zombies (`test_worker_parent_death`; its 12 Dec rewrite for R-284 counts a zombie as ended, so rerun it
    there before keeping it on this list);
  - a failed real-window test followed by another real window can segfault under llvmpipe
    (`test_visualizer_plain_orbit.py`; reproduces on `main`).
  At an admitted milestone, rerun the balanced two-worker suite (`tools/linux_pytest.py --chunked --jobs 2`)
  and compare with the same baseline; `--isolated` is opt-in diagnosis, not a routine gate.
- [ ] Linux defects from the 7 Dec Debian 13 run (full suite: 17279 passed, 379 failed, 792 skipped, 28 errors; about
  150 failures are the stage's missing git, the rest software GL, no Secret Service and Windows-only metrics):
  - Transition capture reads one frame late: `NativeTransitionCapture.render()` returns the previous frame (a page
    curl at progress 0.4 matched the source on the first read, the curl on the second). Likely about 80 transition
    pixel failures (page curl, volumetric dissolve, jigsaw, burn, blinds, crumble, disintegrate, tile departure). In
    the native hidden host's read-back: needs a native build. Likely the defect Windows fixed on 7 Dec (`9aad9594f`:
    a rebuilt effect draws nothing while its pipelines warm and keeps the old picture, which the capture returned; it
    now waits on the core's own `warm_pending` and draw count). Rerun these tests on a tree with that commit before
    any native Linux work.
  - Studio exit heap corruption: Escape or close aborts in `free` inside a QImage/QRasterPaintEngine destructor
    during Qt Quick's deferred delete, reproducible alone (`test_oscilloscope_studio.py`, line 663; the Neon Lake and
    Spectrum Studio tests too).
  - MPRIS shutdown hang: `ThreadManager.shutdown` waited 60 s+ in `test_settings_live_family_presence_l3a` on the
    MPRIS listener lane, its worker still blocked in `listen_for_changes` on the real session D-Bus.
  - Untriaged: group 13's Waveform floor and ribbon tests, widget-border, `surface_opacity_adjust`,
    `style_overrides_borderless`, the Studio composition and glyph tests, `text_shadow_geometry`, `scene3d`
    target/stream/compute.
- Health check at head, 20 Dec (`ab4c720de`, the GitHub Linux module of the full build of 20 Dec with the DLSS runtime;
  Linux_Guide §10), after a Windows reinstall left a fresh Debian, re-provisioned by `scripts/linux/wsl_provision.sh`
  (dozen and d3d12 on the RTX 4090 again) and `setup.sh`: the Linux-only tests 123 pass (fewer than 18 Dec because seven
  platform-free files left the `test_linux_` prefix for the Windows suite, `5fdd20552`). The saver ran 25 s on Xvfb
  (burn and shatter transitions, clock and visualizer widgets) and Settings 15 s with the 3D Quality page, drawn, with
  no log finding (`~/SRPSS-testing/health-20261220/ab4c720de`, runs `_035013`, `_035048`).
- Health check at head, 18 Dec (`071d0e3af`, the GitHub Linux module ABI 66 of `ad19ab2a`; Linux_Guide §10): the
  Linux-only tests 181 pass, 3 fail, all stale tests (filed in SideDefects, 18 Dec): two Linux Dashboard build-contract
  fakes (the job is now default-selected; the gitpack fan-out's shape moved) and the graphics-error receiver test's host
  stand-in, which lacks `.state`. The saver ran 25 s on Xvfb (crossfades, a burn transition, widgets) and Settings 15 s,
  drawn, with no log finding (`.artifacts/evidence/display/linux_headless/20261218_run_172242`, `_172316`).
- Health check at head, 7 Dec (`7c5029ced`, the GitHub Linux module of run 47842560685 at `4e428eaba`, ABI 58;
  Linux_Guide §10): the Linux-only tests 170 pass; four stale build-contract fakes failed and were rewritten that day
  against the current tooling (native identity, installed probe, dispatch-only launcher; 18 pass in Debian, each with
  a mutation control); the saver ran 25 s on Xvfb and Settings
  15 s, drawn, with no warning or error. The 6 and 7 Dec Linux product builds failed in Build Runner's pairing (the
  products took the previous native run's ID beside a fresh native build), fixed in 29d61cad4.
  Fixed in that run: the ELF check refused Debian 13's Mesa (a shared version-definition chain) and the QML JIT's
  executable memory file, so the native core never loaded; WSLg's `WAYLAND_DISPLAY` reached the children and opened
  their windows on the desktop (`tests/conftest.py` now refuses a Linux run that could reach the visible desktop).

### Phase 4: Linux backends

- [x] MPRIS media controller; parec monitor capture; pactl system/app volume.
The Visualizer worker is the default on Linux; `--viz-in-process` selects the in-process route. POSIX FIFO,
shared-memory and worker recovery evidence is recorded in the focused investigation, and §2C owns remaining
runtime and frozen-product checks. WSLg evidence does not establish physical desktop or PipeWire behavior.

### Phase 5: build and desktop integration

- [x] `tools/linux_build.py` / `scripts/linux/build.sh` product + `install.sh`; local build and
      `tools/linux_smoke_dist.py` pass.
- [~] `.github/workflows/linux-build.yml`: screensaver and Dashboard selectable (`profile` input or
      `linux-build/dashboard-*` tag); neither profile's updated workflow has yet received a GitHub acceptance run.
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

## 3. Physical Linux desktop: watch list, no boxes

No machine here has a physical Linux desktop and none will (operator, 8 Dec: "we will never ever have the hardware to
test that"), so nothing below is a box or a gate. Each line says where to start when a user reports it.

- GPU performance, vsync and pacing; X11 against Wayland (XWayland). Users run natively, where the driver presents
  without a copy; WSL's frame rate is WSL's presentation, not SRPSS (Linux_Guide §10, GPU route). Start from
  `[VULKAN_DEVICE]` in `screensaver_qml.log` and the scene_fps of `screensaver_perf.log`.
- Multi-monitor and mixed DPI; real players (Spotify, Firefox) over MPRIS; PipeWire desktops.
- Settings' look on a real desktop (the underlay against taste); fonts on common distros.
- Settings over the topmost saver (R-279). Linux has only the fallback: Settings and the Studio take the display
  window's stays-on-top hint (`ui/settings_owner.own_window`). Start there if Settings stays behind the displays,
  or a browser it opens (Gmail's Authorize) does. On Windows, `core/windows/window_band.py` moves the displays out
  of the topmost band; it does nothing elsewhere.
- Display power (`core/display_power.py`). On GNOME a real blank (`PowerSaveMode` != 0) parks the Visualizer and
  stops rotation, and unblank resumes them. On other desktops, or without a session bus, the inert backend logs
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
tests/test_media_volume_runtime.py tests/test_native_thread_pools.py
tests/test_s_hotkey_workflow.py tests/test_visualizer_live_check.py tests/test_core_audio_callback_probe.py
tests/test_scene3d_spheres.py tests/test_scene3d_spheres_mirrors.py tests/test_extruded_bubble_renderer.py
tests/test_extruded_bubble_world_gpu.py tests/test_qt611_shader_admission.py tests/test_combo_popup_single_outline.py
tests/test_theme_typography.py tests/test_account_setup_controllers.py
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

- `tests/test_visualizer_presets.py`: 3 failures on HEAD (Waveform preset JSON lacks `mode`; Sine pill disabled — Sine
  since retired).
- Stale tests failing on every OS (seen in the Linux suite, not Linux work): authored preset/content drift
  (`test_visualizer_preset_completeness` 13, `test_defaults_schema_authority`, `test_onboarding_selection` missing
  `visualizer_waveform_ribbon.png`, Sine-disabled dormancy/enable/technical-sync tests, Waveform/Shockwave pose and
  range tests, missing frozen-settings fixture for newer modes in `test_qt611_shader_admission`); stale stubs
  (`test_input_gain`, `test_monitor_replay_admission`, `test_transition_distribution` 3,
  `test_startup_source_onboarding_resume`, `test_settings_theme_lifetime_contract`,
  `test_qtquick_custom_layout_owner` 8 raw musical replay); source-text assertions (`test_feed_f2_contract`,
  `test_frame_trace`, `test_test_suite_durability`, `test_release_media`).
- `tests/test_build_runner.py::test_preflight_passes_a_complete_release_tree`: missing Waveform floor textures.
- Reddit cards display raw `requests` exception text (proxy/connection errors) to the user.
- Headless churn: main-process RSS ~490 → 780 MB over three hotplug generations under llvmpipe; not investigated.

## Bounded packaging follow-ups

- [ ] Classify Qt FFmpeg optional PipeWire symbol warnings observed during the isolated direct loader probe;
  retain diagnostics and test the intended optional-feature policy. Proven Pulse/parec behavior is separate.
- [ ] Investigate the nonfatal GitHub Screensaver cache-save failure on run `47136801008` at the next Runner
  maintenance slice; the product build and smoke succeeded. Do not rebuild solely for this annotation.
