# Linux Guide

How to run, use, build and test SRPSS on Linux. Windows remains the reference product; Linux runs the same
source. Binding rules for keeping it that way: [Linux Compatibility](../Guardrails/Linux_Compatibility.md).
Open Linux work and known gaps: [`Linux_Plan.md`](../../Linux_Plan.md).

## 1. Requirements

- x86-64 Linux with glibc 2.35 or newer (Ubuntu 22.04+, Debian 12+, Fedora 36+, Arch, …).
- The shared native renderer's policy is Vulkan by default, explicitly selected OpenGL 4.6 Core otherwise.
  A compatible driver and backend capabilities are required (no automatic API/renderer fallback).
  The Dashboard package draws through that core (proved installed in Debian with software Vulkan); what is left is
  in `Linux_Plan.md` §2.
- X11 or Wayland (Qt uses XWayland or native Wayland).
- For media and audio features: a D-Bus session bus (every desktop session has one) and
  PulseAudio or PipeWire with `pactl`/`parec` (`pulseaudio-utils`; PipeWire serves them through pipewire-pulse).

On native Wayland, runtime windows request fullscreen on their selected output and use its exact dimensions:
the compositor owns ordinary top-level placement. The Windows borderless overscan workaround remains on
the existing Windows path; it must not enlarge a Wayland fullscreen buffer beyond its configured output.

## 2. Install a built product

```bash
tar xzf SRPSS-<version>-linux-dashboard-x86_64.tar.gz
SRPSS-<version>-linux-dashboard-x86_64/install.sh            # per user; nothing needs root
srpss-dashboard /c                                            # Settings (also in the app menu)
srpss-dashboard                                               # the Dashboard itself
```

`install.sh` puts the program in `~/.local/opt/srpss-dashboard`, links `~/.local/bin/srpss-dashboard`, adds two menu
entries and replaces the curated presets, themes and sounds in `~/.local/share/SRPSS` (the counterpart of the Windows
installer's ProgramData step). `install.sh --uninstall` removes all of that and keeps your settings.

The Dashboard build's installer uses `~/.local/opt/srpss-dashboard`, the executable/CLI name `srpss-dashboard`
and its own desktop entries. A recognized old `~/.local/opt/srpss-mc` install migrates to that canonical directory
after the new payload installs successfully; old-only uninstall is also supported. Both old and new directories
present, unrecognized Dashboard directories or symlink targets cause an explicit refusal before deletion.
Installation from inside the canonical target is refused to avoid deleting the source payload. Settings under
`SRPSS_Dashboard` and shared `SRPSS` caches retain their existing owners; the separate `SRPSS_MC` Settings migration
is unrelated to this application-directory correction. Uninstalling one profile retains shared catalogues while
its peer remains installed, including a recognized legacy Dashboard location. These are generated installer
contracts; updated native-capable frozen products remain subject to the open validation gates below.

On Debian, the generated tar uninstaller also checks system-package peer ownership before deleting shared
curated data. The canonical peer launcher, deployment script and payload executable must belong to one package
whose `dpkg-query` state is `installed`; paths come from the same layout owner as package staging, not guessed
package names or leftover files. Each query is bounded. Unowned paths and removed packages do not establish a
peer; failed queries, partial/mixed ownership or an uncertain package state refuse uninstall before destructive
changes, including a status query that loses the owner found by the path queries. Hosts without `dpkg-query`
log that ownership cannot be established and preserve shared data while allowing removal of the tar-installed
application; this preservation is not proof of an installed peer. This is coexistence policy, not proof that a
DEB package has passed installation or format acceptance. Settings and shared-data deployment retain their
existing owners; no extra data registry is introduced.

Release builds write no log by default. For the existing writable tarball installation, to enable the main log,
create `srpss-dashboard.logging.cfg` containing `1` next to the installed `srpss-dashboard` binary;
logs then go to `~/.local/opt/srpss-dashboard/logs`.

The Build Runner's Linux job makes a DEB and an AppImage beside the tarball, from the same payload. The DEB installs
with `sudo apt install ./<package>.deb` (APT resolves its declared dependencies; checked on Debian 13 only) and the
AppImage runs as a movable executable. There is no Flatpak: it is an open, bounded assessment. What is left of the
packaging work is in `Linux_Plan.md` §2 D. Immutable package locations require user-owned log/state
paths rather than sidecar writes next to the binary.

For an intentionally rebuilt DEB with the same package version, use `sudo apt install --reinstall ./<package>.deb`; an
ordinary install can leave the already installed version in place. Verify
`/usr/lib/srpss-dashboard/payload/rendering/native/product_native_identity.json` against the intended compiled source,
rather than treating the version string as build identity.

The Build Runner's Linux Dashboard job brings down the Dashboard DEB as
`release/linux/deb-debian13/srpss-dashboard_<version>_amd64.deb`; after installation run `srpss-dashboard` (or
`/usr/bin/srpss-dashboard`). The Dashboard AppImage is
`release/linux/appimage/SRPSS-<version>-linux-dashboard-x86_64.AppImage`. Its explicitly verified WSLg launch mode is
`./SRPSS-<version>-linux-dashboard-x86_64.AppImage --appimage-extract-and-run` after `chmod +x` if needed. (After a
Build Runner batch that built the Linux Dashboard, the DEB, the AppImage and the Dashboard tarball are moved to
`release/gitpack/`.) The actual AppImage runtime temporarily
extracts, runs its own application and removes that temporary tree on exit; this does not require FUSE. Plain FUSE
mounting remains a separate acceptance item. Both launchers forward `/c` for Settings or `/s` for run mode and share the
profile's user-owned Settings/data rather than writing the payload.

## 3. There is no Linux screensaver

Linux ships the Dashboard only. Wayland has no screensaver protocol, so the Screensaver is never built for Linux and
there is nothing to wire into an idle daemon (`xss-lock`, `swayidle`, `hypridle`); GNOME and KDE lock screens are
separate and keep working. An older release did ship one: if an old install is still on disk, remove it by running
that release's `install.sh --uninstall`, or by hand: `rm -rf ~/.local/opt/srpss`,
`rm -f ~/.local/bin/srpss-screensaver ~/.local/share/applications/srpss-screensaver*.desktop`, and delete any idle
daemon line that starts `srpss-screensaver /s`. Installing or uninstalling the Dashboard never touches it and keeps the
shared curated data in `~/.local/share/SRPSS` while it exists.

## 4. Where things live

| Data | Linux | Windows counterpart |
| --- | --- | --- |
| Settings | `~/.config/SRPSS_Dashboard` | `%APPDATA%\SRPSS_Dashboard` (the Screensaver's: `SRPSS`) |
| Shared caches and state | `~/.config/SRPSS` | `%APPDATA%\SRPSS` |
| Curated presets, themes, sounds | `~/.local/share/SRPSS` | `%ProgramData%\SRPSS` |
| Diagnostic logs | `~/.local/state/SRPSS` | `%LOCALAPPDATA%\SRPSS` |

Absolute `XDG_CONFIG_HOME`, `XDG_DATA_HOME` and `XDG_STATE_HOME` values are honoured (the OS location
contract; SRPSS itself is never configured through environment variables). One owner resolves all of these:
`core/platform_paths.py`.

## 5. What differs from Windows

| Feature | On Linux |
| --- | --- |
| Settings and Studio materials (Glass, Acrylic, Frosted, Mica, Smoked) | an opaque underlay derived from each theme replaces the Windows blur; widget card materials are the same as on Windows |
| Media widget | MPRIS (Spotify, browsers, most players); same provider settings |
| Visualizer audio | the default output's monitor (what is playing), never the microphone |
| Volume slider, mute, volume OSD | PulseAudio/PipeWire through `pactl` |
| Held-left orbit | works; the cursor is not confined to the card (Wayland forbids it) |
| Links from widgets | open directly in the default browser |
| Gmail (OAuth and IMAP) and Steam credentials | encrypted with one per-user key held in the Secret Service keyring (your unlocked login keyring); with no unlocked keyring they are not saved, and SRPSS never creates or unlocks one |
| Reddit secure-desktop helper, `.scr`, installer, `/p` | Windows-only |

Anything unavailable says so once in the log with a `[PLATFORM]` line.

## 6. Run from source (development)

```bash
scripts/linux/setup.sh --system-deps              # apt runtime, .venv-linux, pinned requirements, rcc packs
# Use --headless instead when preparing the private Xvfb test environment.
.venv-linux/bin/python main.py /c
.venv-linux/bin/python main.py /s
```

`setup.sh --python /path/to/python3.14` selects the interpreter (CPython 3.14, 64-bit, standard GIL; without
it the script uses `python3.14` or a uv-managed 3.14). The venv is `.venv-linux`. On WSL use a separate
Linux-native checkout/stage (§10), not a shared Windows checkout. Requirements come from the one
`requirements.txt`; Windows-only pins carry `sys_platform == "win32"` markers. `--system-deps`, `--headless`
and `--build` install distro packages using apt/sudo; in the operator's Debian use only approved provisioning.
These are development setup commands, not a future packaged end-user dependency checklist.

### Native SDK download

The fetcher supports an explicit Linux target. Use a separate tool venv with
`native/tool_requirements.txt` and a Linux-only SDK prefix outside the checkout:

```bash
python3.14 -m venv /absolute/task/tool-venv
/absolute/task/tool-venv/bin/python -m pip install -r native/tool_requirements.txt
/absolute/task/tool-venv/bin/python tools/native_sdk_fetch.py --target linux-x86_64 --prefix /absolute/task/sdk-linux
```

On Linux it also pins AMD's FidelityFX SDK v2.4.0 source: `tools/ffx_shader_permutations.py` generates FSR's SPIR-V
headers from it and `native/core/ffx_loader` builds `libamd_fidelityfx_loader_vk.so`, which the Linux module ships
beside `_srpss_native_core.abi3.so` (the [Upscalers guide](Upscalers_DLSS_FSR.md#linux-fsr-built-from-amds-source)
owns it). This downloads and verifies the pinned Qt archives and Vulkan headers, checks the public/private CMake and
header layout plus Qt Core ELF identity, and reuses a valid matching cache. A prefix stamped for another target
is refused before mutation. Omitted `--target` retains the Windows SDK behavior; keep the platform prefixes
separate. This is SDK preparation only; authorized native compilation uses the separate GitHub module job
documented in [Remote builds](GitHub_Remote_Build.md#linux-native-core-module). Loading and renderer acceptance
remain separate gates in `Linux_Plan.md` §2.

Inspect explicit Linux ELF files without loading them:

```bash
.venv-linux/bin/python tools/linux_native_inventory.py --max-glibc 2.35 --json /absolute/task/elf.json /absolute/task/library.so
```

The receipt includes hashes, direct dependencies, search paths and parsed GNU version requirements/definitions.
The optional floor rejects higher or non-release GLIBC requirements in the named files. It does not resolve the
dependency closure, validate loaded origins, or prove a complete package's release floor or renderer behavior.

On Linux, add `--loaded-pyside` to bind QtCore/Gui/Qml/Quick without a GUI application and check each named file's
NEEDED/version closure against the process's mapped libraries and source/venv PySide Qt origins. It records the
mapped image paths/hashes and refuses missing, ambiguous, changed or uninspectable providers. With `--max-glibc`,
the floor also covers the resolved providers. The system libc/loader internal private-version pair requires
explicit matching Ubuntu 22.04 package-byte provenance; distributed native files receive no private-version
exception. This observes one process-map snapshot; it does not import the candidate or prove symbol binding or a
frozen layout. The module workflow separately runs the canonical import check and binds its mapped-image hash to
the inventory and staged bytes.

For a built standalone payload,
`python tools/linux_payload_inventory.py --payload /absolute/payload --output /absolute/task/payload.json`
inspects every ELF using `readelf` and the shared parser. Its bundled-provider candidates and external requirements are
audit inputs, not proof of loader resolution or a publication gate; the Dashboard binary and native module must
exist. `--readelf /absolute/inspection-wrapper` supports private extracted tooling without changing environment
variables or installing system packages. Inspection requires GNU binutils; it is a packaging-tool dependency, not an
application runtime dependency.

The generated Linux `install.sh --seed-missing-data` deploys only absent shared themes, visualizer presets and
notification sounds to the canonical XDG data tree. It installs no application files or desktop entries. Existing
catalogues remain intact as whole trees, including authored changes; missing members are not merged on launch.
This is the deployment operation for immutable package launchers, not a runtime theme-search fallback. It shares
a bounded deployment lock with normal install/uninstall and refuses unsafe paths or incomplete payloads loudly.
DEB/AppImage wrapper acceptance remains tracked in `Linux_Plan.md`; this command does not establish those formats.

## 7. Build the Linux product

On a Linux build runner (or the operator's explicitly authorized local build; agents do not locally compile
native/frozen products):

```bash
scripts/linux/setup.sh --system-deps --build
scripts/linux/build.sh \
  --native-artifact /absolute/exact-native-run-artifact \
  --native-run-id NATIVE_RUN_ID --native-run-attempt RUN_ATTEMPT \
  --native-run-receipt /absolute/native-run-identity.json \
  --product-commit FULL_PRODUCT_COMMIT
.venv-linux/bin/python tools/linux_smoke_dist.py /absolute/dashboard-payload --backend vulkan
```

Supply the original downloaded native artifact (including its
manifest), exact GitHub API run receipt, run ID/attempt and full product commit; the workflow owns acquiring these
inputs. `scripts/linux/build.sh --dry-run` prints declarations without compiling or requiring
native acquisition. Smoke only the affected backend; do not run every combination routinely.

The build reads its Nuitka declarations and Qt size exclusions from the Windows build scripts (comments
skipped), so new Windows includes reach Linux automatically; `tests/test_build_linux_declarations.py` runs on
Windows too and fails if any declaration stops being read. A local build takes about an hour on four cores.

From Windows (no WSL, Hyper-V or Docker; needs only the GitHub CLI, `winget install GitHub.cli` then `gh auth login`):
Build Runner's GitHub Remote tab pre-selects the Linux Dashboard and the Linux native core, or use its headless command.
The Linux Screensaver is not built: screensavers cannot work properly on Wayland (operator, 20 Dec 2026), so a Linux
build is the Dashboard only. The accepted Linux native manifest must already be staged in `release/linux/native_module`.

```powershell
.venv\Scripts\python.exe tools/build_runner.py --mode github --run --select linux_dashboard
```

The Runner delegates to `scripts/linux/build_from_windows.ps1` with the exact native run and product commit. The module
for the app's own sounds comes the same way, but the workflow finds its build by itself and builds it if none fits
([an earlier build for a product](GitHub_Remote_Build.md#an-earlier-build-for-a-product)).
Each selected profile runs `.github/workflows/linux-build.yml`, which compiles once and makes three formats:
- **Ubuntu 22.04 runner:**
  - builds and smoke-tests the payload;
  - stages its DEB and AppDir layouts;
  - assembles the AppImage with the pinned tool and runtime, unpacks it, and smoke-tests its AppRun.
- **Debian 13 container (job `deb`):** reads the DEB's linked dependencies on its named baseline and assembles it. The
  maintainer field is the built commit's author.
- **Clean Debian 13 container (job `deb-install`):** installs the DEB with apt, so its Depends must resolve from
  Debian's archive alone, then runs the packaged native probe through `/usr/bin/srpss-<profile>`.

The script downloads all three only once the whole run passes, checks that they name one version, and only then moves
them:
- `SRPSS-<version>-linux-<profile>-x86_64.tar.gz` into `release\linux`;
- `srpss-<profile>_<version>_amd64.deb` into `release\linux\deb-debian13`;
- `SRPSS-<version>-linux-<profile>-x86_64.AppImage` into `release\linux\appimage`.

Their receipts go to `.artifacts/evidence/build/linux_packages/`. The installed DEB gets the probe only; the drawn smoke
covers the same bytes as the tarball and the unpacked AppImage. Both Linux builds can run concurrently with Windows
jobs; the remote build path requires no local Linux compiler or running WSL. WSL is a separate testing lane (§10).
Dashboard installs to `~/.local/opt/srpss-dashboard` and links `~/.local/bin/srpss-dashboard`; recognized legacy
`srpss-mc` migration follows §2. An older Screensaver install (§3) keeps its `~/.local/opt/srpss` identity and shares
the curated presets/themes, but keeps separate settings (`SRPSS` versus `SRPSS_Dashboard`). The branch must be pushed.
Dispatch requires the exact accepted Linux native run ID; Build Runner reads it from the locally accepted native
manifest. The workflow verifies the original run and compiled-input compatibility before packaging. The frozen loading
and installed-product checks remain separate validation gates.

## 8. Develop and test on Linux

Private service diagnostics use `tools/linux_media_service_proof.py --mode mpris|pulse --output DIR`
to exercise a synthetic player or silent null sink in an isolated temporary session. Pulse can use an
explicit `--pulse-root DIR` extracted runtime; otherwise an installed daemon is required. These checks
do not prove a real Spotify client, operator audio session, desktop integration or physical output.

```bash
.venv-linux/bin/python tools/linux_run_headless.py --shots 8,15     # Xvfb run with real artwork, screenshots
.venv-linux/bin/python tools/linux_pytest.py -q tests/test_platform_paths.py
.venv-linux/bin/python tools/linux_pytest.py --chunked --jobs 2   # lead, admitted milestone only; --isolated is diagnosis
.venv-linux/bin/python tools/linux_xvfb_hotplug_churn.py --cycles 1
```

The headless tools give only their child process an isolated profile, a private Xvfb display and Mesa's
OpenGL 4.6 override for llvmpipe (`tools/linux_headless.py`); the child's main log directory is redirected with the
product argument `--log-dir=<path>`, not an environment variable. Software rendering proves correctness and
pixels, never performance. Verify the actual selected backend and native route separately; this GL-floor
wrapper does not prove Vulkan capability. Existing source smoke and frozen smoke are different gates.

Tests: Linux-only tests live in `tests/test_linux_*.py` and are never collected on Windows; a test pinning a
Windows contract on any OS uses the `windows_platform` fixture or a stated skip
(guardrail §7, `Docs/TestSuite.md` §3.5.1).

## 9. Troubleshooting

| Symptom | Cause / fix |
| --- | --- |
| Exits at start, log says `OpenGL 4.6 Core production requirement was not met` | driver lacks GL 4.6 Core: install the vendor/Mesa driver; check with `glxinfo -B` |
| `Qt resource pack is missing` (source runs) | run `scripts/linux/setup.sh` or `tools/regen_qrc.py` |
| `[PLATFORM] Linux media control (MPRIS) unavailable` | no session bus (e.g. started outside the desktop session) |
| `[PLATFORM] Visualizer audio capture needs parec` | install `pulseaudio-utils` |
| Qt `xcb` plugin errors | `scripts/linux/setup.sh --system-deps` installs the xcb libraries |
| Settings looks flat/opaque | expected: Linux has no Glass/Acrylic compositor primitive (§5) |
| WSLg `glxinfo -B` says llvmpipe | no DRI device under WSLg: the GPU route sets `GALLIUM_DRIVER=d3d12` (§10, GPU route) |


## 10. Debian WSL2 testing from the Windows agents

Operator environment (1 Dec): Debian WSL2 is installed on the Windows development machine. This is a local test
environment, not a required Windows product dependency and not a replacement for a native Linux desktop. An agent
running locally may use `wsl.exe` in its existing Windows session if its execution sandbox permits it; there is no need
to switch its default execution environment. Cloud agents cannot access this installation. The lead coordinates the lane
and records its actual capabilities. Approved provisioning: gnome-keyring (48.0, operator's yes 7 Dec) for the native
credential gate `tests/test_linux_secret_service_real.py`. D-Bus starts it on demand on the Debian user's own bus, and
no test may reach that bus for credentials (Linux_Compatibility §7). The Debian user's login keyring (operator's yes, 8
Dec) is created and unlocked by the Foundry's Linux RUN only (below), never by SRPSS or a test. Anything a test needs
may be installed there without asking (operator, 24 Dec: "You can install anything you want on the debian tester"); that
holds for the Debian machine only, never for Windows.

### Initial probe (PowerShell; each line independent)

```powershell
wsl -l -v
wsl.exe -d Debian -- uname -a
wsl.exe -d Debian -- cat /etc/os-release
wsl.exe -d Debian -- id
wsl.exe -d Debian -- getconf GNU_LIBC_VERSION
wsl.exe -d Debian -- df -h /
wsl.exe -d Debian -- glxinfo -B
wsl.exe -d Debian -- vulkaninfo --summary
```

An unavailable command or access denial is recorded, not interpreted as a GPU failure. Confirm distro
name, x86-64, backend/device, Mesa/WSLg, Python 3.14, `/dev/dxg`, available disk and session/audio services.
Only the lead requests required permissions/provisioning. Do not install another distro, change `.wslconfig`,
default WSL, Hyper-V, emulator or Windows graphics configuration. Microsoft references:
[WSL commands](https://learn.microsoft.com/en-us/windows/wsl/basic-commands) and
[filesystem placement](https://learn.microsoft.com/en-us/windows/wsl/filesystems).

### GPU route (WSLg, provisioned 8 Dec)

Provisioned by `scripts/linux/wsl_provision.sh` (as root:
`wsl.exe -d Debian -u root -- bash /mnt/f/<checkout>/scripts/linux/wsl_provision.sh`; idempotent): the apt packages
(setup.sh's lists, the GPU check tools, gnome-keyring, pipx), dozen from Debian's own mesa source and the profile switch
below. Re-run after a restore (20 Dec 2026: a Windows reinstall left a fresh Debian) or a Debian mesa upgrade; then, as
the Debian user, `pipx install uv` and `scripts/linux/setup.sh` in the checkout.

WSLg exposes the GPU as `/dev/dxg` (the Windows driver's user-mode libraries in `/usr/lib/wsl/lib`), never as a
DRI render node, so Xwayland reports no DRI3 device and Mesa's loader falls back to its software path, whose
default Gallium driver is llvmpipe; Vulkan has only lavapipe because Debian's `mesa-vulkan-drivers` (trixie 25.0.7
and backports 26.1) does not build dozen. Nothing in the shell, `/etc/environment` or the repo forced software.
The route, all inside Debian:

- OpenGL: `/etc/profile.d/srpss-wsl-gpu.sh` exports `GALLIUM_DRIVER=d3d12` (unless already set) when `/dev/dxg`
  exists, so every login shell (`wsl -d Debian`, `bash -l`) runs Mesa's d3d12 driver:
  `D3D12 (NVIDIA GeForce RTX 4090)`, OpenGL 4.6 Core natively (no version override), on X11, Wayland and
  surfaceless EGL. A `wsl.exe -- <command>` without a login shell does not read the profile: pass the variable.
- Vulkan: dozen (`microsoft-experimental`) built from Debian's own `mesa 25.0.7-2+deb13u1` source into
  `/opt/mesa-dzn`, registered by `/etc/vulkan/icd.d/dzn_icd.json`. `vulkaninfo --summary` lists
  `Microsoft Direct3D12 (NVIDIA GeForce RTX 4090)` (Dozen, Vulkan 1.2, discrete) as GPU0 and lavapipe as GPU1;
  Mesa's device-select layer puts the discrete GPU first. Dozen is not a conformant Vulkan 1.3 driver: a Vulkan
  feature the product needs may still be missing there, and its result is GPU evidence only once checked.
  A Debian Mesa upgrade leaves `/opt/mesa-dzn` at 25.0.7; rebuild it from the new source when they diverge.
- Software for one command: `GALLIUM_DRIVER=llvmpipe` (OpenGL) and
  `VK_DRIVER_FILES=/usr/share/vulkan/icd.d/lvp_icd.json` (Vulkan). `LIBGL_ALWAYS_SOFTWARE=1` alone does not
  undo `GALLIUM_DRIVER=d3d12`. The private Xvfb harnesses (`tools/linux_headless.py` `child_env`) set both
  themselves, so software proofs stay software whatever the shell exports.
- Check, without a window: `glxinfo -B`, `eglinfo -B -p surfaceless`, `vulkaninfo --summary` in a login shell.

GPU-route runs are WSLg evidence (GPU through D3D12 translation), never native Linux driver or pacing evidence.

Frame rates in WSL measure WSL's presentation, not SRPSS (8 Dec, evidence
`linux/wsl_performance/20261208/results.txt`).

- **Rendering is not the limit.** The core's hidden host renders on Dozen at about 1,800 fps, and a fixed GPU load
  costs what it does on Windows (0.438 against 0.435 ms).
- **Vulkan presentation is the limit.** With no DRM device, Dozen's window-system path copies every frame through
  the CPU. A plain Qt Quick window with no SRPSS code presents at 5.1 fps at 3840x2160, 12.5 at 2560x1440 and 62
  at 640x360; the saver's 5 fps on two such screens is that copy.
- **OpenGL through the d3d12 driver presents better.** It holds 62 fps at 4K on Xvfb, and the saver ran at about
  30 on the WSLg desktop, where WSLg's delivery to Windows (Weston, RDP) takes the rest.
- **WSL users:** choose OpenGL in the Graphics Backend setting.
- **Native Linux drivers** present without a CPU copy (NVIDIA's own driver, Mesa's RADV and ANV through DRI3 or
  Wayland dmabuf). Users run SRPSS natively, so WSL's frame rate is no measure of the Linux build (closed by the
  operator, 8 Dec).

### GODZIP Foundry Linux RUN

The Foundry's RUN tab has a **Linux** toggle (left of Refresh CLI). On, RUN launches
`wsl.exe -d Debian --cd /mnt/<drive>/<checkout> --exec /bin/sh /mnt/<drive>/<checkout>/scripts/linux/wsl_run.sh
/usr/bin/env GALLIUM_DRIVER=d3d12 /mnt/<drive>/<checkout>/.venv-linux/bin/python <entrypoint> <flags>
--log-dir=/mnt/<drive>/<checkout>/logs/linux` in its own console. This is the one deliberate exception to running against the shared checkout: an operator
RUN of the working tree, not a proof. It needs `.venv-linux` in that checkout (`scripts/linux/setup.sh` run there from
WSL, once; `setup.sh` also regenerates the Qt resource packs) and a Linux native module beside the Windows one for the
native route. Its windows open on the desktop through WSLg. The automatic LOGZIP zips the loose files of `logs/linux`
into `logs/evidence_chest` as `Linux_logs<HEAD>[n].zip`, a retention series of its own.

WSL has no PAM login, so nothing unlocks the Debian user's login keyring, where SRPSS keeps its credential key (without
it a Gmail or Steam save fails after a passed sign-in test). Each Linux RUN unlocks it first, as a desktop login would:
the Foundry passes a random password (256 bits, made once per Windows user, sealed by Windows DPAPI at
`%LOCALAPPDATA%\GODZIP Foundry\wsl_Debian_login_keyring.dpapi`, outside every checkout) in the environment variable
`GODZIP_WSL_KEYRING`, forwarded into WSL only, never on a command line. `wsl_run.sh` pipes it to
`scripts/linux/wsl_keyring_unlock.py`, which sends it over an encrypted Secret Service session to the daemon that owns
`org.freedesktop.secrets` (gnome-keyring's master-password calls: no prompt; the first RUN creates the keyring), prints
one `[GODZIP] WSL login keyring ...` line in the console and unsets the variable before SRPSS starts. The RUN's console
closes with the run, so the same verdict (its time, the line, the helper's exit status) is kept in
`logs/linux/godzip/godzip_wsl_run.log`, which SRPSS's fresh start does not clear and the Linux logzip takes. A refusal
leaves the keyring locked and the RUN goes on without saved credentials. Other launches (a terminal, a WSLg Start-menu
entry) find it unlocked only after a RUN in the same WSL session. If the sealed password no longer opens (another
Windows profile), delete it and `~/.local/share/keyrings/login.keyring` in Debian, then RUN again; saved Linux
credentials need entering again. The seal is made and read only outside a packaged (MSIX) app: such an app's processes,
including an agent inside the Claude desktop app, write new AppData files to
`%LOCALAPPDATA%\Packages\<family>\LocalCache` and read that copy first, though Windows reports no package for them. On 8
Dec such a copy made the keyring with its own password and every Foundry RUN after it was refused
(`org.gnome.keyring.Error.Denied`); the Foundry now refuses a seal with a packaged app's copy beside it, naming the
file, and a first seal whose write was redirected. gnome-keyring's own `--unlock` is not used: it talks to the control
socket, which can belong to a different daemon than the D-Bus name, and a refused password leaves a stray daemon. Tests:
`test_godzip_foundry_linux_run.py` (Windows), `test_godzip_wsl_keyring_unlock.py` (Linux, a private bus and keyring).

### Isolated source and testing

Use a Linux-native directory under the Debian home (for example `~/SRPSS-testing/<task>/<commit>`); the
lead chooses and records the actual path. Stage an exact commit (or a separately recorded working diff)
from the lead's assigned Windows worktree, using a controlled archive/export or clone. Do not execute
Linux tooling against `/mnt/f/Programming/Apps/ShittyRandomPhotoScreenSaver` or copy `.git` worktree
pointers, Windows `.venv`, junctions, generated binaries, credentials or real Settings. Stage only needed
source and explicitly approved test resources; use synthetic profiles and approved test-owned fixtures.
Record the commit, source provenance, Python/Qt, native ABI, module hash and target backend. Do not
push or create an external branch merely to move files. The normal lead worktree remains the source owner.

Enter Debian from PowerShell with `wsl -d Debian`, then from the staged directory run the applicable
commands in §6/§8. For noninteractive agent invocation, call the staged interpreter or a checked-in/
task-owned script by explicit Linux path using `wsl.exe -d Debian -- <command> <arguments>`; use simple
foreground calls within existing agent execution rules. Run `--help` before a tool's first use.
Use a separately staged GitHub-built Linux native module once the port admits one. No local agent native
compilation or frozen product build. The private Xvfb harness is preferred; visible WSLg windows use the
operator's existing visible-run approval rule. Do not launch competing tests on the same Xvfb display or
profile. Treat accelerated WSLg and software Xvfb as different evidence, neither as native desktop
performance/pacing. Use only test-owned audio/DBus sessions where feasible.

### Health check at head (lead)

The Linux-only tests never run on Windows. At a major boundary whose work could reach Linux the lead checks the head
commit (guardrail §7 says which boundaries; no question since the operator's 18 Dec grant) in Debian (a few minutes once
a Linux venv exists):

1. Export the commit on Windows: `git archive --format=tar -o .artifacts/scratch/linux_health/head.tar HEAD`. For the
   whole suite, export a bundle instead (`git bundle create <scratch>/head.bundle HEAD`) and clone it in Debian: the
   suite reads its checkout (artifact paths, worktree and build tools need `.git`; provisioning installs git).
2. In Debian, extract it into `~/SRPSS-testing/health-<date>/<sha>`, copy the accepted GitHub-built
   `release/linux/native_module` into the stage's `release/linux/native_module` only (a second copy elsewhere is a
   second image the process refuses; tests load what the bootstrap loads), and run `tools/regen_qrc.py` there (the Qt
   resource packs are generated, not tracked; without them `ui` refuses to import).
3. With a Linux venv on the pinned `requirements.txt` (an earlier stage's `.venv-linux` serves; install a pin it lacks
   into it), run `tools/linux_pytest.py -q tests/test_platform_paths.py tests/test_linux_*.py`, then
   `tools/linux_run_headless.py --seconds 25 --shots 8,15,24` and `tools/linux_run_headless.py --mode /c --seconds 15
   --shots 10` (Settings is ended by the tool; `--exit-after` is RUN-only).
4. Look at the shots and the log findings, record the result in `Linux_Plan.md` §2 with the commit, delete the tar,
   and release Debian (below).

### Installed-artifact testing

The existing tarball from `F:\Programming\Apps\ShittyRandomPhotoScreenSaver\release\linux` (a Dashboard tarball
collected by a Build Runner batch is in `release\gitpack` instead) is readable at
`/mnt/f/Programming/Apps/ShittyRandomPhotoScreenSaver/release/linux`. Copy a selected authorized artifact into the Linux
test stage and verify its commit/profile/hash before extraction. Use `tools/linux_smoke_dist.py` on the extracted
product (private HOME/XDG profile); the native-aware smoke now verifies carried native identity/Qt origins and runtime
bytes, native visualizer draw/swap plus interior native background observations and a nonfailed completed transition
outcome in a clean trace, detailed wallpaper and Settings liveness. It uses explicit xcb on private Xvfb, not a WSLg
window. Choose `--backend vulkan|opengl` to run only the needed case. Cumulative background observations
are smoke evidence, not exact transition pixel parity; actual frozen execution remains unproved until a product is built
and this check passes. Do not run a destructive install/uninstall on the operator's real Debian home. DEB
package-manager tests belong in a disposable clean runner/container or specifically approved isolated instance.
AppImage's [FUSE fallback](https://docs.appimage.org/user-guide/troubleshooting/fuse.html) is extraction, which does not
establish normal mount/launch; Flatpak's [sandbox
permissions](https://docs.flatpak.org/en/latest/sandbox-permissions.html) must be verified per feature rather than
assumed. These formats are planned, not existing SRPSS CLI options.

### Release the resources when finished

Close only the task's processes, reap its private display/IPC, copy the small evidence receipts through
the lead, and verify no other agent or operator is using Debian. Then, from Windows:

```powershell
wsl --terminate Debian
wsl -l -v
```

WSL2 may retain VM memory while running; closing a terminal is not proof it stopped. Termination releases
Debian's workload, but other distributions may still keep the shared VM resident. Never use `wsl --shutdown`
for this task, terminate other distributions, alter global memory/CPU settings or disturb the operator's
Android emulator. If Debian is in use, defer termination and journal the remaining processes/ownership.
On interruption the next lead checks the journal and cleans up only the task's resources.

### Packaged native diagnostic

The normal packaged products also support startup logging; a separate diagnostic build is unnecessary.
For example, `mkdir -p /home/Basjohn/srpss-diagnostics` followed by
`/usr/bin/srpss-dashboard /s --debug --log-dir=/home/Basjohn/srpss-diagnostics` retains the startup trace.
Use your own absolute writable directory. A return to Settings after the ten-second failure dialog does not
establish missing sources: inspect the first initialization/display error before the Settings handoff.

Both product entrypoints accept `--native-core-probe /absolute/path/report.json --platform offscreen` as the first
argument. This diagnostic uses the canonical loader, records the native module hash and loaded Qt origins, and attaches
an unshown host without opening a GPU device or changing Settings. Compiled probes must load the packaged module; source
checks may pass `--module-dir` explicitly. The old `native/core/python/frozen_probe.py --out ...` build entry delegates
to the same implementation. A source report is not frozen-product acceptance; actual Nuitka discovery and packaged
origins must pass in the built executable.

Beside it, `--app-sound-probe /absolute/path/report.json` loads the module that plays the app's own sounds
(`core/audio/_srpss_app_sound.abi3.so`) and plays both into memory; nothing is heard. The build, the package staging,
the smoke test and the installed DEB ask for both (`tools/linux_product_proof.py`). The sounds go to PulseAudio, or to
PipeWire through its PulseAudio side, by `libpulse0`, which the DEB names because the module opens it by itself.

### Package staging and DEB assembly

The Build Runner's Linux job runs these same tools on GitHub (§7). The commands below are the manual route, for a
payload built elsewhere or a failure investigated by hand.

Compile each needed profile once, then reuse that verified payload for tarball, DEB and AppImage. Ordinary
Windows-only edits do not require a Linux build or format replay unless they affect shared runtime inputs,
translated build declarations, deployment or packaging. Shared payload changes require selected native/import
and dependency checks; launcher/data-path changes additionally require installed first-launch/coexistence checks.
Run the expensive clean-baseline/format matrix when those boundaries change, not for every small product edit.
Never treat a reused receipt as current if its bound source, stage inventory or runtime-input bytes changed.

`python tools/linux_package_stage.py --payload /absolute/SRPSS-<version>-linux-dashboard-x86_64 --layout deb --output /absolute/new-stage`
stages an existing compiled payload. Use the matching canonical payload directory, or `--layout appdir` to add `AppRun`
and root desktop/icon files. The command requires the packaged native probe and ELF inventory (`readelf`);
`--readelf /absolute/private-wrapper` selects inspection tooling without changing PATH or environment configuration.
There is no skip-proof option and the destination must not exist.

On the target Debian baseline,
`python tools/linux_deb_dependencies.py --stage /absolute/new-stage --output /absolute/dependencies.json` audits linked
dependencies without modifying that DEB-layout stage. `--dpkg-shlibdeps /absolute/tool` selects Debian's inspection
owner explicitly. The tool verifies the manifest against current bytes, supplies every retained ELF (including plugins),
and attributes bundled SONAMEs to the same profile package; Debian's installed symbols/shlibs metadata supplies host
package names and minimum versions. Missing libraries/metadata, unresolved private Qt and ambiguous providers refuse.
Debian searches ELF RPATH before `-l`: stale ORIGIN-relative entries resolving to absent external directories are logged
and recorded as warnings, without adding them to `-l`; existing external directories and unknown expansions refuse.
Those conditions are checked again after analysis. Metadata alone does not prove an external load. The receipt retains
diagnostics and source identity outside the runtime tree. This is a linked-dependency input to future control metadata,
not a DEB build or installed runtime proof; optional feature tools, arbitrary runtime loading and device availability
require their separate checks.

Both layouts preserve the complete payload under `usr/lib/<canonical-binary>/payload`. A sibling deployment script
reuses the install/seed owner; `usr/bin/<canonical-binary>` resolves its relocated location, seeds only missing shared
data and forwards every argument (default `/s`). Profile-specific Settings desktop entries use `/c`.
`stage_manifest.json` records source identity, basename-derived version, ELF audit inputs, and complete file-hash/link
inventories; it does not claim the probe reported product version or profile. Probe reports sit outside the immutable
payload. The command builds in an owned temporary directory and atomically publishes without replacing an existing
destination.

These outputs are package-layout inputs, not shippable-format acceptance: the `deb` layout creates no `DEBIAN/control`,
guesses no dependencies and invokes no `.deb` tool; the `appdir` layout creates no AppImage. The receipt's
`runtime_entries` names the format-builder inputs; `audit_only_entries` (`proof/` and `stage_manifest.json`) must remain
outside the eventual runtime package/AppDir. A format builder must select those explicit runtime roots rather than
bundle the entire evidence-bearing stage. The original native identity remains in the immutable payload. Installation,
loader closure and format-specific validation remain separate gates.

On a Debian packaging host with `dpkg-dev` and `binutils`, assemble a DEB explicitly:
`python tools/linux_deb_package.py --stage /absolute/new-stage --dependencies /absolute/dependencies.json --output /absolute/new-package.deb --maintainer 'Name <address>'`.
The destination must be new. The builder verifies the unchanged stage and matching dependency receipt, checks Depends
against dpkg's retained machine-readable substitutions, and packages only the declared runtime roots. It writes control
metadata/checksums, invokes `dpkg-deb --root-owner-group` and publishes without replacing an existing file. It adds no
maintainer scripts or second data initializer. The explicit maintainer is package metadata, not a guessed project
contact. Tiny real-tool fixture tests do not establish SRPSS installed acceptance; actual product dependency closure,
installation/coexistence, first launch and removal remain required.

The DEB control also requires `pulseaudio-utils`, the owner of the `parec` capture and `pactl` control
sidecars. MPRIS uses the bundled Python Jeepney client; it does not require a `gdbus` executable.
Build dependency receipts on the intended distribution baseline: Debian metadata can contain package
names which differ from Ubuntu. A successful Debian install does not establish Ubuntu compatibility.

For an already installed package, check its real launcher without installing a tarball:
`python tools/linux_smoke_dist.py /usr/lib/srpss-dashboard/payload --launcher /usr/bin/srpss-dashboard --backend vulkan`.
The harness seeds an isolated HOME/XDG profile through the launcher, verifies the actual payload/native identity, and
checks hidden `/s` drawing, transition completion and `/c` liveness. It does not alter the operator's profile or prove
GPU performance.

The Linux build explicitly bundles a package-owned, licensed bzip2 provider under its canonical name
`libbz2.so.1.0`, which Python's own `_bz2` asks for. Its runtime-input receipt records source
distribution/package/version, original and replacement hashes, license and ABI inspection. A deliberate
refresh is logged; unrelated conflicts refuse. This shares the GLIBC 2.35 build floor and does not bundle
libc or host graphics drivers. Repacking an earlier compiled payload must retain separate provenance;
do not describe it as a new compilation or overwrite its original archive.

### AppImage assembly and selected verification

Use the same payload and `tools/linux_package_stage.py --layout appdir`. Download the official tool/runtime
URLs from `tools/linux_appimage_toolchain.json` into a retained tool directory; that sidecar is the single pin
authority. The builder verifies both hashes before execution. The runtime's upstream URL can change, so keep
verified bytes by digest and review a pin update deliberately; do not refresh to `latest` during ordinary builds.

```bash
python tools/linux_appimage_package.py --stage /absolute/appdir-stage \
  --output /absolute/SRPSS-dashboard-x86_64.AppImage \
  --appimagetool /absolute/tools/appimagetool-x86_64.AppImage \
  --runtime /absolute/tools/runtime-x86_64 --receipt /absolute/dashboard-image.json
```

Add `--tool-extract-and-run` explicitly when the packaging tool itself cannot mount in CI/WSL; this is logged
in the invocation and is not an automatic fallback. The builder uses the supplied runtime without downloading
another, caps compression at two workers, excludes proof/manifests, and refuses existing outputs. The receipt
binds source/stage/tool/runtime/image hashes. An image with no successful receipt is unaccepted; retain failure
logs, choose a new destination and investigate rather than overwriting it. No signing or update service is implied.

Where FUSE launch is unavailable, verify extraction explicitly:

```bash
python tools/linux_appimage_extract.py --image /absolute/SRPSS-dashboard-x86_64.AppImage \
  --stage /absolute/appdir-stage --receipt /absolute/dashboard-image.json --output /absolute/new-extracted
python tools/linux_smoke_dist.py /absolute/new-extracted/usr/lib/srpss-dashboard/payload \
  --launcher /absolute/new-extracted/AppRun --backend vulkan
```

The extraction verifier binds the image to its assembly receipt and exact stage. It permits only the upstream
runtime's recorded directory-mode conversion to 0700 and the generated relative `.DirIcon`; file hashes, file
modes, other links and runtime entries remain exact. Its sibling audit receipt stays outside the runtime tree.
The existing hidden smoke owns first launch,
native identity, `/s` drawing/transition and `/c`; do not add another initializer or rerun every visualizer.
Extraction is not a normal FUSE mount/launch proof. Test executable launch and relocation on a FUSE-capable host
when available, retaining that evidence separately. Never silently turn a normal launch failure into a pass.

AppImage still needs a compatible host ABI and graphics loader/ICD, desktop libraries from the payload inventory,
and `parec`/`pactl` (`pulseaudio-utils` on Debian) for capture/control. The format does not bundle libc or drivers,
create an audio/session bus, install desktop entries automatically, or make the Dashboard an idle service.
Keep any idle/desktop integration user-controlled and use a stable user-managed image path where needed.
