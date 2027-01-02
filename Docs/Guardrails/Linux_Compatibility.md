# Linux Compatibility Guardrail

Binding rules that keep one SRPSS codebase working on Windows (the primary, accepted
product) and Linux. Live Linux work, gaps and merge notes are in [`Linux_Plan.md`](../../Linux_Plan.md);
how to run, build and test on Linux is in [Linux Guide](../Guides/Linux_Guide.md). This file holds only rules
that stay true.

## 1. Windows behaviour is the reference

- **Windows continuity is an invariant at every merged checkpoint, not merely the final Linux milestone.**
  If the task is interrupted (including a usage cut-off), the operator must still be able to build and run
  both Windows profiles through the existing Build Foundry, Runner, scripts and workflows, without Linux
  being present/running, new Windows dependencies, configuration changes, recovery steps or regressions.
  Preserve Windows behaviour, resolution, defaults, pixels, cadence, performance, lifecycle and validation
  strength. A shared-code change leaves the Windows branch equivalent, or is a genuine shared defect fix
  with Windows evidence; Linux convenience is not justification for a Windows change.
- Land narrow coherent slices only after affected Windows tests and, for native C++/ABI/SDK changes, the
  established GitHub native-module gate and affected native controls. Keep incomplete platform work in the
  assigned worktree. If a source change needs a new Windows native module/shader pack, the validated artifact
  and source must form a coherent checkpoint; never make Windows depend on the next Linux slice to run.
  Do not replace a usable artifact with a partial, failed or incompatible build. Preserve existing operator
  build/live/load permissions, the handover journal and the usage checkpoint.
- Do not remove, weaken or "generalise away" a Windows mechanism (DWM, WinRT media,
  WASAPI loopback, secure-desktop helper, `.scr` modes) to make Linux simpler.
  Linux gets a parallel implementation behind the same owner, or the feature is
  explicitly unavailable there.

## 2. Platform selection

- Branch on `sys.platform == "win32"` (or `core.platform_paths.IS_WINDOWS` /
  `IS_LINUX`). Do not mix in `os.name`, `platform.system()` or ctypes-attribute
  sniffing for new code.
- **Every module must import on Linux.** Windows-only APIs (`ctypes.windll`,
  `winrt`, `pycaw`, `comtypes`, `pyaudiowpatch`, `winreg`, `win32*`, `msvcrt`) are
  imported lazily inside the Windows branch or behind a guarded import. Proof:
  the import sweep in `Linux_Plan.md` → Verification.
- Windows-only subsystems live under `core/windows/` (or are clearly named) and
  are never *called* on Linux. Their callers check the platform first.

- Linux backends talk to the system through CLI sidecars (`pactl`, `parec`) or D-Bus, never environment
  configuration. A sidecar's blocking stdout reader runs on a named ThreadManager worker
  (`core/media/sidecar_reader.py`); no raw threads, no polling cadence, and stop ends the process first.

## 3. Unavailable is loud, never a silent fallback

- When a feature has no Linux implementation, its owner reports it once at INFO or
  WARNING with a `[PLATFORM]` tag naming the feature, and the feature presents
  as unavailable. It must not pretend to succeed, return fake success, or quietly
  substitute different behaviour.
- A Windows API that *returns false/None* on Linux is acceptable only if its
  caller handles "unavailable" explicitly.

## 4. Paths

- `core/platform_paths.py` is the only reader of `%APPDATA%`, `%PROGRAMDATA%`,
  `%LOCALAPPDATA%` and the XDG base-directory variables. Every other path
  authority derives from it (settings store, data/cache root, logs, curated
  presets/themes/sounds). Never read those variables elsewhere, and never
  hard-code `C:\`, `AppData` or `ProgramData` outside Windows-only modules.
- Linux mapping: user roaming → `~/.config`, machine shared/curated →
  `~/.local/share`, user local → `~/.local/state` (absolute `XDG_*` values honoured).
- Open folders and URLs through Qt (`QDesktopServices`), not `explorer`,
  `os.startfile`, `cmd /c start` or PowerShell.

## 5. Dependencies

- `requirements.txt` is the single dependency authority for both systems.
  Windows-only distributions carry `; sys_platform == "win32"`; Linux-only ones
  carry `; sys_platform == "linux"`. Never add a second Linux requirements list.
- Pins stay identical across systems where a distribution exists on both. A Linux-specific SDK/compiler/
  dependency must not change Windows pins, setup, cache or accepted binary contracts. Exact Qt/PySide6,
  private headers, CPython/native ABI and platform runtime provenance are verified on each target.
- Keep Linux development and packaging dependencies distinct from required end-user dependencies.
  A package declares or bundles what it actually needs; host graphics drivers/loaders/ICDs and foundational
  system libraries follow the supported ABI/OS floor. No conflicting bundled driver, libc or second Qt.
- Compile one Linux standalone payload per product profile and derive distribution formats from it. A
  packaging format must not become a second application, settings owner, renderer or compile pipeline.
  Linux artifact names, output paths, hashes, commit/profile/platform metadata, retrieval and atomic staging
  must be distinct from the Windows equivalents. Linux jobs never block, rewrite or change default selection
  of Windows jobs: a Linux job may be a default itself (the Linux Dashboard and core, 8 Dec 2026), but an
  unavailable one drops out of the default instead of blocking it. No WSL dependency in Windows build/run paths.
- Package-owned files are immutable; mutable user settings, logs and curated-data initialization use the
  existing per-OS path/data owners. Preserve both profile identities and co-installation, upgrade and removal
  contracts; never remove the other profile's data or write an operator's home as root. Do not overwrite
  authored content merely because a package starts. AppImage/Flatpak read-only application locations must not
  be used as write targets. Sandbox permissions are explicit and least privilege; no host-spawn/blanket
  permissions or falsely successful unavailable features to bypass Flatpak's boundaries.

## 6. Rendering

- The native Qt/QRhi renderer is shared across Windows and best-effort Linux. Port platform services behind their
  existing owners; do not exclude the whole native core or create a separate Linux renderer. Preserve Windows
  build reliability, pixels, performance, cadence, resource lifetime and validation strength.
- Follow the shared backend policy (Vulkan default, explicitly selected OpenGL); unavailable devices/capabilities
  refuse loudly, with no automatic renderer/API fallback. The OpenGL 4.6 Core floor remains for that selected path;
  no GLES/4.5 renderer fallback. Native payload availability, ABI/Qt identity and actual drawn-route evidence
  must be checked in the smoke/acceptance path. A detailed wallpaper, hard cuts or Settings liveness alone
  do not prove native visualizer/transition support. Missing or incompatible native artifacts cannot pass
  as native success. Linux compilation does not establish GPU/runtime acceptance.
- Headless Linux harnesses may give their child process Mesa's 4.6 version
  override for llvmpipe (`tools/linux_headless.py` owns it). That is a test-environment
  knob, never product configuration, and software-rendered runs are never
  performance, pacing or Windows evidence.

## 7. Tests

- Tests of a Linux branch or Linux-only backend live in `tests/test_linux_*.py`. Off Linux they are never
  run: `tools/impacted_tests.all_test_files()` (whole-suite and `--changed` selection) leaves them out and
  `tests/conftest.py` neither collects nor runs them (directory or explicit file). Never put a Linux-branch test
  in a shared file.
- A contract that needs no Linux (a build job's selection, the workflow's job graph, an installer script, a
  platform-injected non-Windows branch) stays out of the `test_linux_*` prefix, which would hide it from the Windows
  suite: `tests/test_build_linux_*.py` and `tests/test_settings_material_underlay_non_windows.py` run everywhere,
  so they cannot rot between Linux health checks.
- Each Windows owner's platform selection ("Windows still constructs the Windows owner") is pinned in
  `tests/test_platform_selection.py`, which runs everywhere.
- **The general admitted form of a non-Windows case in a shared file:** a platform-injected case of a shared selection
  function (the platform flag patched, e.g. `core.platform_paths.IS_WINDOWS` to `False`), asserting only what that
  pure function selects. It runs on Windows and needs nothing of Linux. Today's only instance is the `[False]` case
  of `test_the_visualizer_runs_on_the_engine_worker_by_default` in `tests/test_platform_selection.py`, the only
  negative control for the Linux engine-worker default that can run on Windows. A test that needs Linux to run
  (a Linux backend, sidecar, path root or real Linux behaviour) is never this form: it lives in `tests/test_linux_*.py`.
  The explicitly admitted daemon-free shared credential API exception is described below.
- Tests that pin a Windows contract select it explicitly: the `windows_platform`
  fixture for path roots, or `pytest.mark.skipif(sys.platform != "win32", ...)`
  when the test needs a real Windows API. Never delete or loosen the assertion to
  make Linux pass.
- Tests must not import Windows-only modules at collection time.
- Daemon-free shared credential API contracts may inject the platform selector and a fake Secret Service
  on Windows (`tests/test_credential_protection.py`). Real AES-GCM uses the Linux-marked dependency when
  available and otherwise skips only those cases; Windows DPAPI/format checks still run. These source
  contract tests do not establish native Linux D-Bus, keyring prompts or `flock` execution.
- **The key of stored credentials** (`core/secret_service_key.py`) is looked up for each operation, never kept in
  memory. Deleting or replacing it makes the existing files unreadable, and the user signs in again: a read never
  creates a replacement, a later save may. A missing default collection is refused, never quietly created. A locked
  keyring is refused without a prompt, and what a page shows of the credentials' state asks no D-Bus on the GUI thread.
- A Linux test never reaches the developer's own Secret Service, which D-Bus starts on demand once a provider is
  installed. A test that saves or loads credentials gives itself a test key (patch
  `core.secret_service_key.user_key`) unless it owns a private bus. The native gate
  `tests/test_linux_secret_service_real.py` owns its bus, gnome-keyring and dbus-monitor per test.
- `tests/conftest.py` isolates both the Windows variables and the XDG roots; a
  test run must never touch a real user profile on either system.
- Linux test runs go through `tools/linux_pytest.py` (display + GL floor confined
  to the child), so test commands carry no environment-variable writes.
- **The Linux-only tests never run on Windows, so at a major boundary the lead runs them through WSL2, no question
  needed (operator, 18 Dec: "You don't need my permission to run the WSL2 tests when you choose to"; the 7 Dec rule
  asked first: "at major boundaries ... only major ones and if the work could have logically effected it"):** a major
  boundary is a release gate, a milestone or phase close, or a large merge. Confirmed on 23 Dec and 2 Jan, with one
  condition: "just don't be excessive as it is very very slow and uses many resources". So the few files the work
  reaches, never beside other heavy runs. Run only when that work could reach Linux: shared runtime, rendering or the
  native core, build and packaging tooling, settings or credential storage, dependencies, Linux-specific code. Never run
  after Windows-only code, docs or tests. Run the health check at head (`Docs/Guides/Linux_Guide.md` §10, "Health check
  at head"); a red there is a red like any other, fixed or boxed in `Linux_Plan.md`. A Linux task the operator asked for
  carries its own narrow runs (the files it changes).

## 8. Evidence limits

- Distinguish source review, Linux compile/import/ABI proof, hidden Xvfb/llvmpipe execution, accelerated WSLg
  execution, package installation/launch and physical Linux desktop acceptance. Record actual commit, module
  identity, backend, device/driver, test environment and outcomes. An unavailable GPU/API is a stated limitation,
  never a successful route or an excuse to silently fall back.
- Linux CI/cloud or Debian WSL2 software evidence proves imports, IPC, lifecycle, settings, correctness and rendered
  pixels where measured. WSLg may prove additional accelerated execution; neither proves native Linux real-GPU
  performance, vsync/pacing, compositor (X11/Wayland) behaviour, physical multi-monitor/DPI, hardware audio devices or
  desktop integration. Those are limits, not work: no such machine will ever be here ([the
  rule](../Guardrails.md#hardware-we-never-have)); `Linux_Plan.md` section 3 says where to start when a user reports
  one. A container install test is not a desktop launch test.
- Test what the available Debian environment can establish. Do not declare an unexecuted gate passed, and do not write
  one that only a native Linux machine could pass. Existing permission boundaries for builds, visible sessions, load and
  physical acceptance apply.

## 9. WSL / Windows-host development isolation

- Use a specifically named, operator-approved distribution on demand (the current environment is identified
  in the Linux guide). The lead coordinates access, bounded execution and cleanup; a local agent may use
  Windows-to-WSL interop when its sandbox permits, but no sandbox bypass, global agent migration or remote
  agent access is implied. A refusal is a blocker to report, not permission to alter host settings.
- Linux runs in a separate checkout or exact-revision source stage on the Linux-native filesystem. The
  Windows checkout and worktrees, Windows `.venv`, generated resources, release artifacts and user data are
  not Linux working directories. Mounted Windows drives are read-only sources for controlled staging;
  only the lead may explicitly retrieve evidence/artifacts through the established worktree/build owners.
  Do not bring a Windows `.git` worktree metadata pointer, junction, venv, SDK, mutable profile or credentials
  into a Linux stage. Return changes through normal lead-controlled commits/merges; the stage is disposable.
- Linux `.venv-linux`, SDKs, caches, RCC/QSB, native `.so`, Nuitka/package products, logs and isolated test
  profiles remain within their platform/task roots. No global pip, no cross-platform artifact reuse and
  no global environment-variable configuration. Privileged provisioning or installation in the operator's
  distro requires explicit permission; do package install/removal checks in disposable test environments.
- Lead coordinates one bounded Debian lane initially, avoids concurrent conflicting Xvfb/IPC/profile
  runs, and keeps real WSLg windows under the existing visible-session rule. No agent-started loads,
  unauthorized local native/frozen builds, unbounded background work or changes to Windows virtualization,
  `.wslconfig`, resource caps, default distributions, emulator settings or other distributions.
- Record ownership before each run and clean up its own children/IPC. Once no user or job needs Debian, the
  lead terminates only that distribution (`wsl --terminate Debian` for the current installation); do not
  globally shut down WSL, terminate another distribution or kill an unrelated process. If an interruption
  prevents cleanup or another user needs Debian, journal what is still running and leave shared services alone.
  Never leave a Windows build dependent on WSL or its cleanup.
