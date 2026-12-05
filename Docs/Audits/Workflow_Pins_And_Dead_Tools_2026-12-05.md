# Workflow pins and tool caller audit — 2026-12-05

At checkout `2b3224889`, read-only `git ls-remote` against the official upstream GitHub repositories resolved these major refs on 2026-12-05. The Windows native module workflow now uses the returned full object IDs, retaining the original major tag in comments:

| Upstream ref | Resolved object ID |
| --- | --- |
| https://github.com/actions/checkout.git `refs/tags/v4` | `11d5960a326750d5838078e36cf38b85af677262` |
| https://github.com/actions/setup-python.git `refs/tags/v5` | `a26af69be951a213d495a4c3e4e4022e16d87065` |
| https://github.com/actions/cache.git `refs/tags/v4` | `0057852bfaa89a56745cba8c7296529d2fc39830` |
| https://github.com/actions/upload-artifact.git `refs/tags/v4` | `ea165f8d65b6e75b540449e92b4886f43607fa02` |

Upload is used twice. These are resolutions at audit time, not guarantees that moving major tags remain at those commits. No workflow execution was performed.

The P1 record `native/spike_p1/README.md` lines 42–49 identifies Vulkan loader 1.4.341 on the reference machine on 7 Nov 2026 and the matching selected 1.4.341 headers; it does not establish the headers used to build Qt 6.12 or the loader on the current machine. The SDK table documentation now explains this historical selection, without changing pins or behavior. No official Qt build record was verified.

## Caller evidence

Searched repository text including hidden workflow files, build scripts, docs and tests for both filenames and basename variants (`verify.compile` and `linux.smoke.dist`); inspected the scripts and the workflow call. Search cannot prove absence of external scripts, shell history, generated names or manual invocations.

- Root `verify_compile.py`: no repository invocation or import found. It compiles three hard-coded UI paths. `Docs/Reference/Tooling.md` lists it as a candidate; `Docs/Audits/Architecture_Audit_2026-11-06.md` and `Docs/Reference/Architecture_Checklist.md` are historical/audit discussion, not calls. Verdict: repository-caller-dead candidate; external manual use unknown.
- `.github/tools/linux_smoke_dist.py`: wrapper delegates to `tools.linux_smoke_dist.main`. No repository invocation of the wrapper found. `.github/workflows/linux-build.yml` invokes `tools/linux_smoke_dist.py` directly, as do Linux guide examples and the build script comment; tests import that canonical module. Verdict: wrapper is repository-caller-dead; the canonical tool is live. External manual use unknown.

No files were deleted. These findings are scoped to the checked-out repository and do not establish whether an operator uses either path outside it.
