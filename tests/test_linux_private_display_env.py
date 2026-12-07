"""The Linux test and headless children stay on their private Xvfb display, never the host desktop (WSLg)."""
from tools import linux_pytest

lh = linux_pytest.lh  # the module object linux_pytest itself uses


def test_headless_child_env_drops_the_host_wayland_socket(monkeypatch, tmp_path):
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    env = lh.child_env(":99", tmp_path, tmp_path)
    assert env["DISPLAY"] == ":99"
    assert "WAYLAND_DISPLAY" not in env


def test_pytest_child_runs_on_the_private_display_only(monkeypatch):
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    seen = {}

    class _Xvfb:
        def terminate(self):
            seen["terminated"] = True

    def call(command, cwd, env):
        seen["env"] = env
        return 0

    monkeypatch.setattr(lh, "start_xvfb", lambda display: _Xvfb())
    monkeypatch.setattr(linux_pytest.subprocess, "call", call)
    assert linux_pytest.main(["--display", ":98", "-q", "tests/nothing.py"]) == 0
    assert seen["env"]["DISPLAY"] == ":98" and "WAYLAND_DISPLAY" not in seen["env"]
    assert seen["terminated"]
