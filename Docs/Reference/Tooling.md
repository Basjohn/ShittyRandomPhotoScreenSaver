# Tooling

This page owns **one row per tool**: where it is, what it is for, who may run it, where it writes and which test and
document describe it. It is the inventory: if a tool exists it has a row here. Flags and behaviour belong to the tool's
`--help` and first lines, which win over a row that differs. Which command proves which claim:
[Harness_Index.md](Harness_Index.md).

**Keeping it current.** Whoever adds, renames, removes or changes a tool edits its row in the same commit (a new file
under `tools/`, `scripts/` or `native/core/python/` without a row is an incomplete change;
`tests/test_tooling_inventory.py` reads the first cell of every row). A tool nobody calls goes to the
[Candidates to retire](#candidates-to-retire) table first; retiring it is the lead's decision.

## Conventions in this page

- `PY` is `.venv\Scripts\python.exe` run from the repository root (a worktree agent uses the main checkout's venv,
  see `Docs/Guardrails/Agent_Worktree_Rules.md`). `-m tools.x.y` modules run from the repository root.
- **Who** column: **ANY** = any agent, because the tool is offscreen/headless/read-only (no visible window, no load,
  no build, no network); **LEAD** = the lead only; **OP** = the operator only (real windows, real hardware, network,
  or a destructive step); **GH** = runs on GitHub's runners through the workflows, never on this machine; **LIB** =
  an importable helper, not a command.
- **Out** column: "layout" = the tool writes through `tools/artifact_paths.py` into
  `.artifacts/evidence/<area>/<topic>/<YYYYMMDD>_<label>/` (or `.artifacts/webp/...`), its `--output`/`--out`
  argument defaults there and an explicit one must lie inside it, and `tools/evidence_media.py` publishes the files
  unchanged on success (a failed run's owner scratch is kept and printed). "scratch" = `.artifacts/scratch/<owner>/`.
  A tool that writes elsewhere says where.
- Flags are copied from the tool's argparse. `[x]` optional, `x|y` choices, `x...` repeatable, `=D` default.
- Rules that bind every row: builds only through GitHub (`tools/build_runner.py --mode github`); load runs (`game60`,
  `tools/gpu_load_generator.py`, `--load`) only by the lead after the operator's yes, at most 10 minutes, never a
  baseline; `tools/d1_run.py` visible runs only by the lead, on Display 1; Display 0 is rare (operator, 12 Nov: only for
  a specific check nothing else can make, through `--allow-primary`, never in a test, recipe or automated run), agents
  use `--hidden`; no live Reddit anywhere (stub DNS/transport); no environment-variable flags; evidence only through
  `tools/artifact_paths.py`; no visible windows in probes and tests; presets are authored content (no tool lists, counts
  or pins preset names or contents).

## 1. Workflow and evidence plumbing

| Path | What it does and how to run it | Who | Out | Tests / docs |
|---|---|---|---|---|
| `tools/artifact_paths.py` | The one owner of every path a tool writes. API: `evidence_dir`, `evidence_arg`, `webp_arg`, `checked_output`, `repository_root`, `default_evidence`. | ANY; `--apply` LEAD | the layout itself | `test_artifact_paths_contract.py` (lists every unrouted writer with its reason); Harness_Index §0 |
| `tools/evidence_media.py` | Publishes owner scratch to the evidence folder unchanged on success; `animated_webp` (24 fps, < 10 MB); `redirect_output`, `finish`. | LIB | layout | `test_evidence_media.py` |
| `tools/agent_handover.py` | State of every agent worktree (branch, commits ahead, uncommitted files, journal, running processes). Never pushes, merges or stops anything. | LEAD | commits / `.artifacts` of main | Orchestrator_Handbook §5-6; Agent_Worktree_Rules |
| `tools/worktree_prepare.py` | Makes a linked worktree runnable: `logs/visualizer_recordings` as a real folder of hard links to the main checkout's recordings, `release/native_module` copied from the main checkout's GitHub build only while the worktree's committed `native/core` tree is the one that build was made from and the generated Qt resource packs. | LEAD (hook), ANY | the worktree's `logs/`, `ui/resources/*.rcc` | `test_worktree_prepare.py`; Agent_Worktree_Rules |
| `tools/run_turn.py` | Every agent's heavy run starts through it: at most four at once on the machine, first come first served, each only while memory and processor have room, below normal priority and last on the graphics card, its `%TEMP%` on D:. | ANY | `D:/Temp/Scratch/SRPSS/run_turns`, `.../run_temp` | `test_run_turn.py` |
| `tools/agent_cost.py` | What each helper of a session has used, and how much of it went into waking up only to look whether a run is done, from the session's own logs. | LEAD | none | `test_agent_cost.py`; `Docs/Guardrails/Agent_Worktree_Rules.md` |
| `tools/naming_reference.py` | Generates `Docs/Reference/Naming.md` (every product name and its persisted id). | ANY | `Docs/Reference/Naming.md` | `test_naming_reference.py` |
| `tests/run_chunked.py` | The maintained test runner. | ANY (focused files), LEAD (the whole suite, `--chunks 32 --jobs 3 --log`) | `logs/` with `--log` | Docs/TestSuite.md; Harness_Index §1 |
| `tools/impacted_tests.py` | Which test files a change can affect (import graph). Feeds `run_chunked --changed`. | ANY | stdout | `test_visualizer_expansion_capability.py`; TestSuite |
| `tools/music_recorder.py` | GUI (Qt) for a friendly 60-second system-loopback clip (`PY tools/music_recorder.py`; also GODZIP Foundry, FOUNDRIES, TOOLS). Shares `RecorderSession` with `visualizer_replay/record.py`. | OP (needs audio, opens a window) | `logs/visualizer_recordings/` (the operator's music, local) | `test_music_recorder.py`; Harness_Index §1 |
| `tools/smp_player.py` | A small window that plays files through the music player's audio core, for finding files it does wrong. | OP; `--memory`: ANY, on the hidden desktop | nothing | `test_smp_player.py`, `test_smp_no_sound_here.py`; 06_Audio_Core_Design §11 |
| `tools/smp_sound_picture.py` | Draws what a setting of the player's audio core does to songs: both waveforms under each other, how loud each is over time, and the range from quiet to loud. Another setting is one line in `WISHES`. | ANY | `.artifacts/evidence/media/sound_<setting>/<date>_<label>/` | `test_smp_sound_picture.py` |
| `tools/admin_drops.py` | Files dropped from Explorer on a tool's window that runs as administrator (Windows blocks the usual way): `let_files_in(window)` after `show()`. Library; an ordinary run is left as it is. | ANY | none | `test_admin_drops.py` |

## 2. Build (builds run only through GitHub workflows)

| Path | What it does and how to run it | Who | Out | Tests / docs |
|---|---|---|---|---|
| `tools/build_runner.py` | The Build Foundry (tkinter GUI, stdlib only) for Normal, Repo Venv and GitHub Remote builds. A local Normal/Venv build is operator-only; agents never build. | LEAD (`--mode github`), OP (local modes) | `release/`, `release/gitpack/`, `logs/` build logs | `test_build_runner.py` and 17 more; Docs/Guides/GitHub_Remote_Build.md |
| `tools/github_remote_build.py` | The GitHub Remote contract: `run --target screensaver\|dashboard\|native_module\|native_module_linux\|audio_module\|audio_module_linux [--branch B]`; `recover` takes a finished run again. For [a module of an earlier build](../Guides/GitHub_Remote_Build.md#an-earlier-build-for-a-product) `find-build` chooses the newest green one with the same inputs and `fetch-build` gets it. | LEAD | `release/<payload>/`, `release/gitpack/` | `test_github_remote_build.py`, `test_earlier_build.py`, `test_native_module_build.py`, `test_github_native_module_ownership.py`, `test_gitpack_collection.py`, `test_build_installer_input_guard.py`; GitHub_Remote_Build.md |
| `tools/carried_build.py` | Which build of a module a finished product carries when another run has compiled it: reads the module's manifest and the identity `admit_build` wrote beside it, and refuses two that name different builds. | LIB | none | `test_earlier_build.py` |
| `tools/build_evidence.py` | Portable operator-build evidence bundle; never invokes a compiler. | LIB (operator) | bundle folder | `test_build_evidence.py` |
| `tools/audio_module_build.py` | What a build of the player's audio core has to be: ABI, dependencies, the runner's own check, licences; and the test player's module beside it. | LEAD (GH) | `release/audio_module/`, `release/audio_listener/`, both also under `release/linux/` | `test_audio_module_build.py`; GitHub_Remote_Build.md, The player's audio core |
| `native/audio/check.py` | Loads a built audio core behind the gate and checks it: `--smp --module-dir D --json F`. Opens no device, makes no sound. | Any | the JSON | `test_smp_gate.py` |
| `native/audio/build.py`, `libraries.py`, `controls.py`, `judge.py` (`judge_files.py`, `judge_loudness.py`), `apple_files.py` | Steps of the audio core's GitHub build, never run here. | LEAD (GH) | the runner's `build/`, reports in `build_evidence/` | `test_audio_module_build.py`; GitHub_Remote_Build.md, The player's audio core |
| `native/audio/judge_outside.py` | The second judge of audio files whose sound changes on the way or whose head lies (FLAC format changes, MPEG against the reference decoder's samples). Part of the audio core's build. | LEAD (GH) | stdout | |
| `native/audio/search.py` | The search in damaged files of the audio core, on GitHub. | LEAD (GH, `audio-search.yml`) | the kept files and `failing/<cause>/` | `test_audio_module_build.py`; [how to start it](../Guides/GitHub_Remote_Build.md#the-search-in-damaged-files) |
| `tools/frozen_build_audit.py` | Frozen module audit and deterministic source provenance. | LEAD / GH | receipt/report paths given | `test_frozen_build_audit.py` |
| `tools/windows_product_native_probe.py` | Windows packaged-product native-core gate for Dashboard/Screensaver. | LEAD / GH | native-product JSON report in build logs | `test_windows_product_native_probe.py`; GitHub_Remote_Build “Windows frozen-product native-core gate” |
| `tools/regen_qrc.py` | Regenerates the binary Qt resource packs (`ui/resources/assets.rcc`, `onboarding_assets.rcc`) with one PySide toolchain. | ANY (`--check`); the `.rcc` are git-ignored and copied into a worktree | `ui/resources/*.rcc`; the committed `.qsb` | `test_qrc_regeneration.py`, `test_quick_shader_packs.py`, `test_shader_packs.py`, `test_shader_lists.py` |
| `tools/build_layout.ps1` | The frozen build's layout and QML import allowlist (owned here; dot-sourced by the build workers). | LIB | none | `test_build_layout.py`, `test_build_layout_qt_version_fence.py` |
| `tools/qml_import_contract.py` | The allowlist above, readable from Python so a test fails on an unreviewed QML import before a release build does. | LIB | none | `test_build_layout.py` |
| `tools/check_qml_source_contract.py` | Headless build preflight for duplicate direct QML property assignments. | ANY | stdout | called by the build workers |
| `tools/nuitka_worker_qt_plugin.py` | Nuitka user plugin: importing PySide6 loads no Qt GUI module in a compiled worker process. | LIB (build) | none | `test_nuitka_worker_qt_plugin.py`, `test_frozen_build_audit.py` |
| `tools/ffx_shader_permutations.py` | Linux FSR: generates the 40 SPIR-V permutation headers `ffx_fsr3upscaler_shaderblobs.cpp` includes from AMD's HLSL with the pinned DXC v1.10.2611 (`Docs/Guides/Upscalers_DLSS_FSR.md`, "Linux: FSR built from AMD's source"). |
| `scripts/linux/ffx_loader_smoke.sh` | Builds `libamd_fidelityfx_loader_vk.so` without CMake (the Debian WSL2 lane has none) and runs its smoke on the machine's Vulkan device: `ffxQuery`, an FSR upscale context made and destroyed. |
| `tools/native_sdk_fetch.py` | Fetches the pinned Qt SDK (qtbase + qtdeclarative), Vulkan-Headers and AMD's FidelityFX SDK v2.4.0 source (66 files on Linux; `ffx_api_loader.h` on both) for the native modules, sha256-checked. | GH / download-only | SDK prefix outside the repository, separate per platform | `test_native_sdk_fetch.py`; GitHub_Remote_Build.md ("The native modules"); Linux_Guide.md §6 |
| `tools/linux_native_inventory.py` | Inspect explicitly named Linux ELF64 amd64 files without loading them: `FILES... [--max-glibc VERSION] [--json PATH] [--loaded-pyside]`. | Any / file inspection | JSON receipt | `test_native_core_elf_check.py`, `test_native_core_dependency_check.py`, `test_linux_native_dependency_origins.py`; Linux_Guide.md §6 |
| `tools/linux_media_service_proof.py` | Private synthetic MPRIS player or silent Pulse null-sink service check: `--mode mpris\|pulse --output DIR [--pulse-root DIR]`; no real Spotify, audio output or desktop-session proof. | Linux / isolated | JSON and service logs | `test_media_service_proof_cli.py`; Linux_Guide.md §8 |
| `tools/linux_product_proof.py` | Validates the packaged native probe against its carried native manifest and product identity; shared by the Linux build and installed-product smoke. | LIB | probe receipt | `test_build_linux_product_proof.py` |
| `tools/recording_corpus.py` | Manages the private proof recording corpus and manifest, including status, admission, verification and restoration from the protected master; recordings remain local. Run `--help` for commands. | CLI / LIB | local corpus and manifest | Visualizer_Proofs.md §10 |
| `tools/visualizer_replay/native_stream_adapters.py` | Adapts production mode programs and schemas to the delivered-record player and its native harness. | LIB | none | `native_stream_player.py` |
| `tools/visualizer_replay/native_stream_resources.py` | Validates, records and replays actual route mesh and texture resources for diagnostic deliveries. | LIB | local delivery resources | `native_record_identity.py`, `native_stream_player.py` |
| `tools/visualizer_replay/reactivity_settings.py` | Resolves frozen reactivity settings, presentation details and declared setting edges for proof material. | LIB | none | `native_record_identity.py`, `reactivity_store.py` |
| `native/core/python/delivered_records.py` | Captures and saves or loads product-route native record deliveries for native mode checks. | LIB | local delivery records | `spectrum_check.py`, `devcurve_check.py` |
| `tools/linux_payload_inventory.py` | Recursively inventory a selected frozen Linux payload with `--payload DIR --output JSON [--readelf EXECUTABLE]`, using readelf and the shared ELF parser. | Linux / read-only | JSON receipt | `test_payload_linux_inventory.py`; Linux_Guide.md §6 |
| `tools/third_party_notices.py` | Write a frozen product's `third_party_notices/` folder: `--report NUITKA_REPORT.xml --product-root DIR [--extra NAME=PATH]`. | Build (Windows + Linux) | `<product>/third_party_notices/` | `test_third_party_notices.py`; Third_Party_Notices.md |
| `tools/linux_package_stage.py` | Stage an already compiled payload: `--payload DIR --layout deb\|appdir --output DIR [--readelf EXECUTABLE]`. | Linux / staging; Windows fixture tests | Stage directory and `stage_manifest.json` | `test_build_linux_package_stage.py`; Linux_Guide.md package staging |
| `tools/linux_deb_package.py` | Assemble an explicit DEB: `--stage DIR --dependencies RECEIPT --output NEW.deb --maintainer 'Name <address>'`. | Debian packaging host; Windows fixture controls | New DEB; no-replace publication | `test_build_linux_deb_package.py`; Linux_Guide.md package staging |
| `tools/linux_appimage_package.py` | Assemble from a verified AppDir: `--stage DIR --output NEW.AppImage --appimagetool FILE --runtime FILE --receipt NEW.json`. | Linux packaging; Windows fixture controls | New image and external provenance receipt | `test_build_linux_appimage_package.py`; Linux_Guide.md AppImage section |
| `tools/linux_appimage_extract.py` | Explicit extraction check: `--image FILE --stage DIR --receipt BUILDER_JSON --output NEWDIR`. | Linux / explicit extraction | New extracted runtime; external receipt/log; no FUSE acceptance | `test_build_linux_appimage_extract.py`; Linux_Guide.md AppImage section |
| `tools/linux_deb_dependencies.py` | Audit a validated DEB-layout stage: `--stage DIR --output JSON [--dpkg-shlibdeps EXECUTABLE]`. | Target Debian / read-only analysis; Windows fake-owner tests | External dependency receipt with tool diagnostics and provenance | `test_build_linux_deb_dependencies.py`; Linux_Guide.md package staging |
| `native/core/build_linux.py` | Linux amd64 native CMake entry: `--build-dir DIR --venv DIR --sdk-root DIR`. | GH only | Build directory/module/QSB | `test_build_linux_native_entry.py`; Linux_Plan.md §2B |
| `tools/python314_probe.py` | Fail-fast Windows runtime/ABI probe for the Python 3.14 cutover. | ANY | stdout | `test_python314_migration_contract.py`; Docs/Guides/Python314_Cutover.md |
| `scripts/venv/build_nuitka.ps1` | Canonical Screensaver Nuitka worker: `[-EntryPoint main.py] [-AppName SRPSS_Screensaver] [-Console] [-KeepExe] [-ReinstallVenvDeps] [-PrepareEnvironmentOnly] [-BuildTarget screensaver] [-DistributionName screensaver] [-LogStem build_nuitka] [-BuildWorkspace normal\|venv] [-OnefileCacheName onefile] [-ProductNameOverride S] [-DescriptionOverride S] [-DiagnosticArtifactName SRPSS_Screensaver_Diagnostic]`. | GH | `release/`, `logs/*_report_*.xml`, `*_footprint_*.json` | `test_build_layout.py`, `test_build_closeout_contract.py` |
| `scripts/venv/build_nuitka_dashboard_onedir.ps1` | Canonical Dashboard one-dir worker: `[-EntryPoint main_dashboard.py] [-AppName SRPSS_Dashboard] [-Console] [-ReinstallVenvDeps] [-BuildWorkspace normal\|venv]`. | GH | as above | as above |
| `scripts/venv/build_reddit_helper.ps1` | Reddit helper worker: `[-EntryPoint helpers/reddit_helper_worker.py] [-AppName SRPSS_RedditHelper] [-Console] [-ReinstallVenvDeps]`; output `release/reddit_helper/SRPSS_RedditHelper.exe`. | GH | `release/reddit_helper/` | `test_build_runner.py`, `test_reddit_helper_task_harness.py` |
| `scripts/build_nuitka.ps1`, `scripts/build_nuitka_dashboard_onedir.ps1`, `scripts/build_reddit_helper.ps1` | Compatibility entry points that forward to the `scripts/venv/` workers with `-BuildWorkspace normal` (same parameters). Do not reintroduce global-Python builds. | OP | as the workers | `test_build_closeout_contract.py` |
| `scripts/build_qtquick_smoke.ps1` | Builds (and with `-Run` runs) the bounded Phase A render-node smoke: `[-Run] [-Windows 1\|2] [-PhaseDelayMs 400]`; output `build/a4_qtquick_smoke/` (ignored). | OP | `build/a4_qtquick_smoke/` | `test_qtquick_build_packaging.py` |
| `scripts/SRPSS_Screensaver_Installer.iss`, `scripts/SRPSS_Dashboard_Installer.iss` | The canonical Inno Setup installers, compiled by the runner's Inno step from the downloaded payloads; the operator may compile them locally, the lead only through the GitHub-fed runner step. | LEAD | `release/` installers | `test_installer_contract.py`, `test_build_closeout_contract.py` |
| `scripts/reddit_helper_task_template.xml` | The Task Scheduler XML template the Reddit helper task is rendered from. | LIB | none | `test_reddit_helper_task_harness.py` |

## 3. Real-saver runs (the product itself, bounded)

All of these start `main.py` / `main_dashboard.py` from source. An agent runs them only invisibly (`--hidden`, or
`visualizer_live_check` with its default empty-region windows) and never with a load.

| Path | What it does and how to run it | Who | Out | Tests / docs |
|---|---|---|---|---|
| `tools/d1_run.py` | The saver on ONE named display, bounded, with grabbed frames, logs and the frame trace. | LEAD (visible), ANY (`--hidden`, `--private-desktop`) | layout `display/d1_run` | `test_d1_run.py`, `test_only_display_cli.py`; Harness_Index "Display 1 run harness" |
| `tools/cpu_attribution.py` | Where a running saver's CPU goes: installed by `d1_run.py --cpu-attribution START:END`, one sampler thread in the saver process reads every thread's CPU time at START and END, names each, and samples every Python thread's stack 100 times a second between them. | LEAD, ANY (`--hidden`) | the `d1_run` run's folder | `tests/test_cpu_attribution.py`; Current_Plan 8.V, 8.C |
| `tools/freeze_saver_profile.py` | Writes the one frozen settings profile every saver run uses from the canonical defaults through the real `SettingsManager`, with the run sources fixed. | LEAD | the committed fixture | `test_saver_frozen_profile.py`; `visualizer_live_check.py`, `d1_run.py` |
| `tools/code_lookup.py` | Everything about a code name in one call: `python tools/code_lookup.py NAME [NAME...]` prints each definition with its source, what it calls, its uses with the function they sit in, its tests and docs. | LEAD, ANY | stdout | `tests/test_code_lookup.py` |
| `tools/doc_wrap.py` | Keeps Markdown inside 120 columns: `python tools/doc_wrap.py FILE...` lists prose lines over the limit, `--fix` refills only the blocks holding one, breaking only at spaces outside backtick spans. | LEAD, ANY | the files in place (`--fix`) | `tests/test_doc_wrap.py` |
| `tools/plan_index.py` | Every plan starts with a rough summary and an index (operator, 16 Dec): `python tools/plan_index.py` names each plan that lacks one or whose index no longer matches its headings; `--fix FILE...` writes the index from the headings. The summary is written by hand. Test: `tests/test_plan_index.py` |
| `tools/studio_harness.py` | Settings and a Studio through the product's real path in one `d1_run.py` run. | LEAD (visible, Display 1), ANY (`--hidden`) | layout `studio/harness` | Harness_Index "Studio harness"; Visualizer_Studio.md section 4 |
| `tools/display_loss_run.py` | A crash hunt around a real display loss (R-293's method): pytest with a time on every line. | LEAD with `--lose-at`, else ANY | none | `test_display_loss_run.py` |
| `tools/display_control.py` | Display scale and console display power on the display named "LG TV". | LEAD | none | none |
| `tools/visualizer_live_check.py` | Live-shape check of a Visualizer mode: the real Dashboard saver, windows with an empty region, recorded music as loopback, optional game-like load. | ANY with `--load none`; LEAD for `game60` | layout `visualizers/<mode>/live_check` | `test_visualizer_live_check.py`, `test_live_check_resources.py`, `test_live_check_settings_roundtrip.py`; Visualizer_Change_Checklist 1C |
| `tools/live_check_mode_switch.py`, `live_check_settings_roundtrip.py` | The mode-switch and Settings-round-trip drivers `visualizer_live_check` runs inside the saver. | LIB | json beside the run | `test_live_check_settings_roundtrip.py` |
| `tools/live_check_resources.py` | External resource readings (handles, threads, RSS, mappings, growth verdict) for `--resource-readings`; read from outside the saver. | LIB | `resource_*.json` | `test_live_check_resources.py` |
| `tools/live_check_transition_session.py` | The transition session behind `visualizer_live_check.py --transition-session` and `preflip_pack.py`: one saver process cycles a named list of transitions, one per image change. | LIB | json beside the run | `test_preflip_session.py` |
| `tools/gpu_present_trace.py` | How a running process reaches the screen: a short DxgKrnl ETW trace with Windows' own `logman`/`tracerpt` read for one process tree. | CLI | `present_trace.json` in `--out` | none |
| `tools/live_check_gpu_units.py` | The native core's GPU timer inside the real saver for `visualizer_live_check.py --gpu-units AT`. | LIB | `gpu_samples.jsonl`, `gpu_units_summary.json` beside the run | `test_visualizer_live_check.py` |
| `tools/live_check_stills.py` | Full-resolution stills of the shown display for `visualizer_live_check.py --stills`. | LIB | `stills/still_<at>s_<k>.png`, `stills.json` | `test_live_check_stills.py` |
| `tools/live_check_view_orbit.py` | A production camera orbit gesture and a camera reset inside the invisible live check (`visualizer_live_check.py --orbit-reset`), recording each gesture's view write and its GUI calls. No CLI. | LIB | `view_orbit.json` | `test_live_check_view_orbit.py` |
| `tools/hidden_window_region.py` | Shared Windows hidden-run admission: pointer-safe empty-region creation and assignment are checked before Settings/Studio show or saver show queueing. | LIB | none | `test_hidden_window_region.py` |
| `tools/private_desktop.py` | A private Windows desktop: `with PrivateDesktop() as desktop: desktop.start(command, cwd=, stdout=)` runs a process where the product sees a secure desktop and no display shows it. | LIB (through `d1_run.py --private-desktop`, `tests/conftest.py`, `tests/run_chunked.py`) | none | `test_private_desktop.py`, `test_no_visible_test_windows.py`; Harness_Index "Display 1 run harness"; TestSuite §3.0 |
| `tools/window_watch.py` | Which windows a run shows, and on which desktop: test, class, largest size, opacity, how long; never a pixel. Exit 3 when something was shown on the user's, else the command's own. | ANY | stdout | `test_no_visible_test_windows.py`; TestSuite §3.0 |
| `tools/built_product_run.py` | A BUILT product run out of sight and judged from outside: private desktop, a home of its own on D:, a job object that leaves nothing running. | LEAD, ANY (one run at a time) | `evidence/build/built_product_run/<date>_<product>_<scene>_<time>/`: pictures, reports, every run's logs | `test_built_product_run.py`; Harness_Index "Built product run" |
| `tools/live_check_display_guard.py` | The live-check tools' one display rule: nothing a tool runs shows on the primary screen (Display 0). | LIB | none | `test_live_check_display_guard.py`, `test_visualizer_live_check.py` |
| `tools/live_check_settings_session.py` | Settings open/close cycles on the real Settings path behind `visualizer_live_check.py --settings-session`. | LIB (runs inside the live check) | json beside the run | `test_live_check_settings_session.py`; Visualizer_Change_Checklist |
| `tools/live_check_settings_edits.py` | Edits during a Settings session: planners that derive one new value from the stored one and write it through the manager's normal `set`, `revert` through `revert_session`, and `analyse_edit_session`'s per-cycle `pass`/`fail`/`not_proven` gates. | LIB | json beside the run | `test_live_check_settings_edits.py` |
| `tools/live_check_resume.py` | The L2 resume check: the Visualizer before and after Settings sessions that keep the display, from the run's own frame trace and usage samples, the stretches aligned to the recording's loop on the worker path. | LIB | json beside the run | `test_live_check_resume.py` |
| `tools/run_matrix.py` | Sequential matrix of bounded RUN sessions. | LEAD | the dedicated output dir (must be new) | `test_run_matrix_harness.py`; Harness_Index §1B |
| `tools/eb_live_phases.py` | The real Dashboard saver with tool-only timers on Extruded Bubble's render stages and logical publish; medians/p90/p99 and drift-solver restarts at exit. Real windows and real load: operator-visible. | LEAD | `--out` | `test_visualizer_live_check.py`; Harness_Index |

## 4. Performance, load and attribution

Judge GPU cost relative to the Crossfade control, record system usage beside every figure, and compare against
`tools/baselines/overhead/` (see [Benchmarks.md](Benchmarks.md)). Offscreen timings never close operator
heavy-load acceptance.

| Path | What it does and how to run it | Who | Out | Tests / docs |
|---|---|---|---|---|
| `tools/heap_block_census.py` | Which native code keeps the default-heap blocks a Settings exit leaves behind. | LIB (runs inside the live check) | `census` json beside the run | `test_heap_block_census.py` |
| `tools/overhead_baseline.py` | Every showcase transition on the native core offscreen, wall time round-robin against a native Crossfade control (no Visualizer modes, GPU queries or call counts since 28 Nov). | ANY | `tools/baselines/overhead/` | Benchmarks.md |
| `tools/baselines/overhead/*.json` | Stored baselines (data, 24 files, 2026-10-10 to 2026-11-14, including `_backdrop` and `_node-path` variants). | data | | Benchmarks.md |
| `tools/preflip_pack.py` | The pre-flip reference pack: the same matrix before and after the flip, gain per row. | LEAD (`--list`: ANY) | `tools/baselines/preflip/<name>.json` | `test_preflip_pack.py`, `test_preflip_session.py`; Benchmarks.md |
| `tools/bench_stability.py` | `PairedBench`, `BenchCase`, `LoadGate`, `ThreadCpuClock`, `SystemSampler`: the measurement machinery that keeps timings trustworthy on a busy machine. | LIB | none | `test_bench_stability.py` |
| `tools/settings_write_baseline.py` | What one settings change costs through the real `SettingsManager` -> store -> writer. | ANY | `--out` in layout `settings/write_baseline` | none |
| `tools/eb_logical_cost_probe.py` | Extruded Bubble's logical tick CPU cost by phase from a real recording; no window, no GL. | ANY | `--json` | Performance_Optimization_Contract.md |
| `tools/studio_drag_profile.py` | Cost of each mouse move and each frame of one slider drag in a hidden Studio. | ANY | `--json` | `test_waveform_studio_replay_budget.py`; Visualizer_Studio.md |
| `tools/studio_paused_edit_replay.py` | GUI-thread cost of a paused Studio edit 6 s into a shipped clip, Bubble / Sphere / Extruded Bubble, hidden. |sphere|extruded_bubble [--budget 0.008] [--clip Human] --out FILE`; `--budget 0` is the former one-evaluation route. | ANY | `--out` | `test_studio_paused_edit_budget.py` |
| `tools/visualizer_replay/identity_variant_probe.py` | The program variant `native_record_identity` records for Extruded Bubble variant b under a backend (Vulkan `[2, False, True]`, OpenGL `[2, False, False]`). |opengl [--seconds 8] --out DIR`. | ANY | `--out` | `test_reactivity_response_integration.py` |
| `tools/spectrum_studio_replay_budget.py` | GUI-thread cost of Spectrum Studio exact replays frame by frame. | ANY | `--out` | `test_spectrum_studio_replay_budget.py` |
| `tools/spectrum_corner_probe.py` | Selected hidden native Spectrum curved-stroke pixels through the existing Spectrum stream/scene seam and canonical runtime QSB baker. | ANY (hidden GPU; serialize runs) | fresh artifact evidence directory: baked pack, four PNGs and report | `test_spectrum_corner_probe.py`, Harness_Index “Native Spectrum” |
| `tools/gpu_load_generator.py` | **LEAD only, after the operator's yes, at most 10 minutes, end-of-chain worst case, never a baseline.** Game-like competing load in its own processes. Prints `ready` when calibrated. | LEAD | stdout | Harness_Index; Agent_Worktree_Rules |
| `tools/perf_measure.py` | Read-only resource sampler of an SRPSS process. | ANY (`--pid` of a hidden run), LEAD (`--launch`) | `--output` | `test_tooling_ownership.py` |
| `tools/frame_trace_report.py` | Summarises the binary `--frame-trace` (publication/draw timing, handoff median/p95, `late_overlapping_handoff`, the core's work a frame per window). | ANY | stdout | `test_frame_trace.py`; Performance_Optimization_Contract.md |
| `tools/frame_trace_cadence.py` | Visualizer presentation cadence from the same trace: per-second publications/draws, publish/swap gap frequency, stall classes. | ANY | stdout | Harness_Index §1B; Visualizer_Proofs §10 |
| `tools/quick_frame_cadence.py` | Qt Quick frame-cycle cadence from a `--frame-trace`: intervals between `quick_before_frame_begin` outside lifecycle windows (median, p90, p99, counts over 16.7/25/50 ms, max). | ANY | stdout |
| `tools/image_change_perf_parser.py` | Image-change admission, cache, GC and HUD telemetry from `screensaver_perf.log`. `LOG ...`. | ANY | stdout | `test_runtime_perf_policy_contracts.py` |
| `tools/image_worker_shm_lifecycle_harness.py` | ImageWorker shared-memory lifecycle and parent-handoff evidence. | ANY | layout `performance/image_worker_shm` | `test_tooling_ownership.py`; Image_Quality.md |
| `tools/qsg_render_timing_report.py` | Qt Quick scenegraph timing from `screensaver_qml.log`. `QML_LOG`. | ANY | stdout | `test_qsg_render_timing_report.py` |
| `tools/memory_slope_report.py` | Warm-plateau slopes of private commit, USS, RSS, handles, cache bytes and VRAM, and per-replacement steps, from `--usage` logs. `LOG_DIR [--warmup-minutes 20] [--settle-minutes 1]`. | ANY | stdout | Harness_Index §10; R-97 |
| `tools/win_memory_map.py` | VMMap-style native memory map of a running process, read from outside. | ANY (hidden run) / LEAD | layout `memory` | Harness_Index §10 |
| `tools/scheduler_trace_capture.py` | Bounded external WPR scheduler capture while SRPSS is in a stable heavy state (R-87). | LEAD | out-dir | `test_scheduler_trace_capture.py` |
| `tools/scheduler_trace_reduce.py` | Reduces one WPR ETL to a tiny attribution report. `CAPTURE_DIR --srpss-log-dir DIR [--render-tid N] [--output-json F] [--output-text F] [--delete-etl]`. | LEAD | outputs | Harness_Index (none) |
| `tools/visualizer_switch_abc_harness.py` | A/B/C causal oracle for Visualizer switches (R-80 window-local event-loop). | LEAD (`contention`, `auto`); ANY (`score`, `classify`) | `--out` | `test_visualizer_switch_abc_harness.py`; Harness_Index §1B |
| `tools/gc_gen2_attribution_harness.py`, `tools/viz_logical_gil_contention_harness.py` | Headless GC and GIL-contention attribution for the closed P0 Visualizer hitch. No flags. | ANY | stdout | Tooling.md (Candidates to retire) |
| `tools/SRPSS_R80_ABC_Runner_GUI_v2.py` | The corrected R-80 ABC oracle runner (GUI). See Candidates to retire. | OP | | Harness_Index |

### 4.1 External profilers on this machine (outside the repository, nothing installed as a service)

Kept on hand for attribution (operator, 7 Dec: "We should be keeping such tools on hand permanently if you need them";
"don't introduce overhead to my system/the project when not in use"). Each runs only while a capture runs; none starts
with Windows, installs a driver or service, or is imported by the product or the tests.

- **PresentMon 2.6.1** (Intel, MIT; `F:\Programming\Portable Installs\PresentMon\PresentMon-2.6.1-x64.exe`, the
  standalone console build, Intel-signed, sha256 `809c3396...142845a` as published with the release). Per present of a
  process: present mode (`Hardware: Independent Flip`, `Composed: Flip`, `Composed: Copy with GPU GDI`, ...), the
  process's GPU busy and wait per frame (`GPUBusy`, `GPUWait`, every engine packet of the process between two presents,
  its own job-thread and present-copy work included), display latency and displayed time. Runs without elevation only
  for a member of Performance Log Users (not since the 20 Dec reinstall: `Start-Process -Verb RunAs`; the operator runs
  without UAC prompts) and then for processes of the same account (another account's, such as `dwm.exe`, are listed by
  PID only). The saver of a `d1_run.py` run is the `d1_run.py --runner` process itself (it runs the entry in process; 19
  Dec, a PID finder that skipped it attached nothing); capture it mid-run:
  `PresentMon-2.6.1-x64.exe --process_id PID --timed 20 --terminate_after_timed --no_console_stats --v2_metrics
  --output_file OUT.csv` (or without `--process_id` for every process, DWM included). Read GPU cost per frame from
  `GPUBusy` beside the trace's `gpu_frame`: the Windows `GPU
  Engine` counter (`usage_sampler`'s `gpu_busy_pct`) reads higher than PresentMon's per-process `GPUBusy` and inflates
  further when other processes share the GPU.
- **Khronos validation layer 1.4.363.1** (LunarG-signed; `F:\Programming\Portable Installs\VulkanValidation\1.4.363.1`:
  `VkLayer_khronos_validation.dll` and `.json` plus the reference `vk_layer_settings.txt`, taken from the Vulkan SDK
  installer `vulkansdk-windows-X64-1.4.363.1.exe`, sha256 `c02932bd...b0113f5bfefc523dd0a6a` as LunarG publishes it,
  because its installer needs elevation; operator's yes, 8 Dec). Nothing is registered: a probe loads it by path in its
  own environment only, never the product or a test: `VK_ADD_LAYER_PATH=<that folder>`,
  `VK_LOADER_LAYERS_ENABLE=VK_LAYER_KHRONOS_validation`, `VK_KHRONOS_VALIDATION_VALIDATE_SYNC=true` for synchronization
  hazards (missing barriers between passes or frames), `VK_KHRONOS_VALIDATION_LOG_FILENAME=<file>`,
  `VK_KHRONOS_VALIDATION_REPORT_FLAGS=error,warn`. Expect a much slower play. It reports one message id at most ten
  times an instance, so a fault that comes first hides a later one of the same id: check what must not hide in a process
  of its own. For DLSS and FSR `native/core/python/upscale_layer_check.py` does.
- **WPR** (`wpr.exe`, part of Windows) through `tools/scheduler_trace_capture.py`; no WPA, xperf or GPUView is
  installed.
- **nvidia-smi** (the driver's) for clocks, power and cross-API utilisation.

Qt's whole frame: `--gpu-pass-timing` (with `--frame-trace`, which `d1_run.py` always passes) also creates each product
window's QRhi with timestamps, so `frame_trace_report.py` prints `gpu_frame` (Qt's whole command buffer, the core's
passes included) beside `gpu_pass=surface` and the rest; without the flag Qt creates no query objects.

## 5. Native core (engine worker, shaders, native module)

All of these draw or run through the production owners offscreen or in unshown runtimes and never show a window or open
a device. The hidden host (`tools/expanded_visualizer_evidence.py: HiddenDisplayHost`) is the native core's kept hidden
host on the API the process chose (`configure_quick_graphics` before the application, Vulkan by default); it starts the
backend itself when no core is loaded. A hidden host never hangs its caller (ABI 80): each frame of `frames(n)` and
`read()` has a deadline (`deadline_s`, the core's 60 s by default), and a frame past it wedges the host (RuntimeError
naming the frame's render-thread step; every later call but `state` and `close` refuses, and close leaks the thread,
window, render control and device that frame holds, and the process ends itself after its last report with exit code
3: `WEDGED_EXIT_CODE`); one still open at interpreter exit is closed then
(`rendering/native/hosts.py`), since the module's own teardown waited forever on a render thread the exit had ended.
`tests/test_native_hidden_frame_deadline.py`.

| Path | What it does and how to run it | Who | Out | Tests / docs |
|---|---|---|---|---|
| `tools/conventions_identity.py` | N1.4's bit-identity proof: every transition and Visualizer mode drawn through its production renderer. | ANY | layout | `test_conventions_include.py` |
| `tools/eb_native_shaders.py` | Bakes or checks Extruded Bubble's native shader packs from its Python shader texts (N5.6; checklist 16). | ANY | the packs in `widgets/spotify_visualizer/shaders/extruded_bubble` (with `--write`) | `test_native_eb_port_core.py`; Native_Port_Playbook checklist 16 |
| `tools/es_native_shaders.py` | Bakes or checks Extruded Spectrum's native shader packs from its Python shader texts (N5.3; checklist 16). | ANY | the packs in `widgets/spotify_visualizer/shaders/extruded_spectrum` (with `--write`) | Native_Port_Playbook checklist 16 |
| `tools/sphere_native_shaders.py` | Bakes or checks Sphere's native shader packs from its Python shader texts (N5.3; checklist 16). | ANY | the packs in `widgets/spotify_visualizer/shaders/sphere` (with `--write`) | `test_native_sphere_program.py`; Native_Port_Playbook checklist 16 |
| `tools/vulkan_shader_readiness.py` | Discovers every shader source the product renders with, bakes each with `qsb` for every shipped target, reports pass/fail and causes (N1.3 census). | ANY | layout | `test_vulkan_shader_readiness.py` (ratchet in N5's order) |
| `tools/visualizer_replay/owner_worker_gate.py` | The production owner on the engine worker: identity, real-time and cost gates. | ANY | layout | 15 tests (`test_visualizer_display_move_retarget.py`, `test_framed_view_*`); Native_Core_P2_Engine_Design.md |
| `tools/visualizer_replay/live_engine_gate.py` | P2b gates on the live-engine rig: the session in process equals the session in the worker. | ANY | layout | 13 tests; same design doc |
| `tools/visualizer_replay/owner_render_parity.py` | Drawn pixels of both paths at non-default settings, mirrored into the production `DisplayScene.qml` in the native core's hidden host (Vulkan by default, `--api opengl` for the fallback). | ANY | layout `native_core` | `test_visualizer_owner_render_parity.py`, `test_owner_render_parity_vulkan.py`, `test_native_stream_player_lean_output.py` |
| `tools/visualizer_replay/engine_worker_gate.py` | Identity gate of the engine worker against the in-process tick on the operator's recordings. | ANY | layout | Native_Core_P2_Engine_Design.md |
| `tools/visualizer_replay/player_sound_gate.py` | The operator's recordings through both ways, as the system's sound and out of the music player's ring, at 44.1, 48 and 96 kHz. | ANY | layout | `test_smp_visualizer_sound.py`; 06_Audio_Core_Design §5 |
| `tools/visualizer_replay/owner_production_replay.py` | The owner's own configure-and-start path replayed over a shipped clip. | ANY | `--out` | `test_visualizer_owner_production_path.py` |
| `tools/visualizer_replay/engine_main_cost.py` | The in-process tick's and DSP's cost per tick per mode (P2b decision record). | ANY | layout | Native_Core_P2_Engine_Design.md |
| `tools/visualizer_replay/live_engine_cost.py` | What P2b removes from the main process, measured on the live engine. | ANY (it measures; no load) | layout | same |
| `tools/visualizer_replay/engine_read_audit.py` | Which beat-engine attributes the logical tick reads, per mode (the live-input surface). Module, no CLI. | ANY | stdout | same |
| `tools/visualizer_replay/live_audio.py` | `recorded_pcm` and `RecordedLoopback`: a recording's native PCM played into the worker's capture callback in real time, never a device. | LIB | none | gates above |
| `tools/card_clip_contract.py` | The Visualizer card's clip contract read off rendered frames, one reading for every renderer that composites into the card: three frames judged against the hidden read, within `TOLERANCE` levels. | LIB | none | `test_visualizer_card_clip_contract.py`, `test_native_core_composite.py`; Harness_Index §13 |
| `tools/native_frame_abi_header.py` | Writes the frame packet ABI and the native frame schemas as `native/core/src/frame_abi_generated.h` for the C++ packet reader; the Python modules stay the single source. | ANY | the header (without `--check`) | `test_native_packet_reader_sources.py`; Harness_Index §13 |
| `tools/native_schema_check.py` | Spectrum's native frame schema on real frames: a shipped clip through the production owner, every frame through an in-process native `PacketMailbox`, each decoded record against the tagged codec bit for bit. | ANY | layout `visualizers/spectrum/native_schema` | Harness_Index §13 |
| `tools/packet_reader_adversary.py` | Adversarial frame streams for the packet readers: one case table run against the Python reference reader or the C++ reader, each case with its negative control. | LIB | none | `test_native_packet_reader_sources.py`, `test_native_core_packet_reader.py` |
| `tools/visualizer_replay/reactivity_plan.py` | Read-only one-mode material/coverage inventory and selected cost preview. No selector lists inventory only; explicit selection reuses the acceptance material/cost owners. | ANY / read-only CPU | JSON stdout / errors stderr | `test_reactivity_plan.py` |
| `tools/visualizer_replay/virtual_display.py` | CPU expanded-owner diagnostic metrics: one explicit physical display/DPR/style descriptor drives runtime identity, exact scene rectangle, host bounds and recording route. | LIB / CPU diagnostic caller | explicit scratch deliveries and evidence | `test_native_expanded_delivery.py` |
| `tools/visualizer_replay/response_view.py` | Schema-bound whitelist of native response fields pooled into fixed input buckets; no raw records, coordinates, trajectories or audio. | LIB / CPU diagnostic caller | selected L reference / explicit diagnostic evidence | `test_reactivity_response_view.py`, `test_reactivity_response_integration.py`, `test_native_expanded_acceptance.py` |
| `tools/visualizer_replay/light_flicker.py` | Whether a mode's light flickers, in drawn pixels, on recorded music through the production DSP: flashes a second over a quarter of a 10 degree field and of the screen (WCAG 2.3.1, ITU-R BT.1702-3, red too), how often and how fast a single light swings, movement and fine detail told apart (`UNLIT` draws a mode again with its lights out). Run it for any change to a light. `python -m tools.visualizer_replay.light_flicker --mode MODE --preset N[,N] --out DIR [--clips A,B] [--seconds 60] [--set KEY=JSON] [--sheet 12.5,31]` |
| `tools/visualizer_replay/pixel_keys.py` | Whether a mode still draws the picture it drew: two pictures for each feature, stored as sums (`tools/baselines/pixels/<mode>.json`), so a feature's look is taken again alone. | ANY / Vulkan | the store, by `take` and `drop` only | `test_pixel_keys.py` |
| `tools/visualizer_replay/same_pictures.py` | Whether two trees draw the same pictures of a preset, to the bit, and which 32 by 32 piece differs by how much. No window, no sound. | ANY / Vulkan | `OUT`, scratch | `test_same_pictures.py` |
| `tools/visualizer_replay/vocal_tracking.py` | How well a mode's drives follow the voice, on recorded music through the production DSP (`Visualizer_Reactivity_Authoring.md` §2C). CPU only. | ANY / CPU | `--out` | `test_vocal_tracking.py` |
| `tools/visualizer_replay/spectrum_filter_diagnostic.py` | CPU/offscreen production Spectrum boundary probe: `python -m tools.visualizer_replay.spectrum_filter_diagnostic --recording TAKE --out DIR` with `--seconds S`, or `--start-input N --end-input END`. | ANY / CPU offscreen | explicit evidence summary and derived lane JSONL | `test_spectrum_filter_diagnostic.py` |
| `tools/pass_block_gl.py` | `PassBlockGL(gl)`: stands in for `OpenGL.GL` in harnesses and tests that draw a converted program by name, so loose-uniform calls set members of its std140 pass block (N1.6). Harness-only. | LIB | none | 8 GL tests (`test_extruded_bubble_*_gpu.py`) |
| `tools/pixel_tolerance.py` | The one pixel tolerance for every native parity harness (D12): exact except the explained class, scatter, ties and flips, each bounded by the harness's measured worst. | LIB | none | `test_pixel_tolerance.py`, `test_pixel_tolerance_routing.py`; Harness_Index §13 |
| `tools/visualizer_replay/native_record_identity.py` | CPU-only native L replay: delivered record/settings/card/packed-block/geometry digests. |opengl` (default Vulkan) names the API the settings are drawn under; every store records it (`drawn_on`) and a compare under the other is refused; a whole-material capture replaces a store of the other API only with `--replace-backend` (the old file kept in `--out` as `*.before.json.xz`). An interrupted-publication marker fences incomplete reference sets; compares reject files changed during replay. Compare stops at the first difference. `--full` acknowledges >10 min/unknown cost; >15 min needs `--milestone-reason`. P probes the selected native Vulkan device/driver/Qt identity before material replay and requires an exact stored runtime match; unmapped mode adapters refuse before replay. See `Visualizer_Proofs.md` for proof status and remaining mode-resource coverage. | ANY | `--out` in layout `native_core/fast_proof` | `test_native_record_identity.py`, `test_reactivity_store.py`; Visualizer_Proofs.md |
| `tools/visualizer_replay/native_stream_player.py` | Hidden native pixel replay. | ANY (serialize GPU runs) | `--out` in layout | `test_native_stream_player.py`, `test_native_stream_player_lean_output.py`, `test_native_stream_player_windows.py`; Visualizer_Proofs.md |
| `tools/visualizer_replay/native_pass_waste.py` | What each pass of one delivery stream works on against what reaches the picture. | ANY (hidden; serialize GPU runs) | `--out` in layout | `test_native_pass_waste.py`; [Vulkan_Waste_Audit](../Historical_Work/Vulkan_Waste_Audit.md) |
| `tools/visualizer_replay/native_stream_cost.py` | Layer C of one explicitly selected delivery stream: generic native items report per-pass GPU median/p90 for 240 frames, then 240 timed whole. | ANY (hidden; serialize GPU runs) | `--out` in layout | `test_native_delivery_resources.py`, `test_native_delivery_adapters.py`, `test_artifact_paths_contract.py`, `test_quick_backend_owner.py`; Visualizer_Proofs.md 13 |
| `tools/visualizer_replay/mode_load.py` | What each Visualizer asks of the machine, side by side: the card's time for a record and the processor's for a step, the figures behind the load pill. | ANY (hidden), through `run_turn --alone` | the table on screen | none |
| `tools/scene_load.py` | How much of the whole card a scene takes at 4K, two seconds from the middle of a song; `--app` in the real app for the processor's part and the rate it keeps. | ANY (hidden); `--app` D1 (unseen, no sound); through `run_turn --alone` | the table on screen | `--app`: `evidence/performance/scene_load/<YYYYMMDD>_<label>/` |
| `tools/visualizer_replay/upscale_resize_cost.py` | What a resize costs with an upscaler drawing the scene: Extruded Bubble on the hidden Vulkan host at rest, in a scripted drag and a scripted wheel, with Native, DLSS, DLSS lifted and FSR in interleaved rounds; per part the frame's median, 95th percentile and longest, the ratio to Native of the same round, the frames evaluated and lifted, the features made, the GPU clock. `[--rounds N] [--size W H] [--out DIR]`; about 12 s a round, report `upscale_resize_cost.json`. Read the ratios, never two runs' milliseconds. |
| `tools/upscaler_facts.py` | Whether NVIDIA DLSS and AMD FSR are built into the native core and available on this GPU (Docs/Guides/Upscalers_DLSS_FSR.md stage 1): starts the Vulkan backend through its owner, opens the core's hidden host (never shown) and prints `upscaler_facts` for its VkDevice (NGX init and capability results, FFX's Vulkan upscaler versions, the device's enabled extensions). `[--module-dir DIR] [--out DIR]`. |
| `tools/visualizer_replay/reactivity_store.py` | Tier/material/fixture definitions and compressed native reactivity stores, one file per mode/layer/API under `tools/baselines/reactivity/` (never shipped). | LIB | `tools/baselines/reactivity/` | `test_reactivity_store.py`, `test_qtquick_build_packaging.py`; Visualizer_Proofs.md |
| `tools/visualizer_replay/pairwise_sets.py` | The pairwise branch sets of Neon Lake and Extruded Spectrum. | LIB | none | `reactivity_settings.py`, `reactivity_store.py` |
| `tools/visualizer_replay/extruded_bubble_music_response.py` | Music against Extruded Bubble's on-screen motion by bubble age. | ANY | `--out` in layout | none |
| `tools/visualizer_replay/coverage_windows.py` | Coverage selection for the fast long-clip proof: picks a take's windows from layer L's records of one continuous run from cold and writes the coverage report that gates acceptance. | ANY | evidence dir |
| `native/core/python/import_check.py` | GPU-free check of the product's native core through `rendering.native.load` (its one importer: exact Qt, ABI, MSVC runtime origin) plus the Qt DLLs' origin. | ANY / GH | `--json` | `test_native_core_loader.py`, `test_native_core_module.py` |
| `native/core/python/host_check.py` | Core device/host proof: `[--apis API ...] [--rounds hidden window kept lifecycle] [--cycles N] [--module-dir DIR] [--require-validation] [--layer-path DIR] [--label L]`. | ANY (default hidden) / LEAD (translucent) | layout `native_core/n2_2` | `test_native_core_host.py`; Harness_Index.md |
| `native/core/python/composite_check.py` | Native composite proof: `[--rounds texels contract overflow window]`, same module/API/validation CLI as host_check. | ANY (default hidden) / LEAD (translucent) | layout `native_core/n2_4` | `test_native_core_composite.py`, `test_native_core_host.py`; Harness_Index.md |
| `native/core/python/mesh_buffer_check.py` | Mesh/buffer proof through the existing API children and validation owner. | ANY (hidden; serialize GPU runs) | layout `native_core/n3_2` | `test_native_mesh_buffer_harness.py`, `test_native_mesh_buffers.py`; D15 |
| `native/core/python/float_texture_check.py` | N5.5 box 1: the 32-bit float item texture: RGBA32F and R32F texels exact in the fragment and vertex stages, `sceneHeightfield` filtering against Python and Vulkan against OpenGL, rebind without a build, bytes and teardown, with its negative controls. | ANY (hidden; serialize GPU runs) | `mesh_buffer_check.py`'s layout | `test_native_neon_lake_core.py` |
| `native/core/python/shafts_composite_check.py` | N5.5's composite with light shafts: the same scene, rays and glow fed to Python's `SceneTarget.end` and the core, judged by the core text's emulation and natively by rules and at sample counts 1, 2 and 4 and on an unaligned card. | ANY (hidden; serialize GPU runs) | `post_stage_check.py`'s layout | `test_native_neon_lake_core.py` |
| `native/core/python/n53_core_check.py` | N5.3's C++ boxes: the overlay composite at a declared fade and the `clear_depth` entry, with Vulkan validation. | ANY (hidden; serialize GPU runs) | `post_stage_check.py`'s layout | `test_native_n53_core.py` |
| `native/core/python/eb_core_check.py` | N5.6 Extruded Bubble core-box proofs on harness scenes, one child per API. | ANY (hidden; serialize GPU runs) | layout `native_core/n5_6` | `test_native_eb_port_core.py`; Current_Plan N5.6 |
| `native/core/python/storage_carry_check.py` | N3.9: a display move carries a mode's GPU-held history (its storage buffers) from the source's native item to the target's inside the core. | ANY (hidden; serialize GPU runs) | layout `native_core/n3_9` | Native_Core_P3_Decisions.md (N3.9); Harness_Index.md |
| `native/core/python/eb_stream_check.py` | Extruded Bubble's item placement for the native-only player: the generic modes' harness (`devcurve_check.py`) with Extruded Bubble's record schema, slot, program and geometry arena. | LIB | none | `test_native_stream_player.py`; Current_Plan N5.6 |
| `native/core/python/field_check.py` | N5.2g ABI 43 field-recipe proofs on a hidden host, one child per API: `--rounds forms deadline ready retire`, `[--apis] [--module-dir] [--layer-path] [--label]`. | ANY (hidden; serialize GPU runs) | layout `native_core/n5_2g` | none yet; Current_Plan N5.2g |
| `native/core/python/waveform_check.py` | N5.4 Waveform Ribbon native proof as generic mode content: `devcurve_check.py`'s item round on the product route's delivered records with Waveform's pieces. | ANY (hidden; serialize GPU runs) | layout `native_core/n5_4` | `test_native_waveform_route.py`; Current_Plan N5.4 |
| `tools/neon_native_shaders.py` | Bakes or checks Neon Lake's native shader packs from its Python shader texts (N5.5; checklist 16). | ANY | the packs in `widgets/spotify_visualizer/shaders/shockwave_grid` (with `--write`) | `test_native_neon_lake_shaders.py`; Native_Port_Playbook checklist 16 |
| `tools/concrete_rain_native_shaders.py` | Bakes or checks Concrete Rain's native shader packs from its texts (`concrete_rain_program.texts`; checklist 16). | ANY | the packs in `widgets/spotify_visualizer/shaders/concrete_rain` (with `--write`) | `test_shader_packs.py`; Native_Port_Playbook checklist 16 |
| `tools/mesh_shader_bake.py` | Compiles the modes' mesh and task stages to `<file>.spv`, and a fragment that takes a value for each triangle to its `.qsb`, which `qsb` cannot, and keeps in each folder's `mesh_shaders.json` what every pack was baked from. | ANY | the `.spv` packs and their manifests beside the sources (with `--write`) | `test_native_core_mesh_shader.py`; N6_7_Mesh.md |
| `tools/waveform_shader_files.py` | Writes or checks Waveform's shader files from its Python shader texts (checklist 16): `--check` (exit 1 on drift) or `--write`, then `tools/regen_qrc.py --shaders` bakes the `.qsb`. | ANY | `widgets/spotify_visualizer/shaders` (source files) | `test_waveform_shader_files.py` |
| `tools/shader_recipes.py` | Makes the app's own list of pipelines by playing every shipped preset and transition in hidden savers with salted shaders. | ANY (`--check`, `--plan`, a trial through `run_turn`); the whole list: LEAD, on the idle machine | the list; `artifact_paths.scratch` | `test_shader_recipes.py` |
| `tools/shader_preparation_proof.py` | The proof that what is on a list is ready for the saver. | ANY, through `run_turn` | `.artifacts/evidence/native_core/shader_preparation` | `test_shader_recipes.py` |
| `tools/shader_recipes_session.py` | The part of `shader_recipes.py` inside the saver process: one run that plays a plan's presets or transitions until no pipeline is being compiled. | LIB | the run's folder | `test_shader_recipes.py` |
| `tools/shader_beside_settings.py` | The part of `shader_preparation_proof.py --beside` inside the saver process: walks through every page of Settings and keeps the interface thread's silences. | LIB | the run's folder | `test_shader_recipes.py` |
| `native/core/python/mesh_retarget_check.py` | Non-CLI implementation of the mesh harness's `retarget` round. Receives that harness's owners; defines no baker, instance, validation or lifecycle route. | LIB | parent's `native_core/n3_2` evidence | `test_native_mesh_buffer_harness.py`; R-236 |
| `native/core/python/uniform_vector_check.py` | Non-CLI optional `mesh_buffer_check --rounds uniform_vectors` implementation. | LIB | parent's `native_core/n3_2` evidence | `test_native_mesh_buffer_harness.py`, `test_native_unsigned_uniforms.py`; D12/D15 |
| `native/core/python/static_scene_check.py` | Non-CLI optional `mesh_buffer_check --rounds static_scene` implementation. | LIB | parent's `native_core` evidence | `test_static_scene_harness.py` |
| `native/core/python/compute_pass_check.py` | Compute admission, parity, triggers, hazards, rest/retirement and cost proof; focused `--rounds`, module/API/validation CLI routed by Harness_Index and `--help`. | ANY (hidden; serialize GPU runs) | layout `native_core/n3_3` | `test_native_compute_passes.py`; D16 |
| `native/core/python/post_stage_check.py` | Transparency/post-stage gate, parity, lifecycle and cost proof; bounded diagnostic rounds are evidence only. Focused `--rounds` and API/validation CLI in Harness_Index/`--help`. | ANY (hidden; serialize GPU runs) | layout `native_core/n3_4` | `test_native_post_stages.py`; D17/R-232 |
| `native/core/python/packet_reader_check.py` | N2.3: the C++ packet reader against the Python reference reader, GPU-free (no host, window or API). Rounds `parity table stress d1 d2 reference`. | ANY | layout `native_core/n2_3` | `test_native_core_packet_reader.py`; Harness_Index §13 |
| `native/core/python/spectrum_check.py` | N2.5: the native Spectrum item, one child per API, on the product route's delivered records: the OpenGL child takes them, the Vulkan child reuses them. | ANY (hidden; serialize GPU runs) | layout `native_core/n2_5` | `test_native_core_spectrum.py`, `test_native_core_spectrum_program.py`; Harness_Index §13 |
| `native/core/python/devcurve_check.py` | N5.1: Spline Curve as generic mode content, and the generic modes' shared harness. | ANY (hidden; serialize GPU runs) | layout `native_core/n5_1_devcurve` | `test_native_harness_child_results.py`, `test_pixel_tolerance.py`; Harness_Index §13 |
| `native/core/python/bubble_check.py` | N5.1: Bubble as generic mode content, the item's contract: `devcurve_check.py`'s item round on the product route's delivered records with Bubble's pieces. | ANY (hidden; serialize GPU runs) | layout `native_core/n5_1_bubble` | `test_native_bubble.py`, `test_native_harness_child_results.py`; Native_Bubble_Diagnostics.md |
| `native/core/python/bubble_cost_matrix.py` | Bubble GPU optimisation: per-pass and per-stage GPU cost over decoration off / on / dense and canonical, wide, tall and expanded cards on both APIs. | ANY (hidden; serialize GPU runs; state machine load) | layout `native_core/bubble_gpu_optimisation` | Harness_Index.md |
| `native/core/python/device_loss_check.py` | N3.6 lifetime: a forced device loss on the hidden host and the rebuild from the last packet; rounds `rebuild`, `control`, `release`, and `scenes`. | ANY (hidden; serialize GPU runs) | layout `native_core/n3_6` | `test_native_core_release_timing.py`, `test_native_core_device_loss*.py`; Native_Core_P3_Decisions.md (N3.6) |
| `native/core/python/oscilloscope_check.py` | N5.1: the Oscilloscope as generic mode content, the item's contract: `devcurve_check.py`'s item round on the product route's delivered records with the Oscilloscope's pieces. | ANY (hidden; serialize GPU runs) | layout `native_core` | `test_native_oscilloscope.py` |
| `native/core/python/generic_mode_check.py` | N2.9: generic mode content on the harness-only mode Probe Rings (`probe_rings/`, never registered). Rounds `blocks reader draw framebuffer uv attached`. | ANY (hidden; serialize GPU runs) | layout `native_core/n2_9` | `test_native_core_mode.py`, `test_native_mode_content.py`; Harness_Index §13 |
| `native/core/python/frame_work_check.py` | What the core says it recorded in a frame against what is known by hand, one item's share alone against the same item beside a heavier one, and records that keep their picture. | ANY (hidden; serialize GPU runs) | layout `native_core/frame_work` | `test_native_frame_work.py`; Harness_Index (the post stages' commands) |
| `native/core/python/device_start_check.py` | Devices made and ended while NVIDIA's NGX starts on another one (ABI 94, `UpscaleDriverScope`). | ANY with an RTX card (hidden; serialize GPU runs) | layout `native_core/device_start` | `test_native_upscale_step.py`, `test_native_core_process_gpu.py`; Upscalers_DLSS_FSR.md (P3) |
| `native/core/python/upscale_layer_check.py` | The Render Methods under the Vulkan validation layer with its shader-access checks. | ANY with an RTX card (hidden; serialize GPU runs) | layout `native_core/upscale_layer` | `test_native_core_host.py`; Upscalers_DLSS_FSR.md (DLSS's models) |
| `native/core/python/spared_work_check.py` | What the core no longer does, against the same scene with it done, byte for byte (the waste audit, ABI 82; the numbers of a mode's settings, ABI 94; the clears, ABI 96; blocks of VRS at an odd size). | ANY (hidden; serialize GPU runs) | layout `native_core/spared_work` | `test_native_core_spared_work.py`, `test_native_mode_settings.py`; Vulkan_Waste_Audit.md; Harness_Index (the post stages' commands) |
| `native/core/python/shadow_map_check.py` | N4.h, ABI 83: the depth-only target, the comparing sampler and the depth bias, then the light's view and both ways of reading it, against rays cast at the same shapes. | ANY (hidden; serialize GPU runs) | layout `native_core/shadow_maps` | `test_native_core_shadow_maps.py`; N4_h_Shadows.md; Harness_Index (the post stages' commands) |
| `native/core/python/mesh_shader_check.py` | N6.7, ABI 86 and 95: a pass drawn by its mesh stage against the same pass drawn by a vertex form, pixel for pixel, in each way a pass may ask for. | ANY (hidden; serialize GPU runs) | layout `native_core/mesh_shaders` | `test_native_core_mesh_shader.py`; N6_7_Mesh.md |
| `native/core/python/surface_field_check.py` | N6.1: the struck water's compute steps (`rendering/gl_programs/surface_field.py`) against the same arithmetic on the CPU (`core/surface_field.py`). | ANY (hidden; serialize GPU runs) | layout `native_core/surface_field` | `test_surface_field.py`; N6_1_Surface.md |
| `native/core/python/round_harness.py` | What round-based native checks share: one child per API and round, the module loaded, validation, its pipeline caches in scratch, the verdict and the evidence folder | ANY | none (callers write) | the checks that import it, such as `shadow_map_check.py` |
| `native/core/python/pipeline_door_check.py` | ABI 92 and 93, what the core gives of its pipelines, asked of a real driver with shaders it has never seen. | ANY (hidden; serialize GPU runs) | layout `native_core/pipeline_door` | `test_native_core_pipelines.py`; [Shader_Preparation.md](../Tasks/Design/Shader_Preparation.md) |
| `native/core/python/fullscreen_pass_check.py` | N4.a: the fullscreen pass and image sampling as a primitive (a transition's fragment drawn between two real photos, against the production GL host). Rounds `shape draw textures timing`. | ANY (hidden; serialize GPU runs) | layout `native_core/n4_a` | `test_native_fullscreen_pass.py`; Harness_Index §13 |
| `native/core/python/transition_route_check.py` | N5.2a/b: the fullscreen transitions on the display's native background layer against the product's frame, dpr 1 and 1.5, real photos. | ANY (hidden; serialize GPU runs) | layout `native_core/<topic>` | `test_native_harness_child_results.py`, `test_pixel_tolerance.py`; Harness_Index (same section) |
| `native/core/python/background_layer_check.py` | N5.7a: the display's background layer on the native core (real PERSONALSET photos through the product's worker arithmetic, overscan placement). Rounds `draw change rest edges cost lifetime`. | ANY (hidden; serialize GPU runs) | layout `native_core/n5_7a` | `test_native_background_layer.py`; Harness_Index (same section) |
| `native/core/python/backdrop_pyramid_check.py` | N5.7b: the card-material backdrop pyramid on the native core (levels, every material's card, cost, rest, transition, route, lifetime). | ANY (hidden; serialize GPU runs) | layout `native_core/n5_7b` | `test_native_backdrop.py`; Harness_Index (same section) |
| `native/core/python/job_service_check.py` | N3.8: the async job service (a photo's upload and GPU mips into a core-owned texture while an item draws, 4K). | ANY (hidden; serialize GPU runs) | layout `native_core/n3_8` | `test_native_core_jobs.py`; Harness_Index (same section) |
| `native/core/python/scene_target_check.py` | N3.1: the core's scene targets (RGBA16F colour/emission, D32F depth, an ambient target) against a Python reference child. | ANY (hidden; serialize GPU runs) | layout `native_core/n3_1` | `test_native_scene_target_harness.py`, `test_native_scene_readback_metadata.py`; Harness_Index (same section) |
| `native/core/python/timer_check.py` | N2.6: the per-pass GPU timer service (off is free, scaling, latched reads, frame-trace round trip); APIs `opengl vulkan d3d11 d3d12`. Rounds `off scaling window trace`. | ANY (hidden; serialize GPU runs) | layout `native_core/n2_6` | `test_native_core_timer.py`; Harness_Index §13 |
| `native/core/python/composite_analysis.py`, `probe_analysis.py`, `timer_analysis.py` | Pure judgements their harnesses import so tests can hold them to negative controls without a built module. | LIB | none | `test_native_core_composite.py`; `test_native_core_host.py`; `test_native_core_timer.py` |
| `native/core/python/vk_validation.py` | The one source of the native harnesses' rule for Vulkan validation messages and the environment rule. | LIB | none | `test_native_core_host.py`, `test_native_scene_target_harness.py` |
| `native/core/python/select_msvc_toolset.py` | Picks the MSVC toolset `build.cmd` may use: the newest under `<VS root>\VC\Tools\MSVC` not newer than the target Python's `vcruntime140.dll`. Build-side. | GH | stdout | `test_native_select_msvc_toolset.py` |
| `native/core/python/frozen_probe.py` | The native core's frozen probe entry: loads the core through `rendering.native.load()` from the package location, checks Qt and the module came from the frozen build's folder, hands an unshown `QQuickWindow` to the host entry. | GH (frozen) / ANY | `--out` | `test_native_module_build.py` |
| `native/core/build.cmd`, `CMakeLists.txt`, `cmake/`, `src/`, `shaders/`, `README.md` | The product's native core `_srpss_native_core` (D5.7; imported only by `rendering/native/`). | GH | `release/native_module/` | native/core/README.md; `test_native_core_build.py` |

## 6. Visualizer modes

Production never imports these; real recorded music is the input (`logs/visualizer_recordings/`, the operator's local
clips: the nine takes `tools/baselines/reactivity/recordings.json` admits are the canonical corpus; shipped Studio clips
live in `assets/production/studio_clips`). Pixels are evidence, not listening acceptance. Capture folders must be new.
`-m tools.visualizer_replay.X` means `PY -m tools.visualizer_replay.X`. Method and traps:
`Docs/Guides/Visualizer_Reactivity_Authoring.md`, `Docs/Guides/Visualizer_Visual_Tuning.md`,
`Docs/Guides/Visualizer_Change_Checklist.md`, [Visualizer_Reference.md](Visualizer_Reference.md).

### 6.1 Replay core, recording and generic audits

| Path | What it does and how to run it | Who | Out | Tests / docs |
|---|---|---|---|---|
| `tools/visualizer_replay/__init__.py`, `driver.py`, `engine.py`, `metrics.py`, `floors.py` | The deterministic offline replay: `driver`, `engine`, `metrics`, `floors`. | LIB | none | 332 tests import the package; TestSuite §7 |
| `tools/visualizer_replay/__main__.py` | The replay CLI: `-m tools.visualizer_replay [--candidate NEW.json] [--report NEW.html]` (both refuse to overwrite). | ANY | `--report` in layout | `test_visualizer_replay.py` |
| `tools/visualizer_replay/record.py` | Records live loopback into a schema 2 clip with no window. | OP | `logs/visualizer_recordings/` | Harness_Index §1; `Docs/Reference/Visualizer_Reference.md` |
| `tools/visualizer_replay/mode_audit.py` | Reactivity audit (level, motion, ceiling/zero occupancy) on recorded music. | ANY | `--save` | TestSuite |
| `tools/visualizer_replay/analysis_controls_audit.py` | Which Audio Analysis controls change a mode's published frame. | ANY | `--out` | `test_audio_analysis_controls.py` |
| `tools/visualizer_replay/cadence_parity.py` | Behaviour at other logical cadences. See Candidates. | ANY | stdout | |
| `tools/visualizer_replay/pcm_reanalysis.py` | `reanalyzed_bubble_bands()`: the one seam that recomputes body-band DSP from recorded native PCM (used by `--reanalyze-pcm`). | LIB | none | 6 tests |
| `tools/visualizer_replay/capture_time_strip.py` | Side-by-side time strip from capture MP4s. | ANY | `--output` | Reactivity_Authoring.md |
| `tools/freeze_visualizer_settings.py` | Freezes resolved Visualizer settings as test fixtures. A deliberate fixture change. | ANY | `tests/` fixture | `_visualizer_frozen_settings.py` |

### 6.2 Per mode

| Path | What it does and how to run it | Who | Out | Tests / docs |
|---|---|---|---|---|
| `tools/neon_lake_capture.py` | Neon Lake (`shockwave_grid`) art through the native route (the core's frames read back from the process's hidden host), no settings writes. | ANY | layout `visualizers/shockwave_grid/capture` | `test_neon_terrain_growth.py`; Neon_Lake_Basin.md |
| `tools/visualizer_replay/neon_lake_music_response.py` | The song's envelope against what the lake, island and shore do. | ANY | `--out` | `test_neon_lake_music_response_chain.py` |
| `tools/extruded_bubble_source_audit.py` | Read-only EB source/geometry diagnostic with documented negative findings; not an acceptance test. See Candidates. | ANY | `--output` | TestSuite 1774, 1787 |
| `tools/visualizer_replay/extruded_bubble_forensics.py` | Bounded, tool-only production replay observation and paired GPU interventions. Without `--capture` no GL. | ANY | layout | `test_extruded_bubble_recorded_reactivity.py`; Harness_Index §6 |
| `tools/visualizer_replay/bubble_response_comparison.py` | Paired real-input, same-window 2D Bubble / EB response custody. | ANY | layout | same test; Reactivity_Authoring §13A |
| `tools/visualizer_replay/bubble_breathing_continuity.py`, `bubble_breathing_overlay.py` | Per-identity breathing from that comparison: `DIR [--min-seconds 2] [--report FILE]`; `DIR --window START,STOP --output PNG [--ids 4]`. | ANY | layout | Reactivity_Authoring.md |
| `tools/visualizer_replay/extruded_bubble_coverage_probe.py`, `extruded_bubble_held_bands.py`, `extruded_bubble_world_probe.py` | EB probes, each run as `-m`: coverage `--output DIR`; held bands `--output FILE [--simulation-ref COMMIT]`; world `--clip PATH --output DIR [--preset 1] [--at 4] [--size 1672x941]`. | ANY | layout | `test_extruded_bubble_world_probe_camera.py`; Harness_Index §6 |
| `tools/visualizer_replay/extruded_bubble_log_inventory.py` | Reads log ZIPs without extracting; EB-only receipts. | ANY | layout | EB Investigation |
| `tools/visualizer_replay/extruded_bubble_layer_speed.py` | Extruded Bubble's per-layer speed on recorded music (1B.10a), no renderer or window. | ANY | layout | Harness_Index §6 |
| `tools/visualizer_replay/extruded_bubble_projection_gate_probe.py`, `extruded_bubble_range_energy_audit.py` | Qt-free EB camera/near-layer discontinuity probe on the presets a run chooses (`--visualizer-preset MODE=N`, repeatable; default the mode's first); quiet/loud Range audit. Each `[--json]`. | ANY | stdout | `test_tool_preset_identity.py`, `test_extruded_bubble_range_energy_audit.py` |
| `tools/visualizer_replay/extruded_bubble_traces.py` | EB reactive signals on real recordings as a PNG of traces. | ANY | `OUT_DIR` in layout | TestSuite |
| `tools/visualizer_replay/eb_chain_population_probe.py` | Free-chain population per logical tick, blinks per chain. Positional `[CLIP=anything_mixed2] [PRESET=1] [SECONDS=40] [OUT_DIR]`. | ANY | layout `visualizers/extruded_bubble/chain_population` | EB Investigation |
| `tools/visualizer_replay/eb_collision_probe.py`, `eb_control_audit.py`, `eb_screen_stats.py` | EB collisions on real music; does each reactive control's authored range reach what is shown; on-screen bubbles per size. | ANY | stdout | Visual_Tuning.md |
| `tools/visualizer_replay/eb_simulation_support.py` | Qt-free EB simulation and synthetic startup fixtures for tests and audits. | LIB | none | 18 tests |
| `tools/visualizer_replay/eb_shaft_mesa_compile.py` | Optional Linux Mesa/EGL shaft shader link gate, no Qt. See Linux. | ANY (Linux) | stdout | EB Investigation |
| `tools/labs/extruded_bubble_lab.py`, `extruded_bubble_references.py` | See Labs. | | | |
| `tools/labs/neon_growth_probe.py` | What the native core works out from Neon Lake's land, for the OpenGL probes of the basin's surface. | LIB | none | |
| `tools/visualizer_replay/bubble_judder.py` | Bubble radius judder on recorded music or fixtures. | ANY | `--report` | `test_bubble_render_judder.py` |
| `tools/visualizer_replay/bubble_fidelity.py` | Identity-preserving Bubble observations and frame-aligned A/B evidence. | LIB | none | `test_bubble_fidelity_report.py` |
| `tools/visualizer_replay/bubble_parity.py` | Save/compare full original-Bubble replay outputs. | ANY | layout | `test_bubble_parity_capture.py` |
| `tools/visualizer_replay/bubble_shape_invariance.py` | Does a card's shape change Bubble's perceived speed/size/density (`[--clip NAME] [--fixture] [--recordings DIR] [--seconds 30] [--preset N...] [--report FILE]`). | ANY | layout | R-170; TestSuite §7 |
| `tools/visualizer_replay/sphere_ramp.py` | Sphere reaction rate and size per passage-intensity band on recorded clips. | ANY | stdout | `test_visualizer_replay_real_scale.py`; Sphere_Visualizer.md |
| `tools/visualizer_replay/sphere_zones.py` | Where Sphere's surface moves and how well it follows a recording. | ANY | stdout, `--json` | `test_sphere_zones.py`; Sphere_Visualizer.md "Musical zones" |
| `tools/visualizer_replay/sphere_golden.py` | The S19 Sphere promotion golden. | ANY | layout `visualizers/sphere/golden_review`; goldens | `test_sphere_promotion_golden.py` |
| `tools/visualizer_replay/devcurve_reactivity_audit.py`, `devcurve_continuous_kicks.py` | Drive distributions and space-time maps; kicks in continuous play. | ANY | layout | Reactivity_Authoring.md |
| `tools/visualizer_replay/waveform_music_response.py` | The song's envelope against what the ribbon does. | ANY | `--out` | Reactivity_Authoring.md |
| `tools/visualizer_replay/waveform_ribbon_breathing_probe.py` | Reaction over whole songs in continuous play. `record --clip PATH... --output DIR`; `analyse INPUT... --output DIR [--presets 1,...,7] [--traces] [--view]`; `recorded INPUT... --output DIR`. | ANY | layout | Docs/Reference/Waveform_Ribbon.md |
| `tools/visualizer_replay/waveform_ribbon_motion_audit.py` | Recorded PCM to realised geometry against a same-clip idle control. | ANY | layout | Harness_Index §6 |
| `tools/visualizer_replay/waveform_ribbon_signal_audit.py` | Native-PCM floor A/B and pooled raw/music statistics. | ANY | layout | Docs/Reference/Waveform_Ribbon.md |
| `tools/visualizer_replay/waveform_ribbon_tail_probe.py` | Tail stagger of the published cloth at fixed scene x. | ANY | stdout | `test_waveform_tail_continuity.py` |

### 6.3 Studios, clips and presets

| Path | What it does and how to run it | Who | Out | Tests / docs |
|---|---|---|---|---|
| `tools/waveform_studio_capture.py` | Hidden capture of a real mode Studio shell rendering the production scene (no window, in-memory store, nothing saved). | ANY | layout `studio/waveform_capture` | `test_studio_tooltip.py`; Visualizer_Studio.md |
| `tools/theme_studio_capture.py` | Hidden capture of the Theme Studio with its real preview process: one PNG per view, with the time to its first and settled picture and the pixels the stage changed against the picture it was given. | ANY | layout `settings/theme_studio` | Settings_Theme_Architecture.md, Theme Studio |
| `tools/theme_studio_live.py` | The real Settings and Theme Studio windows on a private desktop, twice. | ANY | `live.json`, stills | Settings_Theme_Architecture.md, Theme Studio |
| `tools/studio_shape_capture.py` | The Studio's shape instrument in its states (real mouse events, hidden). | ANY | layout `studio/shape_instrument` | `test_studio_shape_instrument.py` |
| `tools/scene3d_quality_sheet.py` | Offscreen sheets of the 3D Quality page from the real `SettingsDialog` on a scratch profile, wide and narrow, two Settings themes, over read-only wallpapers, 3x plus 8x edge crops. | ANY | layout `settings/scene3d_quality` | Scene3D Quality page work |
| `tools/build_studio_clips.py` | Builds the Studios' shipped audio clips (`assets/production/studio_clips`) from native recordings. | ANY (`--check`) | `assets/production/studio_clips` | `test_studio_shipped_clips.py` |
| `tools/studio_clip_loop.py` | Seamless loop points, seam baking and measuring for the shipped clips. | LIB | none | `test_studio_clip_loop.py` |
| `tools/studio_clip_loop_report.py`, `studio_clip_loop_wrap.py`, `studio_clip_length_cost.py` | Measured seam; the picture at a clip's wrap per Studio; what clip length costs. | ANY | `--out` | Visualizer_Studio.md "Studio clips" |
| `tools/visualizer_preset_author.py` | Writes a curated preset from Settings values alone. Authored content: writes one preset file the lead asked for; no tool lists presets. | LEAD / ANY when briefed | `presets/visualizer_modes/` | `test_visualizer_preset_author.py` |
| `tools/visualizer_preset_repair.py` | Interactive preset repair (GODZIP Foundry, TOOLS) and batch modes. | OP (GUI); ANY (batch) | `presets/visualizer_modes/` | 11 tests; Visualizer_Preset_Repair.md |
| `tools/regenerate_visualizer_shipped_presets.py` | Validates or regenerates the repo-local shipped preset artifacts. | ANY | `--check` none | `test_visualizer_preset_tree.py` |

## 7. Transitions

| Path | What it does and how to run it | Who | Out | Tests / docs |
|---|---|---|---|---|
| `tools/transition_contact_sheet.py` | Deterministic transition frames drawn by the native core (`tools/native_transition_capture.py`, no window). Render on personal wallpapers; keep seen candidates. | ANY | layout `transitions/<effect>/contact_sheet` | tests import its fixtures; Transitions.md |
| `tools/bubble_particle_brightness_probe.py` | Bubble ambient brightness through the retained hidden native capture route. | ANY / hidden native | layout `visualizers/bubble/brightness` | `test_bubble_particle_brightness_probe.py`, `test_bubble_ambient_parameter_wiring.py`, `test_native_bubble.py` |
| `tools/native_transition_capture.py` | The native capture the media tools use: `NativeTransitionCapture` has `TransitionCapture`'s face but draws the product's own frame, the native background layer in the process's hidden host, its run's clock held at each progress. | ANY | none (callers write) | the transition tests that capture (`test_qtquick_beam.py` and siblings); `transition_contact_sheet.py`, `release_media.py` |
| `tools/tool_backend.py` | How every tool and the test process start the Quick backend (a module, no CLI): the product's own start, with the pipeline cache files in `.artifacts/scratch/pipeline_cache`, started afresh past 16 MB |  |  |  |
| `native/core/python/transition_references.py` | The cached Python transition and background references the four proof checks read: entries keyed by a digest of what each frame is made of, a missing or changed entry refused with the case named. | ANY | the cache `D:\Temp\Scratch\SRPSS\fast_proof\transition_references\<check>\` | `transition_route_check.py`, `fullscreen_pass_check.py`, `background_layer_check.py`, `backdrop_pyramid_check.py`; proof guide section 3 |
| `tools/qtquick_render_node_smoke.py` | Production-shaped threaded Qt Quick lifecycle smoke. Opens windows; the tests drive it. | OP (tests: ANY) | layout | 6 tests; Transitions.md |
| `tools/gl_error_policy.py` | Turns PyOpenGL's per-call error checking off for a tool that measures or replays a production cost; called before `OpenGL.GL` is first imported. The product loads no PyOpenGL. | LIB | none | `test_gl_error_policy.py` |
| `tools/gl_object_ledger.py` | Live GL object names per kind (textures, buffers, VAOs, FBOs, renderbuffers, queries, programs, shaders, syncs): a leak and first-frame-allocation detector. Importable; no CLI. | LIB | none | none |
| `tools/release_media.py` | Registry-derived showcase WebPs through production offscreen owners (README and release media). One showcase per new or reworked effect; review it yourself. | ANY | `assets/webp/trans`, `assets/webp/viz` (product assets, not evidence) | `test_release_media.py`; [Release_Media.md](Release_Media.md) |
| `tools/overhead_baseline.py`, `tools/conventions_identity.py` | Transition cost and identity: see sections 4 and 5. | | | |

## 8. Evidence and capture (widgets, surfaces, Guided Setup, product assets)

Hidden-host captures render real pixels with no window (offscreen QPA, `QT_QPA_FONTDIR=C:/Windows/Fonts`, or the
hidden product host that calls the product's Quick graphics configuration). Anything that opens one real Quick
window is operator-only (probes never show visible windows).

| Path | What it does and how to run it | Who | Out | Tests / docs |
|---|---|---|---|---|
| `tools/studio_material_capture.py` | Offscreen software capture of the Visualizer Studio shell over a varied backdrop. | ANY | layout `studio/...` (`--out` through `artifact_paths.evidence_arg`) | none |
| `tools/expanded_visualizer_evidence.py` | Expanded Visualizer evidence: digests, the ordinary round trip, display-wide renders; owns `HiddenDisplayHost` (37 test files import the module, 14 of them the host). | ANY | layout + webp | Expanded_Visualizer plan; Native_Core_P2 docs |
| `tools/expanded_display_styles_evidence.py` | The Fullscreen Visualizer's display styles for a 2D and a 3D framed mode. | ANY | layout (see Harness_Index §1B) | Harness_Index §1B "Fullscreen Visualizer display styles" |
| `tools/song_look.py` | How a visualizer mode hears a song, as one still page. | ANY | layout | `test_song_look.py` |
| `tools/motion_look.py` | Motion as one still page, for a judge who sees only stills: overview, neighbouring frames round the largest jumps, a row and a column of pixels through time, brightness and change as lines. | ANY | layout | `test_motion_look.py` |
| `tools/now_playing_edit_sheet.py` | Now Playing in Fullscreen Edit beside the Media card's own Edit: resize-gesture sheets and `geometry.json`, hidden host. | ANY | layout `visualizers/shared/expanded_now_playing` | Expanded Visualizer plan 1C.3 |
| `tools/card_surface_capture.py` | Every card on a surface material, one at a time, on the production scene, never on screen. The default wallpaper is a path on the operator's machine. | ANY | layout `widgets/card_surfaces` | `test_card_surface_panels.py`; Card_Surface_Materials.md |
| `tools/surface_material_capture.py` | Card surface materials on the production display scene. | ANY | layout `widgets/surface_material` | 6 tests; Card_Surface_Materials.md |
| `tools/ordinary_widget_resize_capture.py` | Fixed retained-card pixels and geometry before/after normalisation. Captures for `--compare` stay lossless PNG in owner scratch. | ANY | layout `widgets/resize_capture` | `test_ordinary_widget_resize_capture.py`; [Ordinary_Widget_Resize_Capture.md](../Guides/Ordinary_Widget_Resize_Capture.md) |
| `tools/ordinary_widget_stack_capture.py` | Fixed-snapshot packing review (reuse the resize harness). | ANY | layout `widgets/stack_capture` | same guide |
| `tools/qtquick_abandonment_issues_smoke.py`, `qtquick_achievement_pulse_smoke.py`, `qtquick_clock_smoke.py`, `qtquick_gmail_smoke.py`, `qtquick_media_smoke.py`, `qtquick_reddit_smoke.py`, `qtquick_weather_smoke.py`, `qtquick_friend_system_stats_smoke.py` | Render that widget's retained states in the native core's hidden host. | OP | layout `widgets/<name>_smoke` | none; Harness_Index, §8.5 |
| `tools/settings_native_corners.py` | The real Windows Settings or Studio HWND over controlled light/dark native backgrounds. Shows a real window. | OP | layout `settings` | `test_settings_native_corner_analysis.py`; Settings_Theme_Architecture.md |
| `tools/onboarding_preview_foundry.py` | Builds the deterministic Guided Setup preview assets without showing a window. Writes product assets; MSAA jitter is accepted; keep same-picture files, no manual restore before `--assemble-manifest`. | LEAD | `ui/assets/onboarding/source` (product assets, then `regen_qrc`) | 21 tests; Guided_Setup.md |
| `tools/usu_scenes.py` | The operator's Usu scenes for transition media: every `assets/usu/scenes/UsuScene<N>.png` (Windows-local, never bundled), their mean luma, and the next dark and bright pair in the cycle. | LIB | none | `onboarding_preview_foundry.py`, `release_media.py`; `test_usu_scenes.py` |
| `tools/onboarding_sheet_previews.py` | Cuts Guided Setup widget previews out of an operator screenshot sheet. | LEAD | `ui/assets/onboarding/source` | `test_artifact_paths_contract.py`; Guided_Setup.md |
| `tools/visualizer_capture_core.py`, `tools/visualizer_capture_studio.py` | Operator GUI (`PY tools/visualizer_capture_studio.py`) over `release_media.py`; the core orchestrates it. | OP (GUI) | the chosen folder; `assets/temp` until one is chosen | `test_capture_studio_wallpaper.py`, `test_capture_studio_orbit.py`, `test_capture_studio_vulkan_gpu.py`, `test_artifact_paths_contract.py` |
| `tools/convert_svg_to_png.py` | SVG to transparent PNG with Qt. `SOURCE_DIR [--output DIR] [--size 64] [--keep-svg]`. | ANY | `--output` (product assets) | |
| `tools/convert_weather_svgs.py`, `tools/download_weather_icons.py` | One-off weather-icon convert/fetch helpers (no flags). `download_weather_icons` uses the network. | OP | weather icon assets | |
| `tools/srpss_border_studio.py`, `tools/srpss_border_core.py` | Border Studio: drag-and-drop GUI that converts images to frame-preserving animated WebP borders. |showcase|closeups]`; the core is the converter. Full size first, lossless WebP first at each size when it fits the cap, then lossy, shrinking last (20 Dec: a 90 % start resampled every output). Its other two pages are the Showcase and the Close-ups (next row); Godzip Foundry has a card for each (Showcase Maker, Preset Close-ups). | OP | beside the inputs / chosen folder | `test_artifact_paths_contract.py`, `test_border_studio_sharpness.py` |
| `tools/showcase_songs.py` | Collects the songs that play, with their covers, for the release showcase (reads what Windows says is playing; plays nothing, presses nothing). Kept in `D:/SRPSS_Keep/Showcase Songs`, never in Git. | ANY | `test_showcase_songs.py` |
| `tools/showcase_core.py`, `showcase_page.py`, `showcase_match.py`, `showcase_data.py`, `showcase_text.py`, `showcase_headlines.py`, `showcase_subjects.py`, `showcase_subject_editor.py`, `showcase_session.py`, `showcase_previews.py`, `showcase_closeups.py`, `showcase_authored.json` | A release's top picture by itself: Border Studio's Showcase page, or `PY tools/showcase_core.py propose [--layouts 2 4 6 wide \| --count 12] [--seed N]`, `make [--shots FILE \| --layouts...] [--also KEY...] [--label NAME] [--webp]`, `webp --show FOLDER`. | OP (page), ANY (`make`) | layout `media/showcase`, `media/showcase_closeups` | `test_showcase_core.py`, `test_showcase_data.py`, `test_showcase_text.py`, `test_showcase_page.py`, `test_showcase_closeups.py` |

## 9. Themes, settings and foundries

| Path | What it does and how to run it | Who | Out | Tests / docs |
|---|---|---|---|---|
| `tools/profile_copy.py` | A tool's view of the operator's settings profile. | LIB | owner scratch | `test_live_check_display_guard.py`, `test_d1_run.py`, `test_visualizer_live_check.py` |
| `tools/settings_borderless_capture.py` | Borderless Settings captures and the off-identity compare. | ANY | layout `settings/borderless_settings` | none (lab tool, not imported by product code) |
| `tools/settings_preparation_capture.py` | Pictures of the strip Settings shows while Visualizers are prepared ahead. | ANY | layout `settings/shader_strip` | none (lab tool, not imported by product code) |
| `tools/visualizer_preparing_capture.py` | Pictures of a Visualizer's card while its pipelines are still being made. | GPU | layout `visualizers/shared/preparing_on_the_card` | none (lab tool, not imported by product code) |
| `tools/settings_reverse_split.py` | The one operator command that downgrades a profile: reverses the v3 owner-file layout to the one-file `settings_v2.json`, writing the image atomically and only then removing the v3 files. | OP (destructive on the real profile; ANY on a copy with `--base`) | `settings_v2.json` in the profile | `test_settings_callers_slice4b.py` |
| `tools/ship_theme.py`, `tools/shipped_themes.py` | Takes a theme the Theme Studio exported into `themes/`, with the pack's name, ID and file name. | LEAD | `themes/` | `test_ship_theme.py` |
| `tools/theme_legibility.py` | Every text role of a theme pair against what it is composed over, on its material. | ANY | `--json` | `test_theme_material_legibility_contract.py` |
| `tools/foundry_local_state.py` | What a tool with a window remembers between two starts: one small JSON per tool in this checkout's `.godzip_foundry/` (ignored by Git and GODZIP), written whole or not at all, nothing for no change. | LIB | `.godzip_foundry/` | `godzip_foundry.py`, `visualizer_capture_core.py`; `test_godzip_foundry_core.py` |
| `tools/foundry_chrome.py`, `tools/godzip_foundry_theme.py`, `tools/godzip_themes/` | Shared frameless chrome and appearance picker for the standalone Foundry tools; the Settings-theme bridge; the frozen themes. | LIB / data | none | `test_surface_opacity_adjust.py` |
| `tools/godzip_foundry.py`, `godzip_foundry_core.py`, `godzip_foundry_widgets.py`, `godzip_logzip_retention.py`, `godzip_script_runner.py` | GODZIP Foundry: Git-aware manifest ZIP create/apply/debris review, DIFF tab, CMD tab, LOGZIP retention, PULL tab. | OP (GUI); the core is importable | GODZIP archives; `.deleteme` for explicit debris moves; `logs/evidence_chest` LOGZIPs | `test_godzip_foundry_core.py`, `test_godzip_foundry_linux_run.py`, `test_godzip_wsl_keyring_unlock.py` (Linux), `test_godzip_foundry_script_runner.py` |
| `tools/default_settings_editor.py`, `tools/defaults_foundry_core.py` | GUI for the canonical Normal and Dashboard defaults and its transaction helpers. | ANY (`--smoke-test`); OP (GUI, writes defaults) | the defaults owner | `test_default_settings_editor.py`, `test_defaults_projection.py`; [Defaults_Guide.md](../Guides/Defaults_Guide.md) |
| `tools/check_defaults_authority.py` | Fail-fast audit of canonical defaults ownership. | ANY | stdout | `test_defaults_schema_authority.py` |
| `tools/settings_window_probe.py` | Records every top-level window this process creates while Settings opens (WinEvent hook; the dialog is visible). | OP | `--out` | Harness_Index §8.3 |
| `tools/settings_border_experiment.py` | Lab tool: renders the real offscreen `SettingsDialog` on one populated page for catalogue-picked themes in three border variants made from modified `.srappearance` files through the production writer and `themes_directory=`. | ANY (offscreen, never shown) | `.artifacts/evidence/settings/border_experiment/` | none |
| `tools/flicker_test.py` | Settings-dialog flicker reproduction and constructor-phase isolator (opens windows). | OP | stdout | `test_settings_dark_qss_retirement_contract.py` |
| `tools/winprobe_observer.py` | External Win32 window/foreground observer for flicker investigations. | OP | `--out` | Harness_Index |

## 10. Tests and static checks

| Path | What it does and how to run it | Who | Out | Tests / docs |
|---|---|---|---|---|
| `tests/run_chunked.py`, `tools/impacted_tests.py` | See section 1. | | | |
| `tools/test_durability_audit.py` | High-signal audit for accidental brittleness in the suite (read-only). | ANY | stdout | `test_test_suite_durability.py`; Guides/Test_Durability.md |
| `tools/test_oracle_review.py` | Review-only scanner for brittle source oracles and operator-intrusive tests. | ANY | stdout | `test_test_oracle_review.py` |
| `tools/default_pin_scan.py` | Lists test assertions that may copy today's canonical defaults. | ANY | stdout | `test_default_pin_scan.py` |
| `tools/check_ui_parity.py` | Static parity checks for Settings UI widgets. See Candidates. | ANY | stdout | |
| `tools/pytest_qt_noenv.py` | Opt-in `QApplication` fixture: `-p tools.pytest_qt_noenv` for focused GL tests that own their storage. | LIB | none | 3 tests; TestSuite |
| `tools/qt_garbage_census.py` | Which Qt objects only Python's collector would end, where each was made and what holds it. | ANY | the named JSON | `test_qt_objects_end_on_their_thread.py`; Harness_Index; R-318 |
| `tests/studio_worker_probe.py` | Test-only helpers for Studio clip-worker lifetime: `-m tests.studio_worker_probe clip SETTINGS OUTPUT SECONDS \| parent READY_FILE [unbound] \| suspended READY_FILE [unbound]`. | LIB (tests) | `.ready` file | `test_studio_worker_lifetime.py` |

## 11. Linux (development, Debian WSL2 and CI; software rendering proves correctness, never performance)

Actual tool capabilities below; Linux native artifact and DEB/AppImage/Flatpak work is in `Linux_Plan.md` §2.
WSL testing and isolated source staging: `Docs/Guides/Linux_Guide.md` §10. Windows paths/jobs never depend on WSL.

| Path | What it does and how to run it | Who | Out | Tests / docs |
|---|---|---|---|---|
| `scripts/linux/wsl_provision.sh` | Provisions the Debian WSL2 test lane as root, idempotently (packages, Vulkan through Mesa's dozen, OpenGL on the GPU). | ANY (WSL) | the WSL install | Linux_Guide section 10 |
| `tools/linux_build.py` | Builds the Linux Dashboard product, the only Linux product (Nuitka standalone folder, installer, tarball). On the GitHub Ubuntu runner (`linux-build.yml`); `--dry-run` prints the Nuitka command only. | GH | `release/linux/` | `test_linux_build.py`, `test_build_linux_declarations.py`, `test_build_linux_product_proof.py` |
| `scripts/linux/build.sh` | Shell front for it: `[--output DIR] [--jobs N] [--dry-run]`; needs `.venv-linux` from `setup.sh --system-deps --build`. | GH | as above | Linux_Guide.md |
| `scripts/linux/build_from_windows.ps1` | Triggers the Linux workflow for a pushed branch, follows it, and downloads the tarball, DEB and AppImage together (all three checked before any moves). | LEAD | `-OutDir`, `-OutDir\deb-debian13`, `-OutDir\appimage`; receipts in `.artifacts/evidence/build/linux_packages/` | Linux_Guide.md, `test_build_linux_dashboard_contract.py` |
| `scripts/linux/setup.sh` | Creates `.venv-linux`, installs the pinned requirements, compiles the Qt resource packs. | GH / Linux dev | `.venv-linux` | Linux_Guide.md |
| `tools/linux_headless.py` | Shared Linux headless launch environment (Xvfb start, Mesa GL 4.6 override, `require_linux`) and the profile seeding script. | LIB | none | `test_linux_build.py` |
| `tools/linux_pytest.py` | pytest under private Xvfb with the 4.6 Core override. | ANY (Linux) | `logs/` | Linux_Compatibility.md |
| `tools/linux_run_headless.py` | Runs SRPSS headless on Linux (Xvfb + Mesa), captures screenshots and log findings. | ANY (Linux) | layout `display/linux_headless` | Linux_Guide.md |
| `tools/linux_smoke_dist.py` | Installed frozen Linux smoke on isolated Xvfb: carried native identity/Qt origins and payload hashes, clean trace with native draw/swap and background transition observations, detailed framebuffer, clean `/s` exit and `/c` liveness. | GH | layout `display/linux_smoke_dist` | `test_build_linux_declarations.py`, `test_build_linux_product_proof.py` |
| `tools/linux_xvfb_hotplug_churn.py` | The unmodified app on Xvfb/Mesa with RandR monitors: add and remove the second monitor, report each generation's reveal latency and memory. Not Windows evidence (R-96). | ANY (Linux) | layout `display/linux_hotplug_churn` | Linux_Guide.md |
| `tools/visualizer_replay/eb_shaft_mesa_compile.py` | EB shaft shader link gate on Mesa/EGL, no Qt or OpenGL Python modules. | ANY (Linux) | stdout | EB Investigation |

## 12. Migration and one-off tools

| Path | What it does and how to run it | Who | Out | Tests / docs |
|---|---|---|---|---|
| `tools/artifact_migration.py` | One-off: moves the pre-layout flat evidence (and `logs/evidence_chest`) into the evidence layout and rewrites references. | LEAD | the layout | `test_artifact_migration.py` |
| `tools/settings_migration_audit.py` | Pre-migration against current settings-defaults completeness and diff. | ANY | stdout | `test_settings_defaults_completeness.py` |
| `scripts/cutover_python314.ps1`, `scripts/python314_runtime.ps1` | **Destructive** CPython 3.14 cutover: deletes the repository `.venv` with no backup, reinstalls pinned dependencies, validates the ABI, optionally uninstalls 3.11. | OP | `.venv` | `test_python314_migration_contract.py`; Python314_Cutover.md |

## 13. Probes (one question each; operator hardware, real windows or network)

| Path | What it does and how to run it | Who | Out | Tests / docs |
|---|---|---|---|---|
| `tools/cursor_exit_native_harness.py` | Native reproduction of "the cursor keeps its changed shape after exit" (windows, real pointer). | OP | stdout | `test_qtquick_exit_native_arrow.py`; Contracts.md |
| `tools/cursor_exit_observer.py` | What Windows itself shows as the cursor while the saver exits (windowless observer). | OP | layout `input/cursor_exit` | `test_cursor_exit_observer.py` |
| `tools/hardware_ingress_validator.py` | U-05 hardware ingress validation of a launched Dashboard. | OP | layout `input/hardware_ingress` | |
| `tools/media_key_reality_harness.py`, `media_key_matrix_harness.py`, `media_key_matrix_compare.py` | Media/key routing investigations for Dashboard: observer-backed reality harness; the matrix harness; and the compare runner. | OP | layout `media/` | |
| `tools/gsm_tc_spotify_video_probe.py` | Standalone Spotify GSMTC live-thumbnail cadence probe. | OP | stdout/frames | |
| `tools/steam_followed_g0_probe.py` | Read-only Steam followed-games feasibility probe (network): `--probe \| --news-probe` (one required). Never a live-network test. | OP | stdout | `test_steam_games_followed_g0.py` |
| `tools/feed_probe.py` | Native feed probe for CUSTOM addresses and the shipped NEWS publishers (network). | OP | `--json` | Feeds.md |
| `tools/system_stats_s0_probe.py` | Non-product System Stats S0 source measurement. | OP / LEAD | `--out` | System_Stats_Widget.md |
| `tools/reddit_helper_task_harness.py` | The Reddit helper's Windows Task Scheduler contract. No live Reddit; the actions touch Task Scheduler and ACLs. | OP | stdout | `test_reddit_helper_task_harness.py` |

## 14. Labs and archive (`tools/labs/`; sidecars, never imported by production)

Lab gates and plans: [Docs/Historical_Work/Waveform_Ribbon_Lab_Plan.md](../Historical_Work/Waveform_Ribbon_Lab_Plan.md),
[Ribbon_Path.md](Ribbon_Path.md), [Bubble_Gradient.md](Bubble_Gradient.md),
`Docs/Guides/Visualizer_Labs.md`. All render offscreen: ANY.

| Path | What it does and how to run it | Out | Tests |
|---|---|---|---|
| `tools/labs/waveform_ribbon_lab.py` | Waveform Ribbon scene lab (world-first floor, waveform, distance mist). | layout | `test_waveform_ribbon_lab.py` |
| `tools/labs/waveform_ribbon_targets.py` | WR-00 target table for the approved board; measurement only. | layout | `test_waveform_ribbon_targets.py` |
| `tools/labs/waveform_ribbon_preflight.py` | WR-00 reference custody and projection fixtures. | layout | `test_waveform_ribbon_preflight.py` |
| `tools/labs/waveform_ribbon_music_bakeoff.py` | Audio-synchronised full-reactivity comparison on recorded PCM. | layout | |
| `tools/labs/waveform_ribbon_reactivity.py`, `waveform_ribbon_recorded_input.py`, `ribbon_lighting.py`, `render_target.py` | Lab-only deterministic sources and head dynamics; the adapter over the recorded-PCM authority; optical reduction of ribbon history; the shared context-owned offscreen target. | none | `test_waveform_ribbon_reactivity.py`, `test_ribbon_lighting.py` |
| `tools/labs/ribbon_frame_probe.py`, `ribbon_path_probe.py` | Early WR probes: CPU width-frame cards `[--output DIR]`; WR-01a CPU geometry `[--output DIR]`. See Candidates. | layout | |
| `tools/gl_reference/` | The old Python OpenGL drawing stage: the scene target, its passes, Waveform's scene, the link helper (`gl_resources`) and the offscreen context. | none | `test_product_imports_no_pyopengl.py` |
| `tools/labs/extruded_bubble_lab.py` | EB composition lab (section 4A primitives per operator mock, beside the mocks). No argparse. | `Docs/Reference/Extruded_Bubble/` target paths | |
| `tools/labs/extruded_bubble_references.py` | Resolves the current EB target paths from their sole asset registry, before GL. Library. | none | `test_extruded_bubble_references.py` |
| `tools/labs/extruded_bubble_ice_stage.py` | Extruded Bubble's ice on bubbles put where they show it, in one moment of a recorded song's water, through the product's own route. | layout | |
| `tools/labs/concrete_rain/motion.py`, `cost.py` | Concrete Rain in motion over recorded songs, through the product's own route. | scratch, layout | |
| `tools/labs/concrete_rain/songs.py`, `charts.py` | What the mode hears of a recording, tick by tick, and its runtime played over it; line charts. Libraries. | scratch | `test_concrete_rain_mode.py` |
| `tools/labs/concrete_rain/native_lab.py`, `lab.py` | One frame from numbers written on the command line, with what marching and each pass cost, for judging a still; the first OpenGL look lab. See each file's head. | layout | |
| `tools/baselines/`, `tools/godzip_themes/` | Data, see sections 4 and 9. `tools/onboarding_sources/` (MEGASHEET.png, Visualizers.png) is git-ignored, exists only in the main checkout and is the operator's input to `onboarding_sheet_previews.py`. | | |

## 15. Product entry points that act as tools, and runnable modules elsewhere

| Path | Use |
|---|---|
| `main.py`, `main_dashboard.py` | The product. RUN diagnostics: `--debug/-d --verbose/-v --perf --usage --handle-attribution --viz --geo --life --cache --steam --feeds --noupdates --set --fresh --frame-trace --gui-stall-stacks` (the last needs `--frame-trace`). `--smp` opens the gate of the music player in development, from source only (`core/smp.py`); nothing is visible behind it yet. Bounded runs: `--exit-after SECONDS /s` (RUN only; the product's own terminal path) and `--only-display INDEX` (one screen, numbered as the logs number them). `--log-dir=DIR` redirects logs (a CLI argument, never an environment variable). `tools/d1_run.py`, `tools/run_matrix.py` and `tools/visualizer_live_check.py` wrap these. Contracts: Harness_Index §1B, §10. |
| `main_diagnostic.py` | The dedicated Diagnostic product entry (own per-user diagnostic log root; excluded from `run_matrix`). |
| `.github/workflows/windows-build.yml`, `linux-build.yml`, `native-module.yml`, `audio-module.yml` | The only build paths; driven by `tools/github_remote_build.py` / `scripts/linux/build_from_windows.ps1`. |
| `.github/workflows/audio-search.yml` | No build path: the search in damaged files of the audio core, started by hand (`gh workflow run`). |
| `tests/test_build_linux_dashboard_contract.py` | The Linux Dashboard's build selection (with `tests/test_build_linux_dashboard_remote_preflight_contract.py` for its remote pre-flight). |
| `tests/_*.py` (`_display_manager_doubles.py`, `_gl_test_utils.py`, `_invisible_windows.py`, `_settings_context_stub.py`, `_feed_transport_cancel_probe.py`, `_network_stall_harness.py`, `_qt_exit_tripwire_probe.py`, `_msaa_render_noise.py`, `_visualizer_frozen_settings.py`, `_visualizer_presentation.py`, reference-form modules) | Test infrastructure the rules point agents at: shared doubles, windows that stay out of each other's way (opacity 0, transparent for input, tool window), frozen settings. Not commands. |

## Candidates to retire

Which of these are retired is the lead's decision (useful tools and labs that add no product overhead stay). Evidence is
what a grep of `tests/`, `Docs/` (outside the historical-bug entries and audit snapshots), `.github/` and other tools
found on 12 Nov 2026, counting an import or a path mention as a caller. "Newer" names the tool that does the job now.

| Tool | Evidence it is dead or superseded | Newer / keeper | Confidence |
|---|---|---|---|
| `tools/convert_weather_svgs.py`, `tools/download_weather_icons.py` | One-off weather-icon helpers; only `test_artifact_paths_contract.py` (an unrouted-writer list) and nothing else mentions them; `convert_weather_svgs` repeats `convert_svg_to_png`. | `tools/convert_svg_to_png.py` | medium |
| `tools/SRPSS_R80_ABC_Runner_GUI_v2.py` | GUI front for the R-80 oracle; no test and no tool or doc caller; the CLI `visualizer_switch_abc_harness.py auto/score/classify` does the same job and has a test. | `tools/visualizer_switch_abc_harness.py` | medium |
| `tools/gc_gen2_attribution_harness.py`, `tools/viz_logical_gil_contention_harness.py` | Attribution for the closed P0 Visualizer hitch; no test; the lesson is recorded (GIL-held C calls); the live check reports the GIL share and `--usage` the sampler cost. | `visualizer_live_check.py`, `--usage` | medium |
| `tools/check_ui_parity.py` | Static Settings-UI parity scan; no test and no caller; real-dialog tests replaced stub-host checks. | tests that open the real `SettingsDialog` | medium |
| `tools/extruded_bubble_source_audit.py` | Read-only diagnostic whose violations were its documented purpose; EB is accepted; no test, only TestSuite notes. | `visualizer_replay/extruded_bubble_forensics.py` | low (documented as a diagnostic) |
| `tools/visualizer_replay/cadence_parity.py`, `eb_collision_probe.py`, `eb_chain_population_probe.py`, `extruded_bubble_coverage_probe.py`, `extruded_bubble_held_bands.py`, `extruded_bubble_traces.py` | EB/Bubble one-question probes with no test; mentioned only in Harness_Index's forensic list and the EB investigation record; EB is accepted ("reused only when a concrete regression is reopened"). | `extruded_bubble_forensics.py`, `bubble_response_comparison.py` | low |
| `tools/labs/ribbon_frame_probe.py`, `ribbon_path_probe.py` | Early WR-01a probes (CPU cards) from before the production Waveform mode; no test; `Ribbon_Path.md` only. | `tools/labs/waveform_ribbon_lab.py` | low |
| `tools/qtquick_*_smoke.py` for Abandonment, Achievement Pulse, Clock, Gmail, Media, Reddit, Weather, Friend/System Stats (8 tools) | No test; each opens a real window; the hidden `card_surface_capture` and `surface_material_capture` render the same cards without one (`ordinary_widget_resize_capture` shows a real window: lead only). Keep while retained-state sheets are wanted. | hidden captures in section 8 | low |
| `tools/hardware_ingress_validator.py`, `media_key_reality_harness.py`, `media_key_matrix_harness.py`, `media_key_matrix_compare.py` | Four overlapping U-05 harnesses (same scenarios, same flags); no test and no doc. | one of them, the lead's choice | low |
| `tools/native_schema_check.py` | Spectrum-only native schema parity that `native/core/python/packet_reader_check.py`'s `parity` round repeats through the C++ reader (its docstring says "as tools/native_schema_check.py"); no test imports it; the Python half is covered by `test_native_packet_reader_sources.py`. | `packet_reader_check.py` | low |
| `tools/artifact_migration.py` | One-off move of the pre-layout flat folders (has a test); retire once the lead confirms `plan`/`refs` report nothing left. | the layout owner | low |
| `tools/settings_migration_audit.py` | Its default reference tree `deleteme/PreSettings` is not in git; only the library function `resolvable_key_gaps` is used (by a test). | keep the function, retire the CLI | low |
