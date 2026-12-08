"""GODZIP Foundry's Linux RUN (WSL2 Debian): path and command mapping, the Linux LOGZIP series, and the RUN
switches it no longer offers (Linux_Guide.md section 10, Tooling.md section 9)."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = REPO_ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import godzip_foundry_core as core  # noqa: E402
import godzip_logzip_retention as retention  # noqa: E402

windows_only = pytest.mark.skipif(os.name != "nt", reason="a Linux RUN is launched from Windows through wsl.exe")


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    for args in (("init",), ("config", "user.email", "foundry@example.invalid"), ("config", "user.name", "Foundry")):
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)
    (repo / "tracked.txt").write_text("base\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-m", "base"], check=True, capture_output=True)
    (repo / "main.py").write_text(
        "def parse_screensaver_args():\n"
        "    _filtered = {'--debug', '-d', '--fresh', '--devsteam', '--vulkan'}\n"
        "    return _filtered\n",
        encoding="utf-8",
    )
    return repo


def test_wsl_path_maps_drive_paths_only():
    assert core.wsl_path(r"F:\Programming\Apps\SRPSS") == "/mnt/f/Programming/Apps/SRPSS"
    assert core.wsl_path("C:/Users/x/") == "/mnt/c/Users/x"
    assert core.wsl_path("D:\\") == "/mnt/d"
    for bad in (r"\\server\share\repo", "/home/user/repo", "relative/repo"):
        with pytest.raises(core.GodzipError, match="drive-letter"):
            core.wsl_path(bad)


@windows_only
def test_linux_run_command_goes_through_wsl_with_the_gpu_route_and_linux_logs(tmp_path):
    repo = _repo(tmp_path)
    with pytest.raises(core.GodzipError, match=r"\.venv-linux is missing"):
        core.build_run_command(repo, "main.py", ["--debug"], linux=True)
    (repo / ".venv-linux").mkdir()
    (repo / ".venv-linux" / "pyvenv.cfg").write_text("version = 3.14\n", encoding="utf-8")
    linux_root = core.wsl_path(repo.resolve())

    command = core.build_run_command(repo, "main.py", ["-d", "--vulkan", "--debug"], linux=True)

    assert command == (
        "wsl.exe", "-d", "Debian", "--cd", linux_root, "--exec", "/usr/bin/env", "GALLIUM_DRIVER=d3d12",
        f"{linux_root}/.venv-linux/bin/python", "main.py", "--debug", "--vulkan",
        f"--log-dir={linux_root}/logs/linux",
    )
    with pytest.raises(core.GodzipError, match="not accepted"):
        core.build_run_command(repo, "main.py", ["--devsteam"], linux=True)
    # Off, RUN stays on the Windows venv.
    python_exe = core.repo_venv_python(repo)
    python_exe.parent.mkdir(parents=True)
    python_exe.write_bytes(b"fixture")
    assert core.build_run_command(repo, "main.py", ["--debug"])[0] == str(python_exe)


def test_run_offers_vulkan_but_not_the_effectless_devsteam(tmp_path):
    repo = _repo(tmp_path)
    flags = core.discover_run_flags(repo)
    assert "--vulkan" in flags and "--devsteam" not in flags
    assert "--devsteam" not in core.RUN_FLAG_DESCRIPTIONS


def test_devsteam_is_effectless_and_vulkan_is_consumed():
    # --devsteam sets core.dev_gates' "steam" gate; no production widget descriptor names that gate.
    for name in ("rendering/widget_descriptors.py", "core/settings/widget_family_catalog.py"):
        text = (REPO_ROOT / name).read_text(encoding="utf-8")
        assert 'dev_feature_gate="steam"' not in text and "dev_feature_gate='steam'" not in text
    # --vulkan picks the Qt Quick backend for the start (rendering/quick/bootstrap.py).
    assert "graphics_backend_request()" in (REPO_ROOT / "rendering/quick/bootstrap.py").read_text(encoding="utf-8")


def test_linux_logzip_takes_logs_linux_with_its_own_prefixed_series(tmp_path):
    repo = _repo(tmp_path)
    (repo / "logs" / "linux").mkdir(parents=True)
    (repo / "logs" / "screensaver.log").write_text("windows\n", encoding="utf-8")
    (repo / "logs" / "linux" / "screensaver.log").write_text("linux\n", encoding="utf-8")
    (repo / "logs" / "linux" / "screensaver_perf.log").write_text("perf\n", encoding="utf-8")
    head = core.git_head(repo)[:10]

    assert [p.name for p in core.collect_log_files(repo)] == ["screensaver.log"]
    with pytest.raises(core.GodzipError, match="no selection"):
        core.create_logzip(repo, ["screensaver.log"], linux=True)

    windows = retention.create_chest_logzip(repo)
    linux = [retention.create_chest_logzip(repo, linux=True) for _ in range(6)]

    assert windows.zip_path.name == f"logs{head}.zip"
    assert linux[0].zip_path.name == f"Linux_logs{head}.zip"
    assert linux[0].files == ("screensaver.log", "screensaver_perf.log")
    chest = retention.logzip_chest(repo)
    kept = sorted(p.name for p in chest.iterdir())
    # Five Linux archives kept; the Windows series of the same HEAD is untouched.
    assert f"logs{head}.zip" in kept
    assert sum(name.startswith("Linux_logs") for name in kept) == 5
    assert linux[-1].zip_path.exists()
