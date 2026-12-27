# GitHub Remote builds (Build Runner's third tab)

The two expensive Windows builds, **Screensaver + Diagnostic** (`SRPSS_Screensaver.scr`, one compile, also published as
`SRPSS_Screensaver_Diagnostic.scr`) and **Dashboard** (`SRPSS_Dashboard.exe` and its one-dir payload), can compile on
GitHub's free Windows runners instead of this machine. Build Runner sends each one to GitHub, follows it, downloads
the result, validates it, puts it into `release\` exactly where a local build would, and can then compile the
installers locally. Nothing is virtualised or compiled locally for the remote products: no WSL, Docker or Hyper-V.

Local Debian WSL2 is a separate, on-demand Linux verification lane, not a dependency of Remote builds.
`Linux_Plan.md` §2 owns Linux-native runtime acceptance and packaging extensions; the
[Linux guide](Linux_Guide.md) §10 and [guardrail](../Guardrails/Linux_Compatibility.md) own WSL isolation
and Windows continuity. Existing Windows jobs, defaults, paths and artifact validation must stay unchanged.

Owners: `tools/github_remote_build.py` (the remote contract, both sides), `.github/workflows/windows-build.yml` (the
runner job), `tools/build_runner.py` (the tab). Normal and Repo Venv are unchanged. The product's native core
has its own workflow on the same contract (section "The native core module").

## One-time setup

1. Install the GitHub CLI: `winget install GitHub.cli` (Build Runner's pre-flight says so if it is missing).
2. Sign in once: `gh auth login` → GitHub.com → HTTPS → log in with a browser. The account needs write access to
   `Basjohn/ShittyRandomPhotoScreenSaver` (dispatching a workflow requires it). Check with `gh auth status`.
3. The workflow file must be on the default branch (`main`); GitHub only offers manual runs of workflows it lists
   there. It is committed on `main`, so this is already true.
4. The repository must allow GitHub's own actions (`checkout`, `setup-python`, `cache`, `upload-artifact`): Settings →
   Actions → General → Actions permissions → "Allow Basjohn, and select non-Basjohn, actions and reusable workflows"
   with **Allow actions created by GitHub** ticked. With "local actions only" every run ends at once in
   `startup_failure` (the first attempt, 8 Nov 2026); pre-flight now names this setting before dispatching, and a run
   GitHub refuses to start is logged with its link as an unattributed diagnostic unless it is bound to the exact
   request. Only exact-token run discovery acknowledges a dispatch. The Linux workflow needs the same setting.

## Running a remote build

1. Commit and **push** what you want built. GitHub builds the pushed commit, never your working tree.
2. Open Build Runner (`python tools/build_runner.py`, or `--mode github`) and choose **GitHub Remote**. (`--debug`
   prints the window's DPI awareness mode as it opens; Build Runner reads no environment variable flags.)
3. Read the pre-flight line. It names exactly what GitHub will build: `GitHub builds origin/main @ 1a2b3c4d: <subject>`.
   It warns when your local HEAD is not that commit (unpushed commits) or when you have uncommitted changes, which
   are not part of the remote build.
4. The defaults are ticked (the operator, 8 Dec 2026: both cores and the Linux Dashboard): **Screensaver + Diagnostic
   (GitHub)**, **Dashboard (GitHub)**, **Native Core Module (GitHub)**, **Linux Native Core Module (GitHub)** and
   **Linux Dashboard (GitHub runner)**. **Reddit Helper (local)** is pre-selected when its fingerprint says it is stale,
   and the two installers are pre-selected as on the venv tab. There is no Linux Screensaver job: it is never built
   (operator, 20 Dec). A default the pre-flight marks unavailable (the native cores while local HEAD is not the pushed
   commit; a Linux build without `gh` or an accepted Linux native manifest) is unticked and greyed, never a blocker; the
   headless `--run` drops it from its default with a `Not selected (unavailable)` line, and an explicit `--select` of it
   refuses.
5. **Start Selected.** Each dispatch is acknowledged by exact run visibility before the next request starts;
   queued/building products then execute in parallel on separate runners. Each row shows `Queued`, `Building`,
   `Downloading`, `Validating`, `Publishing`; the progress line shows the runner's current step, and a **GitHub run**
   link opens the run in your browser. The Linux Dashboard, when selected, also starts a separate Ubuntu run on the same
   pinned commit and downloads its separately named tarball into `release\linux` (`Docs/Guides/Linux_Guide.md` §7).
   Their local monitoring runs independently from the Windows pipeline. While GitHub builds, the Reddit Helper (if
   selected) builds locally.
6. When a Windows run succeeds its artifact is downloaded, validated and published; then the selected installers compile
   locally. None of this waits for the Linux run: it has its own process owner on its own thread, so a Windows product
   is published (or its failure reported) as soon as its run ends. The pipeline reports done once all selected Linux
   builds have ended too. A typical run takes about as long as a local build (the runner has 4 cores); your machine
   stays idle.

**Emergency Stop** (or closing the window, after a confirmation that defaults to keeping the build) cancels the real
GitHub runs (`gh run cancel`, the Linux Dashboard's included), not just the local monitoring, and stops any local step.
The Linux job's process owner follows the pipeline's, so one stop ends both. A Linux job stopped before it began
following its run still cancels it: the run is found by the run token its log names (or, for a temporary `linux-build/*`
tag, by the tag, which is also deleted). Already published products stay published; an interrupted download keeps the
previous payload.

Headless (for scripts, or the lead when the operator asks for a build):

```
python tools/github_remote_build.py run --target screensaver --target dashboard
```

Ctrl+C cancels the runs on GitHub. Installers are compiled from the Build Runner tab.

### The run GitHub returns at dispatch (20 Dec 2026)

GitHub's dispatch API returns the run it created (February 2026; `gh` 2.87+ asks for it and prints the run's URL).
Both runners (`tools/github_remote_build.py` and `scripts/linux/build_from_windows.ps1`) follow that run at once: its
workflow path, dispatch event and commit are checked (a later commit on the branch that descends from the requested one
is the same request, since the workflow checks out `inputs.commit` and the manifest records it), and a title GitHub
has not filled in yet (the workflow's declared `name:`) is accepted. The title lookup below runs only when GitHub
returns no run. Why: on 20 Dec GitHub held accepted runs in its queue for 5 to 10 minutes, listed only by the bare
workflow name, so the 2-minute title lookup gave up on green builds three times. The API's `name` field follows a
filled-in title, so it never stands for "not processed yet". A run stuck before GitHub's queue (no jobs, "has not been
queued yet") can be neither cancelled nor deleted through the API; it uses no runner time.

### Recovering a dispatch whose run appeared late

A successful dispatch can remain invisible beyond the client's discovery deadline. The pending message and
`build_evidence/build_runner_<target>_<token>.log` retain the exact commit and token; an invisible run is not evidence
that dispatch failed. **Recover that identity before any retry; do not dispatch a duplicate.**

```
python tools/github_remote_build.py recover --target native_module --commit <full-original-sha> --token <original-token>
```

Recovery performs one bounded lookup (the commit's list, then the workflow's own) and never dispatches. If still
invisible, it reports **visibility pending**, returns nonzero and prints the same recovery command for a later attempt.
`--run-id <id>` may name a known run; both discovery routes verify the exact workflow path, dispatch event, full head
SHA and canonical target/source/token title before following it. Ambiguous matches or identity mismatches are refused.
The original dispatch log is preserved and recovery attempts append to it.

Once identified, recovery uses the existing terminal monitor, artifact download, manifest validation and publication
owner. The requested full commit and token still bind artifact acceptance; neither today's branch tip nor a new token
is substituted. The commit must exist locally so its version, Qt pin and shader list can be read. Recovery can
publish that explicitly requested earlier commit even when local HEAD has moved; it does not assert that the installed
module matches today's source. Ctrl+C uses the existing cancellation behavior for the verified run. Installer work
still belongs to Build Runner.

## What gets checked before anything is replaced

- **The commit.** The SHA is fixed at pre-flight and re-checked at START: if `origin/<branch>` moved meanwhile, nothing
  is dispatched (press **Run Pre-flight**). The runner checks out that exact SHA, verifies it, and
  refuses to describe any other.
- **The build itself.** The runner runs the canonical worker (`scripts/venv/build_nuitka.ps1` or
  `scripts/venv/build_nuitka_dashboard_onedir.ps1`) with all of its own checks: defaults authority, QML source contract,
  QRC regeneration, product assets, runtime dependencies, the frozen module/source audit, the onefile payload and
  shader contracts, and its publication step. Nothing is skipped or weakened for remote builds.
- **The download** (into `build\github_remote\<token>\<product>\` first). `remote_build_manifest.json` must name the
  requested product, commit, version (read from that commit's `versioning.py`) and run token. Every payload and
  report file must match its recorded size and SHA-256; no unlisted file may be present; the diagnostic copy must
  be the same binary as `SRPSS_Screensaver.scr`; the primary binary's Windows product version must equal the version.
- **The native core it carries** (N2.1). Each product run first runs the native workflow for the same commit and token
  (the job `native`; a core that does not compile or fails its import check fails the product run). The build job
  validates that artifact against its checkout and places it in `release\native_module` with its own manifest
  (`tools/github_remote_build.py place-native`) before the compile, the worker embeds it, and
  `tools/windows_product_native_probe.py` launches the produced executables (the Screensaver and its Diagnostic
  companion, or the Dashboard) with the staging tree and the build-tree copy hidden, requiring each to load the core
  from its own payload (`build_evidence\native_core_frozen_probe_<product>_<token>.json`, one required report per
  product so the products' reports cannot overwrite each other). Locally the download is refused unless the carried
  core's manifest names this commit, version, token, source, the commit's pinned Qt and shader sources, lists exactly
  the files the product publishes in `release\native_module`, and the report says every executable loaded the core from
  its own runtime root with the staging tree out of sight. Each product job carries its own compile of the core in its
  artifact and manifest, and that copy is never published locally: `release\native_module` is written only by the
  `native_module` target (the Native Core Module job), so it cannot disagree with the product beside it by last writer
  (each distributable carries its own bytes; a local build reads `release\native_module` as the core to embed).
- **Publishing.** Only then are `release\screensaver` + `release\diagnostic` (Screensaver) or `release\dashboard`
  swapped in. If a swap fails (for example a running `.scr` locks the folder,
  or a Python process holds the native core) the previous payload is restored. A failed run, download or validation
  never touches `release\`.

## Where things land

Batch receipts (runner logs, evidence ZIPs, the retrieved worker and probe reports) live in **`build_evidence\`**
(`tools/build_evidence.py: build_evidence_dir`, the one definition every writer and reader uses), never in `logs\`:
each source launch of the product clears `logs\`. The start of a batch (Build Runner, or `github_remote_build.py run`)
clears that folder's receipts for the jobs it is about to build; a job outside the batch keeps its last receipts, which
the installer guard needs. Nothing is kept by date or count. Inside the GitHub artifact the reports are still `logs/`
paths; only the local destination moved. A local PowerShell worker still writes its raw reports to `logs\`; its
evidence ZIP (in `build_evidence\`) bundles them.

| What | Where |
| --- | --- |
| Screensaver + Diagnostic | `release\screensaver\SRPSS_Screensaver.scr`, `release\diagnostic\SRPSS_Screensaver_Diagnostic.scr` |
| Dashboard | `release\dashboard\` (onedir, `SRPSS_Dashboard.exe`) |
| The native core | `release\native_module\` (`_srpss_native_core.pyd` and its `remote_build_manifest.json`), published only by the Native Core Module job; each product's carried copy stays in its artifact, and its probe report is `build_evidence\native_core_frozen_probe_<product>_<token>.json` |
| Installers (local) | compiled to `release\installers\Setup_SRPSS_Screensaver_Win-x64.exe`, `release\installers\Setup_SRPSS_Dashboard_Win-x64.exe`; moved to `release\gitpack` when the batch ends (below) |
| What the operator publishes | `release\gitpack\` (flat): the two installers, and the Linux Dashboard's tarball, DEB and AppImage; see "Build output: `release\gitpack`" |
| Runner log per product | `build_evidence\build_runner_<product>_<token>.log` (Log link: dispatch, run URL, status, validation; the failed steps' log tail on failure) |
| Worker reports from the runner | `build_evidence\build_nuitka[_dashboard_onedir]_{,report_,footprint_,frozen_audit_}<token>.*` |
| Evidence bundle | `build_evidence\build_evidence_<product>_*.zip` (Evidence ZIP link; same bundle as a local build) |
| The run on GitHub | the row's **GitHub run** link (artifacts expire after 3 days; failure logs after 7) |

## Installers (local)

The stock `windows-2025` runner [software
inventory](https://github.com/actions/runner-images/blob/main/images/windows/Windows2025-Readme.md) was checked on 3 Dec
2026: it lists Inno Setup **6.7.1**, below the scripts' **6.7.2** minimum. Keep compilation local until the hosted
compiler meets that minimum; do not weaken the `.iss` guard or assume the runner has the latest upstream release. A
future migration must validate the compiler before the expensive product build, carry installer hashes/provenance
through the remote manifest, and compile only after the matching payload/native probe and Screensaver helper are
available. Reuse the existing workers and admission owner; do not create another dispatcher or an unpinned automatic
compiler upgrade.

The installers are local jobs, exactly the venv tab's own: the same Inno Setup path (`ISCC.exe` from the Inno Setup 7
then 6 install folders, else PATH; `--iscc <path>` on `tools/build_runner.py` is the only override, no environment
variable) and version stamping, compiling
whatever `release\` holds (operator, 8 Nov: "It's supposed to be local, github has no say"). On this tab they run after
this run's GitHub products are published when those are selected, and straight away when they are not (for example
after an earlier GitHub run or a headless `tools/github_remote_build.py run`). Like the venv tab, an installer is
compiled even when its product's build failed in the same run: it packages the previous payload, which a failed
retrieval leaves in place. The Screensaver installer packages `release\reddit_helper` as it is: select **Reddit Helper
(local)** when its badge says rebuild.

**Input guard.** Before ISCC runs, the installer's input (`release\screensaver\SRPSS_Screensaver.scr`,
`release\dashboard\SRPSS_Dashboard.exe`) is hashed and compared with `published_artifact.sha256` in the newest
`build_evidence\build_evidence_<product>_<token>.zip` (written when that build was validated and published). A missing
or failed evidence record, or any difference in the bytes, refuses the compile and leaves the previous installer in
place. The evidence identifies the product's primary executable only; the rest of the Dashboard folder and the Reddit
Helper are not hashed by it.

## Build output: `release\gitpack`

After everything in a batch has finished (compiles, validation, probes, installer compiles) and every selected job
succeeded, the Build Runner's last stage (`github_remote_build.collect_gitpack`; the kinds are declared once in
`GITPACK_KINDS` beside the targets) **moves** what the operator normally publishes into the flat folder
`release\gitpack`: the Screensaver and Dashboard installer executables, and for Linux the Dashboard's tarball, DEB and
AppImage only. The Linux Screensaver is never collected. Nothing else lands there.

- Only the kinds whose job succeeded in this batch move; items of other products from earlier batches stay as they are.
  A failed or aborted batch moves nothing.
- An item arrives under a temporary name and replaces its previous version in one rename (no half-written file under
  the real name); older versions of the same kind are removed from `gitpack`.
- The Linux Dashboard job brings down its tarball (`release\linux\`), DEB (`release\linux\deb-debian13\`) and AppImage
  (`release\linux\appimage\`) from one GitHub run (`Docs/Guides/Linux_Guide.md`, "Package staging and DEB assembly").
  A job's items are one set and move together or not at all (operator, 9 Dec: "Appimage and Debs need to come together
  in the gitpack too"). If part of a succeeded job's set is missing, none of it moves, the rest stays where the job put
  it, and the batch fails, naming both. An item that was never there is listed as not found.
- A moved item is no longer at its old path (`release\installers\`, `release\linux\`): a Linux Dashboard tarball for the
  WSL lane (`Docs/Guides/Linux_Guide.md`) is then read from `release\gitpack\`. The pre-flight does not warn about a
  missing installer that sits in `gitpack`.

## The native core module (job `native_module`)

The native core is compiled only on GitHub (operator, 12 Nov 2026), by `.github/workflows/native-module.yml`.
Its `source` input accepts only `native/core`:

| Job key | Source | Module | What it is |
| --- | --- | --- | --- |
| `native_module` | `native/core` (the workflow's default source) | `_srpss_native_core.pyd` | the product's native core (D5.7); imported only by `rendering/native/` |

It is a target of the same contract as the products: the workflow compiles it, `tools/github_remote_build.py`
dispatches (with `source=<folder>`), follows, cancels, downloads and validates it, and **Native Core Module (GitHub)**
on this tab runs it. It is pre-selected with the Linux core (8 Dec 2026), and drops out of the default while local
HEAD is not the pushed commit; products carry the core either way, with no standalone module installer.
The workflow is reusable (`workflow_call`): every product run calls it for `native/core` and publishes the core in
`release\native_module` on the runner (section "What gets checked before anything is replaced"); only this target's own
retrieval publishes `release\native_module` locally, a product retrieval does not.

**The lead's commands** (agents never start them, nor any other build):

```
F:\Programming\Apps\ShittyRandomPhotoScreenSaver\.venv\Scripts\python.exe <checkout>\tools\build_runner.py --mode github --run --select native_module
```

`<checkout>` is the checkout whose
`release\` should receive the module: the main checkout, or an agent's worktree (see below). The same runs are
`python tools/github_remote_build.py run --target native_module` without the Build Runner pre-flight, or the tab's
checkbox in the window. The first native build, the P1 spike, is history
(`Docs/Historical_Work/Native_Core_P1_Spike.md`); its lasting proof is in
`native/core/python/host_check.py` and `composite_check.py` (Harness Index).

**What the runner does** (`windows-2025`, about the products' toolchain): checks out the exact pushed SHA and verifies
it; resolves the source's target (`tools/github_remote_build.py native-target --source <folder>`, refused for a folder
no target builds, and checked against the target the run was named for, which Build Runner looks it up by); reads the
Qt version, which is one value: `requirements.txt`'s `PySide6==x.y.z` pin (`tools/native_sdk_fetch.py
--print-qt-version`; each source's CMake guard reads the same pin); creates the repo `.venv` from `requirements.txt`
(PySide6: `qsb.exe` and the Qt DLLs the module binds to); creates a tool venv from `native/tool_requirements.txt`
(ninja, py7zr); fetches that Qt's SDK with `tools/native_sdk_fetch.py` (its entry in `QT_SDKS`: the msvc2022_64 qtbase
and qtdeclarative archives and the Vulkan-Headers release, each checked against its pinned and published sha256 before
anything is extracted; cached per Qt version and script hash); runs `<source>\build.cmd`, the one CMake invocation
(every source takes the same four arguments; MSVC found with `vswhere`, Ninja, Release, Qt Quick part on); runs
`<source>\python\import_check.py`, the GPU-free part (the runner has no GPU device): for the core it loads the module
through `rendering.native` (the exact-Qt guard, the Qt and ABI checks, the MSVC runtime origin check of
`rendering/native/runtime_check.py`, read from the module file before the import: no `msvcp140` import, the loaded
`vcruntime140` copies at least as new as the compiler) and checks the Qt DLLs came from PySide6's folder.
Then it stages (refused when the module, or a baked shader for any shader source in `<source>\shaders\`,
is missing) and uploads.

**What is checked before `release\<job key>` is replaced:** the local HEAD must be the pushed commit (an unpushed or
diverged HEAD makes the rows unavailable at pre-flight and is refused at START; the products, by contrast, build the
pushed tip and warn). The download must name the requested commit, version and run token like a product, plus its
source folder, the Qt that the built commit's `requirements.txt` pins, the PySide6 release of that Qt and an MSVC
version; the `.pyd` must be listed, and exactly one baked shader per shader source the built commit has in
`<source>\shaders\` (read with `git ls-tree` at that commit); every listed file must match its
size and SHA-256 and no unlisted file may be present. Only then is `release\<job key>` swapped (a locked `.pyd`, for
example a Python process that imported it, makes the swap fail and the previous module is restored).

### Windows frozen-product native-core gate

A successful standalone native-module build or probe does **not** prove a Windows product carries that module. The
packaged product gate is intentionally redundant because a prior workflow could build a correct native core beside
the product while Nuitka froze an executable that did not contain it.

For every Windows Dashboard/Screensaver product build:

1. the validated native payload is placed in the product's build input **before** Nuitka/freeze;
2. the frozen source fingerprint includes the exact native module bytes/identity, so changing, omitting or replacing
   the native payload changes or invalidates the product fingerprint;
3. `tools/frozen_build_audit.py verify` validates the real frozen artifact against that fingerprint;
4. `tools/windows_product_native_probe.py` launches/probes the **actual produced executable**, not a sibling
   `release/native_module`, and proves packaged native import/identity: it hides `release/native_module` and the
   ignored `rendering/native/_srpss_native_core.pyd` for the launches (restoring them, refusing a leftover
   `.probe_hidden`), and each probe must report a core inside its own runtime root; the product build refuses to
   fingerprint or verify unless that build-tree copy is byte-identical to the staged core and the staged core matches
   its own manifest (`frozen_build_audit.native_core_identity`, recorded as `native_core` in the frozen receipt);
   the core loads the upscaler runtimes its manifest lists (`srpss_ngx.dll`, `nvngx_dlss.dll`, FFX's loader and
   upscaler DLLs) from its own folder, so the layout copies each one beside the build-tree core (ignored
   `rendering/native/*.dll`), includes it as data at `rendering/native/`, and the same identity holds each copy to
   its staged one; the third-party notices name NVIDIA DLSS and AMD FidelityFX with the licences staged under
   `release/native_module/licences/`;
5. the product's native-probe receipt is required for publication/retrieval. Missing report, mismatched identity,
   absent packaged module or a probe that only succeeds against the standalone module is a hard failure.

These checks belong to the canonical product workers and `.github/workflows/windows-build.yml`; do not replace
them with a separate "native build passed" badge. When changing packaging, fingerprints, Nuitka inputs or native
staging, run the focused negative controls that remove/corrupt the packaged module and verify publication is refused.

| What | Where |
| --- | --- |
| The module | `release\native_module\_srpss_native_core.pyd` and its `shaders\*.qsb` |
| What it was built from and with | `release\<job key>\remote_build_manifest.json` (source, commit, version, Qt, PySide6, MSVC, sha256 per file) |
| Runner log | `build_evidence\build_runner_<job key>_<token>.log` |
| The runner's build log and import check | `build_evidence\<job key>_build_<token>.log`, `build_evidence\<job key>_import_<token>.json` |
| Evidence bundle | `build_evidence\build_evidence_<job key>_<token>.zip` |
| A failed run | the run's `srpss-<job key>-failure-logs` artifact (the logs, CMake's cache and configure log) |

**How a C++ slice iterates** (the agent never pushes or builds; the lead does both):

1. The agent commits its slice in its worktree (its branch is `worktree-agent-<id>`), says so in its journal and asks
   the lead for a `native_module` build of `native/core`.
2. The lead pushes that branch from the main checkout: `git push origin worktree-agent-<id>` (any work-branch name
   works; GitHub runs the branch's own copy of the workflow, so the branch must contain `native-module.yml` with the
   `source` input: GitHub refuses an input a branch's workflow does not declare).
3. The lead runs the command above with `<checkout>` = the agent's worktree, so the validated module lands in that
   worktree's `release\<job key>\` (ignored by git). Pre-flight refuses when the worktree's HEAD is not the pushed
   commit.
4. The agent tests it from there, offscreen and hidden only: the core with
   `python -m pytest tests/test_native_core_module.py` (it skips, saying why, where the module is not built) or
   `python native/core/python/import_check.py --module-dir release/native_module --expect-qt <Qt>`.
5. A failed compile: the row's log names the GitHub run; the failure-logs artifact has the compiler output.
   The next attempt is a new commit, push and run.

The time from dispatch to download is recorded by the lead at N0.9's end-to-end proof; it sets how C++ slices
iterate.

One-time setup beyond the products': `native-module.yml` must be on `main` before GitHub lists it (pre-flight warns
and marks only this row unavailable until then).

Qt upgrades (decision D11, between stages, by the lead): add the version's entry to `QT_SDKS` in
`tools/native_sdk_fetch.py` (from `download.qt.io/online/qtsdkrepository/windows_x86/desktop/qt6_<xyz>/
qt6_<xyz>_msvc2022_64/qt.qt6.<xyz>.win64_msvc2022_64/`: the qtbase and qtdeclarative archive names, their published
`.sha256` and their sizes from the `.mirrorlist` page; the Vulkan-Headers release from `VULKAN_HEADERS`), then change
the PySide6 pins in `requirements.txt`. Nothing else names the version: the workflow, CMake's guard and the manifest
check all read the pin, and a pin with no entry is refused (`tests/test_native_sdk_fetch.py` holds this). The cache key
changes with the version, so the next run fetches the new SDK. Older entries stay in the table as history.

## Linux native core module

The optional `native_module_linux` job uses `.github/workflows/native-module-linux.yml` on Ubuntu 22.04, with
CPython 3.14 standard GIL and the same requirements/Qt pin as Windows. It compiles only the native core:

```
python tools/build_runner.py --mode github --run --select native_module_linux
```

Its source and SDK tool venvs, SDK cache and CMake tree are Linux-specific. `native/core/build_linux.py` receives
explicit build/venv/SDK paths and disables build RPATH. No display, audio, Vulkan ICD or local WSL installation is
needed for this job. Missing runner prerequisites fail with retained logs rather than search-path overrides. Both native
jobs run the staged module's GPU-free tests (its job service's threads, its shader cache) before they hand it over, so
each build proves them on Linux too.

In a mixed remote batch, existing Windows targets dispatch first in their original relative order, then the Linux native
target. Builds execute concurrently. Linux normal discovery and cancellation verify the exact workflow, event, commit
and canonical title/token through the same identity owner as recovery. The Windows requests share one bounded visibility
phase; the Linux request, dispatched last, has a whole window from its own dispatch (20 Dec: with only what the Windows
requests left of the shared one, 87 s of 120, an accepted green Linux build went unfetched). Its lookup lists the
commit's runs, then the workflow's own when that lists none (the exact title is unique; the identity check still
requires the commit). Each identity query takes at most `IDENTITY_QUERY_SECONDS` of the window, and a query that times
out is asked again within it, never reported as a refused identity. If dispatch was possibly accepted but its exact run
remains invisible, use the logged recovery command with `--target native_module_linux`, original commit and token. A
timeout is not permission to dispatch a duplicate. This new target's admission does not implement the separate Linux
product wrappers' broader batch/UX audit.

A batch that selects `native_module_linux` with a Linux product (`linux_dashboard`) builds the products against that
batch's own native run: they dispatch only once the native target is published, so the manifest Build Runner reads names
the new run. When it fails or is cancelled the products are not dispatched (their rows name the native result). Without
the native target in the batch they dispatch at admission against the accepted manifest, as before. (6 and 7 Dec:
products dispatched beside a fresh native build took the previous run's ID and the workflow refused it, as it must.)

The workflow runs the canonical GPU-free import report, then inventories the candidate and its resolved mapped
dependency closure with the GLIBC 2.35 floor. Before publication, the client validates the exact built commit's
Qt/PySide/native ABI/stable ABI contracts, compiler/runtime metadata, verified Actions run/attempt and report hashes. It
reparses the downloaded ELF on Windows and requires the imported mapped-image hash, inventory and staged bytes to agree,
with no RPATH/RUNPATH and complete dependency/version/floor facts. The system libc/loader private-version exception
requires the explicit Ubuntu package-byte provenance described in [Linux guide](Linux_Guide.md#native-sdk-download).

The payload lands only in `release/linux/native_module/` (`_srpss_native_core.abi3.so`, shaders, manifest and
`libamd_fidelityfx_loader_vk.so`, FSR built from AMD's source: the workflow generates its SPIR-V in a pinned Debian 13
image; the [Upscalers guide](Upscalers_DLSS_FSR.md#linux-fsr-built-from-amds-source) owns it). Replacement/rollback
affects that directory alone, including partial-copy failures; Windows modules and other Linux products remain
independent. Reports are `build_evidence/native_module_linux_{build,import,elf}_<token>.*`; failure logs and CMake
configure files remain in the run's `srpss-native_module_linux-failure-logs` artifact.

Compilation and GPU-free import establish the source/venv linked baseline. They do not establish native drawing,
Linux desktop behavior, frozen product support or package installation; `Linux_Plan.md` §2 owns those gates.

## The audio core

`native/audio` is our own sound engine ([design](../Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md)). Three
modules are built from it, by one workflow for two targets, `.github/workflows/audio-module.yml`:

| Module | Who loads it | What opens a sound device in it |
| --- | --- | --- |
| `_srpss_app_sound` | every product, for its own two sounds | an app that somebody has started |
| `_srpss_audio_core` | the coming player, every test and tool | a consent for one run |
| `_srpss_audio_listener` | the test player, `tools/smp_player.py` | its listener's press on Play |

A build of its own, for tests and for the app from source:

```
python tools/github_remote_build.py run --target audio_module --target audio_module_linux --branch BRANCH
```

- **Every product carries the first of them,** for a new mail's sound and Jedi Mode's, and calls this workflow for it:
  `windows-build.yml` beside the native core's, `linux-build.yml` in front of everything. The workflow first looks for
  [a build with the same inputs](#an-earlier-build-for-a-product), and builds and proves only when there is none.
  `place-sound` checks the artifact against its run, its commit and its digest and places `_srpss_app_sound` alone, with
  its licences. The finished
  product then proves it (`--app-sound-probe`): with the staged copies out of sight it loads the module from its own
  folder and plays both sounds into memory.
- **A foreign server stops no product.** Some of the judge's files are fetched from their makers. If one does not
  answer within four minutes, a build by hand fails and a product's build goes on without that file. Another file than
  the pinned one fails both.
- **Build Runner does not list it.** Its targets live in `AUDIO_TARGETS`, apart from `MODULE_TARGETS`, and a product's
  retrieval never touches their folders.
- **It has no Qt.** To compile, the runner installs only ninja. `native/audio/build.py` compiles it on Windows
  (`windows-2025`, its own C++ runtime built in) and Linux (Ubuntu 22.04), `native/audio/check.py --smp` loads and
  checks it there. The check looks into the ring as a Visualizer does, so the runner gets numpy for it, pinned with its
  hashes in `requirements_check.txt`; the module itself needs nothing but Python.
- **The outside libraries** are listed with address and hash in `native/audio/libraries.json`; `libraries.py` fetches,
  checks and compiles them on the runner, and a cache keeps the result.
- **Every build runs the core's own tests** (`native/audio/tests`), on both systems. Linux then runs them again under a
  memory checker with many more broken files. No output device is opened anywhere. The broken files are drawn from the
  run's token, so each build tries others; a failure names the word and the round that
  [make its file again](../Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md#damaged-files-made-by-chance).
- **Four more Linux machines prove beside it that the tests can fail:** the code of every control
  (`native/audio/controls.json`) is taken out in turn, and the named test must fail. Each machine takes every fourth
  one; more of them are more numbers in the workflow's `matrix`. The last job, `finish`, makes one list of their
  reports (`controls.py --merge`), refuses it unless every control was tried on exactly one machine and caught, and puts
  the artifact and its manifest together.
- **Beside it the other two modules are built,** the test player's and the products', from the same object files, each
  with one source file more and a CMake switch only this workflow sets. The check loads each, lets it play into memory,
  and sees that it opens nothing before it is told to, and that it has no other module's way to a device. A build
  without one of them, or with one that failed, is not accepted.
- **On Windows the module is also asked for the list of sound devices** (`native/audio/tests/listing`): a program of
  its own that only this workflow builds, that opens nothing and refuses every computer but GitHub's own machines.
- **On Linux the player also plays on a sound server that leads nowhere** (`native/audio/tests/null_sink`): a program
  of its own with a CMake switch only the workflow sets. It refuses every machine but GitHub's, and
  `tests/test_smp_no_sound_here.py` holds it to that. PulseAudio comes from Ubuntu's packages, for this step and for
  the headers the module is compiled against; the module opens the client library by itself when it needs it.
- **FFmpeg is the second judge,** in this step only: `native/audio/judge.py` makes files with many encoders
  (`judge_files.py`), unpacks each with the core and with FFmpeg, and compares them. FFmpeg comes as a Python package
  with its hash in `requirements_judge.txt`; on Linux the formats' usual programs come from Ubuntu's packages. Nothing
  of either is linked, shipped or fetched to this machine. Every file must agree, or the build is not accepted. Its
  `ebur128` filter also judges the loudness and the peak the core measures (`judge_loudness.py`).
- **Monkey's Audio has no other encoder than its own SDK.** It is compiled into the test program and nowhere else
  (`libraries.json`, `"ships": false`) and makes the judge's files too (`--pack`). What the SDK no longer writes comes
  from FFmpeg's own test files: `native/audio/tests/outside.json` pins them by hash, the runner fetches them for the
  judge, and only the verdicts stay. The FLAC decoder testbench and the MPEG vectors stand there, too, each from a
  pinned commit. Some are songs, so none of them, nor their sound, may go into an artifact, a cache or Git.
- **Apple's own files** come from a job of their own, started by hand and only when they must change: target
  `apple_files` of `audio-module.yml`, on a macOS runner (free for a public repository). Its artifact is kept in
  `native/audio/tests/apple`, and the judge takes the files from there on both systems.

  ```text
  gh workflow run audio-module.yml --ref BRANCH -f commit=FULL_SHA -f token=yyyyMMdd_HHmmss_ffffff -f target=apple_files
  ```
- **Before it is placed,** `tools/audio_module_build.py` compares ABI and Python API with the built commit's sources,
  the run's identity with GitHub, the checked file with the published one, and refuses a file that needs anything beyond
  Windows' own kernel, COM, `advapi32.dll` and `avrt.dll` and `python3.dll`, or beyond glibc 2.35, libstdc++ and libgcc.
- **It lands in** `release/audio_module/` and `release/linux/audio_module/`, with its licence texts and its manifest,
  the test player's in `audio_listener/` and the products' in `app_sound/` beside each. Reports are
  `build_evidence/<target>_build_<token>.log` and `<target>_{check,listener,app,tests,judge}_<token>.json`, on Linux
  also `_null_sink_`, `_tests_checked_` and `_controls_`, Windows also `_listing_`. A failed run places no module and
  keeps the same reports in its artifact `srpss-<target>-failure-logs`.
- **A Screensaver or Dashboard that contains the player is refused,** twice: from Nuitka's report
  (`frozen_build_audit.refuse_player`, both Windows products and the Linux Dashboard) and by name on disk
  (`build_layout.ps1`, both Dashboards).

### An earlier build for a product

[~] Two modules reach a product from a build that was green before: the native core of the Linux Dashboard, always, and
the audio core of both products, whenever one fits. One way serves both (`EARLIER` in `tools/github_remote_build.py`,
[proven on 27 December](../Future_Work/ShittyMusicPlayer/02_ShittyMusicPlayer_Implementation_Plan.md)).

- **The same inputs, or a new build.** The inputs are everything that decides what comes out and whether it is proven:
  the sources, their tests and controls, the lists of outside libraries, the tools that check and stage, the workflow
  itself, and the compiler. GitHub changes the compiler with its machines, so the job asks the machine it runs on
  (`native/audio/build.py --compiler FILE`). The two commits are compared file by file. Nothing is trimmed for it: what
  is taken had every test, every control and the judge.
- **Who chooses.** For the audio core the job `find` does (`find-build`): of the green builds of this repository's
  `audio-module.yml` it takes the newest that fits. For the Linux native core Build Runner names the run it has
  accepted, as before.
- **What does not fit is passed over, with the reason in the log:** other inputs, a judge that lacked a foreign file,
  a workflow that is not this one, an artifact that expires within a day. Then the core is built in this run.
- **What is not what it says it is stops the product.** `fetch-build` compares the artifact with the digest GitHub keeps
  and with the one the choosing job passed on; every file is then compared with the manifest, and the manifest with the
  run, its commit and its workflow. A difference is an error and never a reason to build instead. The way past such an
  artifact is a build by hand (`run --target audio_module…`): the newest that fits is taken.
- **Which build it was** stands in the log of `find` (`TAKEN: … of run …, built from …`), again where it is placed, and
  beside the placed module in `product_native_identity.json`.
- **A broken core ends a product's run at the first failure,** also while the controls still run. A build by hand goes
  on and tells of every failure.
- **An audio core's artifact is kept for 90 days,** the longest GitHub allows here.

| | Finding and placing one | Building one | Until a fault stops the run |
| --- | --- | --- | --- |
| Windows | 50 seconds | 10 minutes | 5 to 9 minutes |
| Linux | 25 seconds | 35 minutes | 1½ to 3 minutes |

### The search in damaged files

`.github/workflows/audio-search.yml` lets a fuzzer look for files that the core cannot bear
([design](../Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md#the-search-that-learns)). It builds nothing that is
shipped, belongs to no target of `github_remote_build.py`, and is started by hand, best before the ABI of the core is
built for a product. GitHub starts it only once the workflow's file is on `main`:

```text
gh workflow run audio-search.yml --ref main -f commit=FULL_SHA -f kind=all -f minutes=20
```

- **`commit`** has to lie on a branch of this repository. GitHub finds the commits of strangers' copies by their number,
  too, and those are refused.
- **`kind`** is `all` or one of `pcm`, `flac`, `mp3`, `opus`, `vorbis`, `alac`, `wavpack`, `aac` and `ape`; `minutes` (1
  to 45) counts for each. One machine builds, then one searches in each kind: about four hours of machine time for all
  of them at 20 minutes, which cost nothing for a public repository, and half an hour by the clock. Behind the search
  each machine has up to 16 minutes more for the files it has found.
- **Red means that a file was found,** or that a machine has not searched at all; the last lines of its log say which.
  For a file it names the cause, and the artifact `failing-KIND` (30 days) has a folder for each cause: `file`, and
  `what.txt` with the words and the way there. In a searched build on a Linux with clang
  `python native/audio/search.py again FILE --build-dir DIR` asks it again.
- **What was learnt** stays in GitHub's cache under `audio-search-KIND-…`, and the next run goes on from the newest. A
  cache that nobody asks for in seven days is thrown away; then the search begins anew with the tests' own files.

## Limitations

- GitHub builds pushed commits only. Uncommitted work needs a commit and push first (the operator's local build covers
  it; the lead never builds locally).
- The runner's toolchain is GitHub's `windows-2025` image (Visual Studio 2022 MSVC) with Python 3.14 from
  `actions/setup-python`, not this machine's Build Tools; the requirement pins and Nuitka version are identical.
- The Linux Dashboard, the only frozen Linux product since 20 Dec, carries the native module and has passed packaged
  native identity plus hidden Debian WSL2 software-Vulkan execution. Tar/DEB/AppImage follow-up and physical-desktop,
  FUSE/Flatpak/publication or feature-specific acceptance remain in `Linux_Plan.md` §2; those residuals do not
  reopen the completed native-port gate.
- The repository is public: its Actions minutes on standard runners are free, and run logs and artifacts are
  visible to signed-in GitHub users until they expire (3 days; failure logs 7).
- Each run reinstalls `requirements.txt` into a fresh `.venv`; Nuitka's compile cache is kept between runs.
- No installer is compiled on GitHub; the lead's installers are the Build Runner's Inno step over the downloaded
  payloads, and the operator may compile them locally too. The Linux job is the other tabs' own
  (`Docs/Guides/Linux_Guide.md` §7); here it builds the pre-flight's commit, and its tarball is downloaded as is (no
  manifest validation like the Windows products; the runner's smoke test is its gate). Only this tab's Linux dispatch
  sends the workflow's `commit` and `token` inputs (`-Commit`): GitHub refuses inputs a branch's `linux-build.yml` does
  not declare (HTTP 422), so the other tabs keep the plain dispatch and find their run by commit and start time, and an
  older branch still builds there. On this tab a branch whose `linux-build.yml` predates the inputs fails its Linux
  dispatch (one cut before 8 Nov has no Windows workflow either).
- Physical acceptance (installing and running the products) is still the operator's.

### Admission, layout and uncertain requests

Build Foundry groups Windows GitHub builds, local workers, local installers and optional Linux jobs, retaining their
existing defaults. Its short-work-area sizing includes the native frame so footer actions remain reachable.

The shared remote owner acknowledges each request before sending the next; it does not wait for build completion. Linux
product subprocesses begin after common admission and admit the next profile only after their pinned
SHA/profile/token/run-ID receipt. The shared remote owner retains its visibility budget. Linux product scripts bound
individual prechecks/dispatch calls, drain both output streams concurrently and terminate the owned process tree on
timeout. Their discovery deadline includes CLI time; artifact download has a separate longer bound, while the build
watch remains cancellable. The scripts own lookup and failure; their coordinator waits for receipt or worker completion,
including cancellation, without a second deadline from process startup. Once acknowledged, the product wrapper checks
long-build status once per minute (`gh run watch --interval 60`); this does not delay admission. A CLI/network error can
follow server acceptance: it retains the possibly accepted request for exact-token discovery, then blocks later
admissions on unresolved uncertainty and prints recovery identity. An unbound startup failure cannot acknowledge or
assign a run to the request. Cancellation still discovers/cancels accepted work; independent results are retained.
Modeled fake-transport regressions establish client admission behavior, not GitHub's underlying service cause.
