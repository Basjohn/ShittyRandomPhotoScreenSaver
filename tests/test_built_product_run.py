"""``tools/built_product_run.py``: what it refuses, and that a built product's folders all move into its sandbox.

No product is started here, and nothing about a product's own values is judged.
"""
from __future__ import annotations

import argparse
import ast
import json
import logging
import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.logging.logger import MainLogFormatter
from tools import artifact_paths, evidence_media
from tools import built_product_run as run

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows products and desktops")


@pytest.fixture
def sandbox(tmp_path, monkeypatch) -> Path:
    monkeypatch.setattr(run, "SANDBOX_PARENT", tmp_path)
    return tmp_path / "one_run"


def _ready(sandbox: Path, settings: dict) -> None:
    profile = sandbox / "home" / "AppData" / "Roaming" / "SRPSS"
    profile.mkdir(parents=True)
    (profile / "settings_v3.json").write_text(json.dumps(settings), encoding="utf-8")
    beat = run.heartbeat_file(sandbox)
    beat.parent.mkdir(parents=True)
    beat.write_text(json.dumps({"updated_at": time.time() + 86400, "pid": 0, "owner_pid": 0, "persistent": True}),
                    encoding="utf-8")


def test_only_a_release_folder_with_one_known_product_is_run(tmp_path):
    with pytest.raises(run.Refusal, match="installed"):
        run.find_product(Path(os.environ["SystemRoot"]) / "System32")
    with pytest.raises(run.Refusal, match="installed"):
        run.find_product(Path(os.environ["ProgramData"]) / "SRPSS")
    folder = tmp_path if not any(run._inside(tmp_path, root) for root in run._installed_roots()) else None
    if folder is None:
        pytest.skip("the test folder is itself under an installed root")
    with pytest.raises(run.Refusal, match="0 known"):
        run.find_product(folder)
    (folder / "SRPSS_Dashboard.exe").write_bytes(b"")
    assert run.find_product(folder)[1] == "dashboard"


@pytest.mark.parametrize("path", ["C:/Temp/run", "D:/Temp/run", str(run.SANDBOX_PARENT), "D:/Temp/Scratch/SRPSS"])
def test_a_sandbox_outside_the_tools_own_scratch_is_refused(path):
    with pytest.raises(run.Refusal, match="sandbox"):
        run.check_sandbox(Path(path))
    assert os.path.splitdrive(run.SANDBOX_PARENT)[0].upper() == "D:"


def test_a_second_run_in_the_same_folder_is_refused_before_it_touches_anything(sandbox, monkeypatch):
    inside = []

    def scene(folder, args, exe, kind):
        inside.append(folder)
        if len(inside) == 1:                            # a second run starts while the first is on
            with pytest.raises(run.Refusal, match="another run"):
                run.run_scene(args, exe, kind)
        return {}

    monkeypatch.setattr(run, "_run_in", scene)
    args = SimpleNamespace(sandbox=sandbox)
    run.run_scene(args, Path("product.exe"), "dashboard")
    assert inside == [sandbox]
    run.run_scene(args, Path("product.exe"), "dashboard")       # the first has ended
    assert inside == [sandbox, sandbox]


def test_every_folder_a_product_reads_moves_and_nothing_of_this_process_is_changed(sandbox):
    base = {"Path": "x", "UserProfile": "C:/Users/me", "APPDATA": "C:/a", "LOCALAPPDATA": "C:/b", "ProgramData": "C:/c",
            "TEMP": "C:/t", "HOMEDRIVE": "C:", "QT_QPA_PLATFORM": "offscreen", "PYTHONPATH": "C:/p"}
    before = dict(base)
    moved = run.sandbox_environment(sandbox, base)
    assert base == before
    assert not any(value.startswith("C:") and not run._inside(Path(value), sandbox) for value in moved.values()
                   if os.path.splitdrive(value)[1])
    for name in run.MOVED_FOLDERS:
        assert run._inside(Path(moved[name]), sandbox), name
    names = [name.upper() for name in moved]
    assert len(names) == len(set(names))                    # Windows reads one of two spellings, and not always the new one
    assert "QT_QPA_PLATFORM" not in moved and "PYTHONPATH" not in moved and moved["Path"] == "x"


def test_nothing_starts_with_a_sound_on_or_without_the_helper_heartbeat(sandbox):
    _ready(sandbox, {"input": {"widget_glow_jedi_mode": False}, "widgets": {"gmail": {"play_sound_on_new_mail": False}}})
    run.check_ready_to_start(sandbox)

    settings = sandbox / "home/AppData/Roaming/SRPSS/settings_v3.json"
    quiet = settings.read_text(encoding="utf-8")
    settings.write_text(quiet.replace('"play_sound_on_new_mail": false', '"play_sound_on_new_mail": true'), encoding="utf-8")
    with pytest.raises(run.Refusal, match="play_sound_on_new_mail"):
        run.check_ready_to_start(sandbox)
    settings.write_text(quiet, encoding="utf-8")

    beat = run.heartbeat_file(sandbox)
    stale = json.loads(beat.read_text(encoding="utf-8")) | {"updated_at": time.time() - 60}
    beat.write_text(json.dumps(stale), encoding="utf-8")
    with pytest.raises(run.Refusal, match="heartbeat"):
        run.check_ready_to_start(sandbox)
    beat.unlink()
    with pytest.raises(run.Refusal, match="heartbeat"):
        run.check_ready_to_start(sandbox)


def test_an_empty_profile_is_refused(sandbox):
    with pytest.raises(run.Refusal, match="no settings"):
        run.check_ready_to_start(sandbox)


def test_the_operators_display_is_refused(capsys):
    assert run.main(["D:/anything", "--display", "0"]) == 5
    assert "REFUSED" in capsys.readouterr().out


@pytest.mark.parametrize("monitors, used", ((2, 1), (1, 0)))
def test_display_0_stands_in_only_while_the_named_one_is_off(monkeypatch, monitors, used):
    asked = SimpleNamespace(GetSystemMetrics=lambda metric: monitors if metric == 80 else 0)
    monkeypatch.setattr(run.ctypes, "windll", SimpleNamespace(user32=asked))
    assert run.one_that_is_on(1) == used


def test_every_run_of_all_scenes_may_start_while_the_named_display_is_off(monkeypatch, tmp_path):
    """28 Dec: ``all`` handed its runs the display that stood in, and each of them refused it."""
    started = []

    def call(command, **_kwargs):
        started.append(command[command.index("--display") + 1])
        return SimpleNamespace(returncode=0, stdout="{}", stderr="")

    monkeypatch.setattr(run, "one_that_is_on", lambda _display: 0)
    monkeypatch.setattr(run, "find_product", lambda _folder: (tmp_path / "a.exe", "dashboard"))
    monkeypatch.setattr(run.subprocess, "run", call)
    monkeypatch.setattr(run.evidence_media, "redirect_output", lambda *_args: tmp_path)
    with run.artifact_paths.use_root(tmp_path / "artifacts"):       # a fresh worktree's real one would be linked first, by a command
        run.main([str(tmp_path), "--scene", "all"])
    assert started and "0" not in started


def test_no_posted_key_can_reach_sound_or_the_screen_capture():
    media_volume_and_capture = {0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0xDC, *range(0xAD, 0xB8)}
    assert not media_volume_and_capture & set(run.KEYS.values())


def test_pixels_are_read_one_way_only():
    """On a private desktop every other read returns the user's real screen (23 Dec: a prototype saved the operator's)."""
    tree = ast.parse(Path(run.__file__).read_text(encoding="utf-8"))
    called = [node.func.attr for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)]
    assert not {"BitBlt", "StretchBlt", "grabWindow", "grab", "GetDC"} & set(called)
    assert called.count("PrintWindow") == 1
    flags = [node.args[2].id for node in ast.walk(tree) if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Attribute) and node.func.attr == "PrintWindow"]
    assert flags == ["PW_RENDERFULLCONTENT"] and run.PW_RENDERFULLCONTENT == 2


def test_a_blank_window_is_no_picture_and_a_strange_one_is_not_kept():
    from PIL import Image
    flat = Image.new("RGB", (320, 180), (7, 7, 7))
    flat.putpixel((3, 3), (12, 10, 9))
    assert run.is_blank(flat)
    ours = Image.new("RGB", (320, 180), next(iter(run.WALLPAPERS.values())))
    ours.paste((240, 240, 240), (0, 0, 160, 90))
    assert not run.is_blank(ours) and run.shows_a_wallpaper(ours)
    strange = Image.linear_gradient("L").convert("RGB")
    assert not run.is_blank(strange) and not run.shows_a_wallpaper(strange)


def test_the_log_reader_tells_a_fault_from_the_tools_own_noise(tmp_path):
    (tmp_path / "screensaver.log").write_text(
        "x │ [ICON] Application icon from D:/p/SRPSS.ico\n"
        "╭─── ⚠  WARNING ─────\n│  2026-12-23 01:28:45   ·   engine.display\n├────\n│  Something is wrong\n╰────\n",
        encoding="utf-8")
    (tmp_path / "diagnostic_crash.log").write_text(
        "Windows fatal exception: code 0x8001010d\nWindows fatal exception: access violation\n", encoding="utf-8")
    said = run.read_logs([tmp_path], 0)
    assert said["facts"]["icon"] and len(said["warnings"]) == 1 and "Something is wrong" in said["warnings"][0]
    assert len(said["automation_noise"]) == 1 and len(said["faults"]) == 1 and "access violation" in said["faults"][0]


@pytest.mark.parametrize("level", [logging.WARNING, logging.ERROR, logging.CRITICAL])
def test_a_record_is_read_at_every_level_as_the_products_own_logger_draws_it(tmp_path, level):
    record = logging.LogRecord("engine.x", level, __file__, 1, "Something is wrong", None, None)
    drawn = MainLogFormatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s").format(record)
    (tmp_path / "screensaver.log").write_text(drawn + "\n", encoding="utf-8")
    [said] = run.read_logs([tmp_path], 0)["warnings"]
    assert said.startswith(logging.getLevelName(level)) and "Something is wrong" in said


@pytest.mark.parametrize("line, started", [
    ("bootstrap reused healthy-helper source=run_session_start", False),
    ("bootstrap task-launched source=run_session_start", True),
    ("launch attempt cwd=C:/x command=['y']", True),
])
def test_a_started_helper_is_noticed(line, started):
    assert bool(run.HELPER_STARTED.search(line)) is started


def test_the_first_draw_is_counted_from_the_modes_own_first_second():
    line = "2026-12-23 02:00:{:02d} - x - INFO - [PERF] [PERF_HUD] screen=1 transition=T_idle viz_mode={} viz_draw_fps={} viz_revision_hz=0"
    log = "\n".join(line.format(*row) for row in [(1, "none", "0.00"), (5, "sphere", "0.00"), (6, "sphere", "0.00"),
                                                  (9, "sphere", "43.73")])
    assert run.first_draw_seconds(log) == 4
    assert run.first_draw_seconds(log.rsplit("\n", 1)[0]) is None


@pytest.mark.parametrize("name, unwanted", [
    ("_srpss_audio_core.pyd", True), ("_srpss_audio_listener.pyd", True), ("first.APE", True), ("client_secrets.json", True),
    ("Qt6Multimedia.dll", True), ("QtMultimedia.pyd", True), ("ffmpegmediaplugin.dll", True), ("avcodec-63.dll", True),
    ("_srpss_app_sound.pyd", False), ("libavif-16.dll", False),
    ("settings_v3.json", True), ("_srpss_native_core.pyd", False), ("_portaudiowpatch.pyd", False), ("tutuogg.ogg", False),
    ("SystemAudioOSDPresentation.qml", False), ("media-player-nine.srappearance", False)])
def test_the_music_players_parts_and_private_files_are_unwanted_and_the_products_own_are_not(name, unwanted):
    assert bool(run.UNWANTED.search(name)) is unwanted


def test_the_drivers_updater_is_not_the_products_leftover_and_a_worker_or_an_unknown_process_is():
    updaters = {1: "nvngx_update.exe", 2: "conhost.exe", 3: "NVNGX_Update.exe"}
    assert run.left_behind(updaters) == {}
    assert run.left_behind({**updaters, 4: "SRPSS_Screensaver.exe", 5: "?"}) == {4: "SRPSS_Screensaver.exe", 5: "?"}


def test_the_job_names_what_it_holds():
    script = ("import subprocess, sys; from tools import built_product_run as run; job = run.Job(); "
              "child = subprocess.Popen([sys.executable, '-c', 'input()'], stdin=subprocess.PIPE, creationflags=0x08000000); "
              "print(sorted(job.names().values())); child.communicate(b'x')")
    said = subprocess.run([sys.executable, "-c", script], cwd=Path(run.__file__).parents[1], capture_output=True,
                          text=True, timeout=60, creationflags=0x08000000)
    assert "python" in said.stdout.lower(), said.stderr


def test_a_mode_draws_only_when_its_own_rate_is_above_zero():
    line = "[PERF_HUD] screen=1 transition=T_idle viz_mode={} viz_draw_fps={} viz_revision_hz=0"
    assert run.DRAWS.search(line.format("sphere", "0.40")) and run.DRAWS.search(line.format("sphere", "43"))
    assert not any(run.DRAWS.search(line.format(*row)) for row in [("sphere", "0"), ("sphere", "0.00"), ("none", "43.00")])


def test_the_slots_hold_the_sandboxs_own_layout_and_the_product_would_find_the_first_ones_picture(tmp_path):
    """The names the tool writes are the product's: else a run would say "not found" of a picture nobody could find."""
    from core.settings import SettingsManager
    from core.settings.layout_slots import capture_layout_slot, layout_slot_fingerprint, stored_layout_slot
    from engine.layout_slot_previews import PICTURES_FOLDER, _picture_name

    manager = SettingsManager(application="Dashboard", storage_base_dir=tmp_path)
    run._save_slots(manager, pictured=True)
    widgets = manager.get("widgets")
    held = [stored_layout_slot(widgets, slot) for slot in (run.PICTURED_SLOT, run.BARE_SLOT)]
    assert held[0] == held[1] == capture_layout_slot(widgets)
    names = [path.name for path in (Path(manager.get_settings_dir()) / PICTURES_FOLDER).iterdir()]
    assert names == [_picture_name(run.PICTURED_SLOT, layout_slot_fingerprint(held[0]))]


def test_an_output_outside_the_evidence_layout_is_refused(tmp_path, capsys):
    with artifact_paths.use_root(tmp_path / ".artifacts"), pytest.raises(SystemExit) as refused:
        run.main(["D:/anything", "--out", str(tmp_path / "elsewhere")])
    assert refused.value.code == 2 and "evidence layout" in capsys.readouterr().err


@pytest.mark.parametrize("child_code, published", [(0, True), (1, False)])
def test_a_whole_set_shares_one_folder_that_is_published_only_when_sound(tmp_path, monkeypatch, child_code, published):
    given = set()

    def child(command, **_options):
        out = Path(command[command.index("--out") + 1])
        given.add(out)
        out.mkdir(parents=True, exist_ok=True)
        (out / f"{command[command.index('--scene') + 1]}.json").write_text("{}", encoding="utf-8")
        return subprocess.CompletedProcess(command, child_code, "", "")
    monkeypatch.setattr(run.subprocess, "run", child)
    with artifact_paths.use_root(tmp_path / ".artifacts"):
        destination = artifact_paths.evidence_dir("build", run.OWNER, "a_set")
        args = argparse.Namespace(folder=tmp_path, mode="bubble", display=1, backend="", sandbox=None, out=destination)
        code = evidence_media.finish(run.run_all(args))
        assert code == child_code and len(given) == 1 and artifact_paths.in_scratch(next(iter(given)))
    assert destination.is_dir() is published and next(iter(given)).is_dir() is not published
    kept = destination if published else next(iter(given))
    assert {"probe.json", "saver.json", "mode.json"} <= {path.name for path in kept.iterdir()}


def test_every_runs_logs_are_kept_and_two_of_one_name_both_stay(tmp_path):
    folders = [tmp_path / "logs", tmp_path / "unpacked_logs", tmp_path / "absent"]
    for folder in folders[:2]:
        folder.mkdir()
        (folder / "screensaver.log").write_text(folder.name, encoding="utf-8")
        (folder / "empty.log").touch()
    run.keep_logs(folders, tmp_path / "kept")
    kept = [path for path in (tmp_path / "kept").rglob("*") if path.is_file()]
    assert sorted(path.read_text(encoding="utf-8") for path in kept) == ["logs", "unpacked_logs"]


@pytest.mark.parametrize("shown", ["renewed in place", "on screen already", "a new display", None])
def test_a_slot_counts_as_loaded_however_the_saver_shows_it_and_never_before(monkeypatch, shown):
    """24 Dec: a load renews the display in place now, and the tool still waited for a new one."""
    from engine import renewal_fades
    records = []
    monkeypatch.setattr(renewal_fades.logger, "info", lambda text, *values: records.append(text % values))
    renewal = object.__new__(renewal_fades.RenewalFades)
    renewal._fade, renewal._after_reveal = renewal_fades.LAYOUT_LOAD, ()
    renewal._drop_reveal, renewal._live_manager = lambda: None, lambda: None
    log, said, keys = ["[STARTUP_REVEAL] Display ready"], [], []

    def key(_window, name):
        keys.append(name)
        if len(keys) == 2:                      # the first press only shows the slot
            log.append("[LAYOUT_SLOT] Loaded Quick layout slot 2")
            if shown == "renewed in place":
                renewal._reveal_finished(0)
                log.extend(records)
            elif shown == "on screen already":
                log.append("[LAYOUT_LOAD] slot_load: this layout is on screen already")
            elif shown:
                log.append("[STARTUP_REVEAL] Display ready")

    hand = argparse.Namespace(windows=lambda: [(1, "SRPSS")], key=key, say=lambda text, **_facts: said.append(text),
                              wait=lambda ready, _seconds: ready(), log_text=lambda: "\n".join(log))
    monkeypatch.setattr(run.time, "sleep", lambda _seconds: None)
    assert run._load_slot(hand, "2") is bool(shown) and len(said) == 1
