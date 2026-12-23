# Linux native-core compatibility investigation

## Summary

The evidence and history record for the native Linux port, which closed on 4 Dec for the environment available: both
products built, installed and ran through the packaged native route in Debian WSL2 with software Vulkan. It collects
source audits, build and ELF checks, transport and device-loss proofs, DEB and AppImage acceptance and receipts. It is
not evidence of physical Linux GPU, desktop or audio behaviour; residual items live in the Linux plan.

## Index

- [Scope and status](#scope-and-status)
- [Closeout (4 Dec 2026)](#closeout-4-dec-2026)
- [Accepted build and bounded runtime milestone (2 Dec 2026)](#accepted-build-and-bounded-runtime-milestone-2-dec-2026)
- [Per-user installer upgrade rollback (3 Dec 2026)](#per-user-installer-upgrade-rollback-3-dec-2026)
- [Frozen product integration boundary (3 Dec 2026)](#frozen-product-integration-boundary-3-dec-2026)
- [Starting evidence (2 Dec 2026, source 1e669d5e0)](#starting-evidence-2-dec-2026-source-1e669d5e0)
  - [Worker-proof prerequisites found on 3 Dec](#worker-proof-prerequisites-found-on-3-dec)
- [Source coupling audit](#source-coupling-audit)
- [Vulkan single-queue loss proof (2 Dec 2026)](#vulkan-single-queue-loss-proof-2-dec-2026)
- [Linux shader-tool layout (2 Dec 2026)](#linux-shader-tool-layout-2-dec-2026)
- [Packet-reader lifetime receipt correction (2 Dec 2026)](#packet-reader-lifetime-receipt-correction-2-dec-2026)
- [First bounded source slice](#first-bounded-source-slice)
- [Environment bootstrap acceptance](#environment-bootstrap-acceptance)
- [Linux SDK / presentation evidence limits](#linux-sdk--presentation-evidence-limits)
- [First transport source checkpoint](#first-transport-source-checkpoint)
- [Admitted platform services slice](#admitted-platform-services-slice)
- [Actual Linux Python transport proof](#actual-linux-python-transport-proof)
- [Admitted ELF preflight foundation](#admitted-elf-preflight-foundation)
- [Build dependency inventory input](#build-dependency-inventory-input)
- [Admitted pre-import dependency validation](#admitted-pre-import-dependency-validation)
- [Admitted Linux Vulkan implementation](#admitted-linux-vulkan-implementation)
- [Next loader/build integration boundary](#next-loaderbuild-integration-boundary)
- [Dashboard install identity correction](#dashboard-install-identity-correction)
  - [Linux remote artifact gate foundation (2 Dec)](#linux-remote-artifact-gate-foundation-2-dec)
  - [Linux selected-API refusal and owner lifetime (2 Dec)](#linux-selected-api-refusal-and-owner-lifetime-2-dec)
  - [Ubuntu native workflow and exact run identity (2 Dec)](#ubuntu-native-workflow-and-exact-run-identity-2-dec)
- [Service capability and PyOpenGL inventory (3 Dec 2026)](#service-capability-and-pyopengl-inventory-3-dec-2026)
- [Product-route proof admission correction (3 Dec 2026)](#product-route-proof-admission-correction-3-dec-2026)
- [Immutable package deployment boundary (3 Dec 2026)](#immutable-package-deployment-boundary-3-dec-2026)
- [Linux Spotify integration (3 Dec)](#linux-spotify-integration-3-dec)
- [QtMultimedia runtime dependency (3 Dec)](#qtmultimedia-runtime-dependency-3-dec)
- [Selected 3D Spotify captures and capture preparation (3
  Dec)](#selected-3d-spotify-captures-and-capture-preparation-3-dec)
- [Spectrum curved outline correction (3 Dec)](#spectrum-curved-outline-correction-3-dec)
- [Selected heavy-mode capture boundary (3 Dec)](#selected-heavy-mode-capture-boundary-3-dec)
- [DEB dependency receipt boundary (3 Dec)](#deb-dependency-receipt-boundary-3-dec)
- [Actual DEB acceptance slice (3 Dec)](#actual-deb-acceptance-slice-3-dec)
- [AppImage format boundary (3 Dec)](#appimage-format-boundary-3-dec)
  - [Second-monitor Wayland startup: reproduced and source-corrected (3
    Dec)](#second-monitor-wayland-startup-reproduced-and-source-corrected-3-dec)

## Scope and status

`Linux_Plan.md` owns residual Linux follow-up; `Current_Plan.md` owns global priority. This document is the
evidence/history owner for the native Linux port and its limits. Windows continuity and platform isolation follow
the Linux compatibility guardrail.

## Closeout (4 Dec 2026)

The native Linux port is accepted for the environment actually available: both current products built, installed
and ran through their packaged native route in Debian WSL2 using software Vulkan/llvmpipe. DEB and AppImage hidden
execution are proved. This is sufficient to close the former 8.20 global gate and proceed with Settings.

It is deliberately **not** evidence of physical-Linux GPU performance, compositor-specific desktop behaviour,
hardware audio endpoints, FUSE AppImage launch, Flathub publication, or every optional feed/media integration.
Those are residual Linux-specific checks in `Linux_Plan.md`; they do not turn this completed port back into a
cross-product prerequisite.

## Accepted build and bounded runtime milestone (2 Dec 2026)

[Run 46872168542](https://github.com/Basjohn/ShittyRandomPhotoScreenSaver/actions/runs/46872168542), exact source
`ccffcb62cdb45e09ce205ef2211004badcc4b487`, token `20261202_133205_286527`, passes C++/QSB compilation, canonical
import, Ubuntu22.04/glibc2.35 dependency provenance/floor, manifest, download validation and separate publication
of 49 files to `release/linux/native_module`. Module SHA256:
`08d46104ab2ca307ca279762dbb8603402ef30c438cf16bca3300560817926eb`; ABI57, Qt/PySide6 6.12.1, GCC11.4.
Windows payload is untouched. Build Runner log: `logs/build_runner_native_module_linux_20261202_133205_286527.log`.

In the isolated Debian stage, actual import and four bound Qt origins pass; packet-reader table/D2 pass and the
corrected D1 rerun passes. Hidden Vulkan host and lost/retry rounds pass with exact restored pixels, validation
loaded and zero errors/warnings or excused defects. This is llvmpipe software correctness, not hardware timing.
Process counters report actual fd/thread/RSS/private-resident values and explicit unsupported Windows semantics.
Receipts retained at `.artifacts/evidence/native_core/linux_compatibility/20261202_debian_actual/`:
`import.json`, `packet_initial.json`, `packet_d1_r2.json`, `host.json`, `loss_final.json`, `counters.json`, source hashes
and earlier failed proof receipts. Native-window/secondary-display rounds were not run. The retained driver is
`.artifacts/scratch/linux_native_hidden.py`; it reuses maintained isolation/harness owners and explicit repository
artwork. The export needed real Git metadata for the harness checkout guard: initialized through Windows Git over
the WSL share because Debian has no Git; no guard bypass or system package installation. No owned Xvfb/test children
remain after the final process inventory.

The auditor reviewed the proof/tooling corrections without blockers. Focused controls: 63 artifact/ELF tests,
65 device-loss tests, 14 QRC/tool-layout tests pass. At this historical point the remaining native bundle, POSIX worker and product-route work was still open.
Those boundaries were subsequently exercised through the final packaged products and are superseded by the
4 Dec closeout above. Retain these receipts as provenance; do not use this older paragraph to reinsert Linux
ahead of Settings.

## Per-user installer upgrade rollback (3 Dec 2026)

The existing installer removes the canonical profile directory before copying the replacement, then mutates
launchers and shared catalogues. A copy or later catalogue/launcher failure can therefore leave an existing
installation unusable. Prepare replacement files first and retain the prior application and affected paths until
the full transaction succeeds; exercise failure recovery in temporary homes for both profiles. This is an
landed installer source correction, not installed-product validation. Eighteen temporary-home Debian shell cases pass, covering both profiles, successful cleanup, publication rollback and failed-rollback backup retention; independent source re-review is clear. Receipt: `.artifacts/evidence/builds/linux_installer_transaction/20261203/hardened_and_origins.log`.

## Frozen product integration boundary (3 Dec 2026)

Read-only inventory of the operator's existing `~/.local/opt/srpss-mc` confirms the Nuitka layout: Qt SONAME files
at the distribution root and Qt extension modules under `PySide6/`. The canonical Linux checker must select that
layout explicitly in a compiled module, bind it to the executable and PySide package roots, and retain unique
mapped-image/inode/hash/version closure checks. No failed venv-path fallback or reported-origin trust is admitted.
Expose the existing native frozen probe through a diagnostic-only product CLI, moving its implementation to the
runtime package and retaining the old build entry as a delegate. This permits checking the actual packaged binary
without compiling a separate probe or enabling persistent logging. A product build remains held until requested;
source/path controls alone do not close frozen runtime acceptance.

At this slice's start, the product workflow checked out a clean commit and acquired no Linux native artifact. `linux_build.py`
therefore cannot assume the locally accepted `release/linux/native_module` is present in Actions. The accepted
artifact is from source `ccffcb62`; its provenance must stay intact when a later product commit uses unchanged
native source. Existing `github_remote_build.validate_staging` validates the original artifact and reports before
publication; the frozen product must additionally check compatibility with its own native source, ABI, Qt pin and
required shader set, and carry the module, shaders and original manifest into both profiles. Product builds remain
on hold until this acquisition and frozen-runtime path are validated.
The acquisition candidate now passes independent source review, actionlint and 24 focused controls. It binds GitHub
API identity/event/title/source/attempt to the original manifest through the same validator as run recovery;
compiled-input equality allows proof/doc-only changes. Linux dispatch is explicit and tokened; dead tag fallback
is removed. Missing native selection marks only Linux jobs unavailable. This is source acceptance, not frozen
runtime acceptance: the installed prior Nuitka product has Qt libraries at the dist root and PySide extensions
under `PySide6/`, while the current Linux runtime checker only names source/venv Qt files.

## Starting evidence (2 Dec 2026, source 1e669d5e0)

### Worker-proof prerequisites found on 3 Dec

The sparse POSIX take passed named FIFO/shared-memory normal and abrupt-child cleanup, parent-death cleanup and
owned-mapping refusal. Worker activation initially refused missing authored presets because the original isolated
export excluded them; stage committed presets from Git, preserving dirty operator presets. The Qt-free worker
activation probe then passed. The wake proof also needs a real view/motion span before evolving Spectrum's display
filter; the old test sent none. The owner-lifetime rig creates an unshown Quick window but never starts the native
backend after its QApplication, which Linux correctly refuses. Repair these proof prerequisites at their owners;
do not weaken Spectrum or Linux startup admission. Initial receipts: `20261203_posix/tests.log` and
`staged_presets_r2.log` under the Linux compatibility evidence root.
After those prerequisite corrections, all three selected wake/publication/first-owner-last-owner checks pass in
Debian (14.62s); both affected wake tests also pass on Windows (10.46s). `view_and_backend_r3.log` retains the Debian
rerun. The original four sparse passes and subsequent Qt-free worker activation pass remain separate receipts;
no all-mode render replay or full suite was run.

The lead reached Debian 13.8 WSL2, x86-64, glibc 2.41, with about 954 GiB free. `/dev/dxg` and WSLg exist, but
both queried graphics APIs expose Mesa llvmpipe 25.0.7: Vulkan 1.4.305 device API and advertised OpenGL 4.5.
This is a software correctness environment, not native desktop/GPU performance evidence or the glibc 2.35
release baseline. No driver/API fallback is admitted. D-Bus and Pulse sidecars are present. Python/uv/git/compiler
and Xvfb were absent. The operator explicitly approved `xvfb` and `libnss3`; APT installed 20 new packages with
no upgrades/removals. Task-local Python and caches are staged separately; no other privileged action is approved.

The exact committed source export excludes Windows venv/SDK/release, credentials, real Settings, authored presets
and working audio corpus. Stage/archive/uv checksum and Windows module identity are held in
`.artifacts/evidence/native_core/linux_compatibility/20261202_environment/stage_receipt.json`;
`inventory.txt` holds the actual capability output. The stage is under the Debian-native task directory, not `/mnt/f`.
The Windows module remains SHA-256 `1b844e2544ad2a93643796c857ca3a266f03ebd8e174f83583aa3ad7f49d3eed`,
Qt 6.12.1 / Python 3.14 standard GIL. WSL provisioning does not alter Windows build/run owners.

## Source coupling audit

The auditor's bounded audit is retained in `.artifacts/handover/waveform_batch/LINUX_NATIVE_AUDIT.md`.

| Existing owner | Finding / next boundary |
| --- | --- |
| `native/core/src/geometry_arena.cpp` | POSIX shm_open/fstat/mmap/fd-close/munmap already exists; preserve it and audit its x86 ordering admission. |
| `native/core/src/packet_reader.cpp` | MSVC intrinsics, x64 guard and Win32 mappings block Linux. Needs its own RW POSIX view because accepted frames write consumed_sequence. Keep all common admission, seqlock, identity, pin/retire and last-pin-unmap logic. Never unlink a producer-owned name. |
| `native/core/src/module.cpp` | Library origin discovery and compiler/runtime metadata use Windows APIs; Linux metadata must be explicit without changing Windows keys/values or native/stable ABI. |
| `native/core/src/process_counters.cpp` | Windows-only counters need meaningful Linux equivalents and explicit unsupported fields; audit consumers before null/missing data can pass as fabricated zero. |
| `native/core/src/vulkan_context.cpp` | Loader name/surface extensions/presentation query, debug thread/stack attribution and device-loss pointer swaps are Windows-specific. Device creation has no QWindow argument: graphics-only queue selection is not sufficient presentation proof on Linux. Review Qt's existing host/device seam. |
| `rendering/native/loader.py`, `runtime_check.py` | Linux is explicitly refused, and runtime checking currently returns no problems off Windows. Do not merely remove the refusal: extension suffixes, ELF/dependency/Qt origins and exact ABI/Qt checks must precede enablement. |
| SDK / workflow / staging | CMake's shared Qt/QRhi/shader/stable-ABI structure is reusable. SDK fetch, build.cmd, native workflow and .pyd/MSVC manifests require distinct Linux target/artifact/cache paths and exact private headers. Prove linked Ubuntu22.04/glibc2.35 compatibility separately from Debian. |

## Vulkan single-queue loss proof (2 Dec 2026)

The llvmpipe loss and retry runs recovered exact pixels with clean validation but failed checks that assumed a job
service. The native Vulkan owner creates that service only with two queues; a single queue executes uploads in-frame.
The proof must require valid queue facts and verify the corresponding service or in-frame path, retaining the strict
two-queue stop record and pixel recovery checks. The existing failed receipts remain evidence, not passes; rerun the
bounded loss and retry checks after the harness correction.
The corrected run showed `in_frame_uploads` 2 before and 2 after each loss: the report belongs to the
recreated ModeResources generation, rather than being cumulative across invalidation. Require the new generation
to report both uploads; keep the prior snapshot for diagnosis and retain the separate invalidation and pixel checks.

## Linux shader-tool layout (2 Dec 2026)

The hidden Vulkan host check passed with zero validation warnings or errors. The device-loss harness then refused
before its proof because the selected PySide6 6.12.1 Linux wheel places `qsb` at `PySide6/qsb` while `rcc` is at
`PySide6/Qt/libexec/rcc`. The canonical resolver must derive `qsb` from that selected wheel layout; rerun the loss
check after correcting the resolver. The existing Windows sibling-tool layout remains unchanged.

## Packet-reader lifetime receipt correction (2 Dec 2026)

The accepted Linux module `ccffcb62` passed import, the packet table and D2. D1 passed its lifetime checks but
its final whole-dictionary comparison failed: the cumulative `state_json_off_gui_thread` diagnostic advanced from
94 to 104 while readers, views, handles and closing remained zero before and after. The cleanup check must compare
those four resource counts, while retaining both complete snapshots in the receipt. The neighboring packet-reader
test helper uses the same required fields, ignoring cumulative diagnostics without admitting missing resource counts.
This correction does not turn
the original failed D1 receipt into a pass; rerun the bounded D1 proof against the accepted module.

## First bounded source slice

Port PacketReader mapping and compiler ordering primitives behind its current owner, preserving Windows code and
common ABI/logic. Initial Linux target is amd64 only; require lock-free aligned mapped-word acquire/release,
no process-local mutex or libatomic fallback. Preserve independent mapping lifetime after producer close/unlink,
RW acknowledgements, header/size validation, retired missing names and failed opened malformed mappings, and one
unmap after the last pin. Reuse existing GeometryArena mapping conventions; enforce its ordering architecture limit.
Do not enable loader or claim a Linux module is functional before the other native blockers/build gates are closed.

Existing focused adversarial/lifetime contracts in `tests/test_native_core_packet_reader.py` and
`native/core/python/packet_reader_check.py` own proof. Linux-only cases go in `tests/test_linux_*.py` and execute
through `tools/linux_pytest.py`; keep Windows selection/source controls portable. Native compilation is GitHub only.
Before a source checkpoint, build the Windows module and run affected GPU-free packet/lifetime controls; this
slice alone cannot establish a full Linux compile because the other native owners still block it.


## Environment bootstrap acceptance

A helper completed task-local CPython 3.14.10 (64-bit standard GIL), `.venv-linux`, unchanged pinned requirements
and Qt/PySide6 6.12.1. `pip check` and QtCore/QtWidgets/QtQuick imports pass with no QApplication; maintained resource
regeneration/check reports two current RCC packs and 239 assets. The first wheel-only attempt refused sgmllib3k;
the normal pinned source-distribution packaging of sgmllib3k and Nuitka succeeded. This is dependency installation,
not a native-core or frozen product build. Commands/logs are bound by `environment_setup_receipt.json` beside the
stage receipt. No native renderer, application, audio, GPU or Linux test suite is claimed by this gate.

Transport review requires a Linux malformed-bank alignment refusal before atomic sequence access and distinguishes
missing POSIX names (retired) from permission/resource failures (loud refusal). Actual native tests remain a separate
build gate. The existing Windows mapping and executable ordering paths are preserved.

## Linux SDK / presentation evidence limits

Qt's actual [6.12.1 Linux repository](https://download.qt.io/online/qtsdkrepository/linux_x64/desktop/qt6_6121/qt6_6121/qt.qt6.6121.linux_gcc_64/)
offers RHEL 9.6 x86-64 qtbase/qtdeclarative archives. The primary mirror metadata publishes exact sizes and SHA-256
pins: [qtbase](https://download.qt.io/online/qtsdkrepository/linux_x64/desktop/qt6_6121/qt6_6121/qt.qt6.6121.linux_gcc_64/6.12.1-0-202611180427qtbase-Linux-RHEL_9_6-GCC-Linux-RHEL_9_6-X86_64.7z.mirrorlist)
and [qtdeclarative](https://download.qt.io/online/qtsdkrepository/linux_x64/desktop/qt6_6121/qt6_6121/qt.qt6.6121.linux_gcc_64/6.12.1-0-202611180427qtdeclarative-Linux-RHEL_9_6-GCC-Linux-RHEL_9_6-X86_64.7z.mirrorlist).
Probe actual extraction, private Core/Gui/Qml/Quick headers and runtime linkage before extending the fetch CLI.
Distro/tool documentation alone does not establish the final linked glibc/libstdc++ floor.

The auditor's presentation audit is retained in `.artifacts/handover/reactivity_audit/LINUX_VULKAN_PRESENTATION.md`.
[QVulkanInstance](https://doc.qt.io/qt-6.12/qvulkaninstance.html) provides the platform present-support seam, but an
adopted instance needs the active QPA's WSI extension. A real window's instance/surface setup belongs on the GUI
thread before device selection. The [RenderControl hidden host](https://doc.qt.io/qt-6/qquickrendercontrol.html)
has no native platform window and needs offscreen graphics admission, not presentation. Device-loss replacement
runs on the render thread: do not add GUI window creation/query there or a blocking GUI round trip. Establish the
exact Qt platform requirements and lifetime-bound facts first. Exact Qt 6.12.1 QPA source access was unavailable in
the bounded audit; no unverified internal thread-safety guarantee is claimed.


The Windows normal/venv/GitHub Build Runner smoke routes all pass preflight; GitHub correctly warns that uncommitted
candidate inputs are excluded until checkpoint. No product/installer/helper build was executed. Module/interpreter
identity and results are retained in `windows_continuity.json` beside the environment receipts.

The actual Linux SDK fetch now verifies the pinned sizes and both supplied/published SHA-256, plus the current
Vulkan-Headers 1.4.341 pin, through the existing fetch owner. Extraction has all four required CMake/private-header
trees and 136 valid symlinks; PySide's qsb is present. `sdk_probe.log` and `sdk_inventory.json` retain the result.
A simple SDK/wheel QtCore ELF string scan sees GLIBC_2.34 / GLIBCXX_3.4.29 / CXXABI_1.3.13 in both; this is not
parsed version-needed evidence or proof of the final module's release floor.

The mechanical fetch CLI extension is accepted: explicit `--target linux-x86_64`, Windows the unchanged default,
Linux 6.12.1 pins only, existing archive verification/extraction/layout owner. Archive fingerprints and target stamps
keep caches distinct; cross-target stamped prefixes refuse before mutation. Linux validates private CMake packages,
versioned private headers and Qt Core ELF magic. Windows pins, stamp shape, layout/default commands and corrupt-stamp
recovery are retained. The auditor's final source audit found no actionable blocker; 26 focused fetcher tests pass.
The actual CLI freshly downloaded/extracted into `tooling/sdk-linux-cli-fresh` in the isolated stage, then passed its
repeat cache-hit check. Evidence: `sdk_cli_fresh.log`, `sdk_cli_cache.log` and `sdk_cli_receipt.json` beside the environment
receipts. No build workflow, renderer, loader or staging enablement is claimed by this slice.


## First transport source checkpoint

Commit `c83f1d7e3` is accepted on main after independent audit, 17 focused source/reference controls and the successful
[Windows native GitHub run 46850571713](https://github.com/Basjohn/ShittyRandomPhotoScreenSaver/actions/runs/46850571713).
The staged Windows module SHA-256 is `36830ad87bfb7a36c0a0b8ccdae5de4bcd2f25bb9eb275224d22ae8b63ab129a`;
native ABI remains 57, Qt 6.12.1. All nine actual GPU-free packet-reader tests pass in 5.53 s: schema/refusal,
adversarial/torn copy, own-view lifetime, retirement/drop/acknowledgement, close/read race and record parity.
Thirteen source equivalence checks preserve the supported Windows paths and common ABI/reader logic.
Evidence: `.artifacts/evidence/native_core/linux_compatibility/20261202_transport/slice_receipt.json`.

The Linux branch now has a validated-size read-write POSIX view, fd cleanup and last-pin munmap, lock-free amd64
mapped-word ordering, UTF-8 names and explicit non-ENOENT failures. Geometry retains its existing POSIX mapping and
refuses misaligned sequence strides on Linux before reading. The existing geometry proof has a Linux malformed-header
control queued for actual execution. These are accepted source changes with Windows runtime proof, not a Linux
compile/runtime pass: the other native platform owners and build/loader gates remain open.

## Admitted platform services slice

The existing `runtime_info()` owner will guard its unchanged Windows metadata/origin path and add Linux
compiler/header metadata plus canonical mapped-image origins (`dladdr` / `dl_iterate_phdr`). Ambiguous or
unresolvable origins remain explicit errors; the inventory does not replace later ELF dependency/version validation.
Only Linux links `${CMAKE_DL_LIBS}`. Exact Qt and native/stable ABI contracts stay in place; the Linux loader stays
disabled until the complete preflight/build gates pass.

Process diagnostics use Linux-specific fd, thread, RSS and private-resident metrics with explicit
available/error/unsupported states. Private resident means Private_Clean + Private_Dirty + Private_Hugetlb;
it is separate from Windows private commit. Preserve the Windows counter schema and executable branches.
Update existing host/mesh/post-stage consumers together so absent/error metrics cannot become passing zeroes.
Linux lifecycle comparisons initially use the matched Qt-only control: fd slope no greater than its nonnegative
control slope; private-resident trough growth no greater than nonnegative control growth plus its observed range;
thread growth compared against control. These are provisional falsifiers to evaluate with actual Linux controls,
not measured Linux lifecycle acceptance. Do not relax failures without investigation. RSS is descriptive.

Detailed source/design review: `.artifacts/handover/waveform_batch/LINUX_PLATFORM_SERVICES_DESIGN.md`.
Focused negative tests cover malformed/missing/nonfinite measurements and invalid comparisons. Windows source
equivalence, a GitHub native-module build and affected GPU-free checks gate the checkpoint; actual Linux origin,
counter-direction and lifecycle proof waits for the legitimate Linux module/build/loader.

Platform-services source is accepted at `3b8f6a543` after independent audit and eleven Windows source-equivalence
controls. The [Windows GitHub native run 46854898354](https://github.com/Basjohn/ShittyRandomPhotoScreenSaver/actions/runs/46854898354)
passed; the staged module is SHA-256 `11a2bceebe8d55404b7e3b0bc74849af6ee9e816592e59d64968227cac66e4e2`,
ABI 57 / Qt 6.12.1. Three GPU-free built-module import/identity/runtime checks pass, and an actual counter call
retains the six Windows fields with finite nonnegative values and MSVC metadata. Twenty-six shared Windows
controls and 27 Debian synthetic-measurement/consumer controls pass. Receipt:
`.artifacts/evidence/native_core/linux_compatibility/20261202_services/slice_receipt.json`.
Linux native procfs/origin execution remains open; source and synthetic checks do not establish that gate.

## Actual Linux Python transport proof

`tests/test_linux_visualizer_posix_transport.py` passes both normal and abrupt-producer-exit cases in Debian
through `tools/linux_pytest.py --display :97 -- -q tests/test_linux_visualizer_posix_transport.py` (2 passed, 0.84 s).
A real forkserver child attaches the production named FIFO and frame mapping, publishes a framed wake and packet,
and observes the parent's acknowledgement in the normal case. The abrupt case exits before graceful cleanup;
the parent reads the retained packet after child exit. Both observe wake EOF, enforce FIFO/directory 0600/0700,
and remove the FIFO directory and shared-memory name. Setup/failure cleanup is guarded and bounded.

The stage/check-out test hash is `9b3550193f261686e89d2b544554d7fb62f898a07453a7839a16faaac6a6a7fa`.
Receipt/log: `posix_transport_receipt.json` and `posix_transport_lifetime_test.log` beside the environment receipts.
This crosses the real Linux Python transport boundary; it does not prove the complete engine worker, native C++
mapping, producer restart/generation recovery, Pulse capture or GUI rendering. Those remain in the live checklist.

## Admitted ELF preflight foundation

Add a bounded standard-library ELF64 little-endian amd64 reader for file inventory, shared with the later
existing runtime-check boundary before Linux loader enablement. Read dynamic dependencies, SONAME/search paths and GNU version-needed/definition
tables through validated program-header file ranges, including stripped images; reject malformed/truncated or
unsupported images loudly. This is file inspection only: no `ldd`, subprocess dependency execution or `dlopen`.
The same facts will support Linux dependency/version preflight and the linked-payload glibc-floor receipt.
Preserve the Windows PE checks. Linux enablement still requires unique already-mapped dependency origins,
PySide Qt origin checks and exact Qt/native ABI/CPython validation; parsing alone does not establish symbol binding,
successful import, renderer function or release-floor acceptance for the whole frozen payload.

The file-inventory foundation is accepted after root review and independent audit. Fourteen focused format/floor
controls pass on Windows and Debian (0.22 s in the private Linux launcher). Malformed program/string ranges,
truncated/overlapping GNU chains, numeric-version bounds and a hash/facts single-read control refuse rather than
producing a successful empty receipt. Actual SDK and PySide wheel Core/Gui/Qml/Quick images (eight files) match
independent pyelftools 0.32 inventories for hashes, NEEDED/SONAME/search paths and GNU requirement/definition sets.
All eight pass the explicit numeric GLIBC 2.35 file check. This improves the earlier string-scan evidence, while
the linked native module and complete package dependency closure remain unproved.

Evidence: `.artifacts/evidence/native_core/linux_compatibility/20261202_elf/` (`oracle_comparison.json`,
`elf_probe_receipt.json`, `elf_qt_inventory.json`, `parser_tests.log`, pinned oracle script/commands).

## Build dependency inventory input

The source-only packaging audit is retained in `.artifacts/handover/reactivity_windows/BUILD_DEPENDENCY_AUDIT.md`.
PyOpenGL remains required today: non-worker `main.py` invokes `gl_error_policy` before backend selection,
explicit OpenGL context validation uses `OpenGL.GL`, and portable Nuitka declarations include the package.
Trace remaining runtime consumers before removal; tests/tools and shipped payload needs can differ. This is not
permission to drop the supported OpenGL backend. Qt platform/multimedia/QML plugins, RCC/QSB/assets, Pulse utilities,
D-Bus services and host driver/loader dependencies need actual frozen inventory and missing-dependency controls
before deriving DEB Depends/Recommends and AppImage bundled libraries. `Linux_Plan.md` §2D owns the live tasks.

## Admitted pre-import dependency validation

Build on the accepted ELF reader to compare a candidate's dependency closure and GNU version requirements against
unique already-mapped images after the existing PySide Qt bind. Inspect process maps and on-disk ELF/SONAME facts
without loading a candidate or guessed dependency. Match map inode/device to the current file; refuse deleted,
changed, ambiguous or unresolved required images. Require the four bound Qt origins to match the PySide package's
actual source/venv Qt libraries; frozen layout admission remains separate until measured. Missing versions and
invalid required images are errors, not an OS-loader experiment. Keep Windows PE checks and the Linux loader hold.
Expose this as an explicit inventory diagnostic first; positive/negative fixture controls plus actual bound-PySide
dependency facts gate its use by the later canonical loader. No image execution, silent library search or dependency
auto-install belongs to the check.

The first actual dependency probe refused `libicudata.so.73`: the initial map reader considered executable
mappings only, while ICU's data-only ELF has no executable segment. This is a diagnostic defect, not a missing
runtime library. Inspect offset-zero header mappings instead, ignore positively identified non-ELF data files,
and retain separate mapping instances. Also refuse any uninspectable potential ELF mapping, even beside a valid
same-SONAME image, so invalid competitors cannot disappear from the uniqueness check. The running CPython
executable is an explicit non-dependency provider; its ABI remains validated by the canonical interpreter/module
contract. These process-map facts still do not prove ELF symbol interposition/binding.

The corrected diagnostic is accepted after independent source audit, 23 shared ELF/dependency controls on Windows
and eleven focused dependency controls in Debian (0.57 s). The actual `--loaded-pyside` QtQuick file check passes
with 64 inspected mapped images, all four expected PySide Qt origins and the data-only ICU dependency present.
First-failure evidence is retained beside the successful R2 logs, file/source hashes and
`elf_dependency_wheel_r2.json` under `.artifacts/evidence/native_core/linux_compatibility/20261202_elf_dependency/`.
This is a pre-import foundation only: the Linux module loader remains disabled, and actual module/compiler/ABI,
post-import native origins and frozen-layout admission remain live gates.

## Admitted Linux Vulkan implementation

Use the existing Vulkan/host/bootstrap owners and the exact-Qt design at
`.artifacts/handover/waveform_batch/LINUX_VULKAN_IMPLEMENTATION_PLAN.md` (source hashes beside it).
Keep Windows executed source/calls/output, rendering arithmetic, device/loss policy and public native ABI intact.
Linux uses `libvulkan.so.1`, the active xcb/Wayland WSI extension, and explicit non-null function/surface checks plus
generic `VK_SUCCESS` + `VK_TRUE` and Qt platform presentation checks. Qt's own missing-function/unchecked-result
and same-surface retry paths cannot substitute for admission. Hidden RenderControl uses graphics-only admission.

The existing WindowRecord owns a Linux GUI application event filter: application filters precede Qt's later
object swapchain-teardown filter. Revoke its generation-scoped surface admission under the record mutex, release
before Qt waits, and re-admit synchronously on surface creation for the same physical device/family. Device-loss
replacement consumes the current fact under that mutex without GUI/QPA queries or blocking GUI dispatch.
Invalid admission blocks only positive exposure/update requests; negative exposure/hide/destruction must reach Qt.
No per-frame driver queries, timer, thread, observer manager or second window registry.

Terminal recreation failure records/logs the error immediately and queues one lifetime-guarded sceneGraphError
delivery after the platform-create/event-filter stack unwinds. Never emit synchronously there: an external direct
slot could destroy the watched window reentrantly. A Linux-only bootstrap receiver calls the existing queued
application-quit authority with a distinct graphics-error reason; initial refusal uses the existing host error path.
Port Linux stack/thread diagnostics and pointer loss injection under existing owners; admit matching Linux-only
validation basename attribution without broadening defect IDs/phases/excuses. Direct production grab/render
bypasses were not found in the source trace; desktop grabs are QScreen operations, not Quick direct rendering.

Focused shared production admission logic may use a private injected-dispatch native test target (GitHub-only
compilation), without exported module/test ABI or a copied Python algorithm. Scope negatives proportionally;
source checks cannot claim unexecuted native failures. Windows source-equivalence, built-module and affected loss/
retry proof gate merge. Actual Linux hidden/window startup, surface recreation, terminal refusal, loss/retry,
teardown and complete loader/build validation remain required before functional Linux acceptance.

The first in-progress source audit caught two Linux-only defects before build: a missing graphics-only admission
argument on the hidden retry, and a window loss during surface destruction that could later re-admit a lost
device. The bounded correction uses the existing once-only queued terminal error path for real-window replacement
failure, invalidating admission under the record lock and queuing after unlock. Hidden retry and Windows policy
remain unchanged. These findings remain unaccepted until the corrected source audit and build gates pass.
Seven focused Python consumer controls passed in Debian through the private Xvfb launcher (0.91 s), with no native
module calls: validation attribution/phase limits and pre-attach bootstrap error routing. They do not establish
native presentation, surface recreation or loss recovery. Review artifacts remain under
`.artifacts/handover/reactivity_audit/LINUX_VULKAN_CANDIDATE_REVIEW.md`.

## Next loader/build integration boundary

Extend the canonical `rendering.native.loader` for Linux amd64 source/venv use, using the accepted ELF and mapped
dependency owner before import, then the existing exact Qt/native ABI/CPython checks and native-reported origin
facts after import. No guessed dependency loads, changed Windows PE/MSVC checks or alternate importer. Refuse
ambiguous module candidates and wrong own-module/Qt origins. Linux compiler/header metadata must be explicit;
actual GNU symbol-version compatibility comes from mapped ELF facts, not a guessed compiler-version threshold.
Frozen PySide layouts stay unadmitted until the packaging inventory establishes their paths.

The separate Linux native target will use `release/linux/native_module`, an Ubuntu 22.04 GitHub runner, the pinned
Linux SDK and existing shader staging/manifest/retrieval owner. Keep Windows keys, payload, cache and manifest
contract intact. The Linux build entry uses explicit SDK/venv/build CLI paths and disables absolute SDK build
RPATH. Import/ABI/origin and actual linked ELF GLIBC 2.35 checks gate publishing the Linux module; compilation is
GitHub-only through Build Runner. A downloaded module is still not functional renderer acceptance: the bounded
Debian native transport, hidden rendering, surface/loss/lifecycle controls remain separate gates.

The Linux CMake entry is accepted as a command-orchestration foundation after root source review and six focused
fake-subprocess controls executed in Debian (0.17 s). Space-containing explicit paths, configure/build/discovery
failures, unsupported platform, missing inputs and out-of-venv qsb are covered without invoking CMake or compiling.
Evidence: `.artifacts/evidence/native_core/linux_compatibility/20261202_build_entry/tests_r2.log`. The initial
root staging command contained a mistyped destination and ran no tests; it is retained separately, not counted as
validation. Workflow, canonical loader, linked artifact and runtime acceptance remain open.

The canonical Linux source/venv loader foundation is accepted after corrected independent source review,
28 focused existing Windows loader/dependency controls and 27 Debian loader controls (nine Windows-only controls
skip there). It reuses the common exact Qt/native/CPython gate, validates the ELF dependency closure before import
and checks native origins/compiler metadata afterward. Package and explicit-directory candidates are unique;
cross-name cached modules cannot load a second image. Own-image admission requires a unique independent map with
matching extension filename, ELF facts and hash, separate from the Qt providers. The own-image consumer positive
uses a declared synthetic map because no legitimate Linux module exists yet; actual Qt/runtime mappings are read.
Initial review caught the package-path ambiguity bypass and missing independent own map; both have negative
controls. Evidence: `.artifacts/evidence/native_core/linux_compatibility/20261202_loader/tests_r2.log` and
`.artifacts/handover/reactivity_audit/LINUX_LOADER_CANDIDATE_REVIEW.md`. Actual built-module import, linked baseline,
native counters/transport/rendering and frozen layouts remain unaccepted, with no automatic API fallback.

The corrected Vulkan candidate passed final bounded independent source review and 19 Windows source/AST/ABI
projections against the prior accepted owner, with final file hashes verified by root. Sixty-eight exact GPU-free
controls pass. Initial Linux attachment now requires ownership before native-handle creation: otherwise a failed
attempt could leave a caller-owned surface alive while the zero-device process instance retired. The scope guard
destroys only the attempt-created native handle and restores instance/surface configuration while record/observer
owners remain alive; the QQuickWindow QObject survives. Product bootstrap already attaches before creation/show.
This narrows the earlier compatible-precreated-handle proposal for a concrete lifetime reason. Source is admitted
for the Windows GitHub native-module gate; actual Linux compile/runtime and Windows replacement-artifact checks
remain open. Source receipt: `20261202_vulkan/source_review.json` in the Linux compatibility evidence directory.

The existing GPU-free `native/core/python/import_check.py` now reports Linux source/venv identity through the
canonical importer, retaining full native runtime/compiler/ABI metadata and checking the four bound PySide Qt
origins. Eight synthetic report/refusal controls pass in Debian (0.21 s), and two existing Windows import-report
controls pass unchanged. This validates the report consumer, not a compiled Linux module. Receipt:
`20261202_loader/import_report_tests.log` under the Linux compatibility evidence directory.

Windows Vulkan checkpoint build 46861552437 succeeded for source `124167220`; Build Runner validated/published 48
files against Qt/PySide 6.12.1 and MSVC 19.44.35230. Three actual import/ABI/runtime controls pass. The focused native
loss run reports failure: hidden `lost` and `retry` Crossfade fixtures are black before loss, despite their loss,
replacement, cleanup and before/after equality checks passing. Both actual window loss/retry rounds pass, including
their nonblack probe and exact pixels. This is not a full continuity pass. Retain the failure at
`.artifacts/evidence/native_core/n3_6/20261202_20261202_linux_port_windows_continuity/summary.json`; next compare the
same hidden fixture with the prior accepted services module before attributing the cause or changing an oracle.

The Linux GitHub build integration design is admitted at
`.artifacts/handover/waveform_batch/LINUX_NATIVE_GITHUB_BUILD_DESIGN.md`: first extend existing target/manifest/ELF
validation and nested publication with focused artifact controls, then the workflow/optional Build Runner row and
exact discovery/recovery. Keep Windows target defaults/manifest shape/cache/artifact intact. Use the existing ELF
and dependency owners for the resolved provider closure rather than another resolver or parser. A first-run
prerequisite gate records actual runner tools/dependencies and concrete configure/import errors; add only packages
shown needed on GitHub, without a speculative Qt-source-build dependency list. Product packaging and general
Build Runner UX/batch repair stay separate admitted tasks, not claims made by this module-target slice.

The prior accepted services artifact was downloaded to a separate scratch directory and validated by the existing
artifact owner (48 hashed files, exact source/Qt/token). Its hidden loss/retry fixture fails the same nonblack
baseline checks, so the failure predates the Vulkan port. A bounded instrumented current-module run records
`draws=0`, explicit `last_reason=warming`, zero pending units and black RGB on the immediate first read; advancing
one existing host frame without publishing another input yields `draws=1` and RGB max 254. Recovery's immediate
read has the same warm-up timing issue. Evidence: `20261202_vulkan/warmup_current/warmup_probe.json`; the prior
control is `n3_6/20261202_20261202_linux_port_prior_services_control/summary.json`.

Repair only the maintained loss fixture: advance existing host frames while the native state explicitly reports
pipeline warming, bounded by its reported build-unit count, recording each observation. Keep black/non-drawing
non-warming output as failure; require a nonblack draw after loss as well as before and retain exact image equality.
No new input publication, sleep, product warm-up/pacer change or reference replacement. Prove on current and prior
artifacts, with focused synthetic helper controls, before closing the continuity gate.

The repaired fixture passed bounded independent source review and 64 focused GPU-free controls. The actual
current Windows module passes all four selected validated Vulkan `lost`, `retry`, `window_lost`, `window_retry`
rounds; the separately validated prior services module passes both hidden rounds with the same repair. Exact
before/after pixels, nonblack draws, owner delivery, replacement/retry and teardown checks all remain required.
Accepted R2 receipts are `n3_6/20261202_20261202_linux_port_windows_continuity_r2/summary.json` and
`n3_6/20261202_20261202_linux_port_prior_services_control_r2/summary.json`. Initial failed receipts are retained.
This closes Windows continuity for the Vulkan source checkpoint; Linux native compilation and runtime remain open.

## Dashboard install identity correction

The confirmed active naming mismatch was Linux `tools/linux_build.py`'s install ID `srpss-mc`, despite its
`srpss-dashboard` executable. Current Windows source already publishes `SRPSS_Dashboard.exe`; no current Windows
naming defect was established. Linux now installs to the canonical Dashboard directory, migrating/removing only
recognized legacy application directories after success and refusing old/new conflicts, unrecognized/symlinked
targets or source-inside-target deletion. Legacy Settings migration remains with `json_store.py` and shared
caches with `storage_paths.py`; neither owner's semantics changed.

Corrected independent source audit is clear. Twenty-four focused Debian build/profile/shell controls passed, then
ten migration shell controls passed after the final legacy-launcher/failing-copy additions. They exercise both
profile orders, conflict/incomplete payload, physical-path aliases, peer uninstall and Settings/cache bytes on
temporary homes only. Initial two stale test-fixture assumptions were corrected without changing product policy.
Evidence: `.artifacts/evidence/builds/linux_dashboard_identity/20261202/{tests_r2,migration_final}.log`.

### Linux remote artifact gate foundation (2 Dec)

The optional `native_module_linux` target now owns a separate `release/linux/native_module` payload and its own
workflow registration check. Windows job defaults, target identities and manifest shape are preserved. Linux
manifests require the built commit's exact Qt/PySide, native/stable ABI and compiler/runtime contracts, verified
Actions run/attempt, and hashed import and resolved-provider ELF receipts. The downloaded `.so` is independently
parsed before publication: its hash/facts must agree with the independently mapped import-time image and inventory,
with no RPATH/RUNPATH and a complete resolved dependency/version/floor check. Only the observed Ubuntu 22.04
libc/loader/libm/libresolv images can use explicit matching package-byte provenance for internal `GLIBC_PRIVATE`
references to libc/loader; there is no blanket private-symbol
exception. Source bootstrap selects the Linux payload while packaged-module priority and the Windows path remain.

The auditor caught and re-reviewed two corrections: import-time mapped-image hash binding, and cleanup of a partially
copied destination before restoring the prior payload. Nested backups affect only the selected module directory;
Windows payloads and Linux sibling products are protected by injected partial-copy controls. Portable focused
regressions pass (172 passed, 8 Linux-only skipped, 42.23 s), with 24/24 source/target preservation checks. Root's
Debian import/ELF controls pass (22, 0.32 s) and pure bootstrap selection controls pass (3, 0.36 s). Evidence:
`.artifacts/evidence/native_core/linux_compatibility/20261202_remote_artifact/`, source review at
`.artifacts/handover/reactivity_audit/LINUX_REMOTE_ARTIFACT_REVIEW.md`.

This is artifact admission machinery, not a Linux compile or renderer pass. Next: finish the Ubuntu workflow and
exact normal-dispatch/cancellation identity, run the authorized GitHub native build, then execute the downloaded
module in Debian. Product packaging, general Runner UX/batch pacing and dependency removal remain separate items.

### Linux selected-API refusal and owner lifetime (2 Dec)

The shared bootstrap previously inherited Windows's recorded-start OpenGL fallback and missing-core/window-host
degradation. Linux now preserves the selected API and requests the existing queued quit with the actual failure
reason before raising for a missing core, failed Vulkan instance or failed native window host. It does not consume
Windows startup-fallback records. Windows policy and branches remain unchanged; Spec distinguishes the contracts
and points to canonical requirements/ABI authorities instead of restating obsolete pins.

The auditor found an initial OpenGL attach bypass and then a cleanup/lifetime issue: failure to add a later window
must preserve the existing core, started state and hosted resources until shutdown. Both are corrected and reviewed;
the owner-identity control verifies that the existing core, started state and hosts survive the refusal.
Root Debian startup/selection controls pass (12, 0.56 s), and 17 exact GPU-free Windows backend controls pass (1.43 s).
Evidence: `.artifacts/evidence/native_core/linux_compatibility/20261202_startup_refusal/`.
The initial Debian run failed in the fixture before product code because a patched application instance lacked
pytest-qt event processing; the test now uses the existing isolated `qt_app` fixture. The original log is retained.
These are production-boundary refusal controls, not actual Linux renderer acceptance.

### Ubuntu native workflow and exact run identity (2 Dec)

The separate `native-module-linux.yml` uses Ubuntu 22.04/CPython 3.14 standard GIL, isolated source/tool venvs and SDK
cache, the canonical Linux build/import/inventory owners and complete staged shaders. It retains setup/build/import/
ELF/tool metadata and failed CMake logs. No speculative APT list, display, audio, ICD or SDK linker-search override is
introduced. Independent source review and official actionlint 1.7.12 YAML/expression validation are clear (shellcheck/
pyflakes unavailable). Syntax receipt: `20261202_remote_artifact/workflow_syntax.json` under the Linux evidence root.

Normal Linux dispatch, uncertain responses, cancellation and recovery use exact workflow/event/SHA/title/token
identity and refuse ambiguity without redispatch. Existing Windows targets retain their relative order and dispatch
before the Linux target. Mixed discovery consumes one common visibility budget, including list/API/startup-failure
queries and waits, preserving existing Windows-only behavior. The auditor caught an initially unbounded shared
startup-failure lookup; the corrected budget and cancellation paths have focused fake-clock/transport controls.
Final dispatch/recovery regressions pass (132, 39.24 s), including 34 focused dispatch/recovery controls and
14 Windows specialization/source-preservation checks. Evidence:
`.artifacts/evidence/native_core/linux_compatibility/20261202_linux_dispatch/`.
The first actual native GitHub run remains the compiler/dependency/import/floor gate; source and synthetic checks
do not close it.

Debian Khronos validation tooling is prepared without privileged provisioning: package
`vulkan-validationlayers=1.4.309.0-1` was downloaded and checked against the APT repository SHA256, then extracted
under the isolated stage's `tooling/validation-layers-debian-1.4.309`. A separate manifest names the extracted binary
by absolute path for the existing `--layer-path` control; original package files are retained. The library loads,
with no system install or native-core/device execution. Receipt:
`20261202_remote_artifact/debian_validation_tool.json` (package/library/manifest hashes and exact paths).

First Linux native run failed at Qt CMake dependency configuration: [46867871594](https://github.com/Basjohn/ShittyRandomPhotoScreenSaver/actions/runs/46867871594),
exact source `9ff6d39998fa83ad413da593da7e903a3e693eb3`, token `20261202_130618_625924`.
Build Runner verified its exact identity at normal discovery and reported the terminal failure without publication.
Log: `logs/build_runner_native_module_linux_20261202_130618_625924.log`; failure artifact retained under
`.artifacts/evidence/native_core/linux_compatibility/20261202_github_first/`.
GNU 11.4 and the exact SDK were found, but Qt6Gui's `WrapOpenGL` requires missing OpenGL/GLX link libraries and GL
headers. No C++ compilation/import/ELF gate ran. The next correction is the concrete Ubuntu development prerequisite
pair `libgl-dev` (including its GLX dependency) and `libopengl-dev`, confined to this GitHub workflow. Then repeat the
native build; downloaded manifest/ELF admission and isolated Debian import/transport/counters/drawing/loss remain.
Ubuntu's [libgl-dev dependency record](https://packages.ubuntu.com/jammy/libgl-dev) and
[libopengl-dev file inventory](https://packages.ubuntu.com/jammy/amd64/libopengl-dev/filelist) support this narrow
package mapping. These are development inputs for the disposable runner, not a product runtime/package dependency list.

The second run [46868413441](https://github.com/Basjohn/ShittyRandomPhotoScreenSaver/actions/runs/46868413441),
source `0d323158b144fa853fc23737daaf782dc8a46f17`, token `20261202_130932_744496`, found the corrected OpenGL
dependencies but stopped at Qt6GuiPrivate's missing XKB development dependency, again before C++ compilation.
Failure files are retained at `20261202_github_second/`. Exact pinned SDK dependency declarations were inspected
across the Core/Gui/Qml/Quick public/private and transitive QmlModels/QmlMeta/Network/OpenGL packages: required
third-party configuration is WrapAtomic, WrapOpenGL, XKB and optional WrapVulkanHeaders. The SDK's
`Qt6/3rdparty/kwin/FindXKB.cmake` specifically requests `xkbcommon/xkbcommon.h`, `libxkbcommon` and its pkg-config
version. Add only `libxkbcommon-dev` to the measured workflow prerequisites; do not copy Qt's full source-build list.

The third run [46868955975](https://github.com/Basjohn/ShittyRandomPhotoScreenSaver/actions/runs/46868955975),
source `578574d70117651789ffa9d9649f705cbd6c1a57`, token `20261202_131247_515453`, completed CMake configuration and
entered shader generation. PySide's qsb could not start because `libEGL.so.1` was absent; no native C++ source compiled.
Add the measured runtime package `libegl1` to the disposable runner and a GPU-free Qt import/qsb-version preflight
before compilation. This makes repeat runs expose missing tool/runtime dependencies directly instead of reporting
the same loader error once per shader. Keep actual compile/import/dependency acceptance unchanged.

The fourth run [46869529652](https://github.com/Basjohn/ShittyRandomPhotoScreenSaver/actions/runs/46869529652),
source `217ffc5184a46765bd933332d3f17c1043c42e22`, token `20261202_131612_880120`, compiled all native sources and
shaders successfully. Canonical pre-import refused the resulting module because its NEEDED `libOpenGL.so.0` was
not already mapped by PySide. Failure files are retained at `20261202_github_fourth/`. Actual pinned PySide QtGui
NEEDED facts and mapped images show `libGL.so.1` plus GLX; the SDK's Qt6Gui interface uses WrapOpenGL -> OpenGL::GL,
whose CMake default selects the separate GLVND libOpenGL/GLX pair. The bounded correction is the Linux build entry's
explicit `-DOpenGL_GL_PREFERENCE=LEGACY`, selecting the existing libGL ABI provider used by PySide. This is CMake's
[documented provider preference](https://cmake.org/cmake/help/latest/module/FindOpenGL.html#hints), not a renderer/API
fallback or an OpenGL floor change. Independent source review finds no blocker; actual linked import, no-RPATH,
dependency/version and GLIBC gates remain required. No loader bypass, guessed preload or Windows build change.
The existing canonical-install copy transaction gap is explicitly queued in `Linux_Plan.md` §2D, separate from this
bounded legacy migration; no operator installation or frozen build ran.

The fifth run [46870521581](https://github.com/Basjohn/ShittyRandomPhotoScreenSaver/actions/runs/46870521581),
source `b186fef14`, token `20261202_132210_965720`, compiled successfully and passed the canonical import check.
The ELF floor gate then refused Ubuntu22.04 system `libm.so.6` and `libresolv.so.2` for their internal
`GLIBC_PRIVATE` requirements on libc/loader. Retained receipts: `20261202_github_fifth/` in the Linux compatibility
evidence directory. The bounded correction extends the recognized system images by these two observed SONAMEs
only. Exact Ubuntu22.04 `libc6:amd64` package version `2.35-`, file ownership, mapped SHA and registered MD5 proof
remain required; private providers remain libc/loader only and the numeric GLIBC2.35 floor is unchanged. Native
and other distributed images gain no exception. Repeat artifact-floor/publication and actual runtime gates remain
root-owned; successful compilation/import alone is not renderer acceptance.
The auditor's bounded source review is clear. Root's focused artifact/ELF controls pass: 63 tests in 1.53s,
including package-byte/provenance refusals and the numeric floor. Actual CI remains required.

## Service capability and PyOpenGL inventory (3 Dec 2026)

Debian read-only `command -v pulseaudio pactl parec paplay dbus-daemon dbus-run-session` found none of the required executables. Current Pulse and MPRIS tests replace subprocess/bus transport; actual service integration is capability-bound, not passed. A future real probe needs a private Pulse socket/null sink with explicit server arguments and generated silence, and a private D-Bus session with a test-owned MPRIS player. Do not use the operator's session/default sink or imply that fake transport proves actual services. No additional provisioning was performed.

PyOpenGL remains product-reachable: `main.py` eagerly invokes `rendering.gl_error_policy`; `rendering/quick/bootstrap.py::validate_current_opengl_context` queries actual GL/GLSL/vendor/renderer and required entry points. Native Waveform value generation still imports GL-owning `scene3d` modules, including floor/fog/ribbon/bursts/waveform; native Extruded Bubble uses `scene3d/defocus.py` and `probe.py`. Native route also reads `ribbon_bursts.BURST_QUAD`. These are migration seams, not grounds for deleting the dependency immediately. Move context validation to existing Qt/native ownership while preserving explicit GL capability refusal, then extract shared pure values from GL renderer modules with affected-mode parity/import-blocker checks. Independent GL reference tools remain valid development consumers. Only exclude the frozen dependency after both profiles/backends pass without it.

The shared diagnostic passes source execution with the actual Windows and Debian accepted modules, including unshown host attach. Reports: `.artifacts/evidence/native_core/frozen_probe/20261203/{windows_source,linux_source}.json`. Windows focused loader/entrypoint checks: 23 passed; Debian explicit wheel/frozen-layout origin controls: 6 passed. Independent source review is clear. These checks deliberately do not establish actual frozen import or GPU drawing.

## Product-route proof admission correction (3 Dec 2026)

A 20-second invisible source Vulkan run exited zero with 1,631 matched native visualizer cycles and four transition activity windows. Its trace END records do not prove successful transitions: the owner also emits END for a failed/cut/retired run. The auditor identified this false-pass path before the smoke candidate landed. Strengthen diagnostic-only observation with actual native background draw-counter advances during interior effect samples and a distinct clock-complete/nonfailed outcome; require matching visualizer swaps within that window. Keep pixel detail as a separate check and do not call this visual parity or hardware performance. Source evidence: `.artifacts/evidence/native_core/linux_compatibility/20261203_source_smoke/`. The same take exposed a local-close pipe recv TypeError on shutdown; reproduce and fix only that close boundary, preserving active-error reporting.

The first stronger observer candidate rearmed the existing queued afterRendering edge on each traced tick; its 20-second Debian run segfaulted during teardown in PySide signal delivery (`20261203_source_smoke_r2/logs/native_faults.log`). Do not land that mechanism or label that take passed. Avoid the added queued-receiver lifetime: observe the previous native draw counter synchronously on the already existing GUI transition clock, only with explicit frame tracing. A repeated run must pass before accepting this correction; the crash's exact underlying PySide cause is unproved.

The revised synchronous observer passed the actual 20-second source Vulkan take (r3): exit zero, 1,571 matched native presentation cycles, two runs with distinct interior native background counters and a nonfailed completed outcome, clean trace and no Qt warnings/errors or listener-close error. Windows focused smoke/background/declaration checks and Debian controls pass; the auditor's re-review is clear. Counters do not establish exact transition pixel parity. R2 crash attribution remains unproved; the rejected candidate is retained as evidence rather than an accepted fix for a generalized PySide lifetime issue.

The Dashboard OpenGL attempt refused the declared 4.6 Core context because PyOpenGL reported required functions unresolved. A private Qt context comparison then reported GL4.6 Core/GLSL4.60 and Qt addresses for every required function, while PyOpenGL reported null wrappers for compute/image/storage/uniform functions. This directly establishes a bootstrap capability-query defect, not permission to lower the supported floor. Receipt: `.artifacts/evidence/native_core/linux_compatibility/20261203_qt_gl_probe/stdout.txt`; the candidate moves discovery to the actual Qt context while preserving every capability/version/profile requirement.

The corrected Dashboard fixture explicitly sets Media's canonical monitor owner to the only Xvfb display and disables random transition selection for the sparse Crossfade fixture. The actual Dashboard/OpenGL source take then passed: 20-second normal exit, 1,549 matched native presentation cycles, one accepted transition window, clean trace. Receipt: `.artifacts/evidence/native_core/linux_compatibility/20261203_dashboard_gl_r3/`. The preceding r2 verified Qt capability admission/background but lacked a Visualizer because the fixture left Dashboard's Media owner on display 2; it is not a full smoke pass.

Qt capability-query correction is accepted at source/runtime boundary: the exact production validator passes on a hidden real Windows NVIDIA context (GL4.6 Core, GLSL4.60 NVIDIA, all required groups) and actual Debian Dashboard native OpenGL source rendering. Windows receipt `.artifacts/evidence/native_core/qt_context/20261203_windows/probe.json`; 29 affected unit controls pass, independent source audit clear. This does not remove the remaining PyOpenGL wheel consumers or establish a new frozen product's contents.

The maintained Windows hidden native-host check also passes both OpenGL and Vulkan with the accepted Windows
module (`.artifacts/evidence/native_core/n2_2/20261203_20261203_windows_bootstrap/summary.json`). Vulkan validation
layers were not loaded, so zero reported errors/warnings is functional evidence only. The bounded normal Windows
startup source audit found no additional concrete bootstrap defect. Neither result establishes a frozen Windows
product or closes the existing physical-desktop/device-loss gate.

## Immutable package deployment boundary (3 Dec 2026)

The first frozen Screensaver run `47107542618` compiled successfully on Python 3.14.10/Nuitka 4.2, then failed
the required packaged native probe with `no Linux extension in .../rendering/native`. No product archive was
published. The native payload had been copied immediately before this probe; the two loader refusal sites use
the same text, so the retained receipt does not distinguish candidate-suffix discovery from a missing default
import spec. Preserve this evidence limit. Receipt: `.artifacts/evidence/build/linux_product_native/20261203_screensaver_47107542618/`.

Candidate correction: use the existing explicit `ExtensionFileLoader` path for the unique packaged Linux
candidate too, rather than depending on a frozen importer's default spec. Admit the canonical stable-ABI filename
explicitly alongside interpreter suffixes, while preserving ELF/hash, ABI, exact Qt, loaded-origin and single-image
alias checks. Windows import routing stays unchanged. Reproduce both missing-suffix and missing-spec seams before
accepting source changes; a new actual frozen run remains required. Add precise discovery diagnostics and retain
failed compiled payloads under a separate quarantine identity so later failures do not require a full rebuild just
to inspect them. Quarantine must never satisfy product publication or native admission.

The corresponding Dashboard run `47112550111` also compiled successfully and failed its packaged native probe;
no accepted archive was published. The explicit-file loader correction passes 52 focused Debian checks (one
platform skip) and 46 Windows continuity checks, including the platform-specific media UI checks. Both the explicit
module-directory and default packaged-directory routes import the actual accepted Linux module and attach an
unshown host. The packaged-route receipt is
`.artifacts/evidence/native_core/frozen_probe/20261203_loader_candidate/linux_packaged_branch.json`;
its module SHA remains `08d46104ab2ca307ca279762dbb8603402ef30c438cf16bca3300560817926eb`, ABI 57, Qt 6.12.1.
Independent source review found no blocking defect. These are source-runtime checks; actual frozen reruns remain
required, including confirmation that the frozen package directory resolves to the copied native image.

The first authorized two-profile product batch exposed an output-ownership defect: generic Runner cleanup removed
the entire shared `release/linux` directory after the first worker had read its native run ID. This erased
`native_module/remote_build_manifest.json`; the second profile then refused before creating its worker log. A
subsequent Dashboard-only preflight confirmed the missing input. The original Screensaver GitHub run remains
unaffected. Scope Linux cleanup to the selected profile's expected archive, preserving accepted native inputs,
peer archives and other shared data. Reproduce with real temporary filesystem sentinels before accepting the fix.
The competing admission deadline was a separate proved source hazard, not the established cause of this batch.
Both profile filesystem regressions fail against the previous implementation by deleting the manifest, and pass
against selected-archive cleanup. Windows old-output and locked-output controls also pass (four focused cases).
The accepted native input was restored from the isolated Debian copy, retaining module SHA-256
`08d46104ab2ca307ca279762dbb8603402ef30c438cf16bca3300560817926eb` and run `46872168542`.

The current tar installer owns shared themes and sounds; frozen theme discovery deliberately reads only that shared
root. AppImage has no install step, so simply wrapping the executable would lose the curated catalogue on a fresh
user profile. Preserve the catalogue contract by extending the Linux deployment owner with explicit absence-only
seeding before package launch, rather than adding filesystem fallbacks to catalogue discovery. Existing frozen
visualizer preset bootstrap already owns its shared root and must not gain a competing runtime initializer.
Deployment must serialize both profiles, preserve existing authored files, and never write root's home from DEB
maintainer scripts. Keep failed deployment loud. Package wrappers remain unimplemented until their live plan boxes
are proved; do not infer acceptance from this design.

The notification default returns a relative bundled resource when no installed sound exists, and its existing
resolver already checks the bundled root before CWD. This is not yet a proved runtime defect: trace the actual
playback caller before changing selection precedence. Derive host dependencies from the actual frozen executable,
module and plugins; build-machine APT inputs are not a runtime dependency declaration.

## Linux Spotify integration (3 Dec)

Corrected the media Settings owner to describe Linux MPRIS and PulseAudio/PipeWire, retain Windows GSMTC/Core
Audio descriptions, and hide the Windows-only MusicBee plugin action on Linux. Provider IDs and selection owners
are unchanged. Constructed platform UI, provider registry and loader continuity checks pass on Windows and Debian.
A real private D-Bus daemon with a simulated Spotify MPRIS service passed production metadata/timeline queries,
PlayPause, SetPosition and PropertiesChanged delivery; its listener and daemon retired cleanly. This establishes
the adapter transport, not the identity, artwork permissions or audio behavior of a real DEB/Snap/Flatpak client.
No speculative process aliases were added.

The operator subsequently authorized installing and opening the official Debian Spotify client and signed in.
Version `1:1.3.4.258.gc60b10b0946a` exports `org.mpris.MediaPlayer2.spotify`, root identity `Spotify`, desktop
entry `spotify`, and an actual Pulse sink input with `application.process.binary=spotify`. The production
controller and volume adapter passed real title/artist/duration/artwork decoding, pause/resume, advancing position,
seek, next/previous, and app-volume change/readback. The probe restored the original track, position, playing
state and volume. Receipts: `.artifacts/evidence/native_core/linux_media_services/20261203/spotify_deb/`.
This verifies the Debian client under WSLg; Snap/Flatpak and physical-desktop behavior are separate evidence.
The installed Spotify application and its login data are operator-owned and must remain available for future
checks (explicit direction, 3 Dec). Do not remove or reset them during test cleanup.

Actual production monitor capture and analysis received the playing music from `RDPSink.monitor`: 396 feature
frames, 319 distinct analysis commits in eight seconds, peak PCM 0.570, final callback age 3.49 ms. Pausing Spotify
produced zero PCM and zero feature energy during a separate three-second capture; resuming restored nonzero PCM
(peak 0.429) and changing feature energy. Both capture owners drained. These establish live audio-to-feature
delivery and its pause/resume attribution, not a physical Linux desktop.

The corrected standalone recorder captured four seconds of that real music: 365 frames, 25 typed events, 32
musical onsets and an 11.8 ms longest frame gap. Replaying two seconds through the maintained Spectrum snapshot
and hidden native Vulkan renderer produced 20 distinct frames; 19 are nonempty and all 19 consecutive pairs change.
The initial frame is blank. The original scratch diagnostic required every frame to be nonblank and returned
false; retained `native_spectrum/review.json` explicitly accepts output/motion while preserving that original
receipt and excluding first-frame timing/full reactivity parity. The lead visually inspected the rendered bars.
No reference baseline was changed and no other mode was replayed.

## QtMultimedia runtime dependency (3 Dec)

The isolated Debian Settings test could not import `PySide6.QtMultimedia` because
`libva-drm.so.2` was absent. Debian's `libva-drm2` supplies that library; the
Linux setup runtime package list omitted it. Add it to that list and recheck
the selected tests on Debian. Actual QtMultimedia import succeeds after privately extracting `libva2` and
`libva-drm2` and preloading their libraries in the test child; no system package was installed. The latter package's
APT dependency brings `libva2`. This setup correction does not establish the complete frozen-package dependency closure.

The standalone recorder's Linux monitor initially failed because its helper ThreadManager was not available to
the Pulse sidecar reader. The corrected recorder binds the reader to its private helper without replacing an
embedded app-shared manager; rejected reader admission reaps the started `parec` child and closes its pipes.
Twenty-four focused Debian controls passed, and the real Spotify recorder proof above subsequently completed.

The mapped-header correction was reviewed by the auditor. Debian ran 19 focused mapping, dependency-origin and
real suspended/killed-worker recovery controls in 15.57 seconds. Ordinary unlinked semaphore mappings no longer
cause false native admission refusal; data-only ICU remains recognized, and ELF, short/denied and executable
image cases retain strict admission. Nine other recovery/audio controls had already passed. These are source and
WSLg/Debian evidence, not physical desktop, PipeWire or Firefox proof.

GitHub product runs `47118087014` (Screensaver) and `47118131214` (Dashboard) succeeded for compiled source
`d7c8942c7706fbbdb325872e27298209a5f66463`, carrying native module
`08d46104ab2ca307ca279762dbb8603402ef30c438cf16bca3300560817926eb` (ABI 57, Qt 6.12.1). Private invisible
installed Vulkan smoke passed for both profiles: Screensaver presented 761 cycles and Dashboard 757, each with
one completed transition and a clean retained chain. The `native_acceptance.json` receipts are in
`.artifacts/evidence/build/linux_products/20261203/{screensaver,dashboard}-local-smoke/`. These are activity and
transition observations, not proof of source emission, freshness or physical GPU timing. Both recursive payload
inventories contain 228 ELFs and both common DEB staging layouts passed; the profile stage manifests are in the
same evidence root. No actual DEB was built by that stage. Actual `libQt6Multimedia` declares a needed
QtConcurrent library that must be included in the final candidate; these immutable products also predate the
recorder and mapped-header corrections.

The workflow now restores and explicitly saves its compilation cache even after a required product proof fails.
Failed compiled payloads are retained for seven days under a distinct quarantine artifact with an ineligible
receipt; they never satisfy the success-only product upload. Four executed temporary-filesystem controls cover
both profiles with and without compiled output, and the extracted cache condition covers misses, exact hits and
missing keys. Fourteen focused build declaration tests and actionlint pass; independent source review is clear.

## Selected 3D Spotify captures and capture preparation (3 Dec)

Extruded Spectrum and Sphere each rendered 20 hidden Vulkan frames from the same real Spotify recording used
above. Both produced changing output; the lead inspected ES bars/reflections and Sphere cube geometry. ES's first
two snapshots were blank, while all Sphere snapshots contained output. These are selected output/motion checks,
not live startup timing, full reactivity or durable reference acceptance. Sphere remains a weak-reactivity placeholder.
Receipts and final images: `.artifacts/evidence/native_core/linux_media_services/20261203/spotify_deb/native_3d/`.

The first ordinary single-snapshot take stalled with one accepted record, zero admission refusals and no generic
content draws: pipelines were waiting for subsequent warm records. Explicit existing diagnostic preparation
completed both cases. The maintained default capture route now enables that policy after its first successful
generic publication, once per bound identity, and resets on unbind. Enabling it at content creation was too early:
the subsequent binding retired that source and its policy; that failed candidate was not committed. The corrected
maintained route passed both actual 20-frame cases without a monkeypatch, with pixels matching the diagnostic
control. Live and Studio routes retain their scheduling. No extra target readback or material advancement is added.

## Spectrum curved outline correction (3 Dec)

The reported missing bar corners were reproduced in the native renderer: circular clipping admitted curved-ring
pixels which the rectangular border strips then classified as fill. The shader now uses the existing effective
radius and stroke width to classify that curved ring for solid top corners, segmented corners and the solid
Bar Fill under-composition. Authored radii, bar dimensions and musical response are unchanged.

The maintained `tools/spectrum_corner_probe.py` passed paired old-source/changed-source Vulkan checks on Windows
and Debian WSL. Radius 2 with fractional height, radius 4 and segmented corners reproduced the missing stroke
before the correction and contained the stroke after it; straight-edge, fill and exterior controls passed in
both takes. The radius-zero control was byte-identical across each pair. The probe records reflected native
uniforms and identical input record hashes, rather than guessing effective geometry from requested settings.
Receipts: `.artifacts/evidence/visualizers/spectrum/corners/20261203_{windows_old,windows_fixed,linux_r6_defect,linux_r6_fixed}/`.
The regenerated production QSB matches the proven Windows candidate SHA-256
`46a988216bfa2f4d9ff5c7d6c2fce159a104aba447c210aa9540a55914a0890f`.
The earlier incorrectly calibrated probe take is retained as invalid evidence. No durable reference was replaced;
these selected pixels do not establish full visual parity or a performance improvement.

## Selected heavy-mode capture boundary (3 Dec)

Extruded Bubble produced four changing, nonempty Linux Vulkan frames from the same real Spotify recording.
All three drift families had named, held geometry-arena keys, and the private arena retired after capture.
The release-media tool now uses the existing workerless arena context for this mode; an earlier take without
that context omitted family geometry and is retained as limited evidence. The accepted selected receipt is
`.artifacts/evidence/native_core/linux_media_services/20261203/spotify_deb/native_heavy/fixed/extruded_bubble/`.

Waveform (`waveform_ribbon`) requires current raw-PCM musical reanalysis, now entered by release-media for modes
declaring that capability. Its subsequent capture stall is localized before native publication: replay generates
framed geometry at aspect 1.5, then the showcase replaces presentation with aspect 16:9. Ready snapshots after
roughly 0.75 seconds pass the original camera gate and fail the substituted one. Generate geometry with the
showcase's logical viewport and actual physical presentation before rendering; viewport alone rounds to 498/280
and still differs from the drawn 16:9 view. Replay now resolves that supplied presentation through the existing
camera owner before simulation, preserving its default path. Its physical motion span uses that same owner input.
The capture rejects unprimed or mismatched Waveform snapshots immediately with an actionable error, instead of
retrying an unpublishable snapshot for 600 frames. It neither skips frames nor bypasses native readiness.

The corrected selected Linux Vulkan capture passed at one second into the recording: two nonempty, changing
frames, with ribbon geometry, bloom and floor/reflection output visually inspected. Receipt and PNGs:
`.artifacts/evidence/native_core/linux_media_services/20261203/spotify_deb/native_heavy/waveform_camera_fixed/`.
A preceding corrected-camera native attempt exceeded its 90-second process budget without a retained frame;
the subsequent bounded diagnostic completed successfully. This is selected output evidence, not a latency claim.
Both heavy-mode takes used Mesa llvmpipe software Vulkan in Debian WSL, not a physical GPU performance baseline.

## DEB dependency receipt boundary (3 Dec)

`tools/linux_deb_dependencies.py` verifies the common stage and every retained ELF before and after analysis,
then asks Debian's `dpkg-shlibdeps` for versioned linked host requirements. Only verified bundled SONAMEs receive
same-package local-shlibs attribution; missing private Qt, ambiguous filenames/providers, missing host metadata
and changed bytes refuse. The actual immutable old Screensaver stage correctly refused its 13 missing private
Qt SONAMEs, including Concurrent. An initial overly strict refusal of an absent external wheel RPATH was narrowed:
absent ORIGIN-relative directories are recorded as warnings, while existing external paths or unknown expansions
refuse, because Debian searches RPATH before supplied private directories. Those conditions are rechecked afterward.
Nineteen focused controls passed; independent source review is clear. A positive real Debian dependency-owner run
against the final rebuilt stage remains open. This tool creates no DEB, mutates no stage and establishes no runtime
loader origin or optional-feature availability. Debian tool packages downloaded privately for investigation were
not installed globally and are not themselves a dependency-closure proof.

The operator subsequently approved installing `dpkg-dev` and `binutils`: 19 new Debian packages, no upgrades or
removals. Real Debian controls confirmed same-package private-library attribution and exposed that verbose dpkg
debug output shares stdout with `-O`; the owner now uses its documented dedicated substitution output file and
retains verbose diagnostics separately. Twenty-six focused Debian checks passed, including a real tiny DEB
build/inspection/extraction with a deliberately stubbed stage verifier, not a product acceptance claim.
Failed owner analysis now retains complete diagnostics in an ineligible failure receipt and prints a bounded
summary, preventing megabytes of verbose output from flooding the operator/agent context.

Final Dashboard product run `47136858279` succeeded for compiled source `274fa12e11d9b567632ebe643d639174b08e5fe1`.
Its local common stage passed the actual packaged native probe and contains 215 ELF files; matching private
QtConcurrent is present and the earlier unresolved private Qt closure is gone. The full Debian dependency
audit then failed on a distinct real alias: retained Qt FFmpeg `libavformat.so.63` needs `libbz2.so.1`, while
Debian's package-owned filename resolves to `libbz2.so.1.0` and its shlibs metadata declares only ABI `1.0`.
Do not infer a host dependency or ignore missing metadata. The admitted next slice is an explicit licensed
portable bzip2 runtime from the Ubuntu build baseline, verified private filename attribution and real loader
selection proof. A repack must preserve original compiled/native identity and separately record added bytes.
This small runtime is neither libc nor a graphics driver. Product DEB assembly remains unaccepted until that
dependency boundary and the later install/coexistence gates pass.

The Screensaver final run `47136801008` also passed. Both exact final products contain 215 ELF images and passed
the required private Qt closure and packaged native probes. Their CI invisible installed Vulkan checks retained
243 Screensaver and 358 Dashboard native presented cycles, with a completed transition in each; this is activity
evidence, not hardware timing. Receipts: `.artifacts/evidence/build/linux_products/20261203_final/`.
The bzip2 failure was narrowed further: the canonical library is already bundled, while its requested `.so.1`
alias is absent. An explicit runtime refresh/alias/license step must account for Nuitka-transformed preexisting
library bytes rather than falsely calling them identical to an installed source package. Keep that refresh
separate from the unchanged compiled executable/native identity and preserve the original archives.

## Actual DEB acceptance slice (3 Dec)

The bzip2 boundary is corrected at the Linux build input. The explicit repack preserves both original compiled
archives and executable/native identities, recording every changed/added file separately. Debian's installed
`libbz2-1.0` 1.0.8-6 supplies the canonical and requested alias bytes, SHA-256
`c630f057efedc12f848710d71f40283895591e5b4608539f387895c64e0553da`. Ownership, package metadata,
license, ELF SONAME and GLIBC requirements were verified; actual requirements are below the 2.35 floor.
A fresh-process Qt `libavformat.so.63` load mapped the verified private alias; both complete dependency analyses
and packaged native probes then passed. This is tested loader selection, not a promise about arbitrary preloads.

Both final DEBs were assembled from these stages, with linked host requirements from real Debian metadata and
mandatory `pulseaudio-utils` for parec/pactl. APT installed only the two test applications; same-version reinstall
passed. Actual system launchers passed hidden Vulkan `/s` drawing/transition and `/c` liveness in separate isolated
profiles. Both installation orders and both peer-removal orders passed native identity and full payload inventory
checks. Three test-authored config/preset/theme markers survived all operations. Tar install with the documented
`--keep-themes --keep-presets` flags and tar uninstall retained shared data while system peers existed. Default
tar replacement policy is unchanged. Both test DEBs were removed afterward; operator Spotify/login was untouched.

These are Debian 13 candidates, not Ubuntu acceptance or a published release. Dependency names include the
packaging host's ABI naming. Version-changing upgrade, clean baseline and release automation remain open.
AppImage is still a separate format gate; no new compilation is needed. Windows focused package/build controls:
96 passed, one Linux-only skip. Debian focused builder/dependency/runtime/probe controls: 69 passed, including
a tiny real dpkg-deb build/extraction (that fixture alone is not product proof).

Receipts and installed smoke: `.artifacts/evidence/build/linux_products/20261203_final/`, including
`deb-coexistence/`, `dashboard-deb-smoke/`, `screensaver-deb-smoke/` and `deb-packaging/`.
The original runtime archives remain under `release/linux/`; explicit repacked DEBs are retained separately.

## AppImage format boundary (3 Dec)

Both images assembled from the same verified compiled payloads without another compilation. The packaging tool
and type-2 runtime are pinned centrally in `tools/linux_appimage_toolchain.json`; their downloaded SHA-256 values
match the official GitHub release asset digests. The runtime URL is mutable, so retain the accepted bytes by hash
and refuse future changed downloads rather than automatically blessing them. Screensaver's actual assembly
confirmed the explicit two-processor squashfs limit. GPG signing is not configured; these are local test artifacts.

Normal tool launch in this Debian WSL environment failed because no suitable `fusermount` executable is installed,
despite `/dev/fuse` being present. The explicit extract-and-run packaging-tool option succeeded. Product extraction
is a separately labelled verification path and establishes no native FUSE mount acceptance.

The first strict extraction verifier correctly refused a mode difference: all 92 extracted Dashboard directories
were mode 0700 rather than the staged 0755. Every file hash/mode and existing link matched; `.DirIcon` was the
expected generated relative icon link. The pinned upstream runtime's `src/runtime/runtime.c` `mkdir_p` uses 0700
(lines 624–657), and its extraction branch uses that helper for directories; regular files restore their modes.
This requires an explicitly recorded directory-only extraction normalization, never weakened file/hash/link checks.
The failed take and complete inventory diff are retained with the AppImage evidence.

The corrected extraction check passed for both images, retaining 92 directory-mode conversions per profile and
requiring exact file/hash/link contents plus the canonical generated icon link. Both extracted `AppRun` launchers
then passed hidden Vulkan native identity, drawing through a completed transition, `/s` pixels and `/c` liveness.
Screensaver's image was renamed and its extracted tree moved to a path containing spaces before its smoke; the
image hash was unchanged. Repeated cross-profile launch probes preserved all three test-owned config/theme/preset
markers from the DEB coexistence profile. Full runtime inventories were unchanged after launch (1,182 entries
per profile); this writable extraction check does not establish normal read-only mounted behavior. No Spotify
profile data or operator settings were accessed.

Retained images: `release/linux/appimage/SRPSS-5.1.5-linux-{dashboard,screensaver}-x86_64.AppImage`.
Dashboard SHA-256: `4865b4955655053bdf583384f921c2a3283685b614ecc374fdcc8ca4fd09b7a5`.
Screensaver SHA-256: `31ac396a9e692cbd5630f0470366fce65ecf4a71b0fef55e6c783969fb92ff41`.
Assembly/extraction receipts, full logs, initial mismatch and selected smoke are in
`.artifacts/evidence/build/linux_products/20261203_final/appimage/`; tool release records/bytes are in sibling
`appimage-toolchain/`. Windows focused format/stage/tool inventory checks: 33 passed, one Linux-only skip.
Debian focused AppImage checks: 14 passed after refreshing the staged test files to the current CLI. An earlier
Debian test used the older copied fake command indices and failed; the refreshed source tests passed without a
production change. The auditor reviewed both builder and extractor with no blocking source finding.

These are local, unsigned test artifacts, not a published distribution, cross-distribution acceptance or GPU
performance evidence. Normal FUSE, version-changing replacement, clean host prerequisites and release wiring
remain distinct bounded tasks. The new background GitHub batch was started separately for pushed source
`f1b2bb839ca9366f4853655404e13e049de635ae`; it is deliberately not polled at the operator's request and does not
include later stand-alone format-tool changes. Those tools consume its compiled payload without rebuilding it.

### Second-monitor Wayland startup: reproduced and source-corrected (3 Dec)

The operator's installed Dashboard debug run at 20:13:11 has 69 queued images, two detected monitors and only
screen index 1 selected. It aborts with `cannot show a topology-displaced Quick display window`, then enters
Settings. This establishes a pre-show binding loss, not missing sources. Null desktop capture explicitly takes
the no-seed path; the Gmail credentials error is separate. The supplied trace does not contain the earlier
expected/observed screen-change identities, so it cannot establish why the binding changed.

Source trace: `QuickDisplayWindow` selects/binds the screen, attaches the native host, and applies geometry
only in `show_on_screen`. Linux Vulkan's `prepareLinuxVulkanWindow` calls `window->create()` during hosting,
before that geometry is applied. The candidate places Linux windows before hosting; Windows retains its
existing order. No native change, guard relaxation, retry, platform substitution or per-frame work is added.
The existing binding-loss owner now logs expected/observed identities, geometry and visible/requested-visible
state before retiring the binding.

The 22:08 operator repeat still runs installed source `274fa12e11d9b567632ebe643d639174b08e5fe1`, verified from
`/usr/lib/srpss-dashboard/payload/rendering/native/product_native_identity.json`; it does not contain the first
placement change. A later direct QWindow probe with both WSLg outputs reproduced monitor 2 becoming monitor 1
on `create()` at default geometry; placing first preserves monitor 2 through platform creation.

Three bounded visible source/native WSLg takes used isolated Settings, two synthetic images, selected monitor
2, explicit Vulkan/Wayland and the installed accepted native module, without changing the operator's profile:

- Placement alone initializes, but normal `show()` is assigned to monitor 1 by the compositor; the genuine
  binding guard triggers display recreation. Initial placement alone is insufficient.
- `showFullScreen()` targets monitor 2 and draws, but inherited Windows overscan supplies 3840x2161 against
  a configured 3840x2160 output. Wayland terminates the connection with an explicit buffer-size protocol error
  (exit 255). Do not retain overscan for native Wayland fullscreen.
- Final source requests Wayland fullscreen and exact output geometry on initial placement and metric changes.
  Monitor 2 stays bound in generation 0, both blue/purple images reach native drawing and frame swaps while
  visible/exposed, no binding-loss/protocol error occurs, and the ten-second deadline exits normally (code 0).

Windows retains normal borderless show/overscan, X11 retains its existing show path, and no actual displacement
guard is weakened. Focused window controls pass on Windows and Debian (15 each), including Wayland/Wayland-EGL
fullscreen selection, exact dimensions after metric changes, other-QPA show routing and binding-loss rejection.
Command: `python -m pytest tests/test_qtquick_window.py -q --display-disruptive -o addopts=`. The switch admits
guarded/queued show tests with their actual host/queue stubbed; those controls do not display real windows.

Receipts, logs and the supplied installed-run output:
`.artifacts/evidence/build/linux_products/20261203_final/wslg_second_display/` (three separately retained takes).
The bounded launch script is `.artifacts/handover/linux_packaging/wslg_second_display.py`; live WSL logs are
under `/home/Basjohn/SRPSS-testing/wslg-second-display-20261203-fullscreen-exact/`. The earlier single-output
640x480 placeholder observation was not the cause proved by this two-output reproduction. WSLg source/native
success is not physical Linux hardware, all-widget acceptance or proof the installed frozen package is updated.

The operator subsequently requested visible script -> DEB -> AppImage proofs and replacement of the installed
Dashboard. The normal, unmodified source entrypoint (no loader monkeypatch or isolated Settings) completed a
45-second monitor-2 run against the operator's 69-image profile, native Vulkan renderer and default visualizer
worker. The operator confirmed the visible launch. It exits normally; logs are
`/home/Basjohn/srpss-diagnostics/source-live-986727674/`. `vulkaninfo --summary` retained there reports only
CPU Vulkan `llvmpipe (LLVM 19.1.7, 256 bits)`, Mesa 25.0.7-2+deb13u1; this explains a substantial software-rendering
penalty and prevents treating this 4K WSLg proof as physical GPU performance evidence.

Selected frozen Dashboard run `47194922967` is pinned to `986727674944c76fe072e6d573872637f29082af`, using the
already accepted native artifact (no extra native build). APT replacement must use `--reinstall` because the
package version remains 5.1.5, and installed product identity must match before visible acceptance. The owned
coordinator `.artifacts/handover/linux_packaging/install_dashboard_986727674.py` waits for the downloaded
archive, refuses a different source, and reuses common staging/dependency/DEB/AppImage tools; it does not install
anything itself or poll GitHub. Root owns the explicitly authorized install and sequential visible launches.

That selected build completed successfully. The coordinator verified the archive source, packaged native probe,
ELF inventory and real Debian dependency closure, then assembled the DEB and AppImage from one compiled payload.
The reviewed finish owner `.artifacts/handover/linux_packaging/finish_visible_dashboard.py` explicitly reinstalled
the same-version DEB through APT and checked the installed product identity before opening it. Normal-profile
visible DEB and AppImage runs both draw on screen index 1 without binding loss and exit 0. AppImage used its
actual pinned runtime's `--appimage-extract-and-run`, not a separately extracted AppRun or FUSE mount; its visible
wallpaper, Bubble, clock and widget cards were also inspected with a Computer Use window capture. This does not
accept FUSE mounting or every widget's network/authentication state (Gmail remains unconnected in this profile).

Final proof: `.artifacts/evidence/build/linux_products/20261203_final/installed_dashboard_986727674/live-proof.json`
and sibling install console, profile logs, dependency/native identity and AppImage assembly receipts. Installed
source is `986727674944c76fe072e6d573872637f29082af`; native source is
`fbf174328f08e0443acf5175c047a18cf40c4fa1`, run `47189246096`, attempt 1. The successful files replace the old
canonical `release/linux/deb-debian13/srpss-dashboard_5.1.5_amd64.deb` and
`release/linux/appimage/SRPSS-5.1.5-linux-dashboard-x86_64.AppImage`; previous bytes are retained only alongside
the private proof receipts. The installed Dashboard is now corrected; no operator reinstall is required.
Screensaver frozen files were not rebuilt by this selected Dashboard run. Other Linux release/baseline work and
physical GPU performance remain separately scoped in `Linux_Plan.md`.
