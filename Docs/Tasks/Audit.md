# Resolve audit and Linux credential findings

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist of what remained after the 13 Nov audit merged and the Linux credential port landed. It holds a
C++ item for the next native build round and the open credential leftovers (fixed temp paths for Steam and OAuth writes,
plain:: bytes from load_encrypted, a wrong popup after a cancelled IMAP save, Sign Out racing an in-flight save, stray
temp siblings). Linux is best effort.

## Index

- [1D. Operator requests (12 Nov, evening)](#1d-operator-requests-12-nov-evening)
  - [1D.10 Audit of 13 Nov: what is left after its merge (14
    Nov)](#1d10-audit-of-13-nov-what-is-left-after-its-merge-14-nov)
  - [1D.9 Linux credential encryption (ported and merged; leftovers; Linux is best
    effort)](#1d9-linux-credential-encryption-ported-and-merged-leftovers-linux-is-best-effort)

## 1D. Operator requests (12 Nov, evening)

### 1D.10 Audit of 13 Nov: what is left after its merge (14 Nov)

- [ ] C++, with the next native build round: excuse `vulkan_context.cpp`'s two Qt messages (its validation callback)
  only when Qt6Gui is the caller; prune `surfaces.cpp`'s window registry (`RegistryEntry`). Then the lead runs
  host_check, which also proves the new `front_face_fixed_cw` control and the Qt-only cycle verdict on the GPU.

### 1D.9 Linux credential encryption (ported and merged; leftovers; Linux is best effort)

**Context**

- The port is merged: Linux credentials are protected by a per-user Secret Service key with purpose-bound authenticated
  data and no plaintext fallback; Windows DPAPI bytes, prefixes and legacy reads are unchanged.
- The IMAP save commits at one point (temp sibling, then `os.replace`); a `plain::` OAuth token file is refused
  before any unpickle on every platform and left untouched.
- Contracts: `core/gmail/imap_credentials.py`, `core/windows/dpapi.py` and
  `Docs/Architecture/Persisted_Input_Compatibility.md`.

- [ ] Windows credential publication: Steam credentials and the direct OAuth token write still use a fixed
  `.tmp` path. Move both to the IMAP save's temp-sibling-and-replace commit point. Independent
  audit (persistence).
- [ ] `load_encrypted` in `core/windows/dpapi.py` still returns `plain::` bytes to its other callers. List the
  callers; refuse where no legacy reader needs them.
- [ ] Settings shows the login-failure popup after a cancelled IMAP save. No popup for a cancel.
- [ ] Sign Out that fails on a busy lock while a save is in flight: the save then publishes. Sign Out must win
  (retry inside the bounded wait, or mark the save revoked before taking the lock).
- [ ] A stray temp sibling left by a crash mid-write is swept at the next save.
