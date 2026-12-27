"""Linux Dashboard product selection and isolation (no Linux toolchain or GitHub run required).

These checks run on Windows too; they ensure the GitHub Remote row selects the real Dashboard entrypoint,
that both Linux products publish different artifacts and that their installed settings stay separate.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.product import DASHBOARD, SCREENSAVER, current_product
from tools import build_runner, linux_build

ROOT = Path(__file__).resolve().parents[1]


def test_linux_nuitka_builds_the_dashboard_entrypoint(tmp_path: Path) -> None:
    dashboard = linux_build.nuitka_arguments(tmp_path / "dashboard", 2)
    assert dashboard[-1] == "main_dashboard.py"
    assert "--output-filename=srpss-dashboard" in dashboard
    assert any(arg == "--include-data-dir=presets=presets" for arg in dashboard)
    assert f"--report={tmp_path / 'dashboard' / 'nuitka-report.xml'}" in dashboard
    assert all("-linux" not in arg for arg in dashboard if arg.startswith("--output-filename="))
    assert not hasattr(linux_build, "PROFILES")  # the Dashboard is the one Linux product


def test_linux_dashboard_appears_only_as_a_github_remote_job(tmp_path: Path, monkeypatch) -> None:
    # Every Linux product run names the accepted native module run it carries (read from the staged manifest).
    monkeypatch.setattr(build_runner, "_linux_native_run_id", lambda _root: "4242")
    native = ["-NativeRunId", "4242"]
    assert "linux_dashboard" not in {job.key for mode in ("normal", "venv")
                              for job in build_runner.jobs_for_mode(mode, tmp_path)}
    jobs = {job.key: job for job in build_runner.jobs_for_mode("github", tmp_path)}
    assert "linux_screensaver" not in jobs          # the Linux Screensaver is never built (operator, 20 Dec)
    assert jobs["linux_dashboard"].expected_artifact.name.endswith("-linux-dashboard-x86_64.tar.gz")
    assert jobs["linux_dashboard"].default_selected
    commit = SimpleNamespace(branch="main", sha="a" * 40)
    pinned = build_runner.PreflightResult(remote_commit=commit)
    assert build_runner._job_arguments(jobs["linux_dashboard"], pinned) == [
        "-Profile", "dashboard", *native, "-Branch", "main", "-Commit", "a" * 40,
    ]
    assert build_runner._job_arguments(jobs["linux_dashboard"], build_runner.PreflightResult()) == [
        "-Profile", "dashboard", *native]


def test_dashboard_frozen_executable_resolves_its_own_settings_profile(monkeypatch) -> None:
    main = sys.modules["__main__"]
    original_file = getattr(main, "__file__", None)
    try:
        monkeypatch.setattr(main, "__file__", "/srv/runtime/app", raising=False)
        monkeypatch.setattr(sys, "argv", ["/home/test/.local/opt/srpss-mc/srpss-dashboard", "/s"])
        assert current_product() is DASHBOARD
        monkeypatch.setattr(sys, "argv", ["/home/test/.local/opt/srpss/srpss-screensaver", "/s"])
        assert current_product() is SCREENSAVER
        monkeypatch.setattr(sys, "argv", ["/home/test/projects/srpss-dashboard/src/main.py", "/s"])
        assert current_product() is SCREENSAVER  # repo folder names are not product identities
    finally:
        if original_file is None:
            delattr(main, "__file__")
        else:
            setattr(main, "__file__", original_file)


def test_the_linux_install_script_has_its_executable_desktop_entries_and_uninstall() -> None:
    dashboard = linux_build.install_script()
    for binary, script in (("srpss-dashboard", dashboard),):
        assert f'APP="{binary}"' in script
        assert 'PREFIX="$HOME/.local/opt/$INSTALL_ID"' in script
        # The launcher link is staged transactionally beside its target (rolled back on failure).
        assert 'prepare_target "$BIN/$APP"' in script and 'ln -s -- "$PREFIX/$APP" "$PREPARED"' in script
        assert '"$APP:$APP_LABEL:/s"' in script
        assert '"$APP-settings:$APP_LABEL Settings:/c"' in script
        assert '$APPS/$id.desktop' in script
        assert "__APP_" not in script and "__RUN_MODE__" not in script
    assert "SRPSS Dashboard" in dashboard


def test_workflow_and_dispatch_have_distinct_linux_artifact_authorities() -> None:
    workflow = (ROOT / ".github/workflows/linux-build.yml").read_text(encoding="utf-8")
    dispatcher = (ROOT / "scripts/linux/build_from_windows.ps1").read_text(encoding="utf-8")
    assert "--profile" not in workflow  # the Python tools build the one product
    assert "srpss-linux-dashboard" in workflow and "screensaver" not in workflow.lower()
    assert "SRPSS-*-linux-dashboard-x86_64.tar.gz" in workflow
    assert "profile: dashboard" not in workflow and "default: dashboard" in workflow
    # The dispatcher passes the profile as a workflow input with a run token, finds its run by that token, and
    # reads the workflow from the exact remote commit it dispatches (the tag route is gone).
    assert "ValidateSet('dashboard')" in dispatcher and "'screensaver'" not in dispatcher
    assert "'-f', \"profile=$Profile\"" in dispatcher and "'-f', \"token=$token\"" in dispatcher
    assert "'--json', 'databaseId,displayTitle'" in dispatcher and "displayTitle -like \"*$token*\"" in dispatcher
    assert "'srpss-linux-dashboard'" in dispatcher
    assert "\"$($remoteSha):.github/workflows/linux-build.yml\"" in dispatcher


def _workflow_jobs(workflow: str) -> dict[str, dict]:
    """The workflow's job graph by its indentation (no YAML library ships with the project): each job's ``needs`` and
    ``container`` scalars, its named steps in order and its own text."""
    jobs: dict[str, dict] = {}
    current: dict | None = None
    in_jobs = False
    for line in workflow.replace("\r\n", "\n").split("\n"):
        if not line.strip() or line.lstrip().startswith("#"):
            if current is not None:
                current["text"] += line + "\n"
            continue
        if not line.startswith(" "):
            in_jobs = line.rstrip() == "jobs:"
            current = None
            continue
        if not in_jobs:
            continue
        if line.startswith("  ") and not line.startswith("   ") and line.rstrip().endswith(":"):
            current = jobs.setdefault(line.strip()[:-1], {"steps": [], "text": ""})
            continue
        if current is None:
            continue
        current["text"] += line + "\n"
        if line.startswith("    ") and not line.startswith("     ") and ":" in line:
            key, _, value = line.strip().partition(":")
            if key in ("needs", "container", "runs-on") and value.strip():
                current[key] = value.strip()
        stripped = line.strip()
        if line.startswith("      - name:"):
            current["steps"].append(stripped[len("- name:"):].strip())
    return jobs


def test_one_payload_fans_out_to_the_deb_and_appimage_and_all_three_arrive_together() -> None:
    """Operator, 9 Dec: the Build Runner's Linux build makes the DEB and AppImage, and they reach gitpack together."""
    workflow = (ROOT / ".github/workflows/linux-build.yml").read_text(encoding="utf-8")
    dispatcher = (ROOT / "scripts/linux/build_from_windows.ps1").read_text(encoding="utf-8")
    graph = _workflow_jobs(workflow)
    assert list(graph) == ["start", "audio", "build", "deb", "deb-install"]
    build, deb, install = (graph[name]["text"] for name in ("build", "deb", "deb-install"))
    assert workflow.count("tools/linux_build.py") == 1 and "tools/linux_build.py" in build    # compiled once
    assert "for layout in deb appdir" in build and "tools/linux_package_stage.py" in build
    assert "tools/linux_appimage_package.py" in build and "tools/linux_appimage_extract.py" in build
    assert "--launcher build/packages/appimage-extracted/AppRun" in build
    # The DEB's dependencies are read on its named baseline, then it installs on a clean one before the run passes.
    assert graph["deb"]["needs"] == "build" and graph["deb"]["container"] == "debian:trixie"
    assert "tools/linux_deb_dependencies.py" in deb and "tools/linux_deb_package.py" in deb
    assert graph["deb-install"]["needs"] == "deb" and graph["deb-install"]["container"] == "debian:trixie"
    # The app's own sounds: from the audio workflow for the same commit, placed before the one compile. It leaves jobs out,
    # which would keep back everything behind it: every job from there on says in full when it runs. Both modules come by the
    # ID of a run, through the one tool that holds them against their digests, and by no other road.
    assert graph["build"]["needs"] == "[start, audio]" and graph["audio"]["needs"] == "start"
    assert "uses: ./.github/workflows/audio-module.yml" in graph["audio"]["text"]
    assert build.index("place-sound --target audio_module_linux") < build.index("tools/linux_build.py")
    assert build.index("fetch-build --target native_module_linux") < build.index("tools/linux_build.py")
    assert "needs.audio.outputs.run_id" in build and "needs.audio.outputs.digest" in build
    assert "download-artifact" not in build and "github-script" not in workflow
    assert "actions: read" in workflow.split("\njobs:")[0]
    for name, waits_for in (("build", "audio"), ("deb", "build"), ("deb-install", "deb")):
        assert f"if: ${{{{ !cancelled() && needs.{waits_for}.result == 'success' }}}}" in graph[name]["text"]
    assert "Read the linked dependencies and assemble the DEB" in graph["deb"]["steps"]
    for name in ("Install the DEB on a clean Debian 13", "Install the probe's checker (after the package, so it cannot "
                 "satisfy the DEB's Depends)", "Probe the installed launcher"):
        assert name in graph["deb-install"]["steps"]
    assert graph["deb-install"]["steps"].index("Install the DEB on a clean Debian 13") < graph["deb-install"]["steps"].index(
        "Probe the installed launcher")
    assert install.index("./${packages[0]}") < install.index("python3")   # nothing provisioned before the DEB
    assert "run_probe(" in install and "launch_path=Path(f\"/usr/bin/{binary}\")" in install
    for name in ("srpss-linux-dashboard-appimage", "srpss-linux-dashboard-deb"):
        assert f"'{name}'" in workflow
    # The dispatcher refuses a pinned workflow without the packages, and checks all three before moving any.
    assert "$sourceWorkflow.Contains(\"'$artifact-deb'\")" in dispatcher
    assert "$sourceWorkflow.Contains(\"'$artifact-appimage'\")" in dispatcher
    downloads = dispatcher.index("'run', 'download'")
    first_move = dispatcher.index("Move-Item", downloads)
    assert dispatcher.rindex("nothing was moved", 0, first_move) > downloads
    assert "Folder = 'deb-debian13'" in dispatcher and "Folder = 'appimage'" in dispatcher


def test_generated_installers_are_valid_bash_when_available(tmp_path: Path) -> None:
    bash = shutil.which("bash")
    if not bash:
        pytest.skip("bash unavailable (syntax validated in Ubuntu workflow)")
    path = tmp_path / "dashboard.sh"
    path.write_text(linux_build.install_script(), encoding="utf-8")
    assert subprocess.run([bash, "-n", str(path)], check=False).returncode == 0


def test_installing_and_uninstalling_dashboard_preserves_an_older_screensaver_install(tmp_path: Path, monkeypatch) -> None:
    """Actual shell install contract, with tiny test-owned stand-ins rather than a 480 MB Nuitka distribution."""
    bash = shutil.which("bash")
    if not bash or sys.platform == "win32":
        pytest.skip("requires a Linux/POSIX bash for isolated installer execution")
    home = tmp_path / "home"
    home.mkdir()
    data = home / ".local/share"
    env = {**__import__("os").environ, "HOME": str(home), "XDG_DATA_HOME": str(data)}

    def product() -> Path:
        name = linux_build.BINARY
        folder = tmp_path / f"product-{name}"
        folder.mkdir()
        for rel, payload in {
            name: b"stub executable",
            "srpss.png": b"icon",
            "presets/visualizer_modes/bubble/preset_1.json": b"dashboard",
            "themes/theme.srappearance": b"test theme",
            "resources/tutuogg.ogg": b"sound",
            "resources/jedimodeyall.mp3": b"sound",
        }.items():
            file = folder / rel
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(payload)
        (folder / "install.sh").write_text(linux_build.install_script())
        return folder

    dashboard = product()
    # What an older release left behind: a Screensaver install with its launcher and desktop entry.
    older = home / ".local/opt/srpss"
    older.mkdir(parents=True)
    (older / "srpss-screensaver").write_bytes(b"older screensaver")
    (home / ".local/bin").mkdir(parents=True)
    (home / ".local/bin/srpss-screensaver").symlink_to(older / "srpss-screensaver")
    (data / "applications").mkdir(parents=True)
    (data / "applications/srpss-screensaver.desktop").write_text("[Desktop Entry]\n")
    subprocess.run([bash, str(dashboard / "install.sh")], cwd=dashboard, env=env, check=True, capture_output=True)
    assert (home / ".local/opt/srpss/srpss-screensaver").exists()
    assert (home / ".local/opt/srpss-dashboard/srpss-dashboard").exists()
    assert (home / ".local/bin/srpss-screensaver").is_symlink()
    assert (home / ".local/bin/srpss-dashboard").is_symlink()
    assert (data / "applications/srpss-screensaver.desktop").is_file()
    assert (data / "applications/srpss-dashboard.desktop").is_file()
    shared = data / "SRPSS/presets/visualizer_modes/bubble/preset_1.json"
    assert shared.is_file()
    subprocess.run([bash, str(dashboard / "install.sh"), "--uninstall"], cwd=dashboard, env=env, check=True, capture_output=True)
    assert not (home / ".local/opt/srpss-dashboard").exists()
    assert (home / ".local/opt/srpss/srpss-screensaver").exists()
    assert shared.is_file(), "uninstalling Dashboard must not wipe an older Screensaver install's preset tree"


def _native_artifact(root: Path) -> Path:
    """A downloaded native run artifact's layout: the module, its shaders and the run's manifest."""
    payload = root / "release" / "linux" / "native_module"
    (payload / "shaders").mkdir(parents=True)
    (payload / "_srpss_native_core.abi3.so").write_bytes(b"native core stand-in")
    (payload / "shaders" / "scene.spv").write_bytes(b"shader stand-in")
    # Packaging ships what the manifest lists (tools/linux_build.py stage_native_payload), so the stand-in lists both.
    files = {f"release/linux/native_module/{name}": {} for name in ("_srpss_native_core.abi3.so", "shaders/scene.spv")}
    (root / "remote_build_manifest.json").write_text(json.dumps({"github_run_id": "4242", "files": files}),
                                                     encoding="utf-8")
    return root


def test_linux_build_refuses_a_product_without_an_explicit_native_artifact(tmp_path: Path, monkeypatch) -> None:
    """The product carries one validated native run: no artifact or receipt, no build and no product folder."""
    ran = []
    monkeypatch.setattr(linux_build.subprocess, "run", lambda *args, **kwargs: ran.append(args))
    with pytest.raises(SystemExit, match="Explicit validated native artifact is required"):
        linux_build.build(tmp_path, 2, False)
    assert ran == [] and not list(tmp_path.glob("SRPSS-*"))


def _app_sound(repo: Path, commit: str, data: bytes = b"sound module stand-in") -> Path:
    """What ``place-sound`` leaves in the release tree of the runner."""
    import hashlib

    folder = repo / "release/linux/app_sound"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "_srpss_app_sound.abi3.so").write_bytes(data)
    (folder / "remote_build_manifest.json").write_text(json.dumps({
        "target": "audio_module_linux", "commit": "e" * 40, "github_run_id": "77", "github_run_attempt": "1", "files": {
            "release/linux/app_sound/_srpss_app_sound.abi3.so": {"sha256": hashlib.sha256(data).hexdigest()}}}), encoding="utf-8")
    (folder / "product_native_identity.json").write_text(json.dumps({
        "native_commit": "e" * 40, "product_commit": commit, "native_run_id": "77", "native_run_attempt": "1"}), encoding="utf-8")
    return folder


@pytest.mark.parametrize("damage", ["none", "not placed", "another commit", "another file", "another build", "not admitted"])
def test_linux_compiles_only_with_the_module_that_was_admitted_for_its_commit(tmp_path, damage):
    commit = "a" * 40
    if damage != "not placed":
        folder = _app_sound(tmp_path, "b" * 40 if damage == "another commit" else commit)
        if damage == "another file":
            (folder / "_srpss_app_sound.abi3.so").write_bytes(b"planted")
        elif damage == "another build":
            text = (folder / "remote_build_manifest.json").read_text(encoding="utf-8")
            (folder / "remote_build_manifest.json").write_text(text.replace('"77"', '"78"'), encoding="utf-8")
        elif damage == "not admitted":
            (folder / "product_native_identity.json").unlink()
    if damage == "none":
        assert linux_build.app_sound_payload(tmp_path, commit) == folder
    else:
        with pytest.raises(SystemExit, match="LINUX-BUILD"):
            linux_build.app_sound_payload(tmp_path, commit)


def test_linux_build_publishes_the_dashboard_tarball(tmp_path: Path, monkeypatch) -> None:
    """Exercise the real build folder/native placement/publish/tar logic with deterministic stand-ins for Nuitka,
    the native run's validation, the BZip runtime and the packaged probe (each has its own tests). The validated
    native core and its identity are in the payload before the payload check and the probe, and the archive is
    written only after both."""
    from tools import artifact_paths, github_remote_build, linux_product_proof

    def fake_nuitka_run(command, *, cwd, check):
        assert check and cwd == linux_build.REPO
        if "nuitka" not in command:
            assert any(str(arg).endswith("regen_qrc.py") for arg in command)
            return SimpleNamespace(returncode=0)
        output = Path(next(arg.split("=", 1)[1] for arg in command if arg.startswith("--output-dir=")))
        source = command[-1]
        binary = next(arg.split("=", 1)[1] for arg in command if arg.startswith("--output-filename="))
        folder = output / (Path(source).stem + ".dist")
        folder.mkdir(parents=True)
        (folder / binary).write_bytes(f"built:{source}".encode())
        report = Path(next(arg.split("=", 1)[1] for arg in command if arg.startswith("--report=")))
        report.write_text("<nuitka-compilation-report/>", encoding="utf-8")
        return SimpleNamespace(returncode=0)

    def fake_extras(folder: Path):
        (folder / "install.sh").write_text(linux_build.install_script(), encoding="utf-8")

    artifact = _native_artifact(tmp_path / "native_artifact")
    app_sound = _app_sound(tmp_path / "placed", "a" * 40)
    checked_sound = linux_build.app_sound_payload
    monkeypatch.setattr(linux_build, "app_sound_payload", lambda _repo, commit: checked_sound(tmp_path / "placed", commit))
    receipt = tmp_path / "native-run-identity.json"
    receipt.write_text("{}", encoding="utf-8")
    commit = "a" * 40
    validated, checked, probed = [], [], []

    def fake_validate(root, key, native, product_commit, run_id, run_attempt, run_receipt):
        validated.append((root, native, product_commit, run_id, run_attempt, run_receipt))
        assert key == "native_module_linux"
        return {"native_run_id": run_id, "product_commit": product_commit}

    def placed(dist: Path) -> None:
        native = dist / "rendering" / "native"
        assert (native / "_srpss_native_core.abi3.so").read_bytes() == b"native core stand-in"
        assert (native / "shaders" / "scene.spv").is_file()
        assert (native / "remote_build_manifest.json").is_file()
        assert '"native_run_id": "4242"' in (native / "product_native_identity.json").read_text(encoding="utf-8")
        for name in ("_srpss_app_sound.abi3.so", "remote_build_manifest.json", "product_native_identity.json"):
            assert (dist / "core/audio" / name).read_bytes() == (app_sound / name).read_bytes()
        assert (dist / "install.sh").is_file()
        assert not dist.with_name(dist.name + ".tar.gz").exists()        # checked before anything is published

    def fake_notices(dist: Path, output_dir: Path, version: str) -> None:
        # Notices come from this profile's own Nuitka report, before the contract scans the payload.
        assert output_dir == tmp_path / "build" / dist.name.split("-linux-")[1].removesuffix("-x86_64")
        assert version == linux_build._app_version()
        (dist / "third_party_notices").mkdir()
        (dist / "third_party_notices" / "README.txt").write_text("notices", encoding="utf-8")

    def fake_payload_contract(dist: Path, proof: Path) -> None:
        placed(dist)
        assert (dist / "third_party_notices" / "README.txt").is_file()
        checked.append(linux_build.PRODUCT)

    def fake_probe(binary: Path, report: Path) -> dict:
        placed(binary.parent)
        probed.append(binary.name)
        return {}

    monkeypatch.setattr(linux_build.subprocess, "run", fake_nuitka_run)
    monkeypatch.setattr(linux_build, "_write_payload_extras", fake_extras)
    monkeypatch.setattr(linux_build, "bundle_bzip_runtime", lambda dist: {})
    monkeypatch.setattr(linux_build, "write_product_notices", fake_notices)
    monkeypatch.setattr(linux_build, "assert_payload_contract", fake_payload_contract)
    monkeypatch.setattr(github_remote_build, "admit_build", fake_validate)
    monkeypatch.setattr(linux_product_proof, "run_probe", fake_probe)
    monkeypatch.setattr(artifact_paths, "evidence_dir", lambda *parts: tmp_path / "evidence" / "_".join(parts))
    product = linux_build.build(tmp_path, 2, False, native_artifact=artifact, native_run_id="4242",
                                native_run_attempt="1", native_run_receipt=receipt, product_commit=commit)
    assert product.name == f"SRPSS-{linux_build._app_version()}-linux-dashboard-x86_64"
    assert (product / "srpss-dashboard").read_bytes() == f"built:{linux_build.ENTRYPOINT}".encode()
    archive = product.with_name(product.name + ".tar.gz")
    assert archive.is_file() and archive.stat().st_size > 0
    assert validated == [(linux_build.REPO, artifact, commit, "4242", "1", receipt)]
    assert checked == ["dashboard"] and probed == ["srpss-dashboard"]


def test_dashboard_smoke_seeds_an_available_xvfb_display(monkeypatch, tmp_path: Path) -> None:
    """Dashboard's display-2 default must not create a falsely headless one-monitor smoke run."""
    from tools import linux_headless as lh
    from core.settings.display_selection import enabled_monitor_numbers

    assert enabled_monitor_numbers([2], 1) == frozenset()
    assert enabled_monitor_numbers("ALL", 1) == frozenset({1})
    recorded = {}

    def capture(argv, *, cwd, env, capture_output, check):
        recorded["argv"] = argv
        assert cwd == lh.REPO and capture_output and check
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(lh.subprocess, "run", capture)
    lh.seed_profile({"DISPLAY": ":95"}, tmp_path, 4, application="Dashboard")
    script = recorded["argv"][2]
    assert 'settings.set("display.show_on_monitors", "ALL")' in script
    assert recorded["argv"][-2:] == ["Dashboard", "ordinary"]       # the application, then the seed's kind


def test_linux_smoke_failure_includes_child_diagnostics(tmp_path: Path, capsys) -> None:
    """An Xvfb smoke failure must expose logs AND the frozen child's captured output."""
    from tools import linux_smoke_dist

    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / "screensaver_qml.log").write_text("QML trace", encoding="utf-8")
    assert linux_smoke_dist._fail("missing ready marker", logs / "screensaver.log", stdout=b"crash details") == 1
    output = capsys.readouterr().out
    assert "Main log missing" in output
    assert "screensaver_qml.log" in output
    assert "crash details" in output


def test_smoke_does_not_enable_release_logging() -> None:
    """Release profiles remain logging-off; smoke observes actual Xvfb pixels."""
    import inspect
    from tools import linux_smoke_dist

    main_source = inspect.getsource(linux_smoke_dist.main)
    assert "logging.cfg" not in main_source
    assert "_has_rendered_scene" in main_source
    assert "_xvfb_gl46_available" in main_source
    assert "Quick startup display ready" not in main_source


def test_smoke_scene_evidence_rejects_blank_and_nearly_flat_frames(tmp_path: Path) -> None:
    from PIL import Image, ImageDraw
    from tools import linux_smoke_dist

    blank = tmp_path / "blank.png"
    black = tmp_path / "black.png"
    flat = tmp_path / "flat.png"
    scene = tmp_path / "scene.png"
    Image.new("RGB", (480, 270), "black").save(blank)
    Image.new("RGB", (480, 270), "black").save(black)
    Image.new("RGB", (480, 270), (36, 36, 36)).save(flat)
    picture = Image.new("RGB", (480, 270), "black")
    draw = ImageDraw.Draw(picture)
    for x in range(0, 480, 20):
        draw.rectangle((x, 0, x + 9, 269), fill=(x % 190 + 50, 110, 220))
    picture.save(scene)
    assert not linux_smoke_dist._has_rendered_scene(blank, black)[0]
    assert not linux_smoke_dist._has_rendered_scene(blank, flat)[0]
    assert linux_smoke_dist._has_rendered_scene(blank, scene)[0]


def test_smoke_gl_capability_probes_isolated_display(monkeypatch) -> None:
    from tools import linux_smoke_dist

    args = []
    def run(command, **kwargs):
        assert command == ["glxinfo", "-B"]
        assert kwargs["env"] == {"DISPLAY": ":95"}
        args.append(command)
        return SimpleNamespace(returncode=0, stdout=b"OpenGL core profile version string: 4.6 (Core Profile) Mesa")

    monkeypatch.setattr(linux_smoke_dist.subprocess, "run", run)
    assert linux_smoke_dist._xvfb_gl46_available({"DISPLAY": ":95"})[0]
    assert args

def test_linux_smoke_uses_pixels_not_frozen_logs(monkeypatch, tmp_path: Path) -> None:
    """End-to-end harness contract with tiny subprocess/Xvfb stand-ins for the Dashboard."""
    binary = linux_build.BINARY
    from PIL import Image, ImageDraw
    from tools import linux_smoke_dist as smoke

    product_name = "SRPSS-5.1.3-linux-dashboard-x86_64"
    product = tmp_path / product_name
    product.mkdir()
    (product / binary).write_bytes(b"frozen product stand-in")
    (product / "install.sh").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    out = tmp_path / "evidence"  # Matches redirect_output(): scratch/out is not pre-created.
    processes = []
    profiles = []
    screenshots = []

    class FakeProcess:
        def __init__(self, argv, **kwargs):
            self.argv = argv
            self.returncode = None
            processes.append(self)

        def poll(self):
            return self.returncode

        def wait(self, timeout=None):
            self.returncode = 0
            return 0

        def terminate(self):
            self.returncode = 0

        def kill(self):
            self.returncode = -9

    def install(argv, **kwargs):
        assert argv[0] == str(product / "install.sh")
        home = Path(kwargs["env"]["HOME"])
        install_id = linux_build.INSTALL_ID
        installed = home / ".local" / "opt" / install_id / binary
        installed.parent.mkdir(parents=True, exist_ok=True)
        installed.write_bytes(b"installed binary")
        data = tmp_path / "work" / "profile" / "data" / "SRPSS"
        for name in ("themes", "presets/visualizer_modes", "sounds"):
            (data / name).mkdir(parents=True, exist_ok=True)
        return SimpleNamespace(returncode=0)

    def screenshot(display, target):
        screenshots.append(target)
        picture = Image.new("RGB", (320, 180), "black")
        if len(screenshots) > 1:
            draw = ImageDraw.Draw(picture)
            for x in range(0, 320, 16):
                draw.rectangle((x, 0, x + 8, 179), fill=(x % 170 + 50, 110, 220))
        picture.save(target)

    install_id = linux_build.INSTALL_ID
    installed = tmp_path / "work" / "home" / ".local" / "opt" / install_id / binary
    probes, traces = [], []

    def probe(target, report, *, env, launch_path):
        # The packaged native identity is read from the installed binary through its launch path, never install.sh.
        assert target == installed and launch_path == installed and target.read_bytes() == b"installed binary"
        probes.append(report)
        return {"native_module": "identity stand-in"}

    def draw_proof(trace):
        traces.append(trace)
        return {"native_presented_cycles": 2, "completed_transition_runs": [[0, 1]]}

    monkeypatch.setattr(smoke.lh, "require_linux", lambda: None)
    monkeypatch.setattr(smoke.lh, "child_env", lambda *args: {"DISPLAY": ":95"})
    monkeypatch.setattr(smoke.lh, "start_xvfb", lambda *args: SimpleNamespace(terminate=lambda: None,
                                                                             wait=lambda timeout=None: 0))
    monkeypatch.setattr(smoke.lh, "copy_repo_images", lambda path: None)
    monkeypatch.setattr(smoke.lh, "seed_profile", lambda *args, **kwargs: profiles.append(kwargs["application"]))
    monkeypatch.setattr(smoke.lh, "grab_screen", screenshot)
    monkeypatch.setattr(smoke.subprocess, "run", install)
    monkeypatch.setattr(smoke.subprocess, "Popen", FakeProcess)
    monkeypatch.setattr(smoke, "run_probe", probe)
    monkeypatch.setattr(smoke, "_native_draw_proof", draw_proof)       # its own trace tests: test_build_linux_product_proof
    monkeypatch.setattr(smoke, "_xvfb_gl46_available", lambda env: (True, "OpenGL Core 4.6"))
    monkeypatch.setattr(smoke, "SHOT_SECONDS", (0, 0))
    monkeypatch.setattr(smoke.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(smoke.evidence_media, "redirect_output", lambda *args: out)
    monkeypatch.setattr(smoke.artifact_paths, "evidence_dir", lambda *args: out)
    monkeypatch.setattr(smoke.artifact_paths, "run_label", lambda *args: "test")

    assert smoke.main([str(product)]) == 0
    assert profiles == ["Dashboard"]
    assert probes == [out / "native_probe.json"]
    assert len(screenshots) >= 2
    saver = next(proc for proc in processes if "/s" in proc.argv)
    assert saver.argv[0] == str(installed) and "--frame-trace" in saver.argv
    assert traces == [out / "logs" / "screensaver_frame_trace.bin"]
    assert '"native_module": "identity stand-in"' in (out / "native_acceptance.json").read_text(encoding="utf-8")
    assert any("/c" in proc.argv for proc in processes)
    assert not list(tmp_path.rglob("*.logging.cfg"))
