"""``main_player.py``, the music player's own start, in development (Docs/Future_Work/ShittyMusicPlayer/Hosts.md, 8.1)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import main_player
from core import smp as gate
from core.product import DASHBOARD, PLAYER, PRODUCTS, SCREENSAVER
from core.settings.json_store import determine_storage_path
from core.settings.settings_manager import SettingsManager
from tests.test_application_kernel import SCREENSAVER as SCREENSAVERS_HALF

ROOT = Path(__file__).resolve().parents[1]

# The entry file as Python starts it, in a process and folders of its own; the machine's displays stay out of it.
_START = f"""
import json, runpy, sys
sys.path.insert(0, {str(ROOT)!r})
sys.argv = ["main_player.py", *sys.argv[1:]]
if "--smp" in sys.argv:
    from core import display_power
    display_power.create_display_power_backend = lambda *_a, **_k: display_power.InertDisplayPowerBackend("a test")
before = set(sys.modules)
code = 0
try:
    runpy.run_path({str(ROOT / "main_player.py")!r}, run_name=sys.argv.pop() if sys.argv[-1].startswith("__") else "__main__")
except SystemExit as leave:
    code = leave.code
print("RESULT " + json.dumps([code, sorted(set(sys.modules) - before)]))
"""


def _start(folder: Path, *args: str) -> tuple[int, list[str]]:
    env = dict(os.environ)
    for name in ("APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME"):
        (folder / name).mkdir(parents=True, exist_ok=True)
        env[name] = str(folder / name)
    run = subprocess.run([sys.executable, "-c", _START, *args], cwd=folder, env=env, capture_output=True, text=True,
                         timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    said = [line for line in run.stdout.splitlines() if line.startswith("RESULT ")]
    assert said, run.stderr
    return tuple(json.loads(said[-1].removeprefix("RESULT ")))


def _files(folder: Path) -> dict[str, bytes]:
    return {str(path.relative_to(folder)): path.read_bytes() for path in folder.rglob("*") if path.is_file()}


def test_a_closed_gate_reads_and_writes_nothing(tmp_path, monkeypatch, capsys):
    code, loaded = _start(tmp_path)
    assert code == 2 and _files(tmp_path) == {}
    assert not [name for name in loaded if name.startswith(("PySide6", "engine", "core.settings", "core.logging", "main"))]
    monkeypatch.setattr(sys, "argv", ["main_player.py", gate.SMP_FLAG])
    monkeypatch.setattr(gate, "is_compiled_runtime", lambda: True)                  # no build opens it either
    assert main_player.main() == 2 and gate.SMP_FLAG in capsys.readouterr().err


def test_the_player_starts_on_its_own_settings_and_leaves_the_others_as_they_were(tmp_path):
    """A kernel without the screensaver engine, which ends by itself: there is no window to close yet."""
    roaming = tmp_path / ("APPDATA" if sys.platform == "win32" else "XDG_CONFIG_HOME")
    for product in (SCREENSAVER, DASHBOARD):
        SettingsManager(application=product.name, storage_base_dir=roaming).flush()
    others = _files(roaming)
    assert len({Path(name).parts[0] for name in others}) == 2
    code, loaded = _start(tmp_path, gate.SMP_FLAG, f"--log-dir={tmp_path / 'logs'}")
    assert code == 0
    assert "engine.application_kernel" in loaded and not [name for name in loaded if name.startswith((*SCREENSAVERS_HALF, "smp."))]
    assert "main" not in loaded
    after = _files(roaming)
    assert {name: after[name] for name in others} == others
    new = {Path(name).parts[0] for name in after if name not in others}
    assert PLAYER.settings_folder in new and DASHBOARD.settings_folder not in new
    assert not [name for name in after if name not in others and Path(name).parts[:2] == (SCREENSAVER.settings_folder, "settings_v3.json")]
    log = (tmp_path / "logs" / "screensaver.log").read_text("utf-8")
    assert "The player runs as SMP" in log and "Application kernel ended" in log and "ERROR" not in log


class _Start:
    """``AppStart`` as the entry uses it; what is told to it is kept."""
    told: list = []

    def __init__(self, _argv, **told) -> None:
        self.told.append(told)

    def end(self, code, *, unsaved_code):
        self.told.append((code, unsaved_code))
        return code


@pytest.fixture
def told(monkeypatch):
    from engine import app_start

    monkeypatch.setattr(_Start, "told", [])
    monkeypatch.setattr(app_start, "AppStart", _Start)
    monkeypatch.setattr(app_start, "before_qt", lambda: None)
    monkeypatch.setattr(sys, "argv", ["main_player.py", gate.SMP_FLAG])
    return _Start.told


def test_a_start_that_fails_says_so_and_still_ends(monkeypatch, told):
    """Whoever started it learns from the exit code, also when only the last changes are not on the disk (``AppStart.end``)."""
    def no_kernel(_start):
        raise RuntimeError("no kernel")

    monkeypatch.setattr(main_player, "_run", no_kernel)
    assert main_player.main() == 1 and told[1:] == [(1, 1)]
    monkeypatch.setattr(main_player, "_run", lambda _start: None)
    assert main_player.main() == 0 and told[3:] == [(0, 1)]


def test_a_worker_of_the_player_loads_nothing_for_its_main_file(tmp_path):
    """multiprocessing runs the parent's main module first, in every worker."""
    _code, loaded = _start(tmp_path, "__mp_main__")
    assert not [name for name in loaded if name.partition(".")[0] in ("PySide6", "core", "engine", "ui", "rendering", "numpy")]


def test_the_players_logs_have_a_folder_of_their_own(monkeypatch, tmp_path, told):
    from core.logging import logger
    from engine import app_start

    monkeypatch.setattr(main_player, "_run", lambda _start: None)
    main_player.main()
    monkeypatch.undo()
    monkeypatch.setattr(logger, "_ACTIVE_LOG_DIR", None)
    monkeypatch.setattr(logger, "_FORCED_LOG_DIR", tmp_path)
    monkeypatch.setattr(app_start, "setup_logging", lambda **_asked: None)
    (tmp_path / "the_screensavers.log").write_text("keep", "utf-8")
    start = app_start.AppStart.__new__(app_start.AppStart)
    start.argv = ["main_player.py", gate.SMP_FLAG, "--fresh"]
    start._open_logs(False, told[0]["log_folder"])
    assert logger.get_log_dir() == tmp_path / "player" and (tmp_path / "the_screensavers.log").is_file()
    monkeypatch.setattr(logger, "_ACTIVE_LOG_DIR", None)
    start.argv = ["main_player.py", gate.SMP_FLAG, f"--log-dir={tmp_path / 'asked'}"]
    start._open_logs(False, told[0]["log_folder"])
    assert logger.get_log_dir() == tmp_path / "asked"


@pytest.mark.parametrize("acting", PRODUCTS, ids=lambda product: product.name)
def test_a_reset_and_an_import_change_one_products_settings_only(tmp_path, acting):
    """Every product beside every other: nothing one of them does to its own settings reaches another's file."""
    key, managers = "accessibility.dimming.opacity", {}
    for place, product in enumerate(PRODUCTS):
        managers[product] = SettingsManager(application=product.name, storage_base_dir=tmp_path)
        managers[product].set(key, 11 + place)
        managers[product].set("widgets.clock.enabled", bool(place % 2))
        assert managers[product].flush()
    folders = {product: determine_storage_path(product.name, base_dir=tmp_path).parent for product in PRODUCTS}
    assert len(set(folders.values())) == len(PRODUCTS)
    before = {product: _files(folder) for product, folder in folders.items()}
    assert managers[acting].export_to_sst(str(tmp_path / "own.sst"))
    managers[acting].reset_to_defaults()
    assert managers[acting].flush() and _files(folders[acting]) != before[acting]
    assert managers[acting].get(key) not in range(11, 11 + len(PRODUCTS))
    assert managers[acting].import_from_sst(str(tmp_path / "own.sst")) and managers[acting].flush()
    assert managers[acting].get(key) == 11 + PRODUCTS.index(acting)
    for product in PRODUCTS:
        if product is not acting:
            assert _files(folders[product]) == before[product], product.name
            assert managers[product].get(key) == 11 + PRODUCTS.index(product)
