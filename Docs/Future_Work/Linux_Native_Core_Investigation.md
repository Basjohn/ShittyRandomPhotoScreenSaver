# Linux native-core compatibility investigation

`Linux_Plan.md` section 2 owns the live checklist; `Current_Plan.md` owns priority. This document holds source
findings and evidence limits. Windows continuity and platform isolation follow the Linux compatibility guardrail.

## Starting evidence (2 Dec 2026, source 1e669d5e0)

The lead reached Debian 13.8 WSL2, x86-64, glibc 2.41, with about 954 GiB free. `/dev/dxg` and WSLg exist, but
both queried graphics APIs expose Mesa llvmpipe 25.0.7: Vulkan 1.4.305 device API and advertised OpenGL 4.5.
This is a software correctness environment, not native desktop/GPU performance evidence or the glibc 2.35
release baseline. No driver/API fallback is admitted. D-Bus and Pulse sidecars are present. Python/uv/git/compiler
and Xvfb were absent. The operator explicitly approved `xvfb` and `libnss3`; APT installed 20 new packages with
no upgrades/removals. Userland Python and caches are being staged separately; no other privileged action is approved.

The exact committed source export excludes Windows venv/SDK/release, credentials, real Settings, authored presets
and working audio corpus. Stage/archive/uv checksum and Windows module identity are held in
`.artifacts/evidence/native_core/linux_compatibility/20261202_environment/stage_receipt.json`;
`inventory.txt` holds the actual capability output. The stage is under the Debian-native task directory, not `/mnt/f`.
The Windows module remains SHA-256 `1b844e2544ad2a93643796c857ca3a266f03ebd8e174f83583aa3ad7f49d3eed`,
Qt 6.12.1 / Python 3.14 standard GIL. WSL provisioning does not alter Windows build/run owners.

## Source coupling audit

Sol 6.1 High's bounded audit is retained in `.artifacts/handover/waveform_batch/LINUX_NATIVE_AUDIT.md`.

| Existing owner | Finding / next boundary |
| --- | --- |
| `native/core/src/geometry_arena.cpp` | POSIX shm_open/fstat/mmap/fd-close/munmap already exists; preserve it and audit its x86 ordering admission. |
| `native/core/src/packet_reader.cpp` | MSVC intrinsics, x64 guard and Win32 mappings block Linux. Needs its own RW POSIX view because accepted frames write consumed_sequence. Keep all common admission, seqlock, identity, pin/retire and last-pin-unmap logic. Never unlink a producer-owned name. |
| `native/core/src/module.cpp` | Library origin discovery and compiler/runtime metadata use Windows APIs; Linux metadata must be explicit without changing Windows keys/values or native/stable ABI. |
| `native/core/src/process_counters.cpp` | Windows-only counters need meaningful Linux equivalents and explicit unsupported fields; audit consumers before null/missing data can pass as fabricated zero. |
| `native/core/src/vulkan_context.cpp` | Loader name/surface extensions/presentation query, debug thread/stack attribution and device-loss pointer swaps are Windows-specific. Device creation has no QWindow argument: graphics-only queue selection is not sufficient presentation proof on Linux. Review Qt's existing host/device seam. |
| `rendering/native/loader.py`, `runtime_check.py` | Linux is explicitly refused, and runtime checking currently returns no problems off Windows. Do not merely remove the refusal: extension suffixes, ELF/dependency/Qt origins and exact ABI/Qt checks must precede enablement. |
| SDK / workflow / staging | CMake's shared Qt/QRhi/shader/stable-ABI structure is reusable. SDK fetch, build.cmd, native workflow and .pyd/MSVC manifests require distinct Linux target/artifact/cache paths and exact private headers. Prove linked Ubuntu22.04/glibc2.35 compatibility separately from Debian. |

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
