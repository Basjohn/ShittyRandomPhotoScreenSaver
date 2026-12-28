"""``tools/d1_run.py``: the lead's Display 1 run harness, proved without showing a window (1B.14).

Argument handling, the refusals, the profile copy and its settings edits, the crop code on synthetic images, the
teardown paths (a child that hangs, one that exits early, a guard violation) and the verdict. The real saver is never
started here; the hidden end-to-end run is the agent's probe, the visible one the lead's.
"""
from __future__ import annotations

import json
import sys
from functools import partial
from pathlib import Path

import psutil
import pytest

from tools import artifact_paths, d1_run, tool_backend

D0 = d1_run.Display(0, "MSI", True, 0, 0, 1707, 960, 1.5)
D1 = d1_run.Display(1, "LG TV", False, 2560, 0, 2560, 1440, 1.5)
MONITORS = [d1_run.Monitor(0, 0, 2560, 1440, True, r"\\.\DISPLAY1"),
            d1_run.Monitor(2560, 0, 6400, 2160, False, r"\\.\DISPLAY2")]

# The harness is Windows-only: its parent refuses elsewhere and its watchdog ends trees with taskkill.
windows_harness = pytest.mark.skipif(sys.platform != "win32", reason="the D1 run harness is Windows-only")


# -- arguments --------------------------------------------------------------------------------------------------------

def test_steps_parse_and_malformed_ones_are_usage_errors():
    assert d1_run.parse_step("12:grab:Steady A") == d1_run.Step(12.0, "grab", "steady_a")
    assert d1_run.parse_step("3.5:key:esc").arg == "esc"
    assert d1_run.parse_step("4:click:@visualizerExpandGlyph").arg == "@visualizerExpandGlyph"
    assert d1_run.parse_target("10, 20") == ("point", 10, 20)
    for bad in ("12:grab", "x:grab:a", "0:grab:a", "-1:grab:a", "nan:grab:a", "5:jump:a", "5:key:NOPE",
                "5:click:10", "5:click:@", "5:grab:..."):
        with pytest.raises(Exception):
            d1_run.parse_step(bad)


def test_the_display_is_required_and_bounds_hold(capsys):
    for argv in ([], ["--display", "-1"], ["--display", "1", "--seconds", "0"], ["--display", "1", "--seconds", "601"],
                 ["--display", "1", "--viz-set", "devcurve_bar_count=8"], ["--display", "1", "--zoom", "0"],
                 ["--display", "1", "--app-arg=--only-display=0"], ["--display", "1", "--diag", "fresh"],
                 ["--display", "1", "--diag", "exit-after"], ["--display", "1", "--cpu-attribution", "20:20"],
                 ["--display", "1", "--cpu-attribution", "-1:5"], ["--display", "1", "--cpu-attribution", "15"]):
        with pytest.raises(SystemExit):
            d1_run.parse_args(argv)
    assert d1_run.parse_args(["--list-displays"]).list_displays


def test_the_runner_command_forwards_every_option(tmp_path):
    argv =["--display", "1", "--seconds", "25", "--hidden", "--diag", "perf", "--app-arg=--viz-in-process",
            "--step", "16:grab:b", "--step", "12:grab:a", "--crop", "left-mid", "--crop", "bottom-right",
            "--setting", "widgets.global.card_border_width_px=5", "--item", "visualizerCardFrame", "--zoom", "3",
            "--entry", "main", "--cpu-attribution", "15:55"]
    args = d1_run.parse_args(argv)
    assert [step.text() for step in args.step] == ["12:grab:a", "16:grab:b"]            # sorted by time
    assert args.diag == ["--perf", "--noupdates"]                 # no live network unless --updates
    assert d1_run.parse_args(["--display", "1", "--updates"]).diag == []
    with artifact_paths.use_root(tmp_path / ".artifacts"):
        out = artifact_paths.scratch_root("d1_run") / "run" / "out"     # where the parent points the runner
        command = d1_run.runner_command(args, out)
        assert command[1].endswith("d1_run.py") and "--runner" in command
        forwarded = d1_run.parse_args(command[2:])
    assert forwarded.out == out.resolve() and forwarded.runner
    for name in ("display", "seconds", "hidden", "diag", "app_arg", "step", "crop", "setting", "item", "zoom",
                 "entry", "crop_size", "clip", "cpu_attribution"):
        assert getattr(forwarded, name) == getattr(args, name), name


def test_one_salt_is_drawn_in_the_parent_and_given_to_the_core_before_it_makes_a_device(monkeypatch, tmp_path):
    from types import SimpleNamespace

    from rendering.native import loader

    drawn = d1_run.parse_args(["--display", "1", "--salt"])
    assert 0 < drawn.salt <= 0xFFFFFFFF and d1_run.parse_args(["--display", "1"]).salt is None
    with artifact_paths.use_root(tmp_path / ".artifacts"):
        command = d1_run.runner_command(d1_run.parse_args(["--display", "1", "--salt=0x1234"]),
                                        artifact_paths.scratch_root("d1_run") / "run" / "out")
        assert d1_run.parse_args(command[2:]).salt == 0x1234
    for bad in ("0", "0x100000000", "pepper"):
        with pytest.raises(SystemExit):
            d1_run.parse_args(["--display", "1", f"--salt={bad}"])

    given: list = []
    core = SimpleNamespace(pipelines=SimpleNamespace(salt=given.append), pipeline_cache_directory=given.append)
    monkeypatch.setattr(loader, "checked", lambda *_args, **_kwargs: core)
    cores: list = []
    tool_backend.take_the_core(tmp_path / "files", 0x1234, cores)
    assert given == []                                                       # the app loads the core, not the harness
    assert loader.checked(None, "6.x") is core and given == [tmp_path / "files", 0x1234] and cores == [core]
    loader.checked(None, "6.x")
    assert len(given) == 2 and cores == [core]


def test_a_smaller_display_is_handed_on_and_only_where_nothing_is_shown(tmp_path):
    given = d1_run.parse_args(["--display", "1", "--private-desktop", "--as-display", "1920x1080@100"])
    assert given.as_display == (1920, 1080, 100)
    with artifact_paths.use_root(tmp_path / ".artifacts"):
        command = d1_run.runner_command(given, artifact_paths.scratch_root("d1_run") / "run" / "out")
        assert d1_run.parse_args(command[2:]).as_display == given.as_display
    for refused in (["--as-display", "1920x1080@100"], ["--private-desktop", "--as-display", "1920x1080@125"],
                    ["--private-desktop", "--as-display", "small"]):
        with pytest.raises(SystemExit):
            d1_run.parse_args(["--display", "1", *refused])


def test_a_run_never_keeps_the_cores_files_in_the_users_folder(tmp_path):
    out = tmp_path / "out"
    with artifact_paths.use_root(tmp_path / ".artifacts"):
        def files(*more):
            return d1_run.core_files(d1_run.parse_args(["--display", "1", *more]), out)

        assert files() == tool_backend.pipeline_cache_home()
        assert files("--salt=7") == out / "core_files"                         # shaders nobody has seen, and no file of them
        assert files("--salt=7", f"--core-files={tmp_path / 'x'}") == tmp_path / "x"
        command = d1_run.runner_command(d1_run.parse_args(["--display", "1", f"--core-files={tmp_path / 'x'}"]),
                                        artifact_paths.scratch_root("d1_run") / "run" / "out")
        assert d1_run.parse_args(command[2:]).core_files == tmp_path / "x"


def test_a_run_that_names_no_recording_hears_silence_and_opens_no_sound_device(monkeypatch):
    import contextlib

    from tools import visualizer_live_check
    from widgets.spotify_visualizer import audio_worker
    from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner

    assert d1_run.parse_args(["--display", "1"]).clip == "silence"
    monkeypatch.setattr(audio_worker, "create_audio_capture", lambda _config=None: pytest.fail("a sound device"))
    playing = QuickDisplayVisualizerOwner.set_playing
    with contextlib.ExitStack() as stack:
        visualizer_live_check.install_recorded_music(stack, None, clip_start=0.0, seconds=1.0, app_args=())
        source = audio_worker.SYSTEM_SOUND.open(None)
        assert len(source._pcm) and not source._pcm.any()
    assert QuickDisplayVisualizerOwner.set_playing is playing         # what plays is still the system's word


# -- refusals ---------------------------------------------------------------------------------------------------------

def test_the_display_choice_refuses_one_display_a_missing_index_and_the_primary():
    assert d1_run.check_display_choice([D0, D1], 1) is D1
    for displays, index in (([D1], 1), ([D0, D1], 2), ([D0, D1], 0)):
        with pytest.raises(d1_run.Refusal):
            d1_run.check_display_choice(displays, index)
    assert d1_run.check_display_choice([D0, D1], 0, allow_primary=True) is D0
    with pytest.raises(d1_run.Refusal, match="only 1 display"):
        d1_run.check_display_choice([D0], 0, allow_primary=True)


def test_a_hidden_run_whose_display_is_absent_falls_back_to_the_primary_and_a_visible_run_never_does():
    assert d1_run.hidden_fallback_display([D0, D1], 1, hidden=True) is None        # present: no fallback
    assert d1_run.hidden_fallback_display([D0], 1, hidden=False) is None           # visible: refused later
    assert d1_run.hidden_fallback_display([D0], 1, hidden=True) == D0.index        # Display 1 off: the primary
    assert d1_run.check_display_choice([D0], D0.index, hidden_fallback=True) is D0
    with pytest.raises(d1_run.Refusal, match="only 1 display"):
        d1_run.check_display_choice([D0], D0.index)


def test_the_widgets_of_an_absent_display_come_along_to_the_one_that_stands_in():
    widgets = {"media": {"monitor": 2}, "steam": {"monitor": "2"}, "clock": {"monitor": "ALL"}, "mail": {"monitor": 1},
               "own": {"monitor": 2}, "a_number": 2, "none": {}}
    assert d1_run.moved_routes(widgets, 1, 0, {"widgets.own.monitor"}) == [
        ("widgets.media.monitor", 1), ("widgets.steam.monitor", "1")]


def test_the_windows_monitor_must_match_exactly_one_and_not_the_primary():
    assert d1_run.match_monitor(D1, MONITORS) is MONITORS[1]
    with pytest.raises(d1_run.Refusal, match="matches 0"):
        d1_run.match_monitor(D1, MONITORS[:1])
    with pytest.raises(d1_run.Refusal, match="matches 2"):
        d1_run.match_monitor(D1, [MONITORS[1], MONITORS[1]])
    # Qt says not primary but Windows does: still refused.
    swapped = [MONITORS[0], d1_run.Monitor(2560, 0, 6400, 2160, True, r"\\.\DISPLAY2")]
    with pytest.raises(d1_run.Refusal, match="primary"):
        d1_run.match_monitor(D1, swapped)


def test_the_plan_refuses_late_steps_hidden_desktop_grabs_and_unknown_settings():
    def plan(*argv):
        d1_run.check_plan(d1_run.parse_args(["--display", "1", "--seconds", "20", *argv]))

    plan("--step", "15:grab:a", "--crop", "left-mid", "--setting", "widgets.global.card_border_width_px=5")
    for argv in (["--step", "18:grab:a"], ["--hidden", "--step", "5:screen:a"], ["--crop", "left-mid"],
                 ["--hidden", "--step", "5:settings:open"],
                 ["--setting", "widgets.global.no_such_key=1"],
                 ["--mode", "devcurve", "--setting", "widgets.spotify_visualizer.devcurve_base_level=0.5"]):
        with pytest.raises(d1_run.Refusal):
            plan(*argv)



def test_a_mode_setting_without_the_mode_prefix_is_refused_too():
    """A mode whose spec keys carry another prefix (Oscilloscope's ``osc_``): written as a plain setting, the mode's
    activation replaced it while the run said applied. The case is derived from the spec, no preset value read."""
    from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS
    from core.settings.visualizer_mode_settings import require_mode_settings

    mode, key = next((mode, control.key) for mode in VISUALIZER_MODE_IDS
                     for control in require_mode_settings(mode).controls if not control.key.startswith(f"{mode}_"))
    with pytest.raises(d1_run.Refusal, match="--viz-set"):
        d1_run.check_plan(d1_run.parse_args(["--display", "1", "--seconds", "20", "--mode", mode,
                                             "--setting", f"widgets.spotify_visualizer.{key}=1"]))

# -- two displays, the second always invisible (1C.2) -------------------------------------------------------------------

def test_a_step_can_name_the_always_invisible_display_and_only_with_in_process_input_or_a_grab():
    assert d1_run.parse_step("10:hover@0:@visualizerCardFrame") == d1_run.Step(10.0, "hover", "@visualizerCardFrame", 0)
    assert d1_run.parse_step("11:press@0:@visualizerExpandRightGlyph").text() == "11:press@0:@visualizerExpandRightGlyph"
    with pytest.raises(Exception):
        d1_run.parse_step("5:grab@x:a")

    def plan(*argv):
        d1_run.check_plan(d1_run.parse_args(["--display", "1", "--seconds", "20", *argv]))

    plan("--with-hidden-display", "0", "--step", "5:hover@0:@visualizerCardFrame", "--step", "6:press@0:10,10",
         "--step", "7:grab@0:moved")
    for argv in (["--step", "5:grab@0:a"],                                          # no such display in the run
                 ["--with-hidden-display", "0", "--step", "5:click@0:@visualizerCardFrame"],   # posted: dropped
                 ["--with-hidden-display", "0", "--step", "5:screen@0:a"],          # its desktop shows something else
                 ["--with-hidden-display", "0", "--step", "5:key@0:esc"]):
        with pytest.raises(d1_run.Refusal):
            plan(*argv)
    with pytest.raises(SystemExit):
        d1_run.parse_args(["--display", "1", "--with-hidden-display", "1"])


def test_in_process_steps_queue_a_move_then_their_buttons_press_and_release():
    from PySide6.QtCore import QEvent, Qt

    move = (QEvent.Type.MouseMove, Qt.MouseButton.NoButton, Qt.MouseButton.NoButton)
    assert d1_run.in_process_events("hover") == [move]
    for kind, button in (("press", Qt.MouseButton.LeftButton), ("mpress", Qt.MouseButton.MiddleButton)):
        assert d1_run.in_process_events(kind) == [
            move, (QEvent.Type.MouseButtonPress, button, button),
            (QEvent.Type.MouseButtonRelease, button, Qt.MouseButton.NoButton)]
    assert d1_run.parse_step("9:mpress:@visualizerCardFrame") == d1_run.Step(9.0, "mpress", "@visualizerCardFrame")


def test_the_runner_command_forwards_the_invisible_display(tmp_path):
    args = d1_run.parse_args(["--display", "1", "--with-hidden-display", "0", "--hidden",
                              "--step", "5:press@0:@visualizerExpandRightGlyph"])
    with artifact_paths.use_root(tmp_path / ".artifacts"):
        command = d1_run.runner_command(args, artifact_paths.scratch_root("d1_run") / "run" / "out")
        forwarded = d1_run.parse_args(command[2:])
    assert forwarded.with_hidden_display == 0 and forwarded.step == args.step


def test_the_visible_second_display_needs_its_pair_and_the_primary_permission(tmp_path):
    """``--second-display-visible`` (the lead's two-display run, 13 Nov): refused without ``--with-hidden-display``,
    without ``--allow-primary`` or with ``--hidden``; the runner gets both flags back."""
    base = ["--display", "1", "--with-hidden-display", "0"]
    for argv in (["--display", "1", "--second-display-visible", "--allow-primary"],     # no second display named
                 [*base, "--second-display-visible"],                                    # no primary permission
                 [*base, "--second-display-visible", "--allow-primary", "--hidden"]):    # visible and hidden at once
        with pytest.raises(SystemExit):
            d1_run.parse_args(argv)
    args = d1_run.parse_args([*base, "--second-display-visible", "--allow-primary"])
    assert args.second_display_visible
    assert not d1_run.parse_args(base).second_display_visible                          # off unless asked
    with artifact_paths.use_root(tmp_path / ".artifacts"):
        command = d1_run.runner_command(args, artifact_paths.scratch_root("d1_run") / "run" / "out")
        forwarded = d1_run.parse_args(command[2:])
    assert forwarded.second_display_visible and forwarded.allow_primary and forwarded.with_hidden_display == 0


def test_the_pair_admits_exactly_the_two_displays_present():
    class Manager:
        def _get_allowed_screen_indices(self, screen_count):
            return set(range(screen_count))              # the profile's selection: every screen

    d1_run.install_display_pair(1, 0, manager_class=Manager)
    assert Manager()._get_allowed_screen_indices(3) == {0, 1}         # never the third
    assert Manager()._get_allowed_screen_indices(1) == {0}            # a display gone: never another


def test_the_guard_admits_an_off_display_window_only_while_it_cannot_show_a_pixel(monkeypatch):
    """The visible run's guard: a saver window on another monitor kills the run unless the run has an
    always-invisible display and that window cannot show a pixel (``window_could_show`` is None)."""
    chosen = (2560, 0, 6400, 2160)
    other = (0, 0, 2560, 1440)
    showing = {"value": "hwnd 7 could show"}
    monkeypatch.setattr(d1_run.live_check, "window_could_show", lambda _hwnd: showing["value"])
    monitor = MONITORS[1]
    assert not d1_run.off_display_violates(7, chosen, monitor, unseen_ok=True)       # on the chosen display
    assert d1_run.off_display_violates(7, other, monitor, unseen_ok=False)
    assert d1_run.off_display_violates(7, other, monitor, unseen_ok=True)            # it could show: killed
    showing["value"] = None
    assert not d1_run.off_display_violates(7, other, monitor, unseen_ok=True)        # invisible: admitted
    assert d1_run.off_display_violates(7, other, monitor, unseen_ok=False)           # only with the option


def test_the_two_display_guard_judges_each_window_of_one_scan_by_handle():
    """``--second-display-visible``: a window violates only when it is on neither named monitor. One scan per check;
    a window that moves between two scans (or whose rect changes) is still judged, by its handle."""
    chosen, second = MONITORS
    elsewhere = (6400, 0, 8320, 1080)                                    # a third monitor
    as_rect = lambda monitor: (monitor.left, monitor.top, monitor.right, monitor.bottom)  # noqa: E731
    scans = [
        [d1_run.VisibleWindow(1, as_rect(chosen), "hwnd 1 rect A"), d1_run.VisibleWindow(2, as_rect(second), "hwnd 2"),
         d1_run.VisibleWindow(3, elsewhere, "hwnd 3 rect (6400, 0, 7000, 600)")],
        # The next scan of the same windows: hwnd 3 has moved (a new rect, so a new description).
        [d1_run.VisibleWindow(1, as_rect(chosen), "hwnd 1 rect A"), d1_run.VisibleWindow(2, as_rect(second), "hwnd 2"),
         d1_run.VisibleWindow(3, elsewhere, "hwnd 3 rect (6500, 0, 7100, 600)")],
    ]
    calls = []

    def scan(pids):
        calls.append(pids)
        return scans[len(calls) - 1]

    guard = d1_run.two_display_guard(chosen, second, scan=scan)
    assert guard({9}) == ["hwnd 3 rect (6400, 0, 7000, 600)"]
    assert len(calls) == 1                                                # one scan per check
    # Both admitted monitors stay admitted; only the window on neither is named.
    assert d1_run.windows_off_monitors(scans[0][:2], (chosen, second)) == []

    # Negative control: the old guard, two scans compared as strings, lets the moving window through.
    calls.clear()

    def old_guard(pids):
        outside_second = set(d1_run.off_display_windows(pids, second, scan=scan))
        return [entry for entry in d1_run.off_display_windows(pids, chosen, scan=scan) if entry in outside_second]

    assert old_guard({9}) == [] and len(calls) == 2


def _fake_appdata(tmp_path) -> Path:
    appdata = tmp_path / "appdata"
    (appdata / "SRPSS").mkdir(parents=True)
    (appdata / "SRPSS_MC").mkdir()
    for folder in ("SRPSS", "SRPSS_MC"):
        (appdata / folder / "settings_v2.json").write_text(json.dumps(
            {"snapshot": {"widgets": {"spotify_visualizer": {"mode": "bubble", "preset_bubble": 0}}}}))
    return appdata


def test_settings_are_written_to_the_copy_through_the_settings_manager_and_read_back(tmp_path, qt_app):
    from core.settings import SettingsManager

    applied = d1_run.apply_settings([("widgets.global.card_border_width_px", 5),
                                     ("widgets.spotify_visualizer.expanded_display_requested", True)],
                                    application="Dashboard", storage_base_dir=tmp_path / "copy")
    assert applied["widgets.global.card_border_width_px"]["after"] == 5
    assert Path(applied["_path"]) == (tmp_path / "copy" / "SRPSS_Dashboard" / "settings_v3.json").resolve()
    reopened = SettingsManager(application="Dashboard", storage_base_dir=tmp_path / "copy")
    reopened.load()
    assert reopened.get("widgets.global.card_border_width_px") == 5
    assert reopened.get("widgets.spotify_visualizer.expanded_display_requested") is True
    with pytest.raises(KeyError):
        d1_run.apply_settings([("widgets.global.no_such_key", 1)], application="Dashboard",
                              storage_base_dir=tmp_path / "copy")
    # A member of a mapping setting (1D.2's display style): merged into the stored record, the rest kept.
    key = "widgets.spotify_visualizer.fullscreen_overlays"
    stored = reopened.get(key)
    applied = d1_run.apply_settings([(f"{key}.display_style", "borders_to_edge")], application="Dashboard",
                                    storage_base_dir=tmp_path / "copy")
    assert applied[f"{key}.display_style"]["after"] == "borders_to_edge"
    merged = SettingsManager(application="Dashboard", storage_base_dir=tmp_path / "copy").get(key)
    assert merged == {**stored, "display_style": "borders_to_edge"}
    with pytest.raises(KeyError):
        d1_run.apply_settings([(f"{key}.no_such_member", 1)], application="Dashboard",
                              storage_base_dir=tmp_path / "copy")


def test_a_set_step_writes_a_setting_or_a_member_live_through_the_savers_own_manager(tmp_path, qt_app):
    """1D.2: ``AT:set:DOTTED.KEY=JSON`` (a style switch while expanded) writes through the running saver's
    SettingsManager, as Settings would: a whole setting, or one member of a mapping-valued setting merged into it
    (everything else in it kept), read back; an unknown key or member is refused before anything starts."""
    from types import SimpleNamespace

    from core.settings import SettingsManager

    step = d1_run.parse_step('14:set:widgets.spotify_visualizer.fullscreen_overlays.display_style="hide_borders"')
    assert step.kind == "set"
    manager = SettingsManager(application="Dashboard", storage_base_dir=tmp_path / "live")
    before = manager.get("widgets.spotify_visualizer.fullscreen_overlays")
    (tmp_path / "out").mkdir()
    driver = d1_run.D1Driver([step], display=1, out=tmp_path / "out")
    driver._engine = SimpleNamespace(settings_manager=manager)
    driver.fire(0)
    assert driver.results[-1]["ok"] is True, driver.results[-1]
    after = manager.get("widgets.spotify_visualizer.fullscreen_overlays")
    assert after["display_style"] == "hide_borders"
    assert {k: v for k, v in after.items() if k != "display_style"} == {
        k: v for k, v in before.items() if k != "display_style"}
    for bad in ("widgets.spotify_visualizer.fullscreen_overlays.no_such_member", "widgets.global.no_such_key"):
        with pytest.raises(d1_run.Refusal):
            d1_run.check_plan(d1_run.parse_args(["--display", "1", "--seconds", "20",
                                                 "--step", f"5:set:{bad}=1"]))
        driver.steps = [d1_run.parse_step(f"5:set:{bad}=1")]
        driver.fire(0)
        assert driver.results[-1]["ok"] is False


def test_the_mode_asked_for_is_the_one_the_saver_starts(tmp_path):
    """A mode the profile has switched off is switched on in the copy; the saver would start another in its place."""
    from core.settings.visualizer_mode_registry import build_visualizer_mode_activation, resolve_effective_enabled_modes
    from tools.visualizer_live_check import _prepare_profile

    appdata = _fake_appdata(tmp_path)
    file = appdata / "SRPSS_MC" / "settings_v2.json"
    stored = json.loads(file.read_text())
    section = stored["snapshot"].setdefault("widgets", {}).setdefault("spotify_visualizer", {})
    section["mode_activation"] = build_visualizer_mode_activation(["bubble"])
    file.write_text(json.dumps(stored))
    root = _prepare_profile(tmp_path / "run", "shockwave_grid", None, {}, appdata_root=appdata)
    copy = json.loads((root / "SRPSS_Dashboard" / "settings_v3.visualizer.json").read_text())["snapshot"]["widgets"]
    enabled = resolve_effective_enabled_modes(copy["spotify_visualizer"]["mode_activation"])
    assert set(enabled) == {"bubble", "shockwave_grid"}


def test_the_main_entry_edits_its_own_profile_and_the_source_is_never_touched(tmp_path):
    from tools.visualizer_live_check import _prepare_profile

    appdata = _fake_appdata(tmp_path)
    before = {folder: (appdata / folder / "settings_v2.json").read_text() for folder in ("SRPSS", "SRPSS_MC")}
    root = _prepare_profile(tmp_path / "run", "devcurve", 2, {}, appdata_root=appdata, settings_folder="SRPSS")
    ordinary = json.loads((root / "SRPSS" / "settings_v3.visualizer.json").read_text())["snapshot"]["widgets"]
    assert ordinary["spotify_visualizer"]["mode"] == "devcurve"
    assert ordinary["spotify_visualizer"]["preset_devcurve"] == 1
    assert json.loads((root / "SRPSS_Dashboard" / "settings_v2.json").read_text()) == json.loads(before["SRPSS_MC"])
    plain = _prepare_profile(tmp_path / "run2", None, None, {}, appdata_root=appdata)
    assert (plain / "SRPSS_Dashboard" / "settings_v2.json").read_text() == before["SRPSS_MC"]
    assert {folder: (appdata / folder / "settings_v2.json").read_text() for folder in before} == before


# -- crops on synthetic images ----------------------------------------------------------------------------------------

def test_named_points_and_crops_stay_on_the_rectangle_and_inside_the_image():
    rect = (100.0, 50.0, 400.0, 200.0)
    assert d1_run.anchor_point(rect, "left-mid") == (100.0, 150.0)
    assert d1_run.anchor_point(rect, "bottom-mid") == (300.0, 250.0)
    assert d1_run.anchor_point(rect, "bottom-left") == (100.0, 250.0)
    assert d1_run.anchor_point(rect, "bottom-right") == (500.0, 250.0)
    assert d1_run.anchor_point(rect, "top-right") == (500.0, 50.0)
    assert d1_run.anchor_point(rect, "center") == (300.0, 150.0)
    assert d1_run.crop_rect(rect, "left-mid", 32, (1000, 600)) == (84, 134, 32, 32)
    assert d1_run.crop_rect((0.0, 0.0, 1000.0, 600.0), "bottom-right", 32, (1000, 600)) == (968, 568, 32, 32)
    assert d1_run.crop_rect((0.0, 0.0, 1000.0, 600.0), "top-left", 32, (1000, 600)) == (0, 0, 32, 32)
    with pytest.raises(ValueError):
        d1_run.crop_rect(rect, "middle", 32, (1000, 600))


def test_a_zoomed_crop_is_the_source_pixels_in_exact_blocks(qt_app):
    from PySide6.QtGui import QColor, QImage

    image = QImage(64, 48, QImage.Format.Format_ARGB32)
    for y in range(48):
        for x in range(64):
            image.setPixelColor(x, y, QColor((x * 4) % 256, (y * 5) % 256, (x + y) % 256))
    image.setDevicePixelRatio(1.5)                           # as grabWindow returns it: the crop must ignore it
    rect = d1_run.crop_rect((10.0, 8.0, 40.0, 30.0), "bottom-left", 8, (64, 48))
    zoomed = d1_run.zoom_crop(image, rect, 4)
    assert (zoomed.width(), zoomed.height()) == (32, 32)
    x0, y0 = rect[:2]
    for zy in range(32):
        for zx in range(32):
            assert zoomed.pixelColor(zx, zy) == image.pixelColor(x0 + zx // 4, y0 + zy // 4), (zx, zy)


def test_a_grabbed_frame_is_encoded_off_the_gui_thread_and_recorded_on_it(qt_app, tmp_path):
    """A grab's PNG encode never runs on the saver's GUI thread (1C.2: a 4K encode there took 2.0-2.3 s, no window
    rendered meanwhile, and a 1.85 s display move took 7 s), nor while the saver runs (29 Nov: on a worker thread the
    serial encodes cost the whole run). The grab returns at once with its record still open; nothing is written while
    the event loop runs; the exit drain encodes on other threads and completes the records on the draining thread.
    Controls: on the 1C.2 harness the record was complete, and the file written by the GUI thread, on return; on the
    29 Nov harness the first frame was written and recorded while the loop ran (seen failing)."""
    import threading
    import time

    from PySide6.QtGui import QColor, QImage

    driver = d1_run.D1Driver([], display=1, out=tmp_path)
    encoded_on, completed_on = [], []
    save_frame, complete = driver._save_frame, driver._complete

    def recording_save(*args):
        encoded_on.append(threading.current_thread())
        return save_frame(*args)

    def recording_complete(record):
        completed_on.append(threading.current_thread())
        complete(record)
    driver._save_frame, driver._complete = recording_save, recording_complete
    image = QImage(64, 48, QImage.Format.Format_RGBX8888)
    image.fill(QColor(10, 20, 30))
    records = []
    for name in ("a", "b"):
        record = {"index": len(records), "step": f"1:grab:{name}"}
        records.append(record)
        driver._grabbed(None, d1_run.Step(1.0, "grab", name), record, image)
        assert driver.results == [] and "ok" not in record          # nothing written or recorded on the GUI thread
    deadline = time.monotonic() + 0.5                                # the run goes on: nothing is encoded meanwhile
    while time.monotonic() < deadline:
        qt_app.processEvents()
        time.sleep(0.005)
    assert driver.results == [] and not (tmp_path / "frames").exists() and encoded_on == []
    driver.finish()                                                  # the exit drain: everything held
    assert [r["frame"] for r in driver.results] == ["a.png", "b.png"]
    assert all(r["ok"] for r in driver.results)
    assert all((tmp_path / "frames" / r["frame"]).is_file() for r in driver.results)
    assert encoded_on and all(t is not threading.main_thread() for t in encoded_on)
    assert completed_on == [threading.main_thread()] * 2


def test_the_writer_holds_every_frame_until_the_exit_drain_then_encodes_them_together(tmp_path):
    """29 Nov: eight 4K stills encoded one after another on the writer thread (2.7 s each, GIL released) kept it busy
    from the first grab to past the steady window and took Neon Lake on Vulkan from 84 to 62 fps. The writer runs no
    work until ``drain`` (the runner's exit), then runs ``workers`` encodes at once and delivers every outcome, a
    raised error included, in submission order on the draining thread.
    Control: the 29 Nov writer fails it (seen: it has no held queue and no worker count, TypeError; the test above
    and the stills one show its works ran on submit)."""
    import threading
    import time

    writer = d1_run._FrameWriter(workers=3)
    barrier = threading.Barrier(3, timeout=5.0)
    started, delivered = [], []

    def work(n):
        started.append(threading.current_thread())
        barrier.wait()                                   # passes only if the three encodes run at the same time
        if n == 1:
            raise RuntimeError("could not write frame 1")
        return n

    for n in range(3):
        writer.submit(partial(work, n), lambda outcome: delivered.append((threading.current_thread(), outcome)))
    time.sleep(0.2)
    assert started == [] and delivered == []             # submitted during the run: nothing runs
    writer.drain()
    assert len(started) == 3 and all(t is not threading.main_thread() for t in started)
    assert [t for t, _ in delivered] == [threading.main_thread()] * 3
    outcomes = [o for _, o in delivered]
    assert outcomes[0] == 0 and outcomes[2] == 2
    assert isinstance(outcomes[1], RuntimeError) and "frame 1" in str(outcomes[1])
    writer.drain()                                       # a second drain has nothing left to deliver
    assert len(delivered) == 3


_EXIT_DRAIN_SCRIPT = r'''
import atexit
import sys
import time
from pathlib import Path

sys.path.insert(0, sys.argv[1])
from tools import d1_run

out = Path(sys.argv[2])
try:
    writer = d1_run._FrameWriter(workers=2)
except TypeError:                                        # a writer without a worker count (the controls)
    writer = d1_run._FrameWriter()


def work(n):
    (out / f"frame_{n}.txt").write_text(str(n), encoding="utf-8")
    return n


def done(outcome):
    with open(out / "delivered.txt", "a", encoding="utf-8") as stream:
        stream.write(repr(outcome) + "\n")


def exit_drain():
    (out / "before_exit.txt").write_text(" ".join(sorted(p.name for p in out.glob("frame_*"))), encoding="utf-8")
    writer.drain()


atexit.register(exit_drain)                              # as the runners register their finish
for n in range(3):
    writer.submit(lambda n=n: work(n), done)
time.sleep(0.3)                                          # the run goes on
'''


def test_the_exit_drain_writes_every_held_frame_from_an_atexit_callback(tmp_path):
    """The runners drain in ``atexit``, where Python 3.14 starts no thread: a pool made there raised "cannot schedule
    new futures after interpreter shutdown" and the 29 Nov proof run saved none of its 8 stills. A child process holds
    three frames through a short run and exits: nothing was written before the exit, every frame is written and
    delivered by the exit drain.
    Controls: the first deferred writer (a pool made in the drain) delivered nothing and printed that error; the
    pre-deferral writer had written every frame before the exit (both seen failing)."""
    import subprocess

    script = tmp_path / "exit_drain_child.py"
    script.write_text(_EXIT_DRAIN_SCRIPT, encoding="utf-8")
    out = tmp_path / "out"
    out.mkdir()
    completed = subprocess.run([sys.executable, str(script), str(Path(__file__).resolve().parents[1]), str(out)],
                               capture_output=True, text=True, timeout=60)
    assert completed.returncode == 0, completed.stderr
    assert (out / "before_exit.txt").read_text(encoding="utf-8") == ""
    assert sorted(p.name for p in out.glob("frame_*")) == ["frame_0.txt", "frame_1.txt", "frame_2.txt"]
    assert (out / "delivered.txt").read_text(encoding="utf-8").split() == ["0", "1", "2"], completed.stderr


_GRAB_SCRIPT = r'''
import json
import sys

sys.path.insert(0, sys.argv[1])
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QGuiApplication, QOpenGLContext
from PySide6.QtQuick import QQuickView, QQuickWindow, QSGRendererInterface

from tools import d1_run

API = {"opengl": QSGRendererInterface.GraphicsApi.OpenGL, "vulkan": QSGRendererInterface.GraphicsApi.Vulkan}
QQuickWindow.setGraphicsApi(API[sys.argv[2]])
app = QGuiApplication([])
window = QQuickView()
window.setOpacity(0.0)
window.setFlag(Qt.WindowType.WindowTransparentForInput, True)
window.setFlag(Qt.WindowType.Tool, True)
window.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
window.setSource(QUrl.fromLocalFile(sys.argv[3]))
window.resize(320, 200)
out = {"old_path": None}


def old_path():
    """The pre-N2.8 grab's first step: an OpenGL context current on the render thread inside afterRendering."""
    window.afterRendering.disconnect(old_path)
    window.beginExternalCommands()
    try:
        out["old_path"] = "ok" if QOpenGLContext.currentContext() is not None else \
            "no current OpenGL context in afterRendering"
    finally:
        window.endExternalCommands()


def done(result):
    try:
        out["delivered"] = type(result).__name__
        if isinstance(result, Exception):
            out["error"] = repr(result)
        else:
            image = d1_run.frame_image(result)
            out["size"] = [image.width(), image.height()]
            out["device_size"] = [round(320 * window.devicePixelRatio()), round(200 * window.devicePixelRatio())]
            out["pixels"] = {f"{fx},{fy}": image.pixelColor(int(image.width() * fx),
                                                            int(image.height() * fy)).name()
                             for fx, fy in ((0.25, 0.25), (0.75, 0.25), (0.25, 0.75), (0.75, 0.75))}
            out["render_thread_ms"] = grabs[0].render_thread_ms
            out["rhi_memory"] = grabs[0].memory
    except Exception as exc:
        out["error"] = repr(exc)
    print("RESULT " + json.dumps(out), flush=True)
    app.quit()


grabs = []


def first_frame():
    if grabs:
        return
    window.afterRendering.connect(old_path, Qt.ConnectionType.DirectConnection)
    grabs.append(d1_run._FrameGrab(window, done))


window.frameSwapped.connect(first_frame)
window.show()
app.exec()
'''

_QUADRANTS_QML = """import QtQuick
Item {
    Rectangle { x: 0; y: 0; width: parent.width / 2; height: parent.height / 2; color: "#ff0000" }
    Rectangle { x: parent.width / 2; y: 0; width: parent.width / 2; height: parent.height / 2; color: "#00ff00" }
    Rectangle { x: 0; y: parent.height / 2; width: parent.width / 2; height: parent.height / 2; color: "#0000ff" }
    Rectangle { x: parent.width / 2; y: parent.height / 2; width: parent.width / 2; height: parent.height / 2
                color: "#ffffff" }
}
"""


@pytest.mark.parametrize("backend", ["opengl", "vulkan"])
def test_a_grab_reads_the_drawn_frame_back_on_both_backends_and_makes_the_image_off_the_render_thread(
        tmp_path, backend):
    """N2.8: the grab reads the swap chain back through QRhi, so it works on OpenGL and Vulkan: the grabbed pixels
    are the known drawn frame (four coloured quadrants, the right way up) at the window's device pixels. 1C.2: the
    render thread hands over the raw read-back (``RawFrame``); the image is made on the writer thread.
    Controls: the old path (an OpenGL context current in ``afterRendering``) fails on Vulkan here; on the pre-fix
    harness the Vulkan grab failed with that error and the OpenGL grab delivered a ``QImage`` made on the render thread.
    An invisible window in a child process (the graphics API is chosen once per process)."""
    import subprocess

    script = tmp_path / "grab_child.py"
    script.write_text(_GRAB_SCRIPT, encoding="utf-8")
    scene = tmp_path / "quadrants.qml"
    scene.write_text(_QUADRANTS_QML, encoding="utf-8")
    root = Path(__file__).resolve().parents[1]
    completed = subprocess.run([sys.executable, str(script), str(root), backend, str(scene)], capture_output=True,
                               text=True, timeout=120)
    lines = [line for line in completed.stdout.splitlines() if line.startswith("RESULT ")]
    assert lines, completed.stdout + completed.stderr
    out = json.loads(lines[-1][len("RESULT "):])
    assert out["delivered"] == "RawFrame", out
    assert out["size"] == out["device_size"]
    assert out["pixels"] == {"0.25,0.25": "#ff0000", "0.75,0.25": "#00ff00", "0.25,0.75": "#0000ff",
                             "0.75,0.75": "#ffffff"}
    assert out["render_thread_ms"] is not None
    assert set(out["rhi_memory"]) == {"used_mb", "unused_mb", "blocks", "allocations"}
    expected_old = "ok" if backend == "opengl" else "no current OpenGL context in afterRendering"
    assert out["old_path"] == expected_old


def test_steps_are_armed_on_precise_timers_and_fire_in_order(qt_app, tmp_path):
    """Qt's default single-shot is coarse (5 %: about 1 s at 22 s) and reordered steps planned 0.1 s apart (12 Nov: a
    grab fired before the press it was meant to follow). Every step is armed precise and fires in plan order.
    Control: the pre-fix harness armed coarse timers."""
    import time

    from PySide6.QtCore import QObject, Qt, QTimer

    steps = [d1_run.Step(0.05, "key", "esc"), d1_run.Step(0.06, "key", "esc"), d1_run.Step(0.08, "key", "esc")]
    driver = d1_run.D1Driver(steps, display=1, out=tmp_path)
    fired = []
    driver.fire = lambda index: fired.append(index)
    engine = QObject()
    driver._on_reveal(engine)
    armed = [timer for timer in engine.findChildren(QTimer) if timer.isActive()]
    assert len(armed) == 3 and all(timer.timerType() == Qt.TimerType.PreciseTimer for timer in armed)
    deadline = time.monotonic() + 5.0
    while len(fired) < 3 and time.monotonic() < deadline:
        qt_app.processEvents()
        time.sleep(0.002)
    assert fired == [0, 1, 2]


# -- teardown ---------------------------------------------------------------------------------------------------------

def _child(tmp_path, body: str) -> list[str]:
    script = tmp_path / "child.py"
    script.write_text(body, encoding="utf-8")
    return [sys.executable, str(script)]


@windows_harness
def test_a_child_that_hangs_is_ended_by_the_watchdog_and_nothing_is_left(tmp_path):
    command = _child(tmp_path, "import subprocess, sys, time\n"
                               "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])\n"
                               "time.sleep(120)\n")
    seen = {}

    def guard(pids):
        seen.setdefault("pids", set()).update(pids)
        return []

    outcome = d1_run.supervise(command, log_path=tmp_path / "runner.txt", deadline_s=3.0, guard=guard)
    assert outcome["ended"] == "watchdog" and outcome["seconds"] < 30
    assert not psutil.pid_exists(outcome["pid"]) or psutil.Process(outcome["pid"]).status() == psutil.STATUS_ZOMBIE
    for pid in seen["pids"]:                                  # the grandchild went with the tree
        assert not psutil.pid_exists(pid) or not psutil.Process(pid).is_running()


def test_a_child_that_exits_early_is_a_failure_with_its_code(tmp_path):
    outcome = d1_run.supervise(_child(tmp_path, "import sys\nprint('bye')\nsys.exit(3)\n"),
                               log_path=tmp_path / "runner.txt", deadline_s=60.0)
    assert outcome == {**outcome, "ended": "exited", "returncode": 3, "violation": None}
    assert "bye" in (tmp_path / "runner.txt").read_text()
    verdict = d1_run.analyse_run(tmp_path, outcome, [d1_run.Step(5.0, "grab", "a")])
    assert any("exited with code 3" in failure for failure in verdict["failures"])
    assert any("never revealed" in failure for failure in verdict["failures"])
    assert any("never ran" in failure for failure in verdict["failures"])


@windows_harness
def test_a_guard_violation_kills_the_run(tmp_path):
    outcome = d1_run.supervise(_child(tmp_path, "import time\ntime.sleep(120)\n"), log_path=tmp_path / "runner.txt",
                               deadline_s=60.0, guard=lambda pids: ["hwnd 1 on monitor (0, 0, 2560, 1440)"])
    assert outcome["ended"] == "guard" and outcome["violation"] and outcome["seconds"] < 30
    verdict = d1_run.analyse_run(tmp_path, outcome, [])
    assert any("the guard ended the run" in failure for failure in verdict["failures"])


# -- the verdict ------------------------------------------------------------------------------------------------------

def _state(tmp_path, *, events=("initialized", "reveal", "armed", "exit_after_stop", "finish"), results=None):
    steps = [d1_run.Step(5.0, "grab", "a")]
    state = {"events": [{"event": name, "at": i} for i, name in enumerate(events)],
             "results": results if results is not None else [{"index": 0, "step": "5:grab:a", "ok": True}],
             "received": None}
    (tmp_path / d1_run.STATE_NAME).write_text(json.dumps(state))
    (tmp_path / "logs").mkdir(exist_ok=True)
    (tmp_path / "logs" / "screensaver_frame_trace.bin").write_bytes(b"trace")
    return steps


def test_a_complete_run_passes_and_each_missing_piece_fails_it(tmp_path):
    ok = {"ended": "exited", "returncode": 0, "violation": None}
    steps = _state(tmp_path)
    assert d1_run.analyse_run(tmp_path, ok, steps)["failures"] == []
    _state(tmp_path, events=("initialized", "reveal", "armed", "finish"))
    assert any("--exit-after" in f for f in d1_run.analyse_run(tmp_path, ok, steps)["failures"])
    _state(tmp_path, results=[{"index": 0, "step": "5:grab:a", "ok": False, "error": "no item"}])
    assert any("failed: no item" in f for f in d1_run.analyse_run(tmp_path, ok, steps)["failures"])
    _state(tmp_path)
    (tmp_path / "logs" / "native_faults.log").write_text("Windows fatal exception: access violation\n")
    assert any("native fault" in f for f in d1_run.analyse_run(tmp_path, ok, steps)["failures"])
    (tmp_path / "logs" / "native_faults.log").unlink()
    (tmp_path / "logs" / "screensaver_frame_trace.bin").unlink()
    assert any("frame trace" in f for f in d1_run.analyse_run(tmp_path, ok, steps)["failures"])
    _state(tmp_path)
    assert any("watchdog" in f for f in d1_run.analyse_run(tmp_path, {**ok, "ended": "watchdog"}, steps)["failures"])


def test_posted_input_the_window_never_received_fails_a_visible_run_and_is_noted_in_a_hidden_one(tmp_path):
    ok = {"ended": "exited", "returncode": 0, "violation": None}
    _state(tmp_path, results=[{"index": 0, "step": "5:move:1,1", "ok": True}])
    steps = [d1_run.Step(5.0, "move", "1,1")]
    state = json.loads((tmp_path / d1_run.STATE_NAME).read_text())
    state["received"] = {"mouse_move": 0, "key_press": 0}
    (tmp_path / d1_run.STATE_NAME).write_text(json.dumps(state))
    visible = d1_run.analyse_run(tmp_path, ok, steps)
    hidden = d1_run.analyse_run(tmp_path, ok, steps, hidden=True)
    assert any("no mouse event" in f for f in visible["failures"])
    assert hidden["failures"] == [] and any("no mouse event" in n for n in hidden["notes"])
    state["received"]["mouse_move"] = 2
    (tmp_path / d1_run.STATE_NAME).write_text(json.dumps(state))
    assert d1_run.analyse_run(tmp_path, ok, steps)["failures"] == []


# -- the parent end to end, with the child and the displays faked ------------------------------------------------------

def _main(monkeypatch, tmp_path, argv, *, displays=(D0, D1), outcome=None, displays_off=None, supervise=None):
    monkeypatch.setattr(d1_run.live_check, "displays_off_reason", lambda **_kwargs: displays_off)
    monkeypatch.setattr(d1_run, "enumerate_displays", lambda: list(displays))
    monkeypatch.setattr(d1_run, "win32_monitors", lambda: list(MONITORS))
    launched = []

    def fake_supervise(command, **kwargs):
        if supervise is not None:
            return supervise(command, **kwargs)
        launched.append((command, kwargs))
        out = Path(command[command.index("--out") + 1])
        launched.append(("profile_during_run", (out / "profile" / "SRPSS_Dashboard" / "settings_v3.json").is_file()))
        return outcome or {"ended": "exited", "returncode": 1, "violation": None, "pid": 0, "seconds": 0.1}

    monkeypatch.setattr(d1_run, "supervise", fake_supervise)
    with artifact_paths.use_root(tmp_path / ".artifacts"):
        out = artifact_paths.evidence_dir("display", "d1_run", "unit")
        code = d1_run.main(["--display", "1", "--profile", str(_fake_appdata(tmp_path)), "--out", str(out), *argv])
        from tools import evidence_media
        evidence_media._PENDING.clear()          # the CLI's finish() is not part of main(); nothing is published here
    return code, launched


def test_a_refused_display_starts_nothing_and_leaves_nothing(monkeypatch, tmp_path):
    code, launched = _main(monkeypatch, tmp_path, [], displays=(D1,))
    assert code == 2 and launched == []
    assert not (tmp_path / ".artifacts").exists()


@windows_harness
@pytest.mark.parametrize("display", [0, 1])
def test_a_private_desktop_run_may_name_any_display_and_starts_its_child_on_that_desktop(
        monkeypatch, tmp_path, display):
    from tools import private_desktop

    _code, launched = _main(monkeypatch, tmp_path, ["--private-desktop", "--display", str(display)])
    command, kwargs = launched[0]
    assert "--private-desktop" in command and "--hidden" not in command and "--allow-primary" not in command
    desktop = kwargs["start"].__self__
    assert isinstance(desktop, private_desktop.PrivateDesktop)
    assert kwargs["guard"](set()) == []                                     # the guard asks only about that desktop
    monkeypatch.setattr(private_desktop, "active_desktop_name", lambda: desktop.name)
    assert kwargs["guard"](set()) == [f"the private desktop {desktop.name} became the active one"]

    (tmp_path / "control").mkdir()
    _code, launched = _main(monkeypatch, tmp_path / "control", ["--hidden"])            # control: every other run starts here
    assert launched[0][1]["start"] is None


def test_a_private_desktop_run_needs_no_permission_and_takes_every_step_but_a_screen_grab(capsys):
    plan = ["--display", "0", "--private-desktop", "--with-hidden-display", "1", "--seconds", "30"]
    d1_run.check_plan(d1_run.parse_args([*plan, "--step", "5:settings:open", "--step", "8:settings:close",
                                         "--step", "9:click@1:10,10", "--step", "10:pause:on",
                                         "--step", "11:displays:off", "--step", "12:displays:on",
                                         "--step", "13:pause:off"]))
    with pytest.raises(d1_run.Refusal, match="not shown"):
        d1_run.check_plan(d1_run.parse_args([*plan, "--step", "5:screen:a"]))
    for extra in (["--hidden"], ["--allow-primary"], ["--allow-primary", "--second-display-visible"]):
        with pytest.raises(SystemExit):
            d1_run.parse_args([*plan, *extra])
    for step in ("5:settings:", "5:settings:toggle", "5:settings@1:open", "5:pause:toggle", "5:displays@1:off"):
        with pytest.raises(SystemExit):
            d1_run.parse_args([*plan, "--step", step])


@windows_harness
def test_a_failed_run_still_deletes_the_profile_copy_and_keeps_its_settings(monkeypatch, tmp_path):
    code, launched = _main(monkeypatch, tmp_path, ["--mode", "devcurve", "--step", "5:grab:a"])
    assert code == 3
    command, kwargs = launched[0]
    assert launched[1] == ("profile_during_run", True)
    assert kwargs["deadline_s"] > 30 and kwargs["guard"] is not None
    out = Path(command[command.index("--out") + 1])
    assert not (out / "profile").exists(), "the profile copy outlived the run"
    mc = json.loads((out / "run_settings_v3_dashboard.visualizer.json").read_text())
    assert mc["snapshot"]["widgets"]["spotify_visualizer"]["mode"] == "devcurve"
    summary = json.loads((out / "summary.json").read_text())
    assert summary["failures"] and json.loads((out / "plan.json").read_text())["display"]["index"] == 1


def test_a_d1_run_refuses_while_windows_reports_the_displays_off(monkeypatch, tmp_path):
    code, launched = _main(monkeypatch, tmp_path, [], displays_off="Windows reports the displays off")
    assert code == 2 and launched == []


# -- the declared sleep window (NF rehearsal, 29 Nov) -------------------------------------------------------------------

# The 29 Nov rehearsal's kill: the LG TV out of the topology, the saver's window nearest the MSI.
OFF_D1 = "hwnd 108991602 class Qt6120QWindowToolSaveBits rect (2560, -3, 6400, 2160) on monitor (0, 0, 3840, 2160)"


def test_a_sleep_step_parses_and_must_close_before_the_self_exit():
    assert d1_run.parse_step("20:sleep:75") == d1_run.Step(20.0, "sleep", "75")
    assert d1_run.parse_step("20:sleep:7.50").text() == "20:sleep:7.5"
    for bad in ("5:sleep:0", "5:sleep:-3", "5:sleep:x", "5:sleep:601", "5:sleep@0:10", "5:sleep:nan"):
        with pytest.raises(Exception):
            d1_run.parse_step(bad)
    d1_run.check_plan(d1_run.parse_args(["--display", "1", "--seconds", "20", "--step", "2:sleep:15"]))
    with pytest.raises(d1_run.Refusal, match="sleep window must close"):
        d1_run.check_plan(d1_run.parse_args(["--display", "1", "--seconds", "20", "--step", "3:sleep:15"]))


class _Screen:
    def __init__(self, name):
        self._name = name

    def name(self):
        return self._name


class _Window:
    def __init__(self, screen, rect, dpr=1.5, hwnd=1):
        from PySide6.QtCore import QRect

        self._screen, self._rect, self._dpr, self._hwnd = _Screen(screen), QRect(*rect), dpr, hwnd

    def geometry(self):
        return self._rect

    @property
    def bound_screen(self):
        return self._screen

    def devicePixelRatio(self):
        return self._dpr

    def winId(self):
        return self._hwnd


def _sleep_driver(tmp_path, seconds, *, settle_s=0.2):
    """A driver whose engine has one live unit on screen 1 (the LG TV at the rehearsal's geometry) and whose
    screen signals are a fake QGuiApplication's."""
    from types import SimpleNamespace

    from PySide6.QtCore import QObject, Signal

    class Screens(QObject):
        screenRemoved = Signal(object)
        screenAdded = Signal(object)

    unit = SimpleNamespace(screen_index=1, is_retired=False,
                           runtime=SimpleNamespace(window=_Window("LG TV", (2560, -2, 2560, 1442), hwnd=49746302)))
    driver = d1_run.D1Driver([d1_run.Step(1.0, "sleep", f"{seconds:g}")], display=1, out=tmp_path)
    driver._engine = SimpleNamespace(display_manager=SimpleNamespace(displays=[unit]))
    driver._screens = Screens()
    driver.sleep_settle_s = settle_s
    return driver, unit


def _until_closed(qt_app, driver, limit_s=5.0):
    import time

    deadline = time.monotonic() + limit_s
    while not driver.results and time.monotonic() < deadline:
        qt_app.processEvents()
        time.sleep(0.005)
    assert driver.results, "the sleep window never closed"
    return driver.results[0]


def test_a_sleep_window_records_the_screen_leaving_and_rejoining_and_passes_when_the_window_is_back(qt_app, tmp_path):
    """The rehearsal's sequence faked: the TV leaves (the window pushed to the MSI), rejoins, the product rebuilds a
    new window at the old geometry; the window closes a settle after the TV is back, and passes."""
    driver, unit = _sleep_driver(tmp_path, 5.0)
    driver.fire(0)
    tv = _Screen("LG TV")
    unit.runtime.window = _Window("MSI G321Q", (0, 0, 2560, 1442), hwnd=49746302)       # Windows moved it
    driver._screens.screenRemoved.emit(tv)
    driver._screens.screenAdded.emit(tv)
    unit.runtime.window = _Window("LG TV", (2560, -2, 2560, 1442), hwnd=108991602)      # the product's rebuild
    row = _until_closed(qt_app, driver)
    assert row["ok"] and row["returned"] and row["closed_by"] == "settled"
    assert [r["screen"] for r in row["screens_removed"]] == ["LG TV"] == [r["screen"] for r in row["screens_added"]]
    assert row["reference"]["hwnd"] == 49746302 and row["after"]["hwnd"] == 108991602     # a new window, same place
    events = {event["event"]: event for event in driver.events}
    assert events["screen_removed"]["windows"][0]["screen"] == "MSI G321Q"                 # where it was meanwhile
    assert events["sleep_open"]["seconds"] == 5.0 and events["sleep_close"]["ok"]
    verdict = d1_run.analyse_run(tmp_path, {"ended": "exited", "returncode": 0, "violation": None}, driver.steps)
    assert not any("sleep" in failure for failure in verdict["failures"]) and verdict["notes"] == []


def test_a_window_that_never_returns_fails_the_sleep_step(qt_app, tmp_path):
    """Negative controls: the TV back but the window left on the MSI fails at the settle; the TV never back fails at
    the declared window's end; both are failures in the verdict, never a silent pass."""
    driver, unit = _sleep_driver(tmp_path, 5.0)
    driver.fire(0)
    tv = _Screen("LG TV")
    unit.runtime.window = _Window("MSI G321Q", (0, 0, 2560, 1442))
    driver._screens.screenRemoved.emit(tv)
    driver._screens.screenAdded.emit(tv)
    row = _until_closed(qt_app, driver)
    assert not row["ok"] and row["closed_by"] == "settled" and "not back on LG TV" in row["error"]
    verdict = d1_run.analyse_run(tmp_path, {"ended": "exited", "returncode": 0, "violation": None}, driver.steps)
    assert any("step 1:sleep:5 failed: the window is not back" in f for f in verdict["failures"])

    gone = tmp_path / "gone"
    gone.mkdir()
    driver, unit = _sleep_driver(gone, 0.4, settle_s=10.0)
    driver.fire(0)
    driver._screens.screenRemoved.emit(_Screen("LG TV"))
    unit.is_retired = True                                         # torn down, nothing rebuilt
    row = _until_closed(qt_app, driver)
    assert not row["ok"] and row["closed_by"] == "window_end" and "0 live display units" in row["after"]["error"]


def _sleep_guard(tmp_path, events, monitors, clock):
    state = tmp_path / d1_run.STATE_NAME
    state.write_text(json.dumps({"events": events}))
    inner = lambda pids: [OFF_D1]                                    # noqa: E731  the window off the TV, every scan
    return d1_run.sleep_window_guard(inner, MONITORS[1], state, monitors=lambda: monitors["now"],
                                     clock=lambda: clock["now"]), state


def test_the_sleep_guard_admits_the_display_leaving_only_inside_the_declared_window(tmp_path):
    monitors, clock = {"now": list(MONITORS)}, {"now": 100.0}
    opened = [{"event": "reveal"}, {"event": "sleep_open", "index": 2, "seconds": 60.0}]
    guard, state = _sleep_guard(tmp_path, opened, monitors, clock)

    # The TV present: a window off it is a kill even inside the window (never Display 0 while D1 is there).
    assert guard({1}) == [OFF_D1]
    monitors["now"] = MONITORS[:1]                                   # the TV leaves the topology
    clock["now"] = 101.0
    assert guard({1}) == [] and guard({1}) == []                     # admitted, recorded once
    assert len(guard.record["admitted"]) == 1 and guard.record["admitted"][0]["windows"] == [OFF_D1]
    monitors["now"] = list(MONITORS)                                 # the TV rejoins: the settle runs
    clock["now"] = 110.0
    assert guard({1}) == []
    clock["now"] = 110.0 + d1_run.SLEEP_SETTLE_S + 0.1
    assert guard({1}) == [OFF_D1]                                    # back, settled, still off it: strict
    assert [row["chosen_present"] for row in guard.record["topology"]] == [False, True]

    # Closed by the runner: strict at once, the TV gone or not.
    monitors["now"] = MONITORS[:1]
    state.write_text(json.dumps({"events": [*opened, {"event": "sleep_close", "index": 2, "ok": False}]}))
    assert guard({1}) == [OFF_D1]


def test_the_sleep_guard_is_strict_without_the_declared_step_and_after_its_own_bound(tmp_path):
    """Negative controls: the same sequence without a ``sleep_open`` kills at once; a window the runner never closes
    stops being admitted N + SLEEP_STATE_SLACK_S s after the guard first read it."""
    monitors, clock = {"now": MONITORS[:1]}, {"now": 0.0}
    guard, state = _sleep_guard(tmp_path, [{"event": "reveal"}], monitors, clock)
    assert guard({1}) == [OFF_D1] and guard.record["admitted"] == []

    state.write_text(json.dumps({"events": [{"event": "sleep_open", "index": 0, "seconds": 30.0}]}))
    clock["now"] = 1.0
    assert guard({1}) == []
    state.write_text("{ partial")                                    # mid-write: the last good read stands
    clock["now"] = 1.0 + 30.0 + d1_run.SLEEP_STATE_SLACK_S - 0.1
    assert guard({1}) == []
    clock["now"] = 1.0 + 30.0 + d1_run.SLEEP_STATE_SLACK_S + 0.1
    assert guard({1}) == [OFF_D1]


@windows_harness
def test_the_run_admits_the_rehearsal_sequence_only_with_a_declared_sleep_window(monkeypatch, tmp_path):
    """The parent end to end: the 29 Nov sequence (the TV out of the topology, the window nearest the MSI) kills a
    run without a sleep step (exit 5, as on the day) and is admitted and recorded with one."""
    monkeypatch.setattr(d1_run, "off_display_windows", lambda pids, monitor, **_kw: [OFF_D1])

    def supervise(command, **kwargs):
        out = Path(command[command.index("--out") + 1])
        declared = any(token.startswith("--step=") and ":sleep:" in token for token in command)
        events = [{"event": "sleep_open", "index": 0, "seconds": 40.0}] if declared else []
        (out / d1_run.STATE_NAME).write_text(json.dumps({"events": events, "results": []}))
        monkeypatch.setattr(d1_run, "win32_monitors", lambda: list(MONITORS[:1]))      # the TV leaves
        found = kwargs["guard"]({1})
        return {"ended": "guard" if found else "exited", "returncode": 1 if found else 0,
                "violation": found or None, "pid": 0, "seconds": 0.1}

    code, _ = _main(monkeypatch, tmp_path / "plain", ["--seconds", "60", "--step", "5:grab:a"], supervise=supervise)
    assert code == 5
    code, _ = _main(monkeypatch, tmp_path / "slept", ["--seconds", "60", "--step", "5:sleep:40"],
                    supervise=supervise)
    assert code == 3                                                 # not the guard: the fake run lacks a reveal
    summary = json.loads(next((tmp_path / "slept" / ".artifacts").rglob("summary.json")).read_text())
    assert summary["outcome"]["ended"] == "exited"
    assert summary["outcome"]["sleep_guard"]["admitted"][0]["windows"] == [OFF_D1]


def test_a_read_back_is_kept_until_qt_filled_it_and_pruned_only_on_its_own_thread():
    """R-283: a grab dropped before Qt filled its QRhiReadbackResult freed it under Qt (an access violation in
    QRhi::beginFrame). Kept whoever drops the grab; pruned only on the recording thread, since Qt sets pixelSize
    before it writes the data and another window's thread could otherwise free a result mid-write."""
    import threading

    class Size:
        def __init__(self):
            self.empty = True

        def isEmpty(self):
            return self.empty

    class Result:
        def __init__(self):
            self.pixelSize = Size()

    saved = list(d1_run._READBACKS_IN_FLIGHT)
    d1_run._READBACKS_IN_FLIGHT.clear()
    try:
        result = Result()
        d1_run._keep_readback(result)
        result.pixelSize.empty = False                       # Qt filled it, on this (the recording) thread

        other = threading.Thread(target=d1_run._keep_readback)
        other.start()
        other.join()
        assert [r for _, r in d1_run._READBACKS_IN_FLIGHT] == [result], "another thread pruned a result"

        unfilled = Result()
        d1_run._keep_readback(unfilled)
        assert [r for _, r in d1_run._READBACKS_IN_FLIGHT] == [unfilled], "kept after Qt filled it, or dropped early"
    finally:
        d1_run._READBACKS_IN_FLIGHT[:] = saved
