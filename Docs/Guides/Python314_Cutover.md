# Python 3.14 | Windows Toolchain

The repo-root `.venv` is Python 3.14 (standard GIL, x64), installed through Python Install Manager under
`%LOCALAPPDATA%\Python`. **Do not run `scripts/cutover_python314.ps1` on this machine**: it deliberately destroys
`.venv`; it is only for a fresh machine the operator wants cut over.

## Interpreter, dependencies and compiler

- Run tools with the repo `.venv\Scripts\python.exe` (`pythonw.exe` for desktop shortcuts), never a global `python`.
- `requirements.txt` and the helper requirements pin the versions (PySide6/Qt, NumPy, Nuitka, PyAudioWPatch;
  `threadpoolctl` inspects the NumPy 2 BLAS backend).
- Frozen Windows builds need Visual Studio 2022+ Build Tools (*Desktop development with C++*, MSVC, Windows SDK).
  Nuitka's MinGW64 flow is unsupported on 3.14; keep `--msvc=latest` until the operator accepts another compiler.
- `scripts/python314_runtime.ps1` resolves the one interpreter; Build Runner's Normal and Repo Venv modes have separate
  workspaces but use the same repo `.venv` Python. Godzip Foundry's RUN SCRIPT does not rewrite pasted commands.
- Keep `core/native_threads.py`'s **one OpenBLAS thread before NumPy import** (child processes too) and the Qt GUI
  image-pool thread retention (R-99/R-97): native memory and thread-churn guardrails.

**Managed-sandbox warning.** A coding agent's sandbox can print `Failed to find real location of ...python.exe` on venv
startup (`GetFinalPathNameByHandleW` is refused there). The venv is not broken: do not recreate it, change ACLs or add
environment-variable workarounds. Investigate only if it also appears outside the sandbox.

## Builds

Who builds, where and when: [Orchestrator Handbook](Orchestrator_Handbook.md) section 7. Agents never start Build
Runner, Nuitka, installers, trial builds or helper freezes; they diagnose the reports a build brings back. The worker
scripts (`scripts/venv/`, not `script/venv`): `build_nuitka.ps1` (Standard and Diagnostic, one compile),
`build_nuitka_dashboard_onedir.ps1`, `build_reddit_helper.ps1`.

Each Build Runner job leaves an **Evidence ZIP** (`build_evidence/build_evidence_<job>_<run-id>.zip`): `evidence.json`
(size and SHA-256 of the product, not the product), the transcript and the reports of that run; an absent XML is
reported as missing. Nuitka workers also check critical modules (`rendering.quick.context_menu`,
`core.sources.image_bans`, engine modules) in the XML before publishing, and a source fingerprint keeps a onefile
extraction directory from being reused across revisions. That is build provenance, not proof of what appears on screen.

A build is accepted on Windows by frozen launch and exit, dual-display transitions (400 ms desync, 200 ms first-image
stagger), audio and widgets, image cache and prefetch, footprint and clean retirement.
