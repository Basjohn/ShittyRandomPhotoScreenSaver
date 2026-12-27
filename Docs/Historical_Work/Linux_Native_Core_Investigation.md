# HISTORICAL WORK: the native Linux port (closed 4 Dec 2026)

## Summary

The native core was ported to Linux, and the products of that day built, installed and ran through the packaged native
route in Debian WSL2 on software Vulkan (llvmpipe). Current work and open items are in
[Linux_Plan.md](../../Linux_Plan.md), rules in [Linux Compatibility](../Guardrails/Linux_Compatibility.md), commands in
the [Linux Guide](../Guides/Linux_Guide.md). This page keeps what was proved, what never was, and what was learnt.

## Index

- [What is proved, and what is not](#what-is-proved-and-what-is-not)
- [Operator approvals, as they stood](#operator-approvals-as-they-stood)
- [Traps learnt, with their reason](#traps-learnt-with-their-reason)
- [Where the records are](#where-the-records-are)

## What is proved, and what is not

Proved in Debian WSL2: GitHub Linux module build with its glibc floor (Ubuntu 22.04, glibc 2.35), canonical import and
bound Qt origins, the packet reader, hidden Vulkan drawing and device loss with retry (exact pixels, no validation
finding), DEB install and coexistence, AppImage extraction and hidden `/s` and `/c`, and one visible DEB and AppImage
run of the Dashboard under WSLg.

**Not evidence of** physical-Linux GPU performance (WSLg's Vulkan is llvmpipe on the CPU, so its frame rate says
nothing), compositor behaviour on a real desktop, PipeWire or audio hardware, a FUSE mount of the AppImage (Debian WSL
has no `fusermount`), Flathub, every widget's network and sign-in state, or other distributions. The images were
unsigned and nothing was published. Nobody here has a physical Linux desktop.

## Operator approvals, as they stood

He approved installing `xvfb` and `libnss3` in Debian WSL (2 Dec), and the Linux frozen builds with their packaged
probes and invisible smoke (3 Dec). He asked for the visible script, DEB and AppImage runs of the Dashboard and
confirmed the visible launch. His standing words are in `Linux_Plan.md`.

## Traps learnt, with their reason

- **One Vulkan queue means no job service** (llvmpipe): uploads run in-frame. A loss proof must check the queue facts
  and the matching path, and reads the new generation's report, not a cumulative one.
- **The Linux PySide6 wheel puts `qsb` at `PySide6/qsb`** and `rcc` in `Qt/libexec`: resolve from the wheel's layout.
- **Vulkan admission on Linux:** explicit function and surface checks with `VK_SUCCESS` and `VK_TRUE`, not Qt's
  unchecked paths; a window's surface admission is revoked and re-admitted by an application event filter, which runs
  before Qt's swapchain teardown; a terminal failure is queued, never emitted inside the platform event (a direct slot
  could destroy the window under it); no GUI or QPA query from the render thread's loss path. No receipt here shows a
  real window's surface recreation.
- **A packaged Linux module is loaded by explicit file path** (`ExtensionFileLoader`); a frozen importer's default spec
  did not find it (run 47107542618).
- **Wayland and a second monitor:** `window->create()` at default geometry moves the window to the first output. Linux
  places the window before hosting, asks for fullscreen at the output's exact size and uses no overscan (a 3840x2161
  buffer is a protocol error).
- **The AppImage runtime extracts directories as 0700**: the verifier normalises directory modes only, never files,
  hashes or links. Keep the runtime's accepted bytes by hash (its URL is mutable).

## Where the records are

Run numbers, hashes, receipts and every slice's source audit:
`git show 65476be36:Docs/Future_Work/Linux_Native_Core_Investigation.md`; evidence under
`.artifacts/evidence/build/linux_products/` and `.artifacts/evidence/native_core/linux_compatibility/`.
