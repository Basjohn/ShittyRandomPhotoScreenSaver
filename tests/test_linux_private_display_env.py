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
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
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
    assert "XDG_SESSION_TYPE" not in seen["env"]
    assert lh.visible_desktop_reason(seen["env"]) is None      # what the conftest guard admits
    assert seen["terminated"]


def test_this_run_is_on_a_private_display():
    # The conftest guard admitted this process: nothing in its environment reaches the visible desktop.
    import os
    assert lh.visible_desktop_reason(os.environ) is None


def test_the_guard_refuses_every_route_to_the_visible_desktop():
    private = {"DISPLAY": ":96"}
    assert lh.visible_desktop_reason(private) is None
    assert lh.visible_desktop_reason({"QT_QPA_PLATFORM": "offscreen"}) is None
    # Negative controls: WSLg's own environment, each route alone.
    assert "WAYLAND_DISPLAY" in lh.visible_desktop_reason({**private, "WAYLAND_DISPLAY": "wayland-0"})
    assert "XDG_SESSION_TYPE" in lh.visible_desktop_reason({**private, "XDG_SESSION_TYPE": "wayland"})
    assert lh.visible_desktop_reason({**private, "XDG_SESSION_TYPE": "x11"}) is None
    assert "QT_QPA_PLATFORM" in lh.visible_desktop_reason({**private, "QT_QPA_PLATFORM": "wayland-egl"})
    assert "desktop's own X display" in lh.visible_desktop_reason({"DISPLAY": ":0"})
    assert "no DISPLAY" in lh.visible_desktop_reason({})


def test_conftest_refuses_a_run_that_inherits_the_desktop():
    # The guard end to end: pytest started with WSLg's environment stops before any Qt application or test. The
    # target is a test that passes wherever it runs, so only the guard can stop it.
    import os
    import subprocess
    import sys

    target = "tests/test_linux_private_display_env.py::test_the_guard_refuses_every_route_to_the_visible_desktop"
    env = {**os.environ, "WAYLAND_DISPLAY": "wayland-0"}
    completed = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", target],
                               cwd=lh.REPO, env=env, capture_output=True, text=True, timeout=120)
    output = completed.stdout + completed.stderr
    assert completed.returncode == 4, output
    assert "refusing to run Linux tests on the visible desktop" in output and "passed" not in output
