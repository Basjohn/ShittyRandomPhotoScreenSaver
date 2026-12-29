# Resolve audit and Linux credential findings

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist of what remained after the Linux credential port landed: the open credential leftovers (a wrong
popup after a cancelled IMAP save, Sign Out racing an in-flight save, stray temp siblings). Linux is best effort.

## Index

- [1D. Operator requests (12 Nov, evening)](#1d-operator-requests-12-nov-evening)
  - [1D.9 Linux credential encryption (ported and merged; leftovers; Linux is best
    effort)](#1d9-linux-credential-encryption-ported-and-merged-leftovers-linux-is-best-effort)

## 1D. Operator requests (12 Nov, evening)

### 1D.9 Linux credential encryption (ported and merged; leftovers; Linux is best effort)

**Context**

- The port is merged: Linux credentials are protected by a per-user Secret Service key with purpose-bound authenticated
  data and no plaintext fallback; Windows DPAPI bytes, prefixes and legacy reads are unchanged.
- The IMAP save commits at one point (temp sibling, then `os.replace`); a `plain::` OAuth token file is refused
  before any unpickle on every platform and left untouched.
- Contracts: `core/gmail/imap_credentials.py`, `core/windows/dpapi.py` and
  `Docs/Architecture/Persisted_Input_Compatibility.md`.

- [ ] Settings shows the login-failure popup after a cancelled IMAP save. No popup for a cancel.
- [ ] Sign Out that fails on a busy lock while a save is in flight: the save then publishes. Sign Out must win
  (retry inside the bounded wait, or mark the save revoked before taking the lock).
- [ ] A stray temp sibling left by a crash mid-write is swept at the next save.
