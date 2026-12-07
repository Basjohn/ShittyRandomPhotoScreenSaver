# Linux credential audit corrections — 5 December 2026

The six findings against `experimental/linux-secret-service-port` (`844387e5e`) are corrected on
`experimental/linux-credential-audit-fixes`. This branch starts from current main plus the audited port.
Implementation checkpoints are `d30b8371b` and `daacb896a`; adapter tests are `8ef89c3ee`, and focused
compatibility documentation is `dda1edad7`. The original port branch is retained without modification.

## Findings and resulting contracts

| Finding | Result | Owning source and regression |
|---|---|---|
| Existing Linux `plain::` IMAP file stays in cleartext | The explicit IMAP bootstrap boundary atomically encrypts valid legacy JSON when protection works and verifies the read-back. The plaintext file is never deleted because protection is unavailable: while migration cannot succeed it stays untouched, is refused for use (disconnected) and migration is retried at the next load; it is replaced only by a successful, verified encrypted write. | `core/gmail/imap_credentials.py`; `tests/test_imap_credential_audit.py` adoption, kept-while-unavailable, retry and replaced-file cases |
| Random key stored as text, with an orphan after failed readback | New keys use `application/octet-stream`. The exact created object path is available before verification I/O; failed verification attempts deletion of that path. Preexisting malformed keys are not silently replaced. | `core/secret_service_key.py`; real SecretStorage format/wrapper tests in `tests/test_secret_service_adapter.py` |
| Interactive and unbounded keyring operations on GUI/fullscreen paths | No automatic collection/item unlock and no execution of creation/deletion prompts. The pinned Jeepney adapter bounds connect/authentication, Hello, sends and replies. Both IMAP UI entry points verify and persist on the existing I/O lane; only prepared state commits on GUI. GUI Steam status/input validation do not probe D-Bus. | `core/secret_service_key.py`, `core/account_setup/controllers.py`, Gmail backend and both UI callers; adapter, worker/thread and lifecycle regressions |
| Steam test encryptors assume Windows | Fake protected prefixes follow the selected platform; an injected Linux production roundtrip exercises the fixture. | `tests/test_steam_credentials.py`, `tests/test_imap_credential_audit.py` |
| One authenticated-data value permits cross-file substitution | Steam, Gmail IMAP and Gmail OAuth have distinct authenticated purposes. Every production credential caller supplies its purpose; cross-purpose decryption fails. There is no retry with the old global AAD. | `core/windows/dpapi.py`, Steam/Gmail callers; all purpose permutations and old-global-AAD refusal tests |
| Hollow and missing tests | Missing-collection tests prove lookup was reached. A locked item that would successfully unlock is refused without calling unlock. Distinct prompt, corruption, plaintext migration and Windows refusal of a Linux Steam file are covered. | `tests/test_credential_protection.py`, `tests/test_imap_credential_audit.py`, `tests/test_secret_service_adapter.py` |

The independent review also corrected two follow-on issues: saved Linux Steam credentials now retain an
explicit **unchecked** state through the controller/onboarding instead of appearing absent, and terminal IMAP
requests release their secret fields and references. Destruction callbacks use weak references and detach after
completion. A save writes its replacement to a temp sibling and `os.replace`s it only at one commit point, so a
cancel before it leaves the previous file untouched and nothing is ever restored or deleted. A save committed
before a cancel (destroyed tab, retired page, superseding request) is published to the backend regardless of any
widget, so disk and memory agree; only a newer publication or a Sign Out that removed the file refuses it.

Signout cancels pending saves and tries the credential file lock without waiting. It reports completion only
after deletion succeeds; a busy lock or unlink failure retains the prior GUI authentication state and reports
failure. There is no queued deletion that can disappear at shutdown or delete a later save.

## Verification and review

- Lead integrated gate on source `daacb896a`: **149 passed in 17.93 s, zero skips**. It used the canonical Windows
  interpreter, offscreen QApplication arguments and the staged pinned cryptography 46.0.3, SecretStorage 3.4.1
  and Jeepney 0.9.0 sources. No environment flags, daemon, network authentication, builds or visible UI were used.
- Eleven focused files: `test_credential_protection.py`, `test_imap_credential_audit.py`,
  `test_secret_service_adapter.py`, `test_account_setup_controllers.py`, `test_steam_credentials.py`,
  `test_gmail_oauth.py`, `test_gmail_backend_bootstrap.py`, `test_gmail_backend_smoke.py`,
  `test_shared_data_root_writers.py`, `test_onboarding_flow.py`, and `test_gmail_preparation.py`.
- Independent Windows gate: native encryption/decryption ctypes/error/cleanup AST matches the pre-port baseline
  `2b3224889`; old and new DPAPI ciphertext cross-decrypt, legacy `plain::` reads match, and Windows refuses
  `sskey::`. Windows DPAPI bytes, native flags and legacy read admission remain unchanged.
- Implementer observed **12 defect mutations fail**, covering the reported defects and the review follow-ups.
  The mechanical helper additionally observed two real-wrapper Delete failures before fixing its required
  empty D-Bus signature. These are observed controls, not inferred failures.
- Terra 6.1 High independently reviewed source `daacb896a` and found no remaining definite blocker in the bounded
  review. The auditor did not independently rerun the tests; the lead ran the final integrated and Windows gates.

Local retained evidence lives under
`.artifacts/evidence/tests/credentials/20261205_audit_fixes/`: `README.md` records commands/dependencies,
`lead_integrated_gate.txt` records the final gate, and the negative receipts record each mutation result.
Lead drivers are `.artifacts/scratch/credential_lead_review/focused_gate.py` and `windows_compatibility.py`.
They accept an explicit repository path; the integrated driver also accepts staged dependency roots.

## Evidence limits

Native Linux Secret Service, actual cross-process `flock`, desktop and packaged dependency behavior remain
unverified and best effort. (7 Dec: the native keyring and cross-process `flock` are now proven by
`tests/test_linux_secret_service_real.py`; Linux_Plan Phase 2 holds the current status.) The auth helper has finite stage timeouts; its initial NUL write retains the connect
timeout, so this is not a strict whole-operation wall-clock SLA. File serialization guarantees apply to cooperating
SRPSS writers using the shared lock. The extra byte comparison is a best-effort guard against other writers;
it does not make compare/replace/unlink atomic against arbitrary uncooperative filesystem mutation.

An OS denial of both rollback and deletion cannot guarantee removal; it is logged critically without secret
exception contents. No automatic unlock, plaintext fallback, old-AAD retry, preset/default assertion, build,
refresh/vsync/pacer modification or native Linux acceptance is part of this correction.

The explicit compatibility rules remain authoritative in
[Persisted Input Compatibility](../Architecture/Persisted_Input_Compatibility.md), and native Linux acceptance
is tracked in [Linux Plan](../../Linux_Plan.md). The separate preexisting Windows OAuth pickle migration in
Current Plan remains with its existing owner.
