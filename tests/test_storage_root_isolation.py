"""An isolated SettingsManager owns every Settings-side storage path.

``APPDATA`` points at a separate "real profile" directory in each test; any
file appearing there is a leak through profile-name resolution.
"""
from __future__ import annotations

import os
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.settings import storage_paths
from core.settings.storage_paths import StorageRoot


@pytest.fixture
def real_profile(tmp_path, monkeypatch, windows_platform) -> Path:
    real = tmp_path / "real_appdata"
    real.mkdir()
    monkeypatch.setenv("APPDATA", str(real))
    storage_paths.reset_module_cache()
    yield real
    storage_paths.reset_module_cache()


@pytest.fixture
def isolated_settings(tmp_path):
    from core.settings import SettingsManager

    return SettingsManager(
        organization="Test",
        application=f"StorageRoot_{uuid.uuid4().hex}",
        storage_base_dir=tmp_path / "isolated",
    )


def _files(root: Path) -> list[Path]:
    return [path for path in root.rglob("*") if path.is_file()]


def test_storage_root_overrides_profile_resolution(real_profile, tmp_path) -> None:
    root = StorageRoot(tmp_path / "explicit")

    assert storage_paths.get_app_data_dir(root) == root.app_data_dir.resolve()
    assert storage_paths.get_steam_credential_meta_file(root).is_relative_to(root.app_data_dir.resolve())
    assert storage_paths.get_steam_cache_dir(root, "profile_x").is_relative_to(root.app_data_dir.resolve())
    # An explicit root never becomes the process's cached profile resolution.
    assert storage_paths.resolve_app_data_dir() == (real_profile / "SRPSS").resolve()
    assert _files(real_profile) == []


def test_isolated_manager_exposes_its_settings_directory_as_storage_root(
    real_profile, isolated_settings
) -> None:
    root = isolated_settings.get_storage_root()

    assert root == StorageRoot(isolated_settings.get_settings_dir())
    assert storage_paths.get_steam_dir(root).is_relative_to(isolated_settings.get_settings_dir())
    assert _files(real_profile) == []


def test_steam_settings_tab_reads_and_writes_only_the_isolated_root(
    real_profile, isolated_settings
) -> None:
    from core.steam.credentials import (
        SteamCredentialPayload,
        read_credential_metadata,
        write_credential_metadata,
    )
    from ui.tabs import widgets_tab_steam

    tab = SimpleNamespace(_settings=isolated_settings)
    profile = widgets_tab_steam._steam_storage_profile(tab)
    assert profile == isolated_settings.get_storage_root()

    credential = SteamCredentialPayload(api_key="k" * 32, profile_identifier="76561197960287930")
    meta_path = write_credential_metadata(credential, profile=profile)
    assert meta_path.is_relative_to(isolated_settings.get_settings_dir())
    assert read_credential_metadata(profile=profile) is not None
    # The production resolution sees nothing: the isolated write did not leak.
    assert read_credential_metadata() is None

    controller = widgets_tab_steam._steam_connection_controller(tab)
    controller.disconnect()
    assert not meta_path.exists()
    assert _files(real_profile) == []


def test_production_settings_keep_canonical_steam_resolution() -> None:
    from ui.tabs import widgets_tab_steam

    class _ProductionSettings:
        def get_storage_root(self):
            return None

    assert widgets_tab_steam._steam_storage_profile(SimpleNamespace(_settings=_ProductionSettings())) is None
    assert widgets_tab_steam._steam_storage_profile(SimpleNamespace()) is None


def test_guided_setup_account_hints_use_the_isolated_root(
    real_profile, isolated_settings
) -> None:
    from ui.onboarding.state import saved_account_states

    gmail_marker = real_profile / "SRPSS" / "gmail_imap_creds.enc"
    gmail_marker.parent.mkdir(parents=True)
    gmail_marker.write_bytes(b"real")

    assert saved_account_states(isolated_settings)["gmail"] is False

    (isolated_settings.get_settings_dir() / "gmail_imap_creds.enc").write_bytes(b"isolated")
    assert saved_account_states(isolated_settings)["gmail"] is True


def test_cache_maintenance_targets_the_data_root_not_the_settings_folder(real_profile, isolated_settings) -> None:
    from ui.tabs.widgets_tab_defaults import _cache_data_root

    class _McSettings:
        def get_storage_root(self):
            return None  # Production manager, e.g. Dashboard with settings in SRPSS_Dashboard.

    assert _cache_data_root(SimpleNamespace(_settings=_McSettings())) == (real_profile / "SRPSS").resolve()
    assert _cache_data_root(SimpleNamespace(_settings=isolated_settings)) == (
        isolated_settings.get_settings_dir().resolve()
    )


_OWN_SHARED_DATA = Path(__file__).resolve().parents[1] / "tests_tmp_shareddata"


def test_no_test_reaches_the_operators_link_queue_or_starts_his_helper() -> None:
    """``tests/conftest.py`` keeps them away. Compared before anything is called: with the guard gone, this test must not
    be the one that queues a link or runs the scheduled task."""
    import subprocess

    from core.windows import reddit_helper_bridge as bridge, reddit_helper_runtime as runtime

    own = _OWN_SHARED_DATA
    for folder in (bridge.get_base_dir(), bridge.get_queue_dir(), bridge.get_signal_dir()):
        assert folder.is_relative_to(own)
    assert runtime.session_ticket_path().is_relative_to(own)
    assert runtime.subprocess is not subprocess

    assert runtime._run_helper_scheduled_task(source="test") is False
    assert runtime._launch_helper(["helper.exe"]) is False


def test_a_process_that_a_test_starts_keeps_to_the_tests_own_shared_folder() -> None:
    """The conftest's guards stay in the test's process; a child has only what it inherits. It says where it would queue
    a link and look for themes, and does neither."""
    import json
    import subprocess
    import sys

    asked = ("import json\n"
             "from core.windows import reddit_helper_bridge as bridge\n"
             "from ui import settings_theme_paths as themes\n"
             "print(json.dumps([str(bridge.get_queue_dir()), str(themes._installed_themes_directory())]))\n")
    done = subprocess.run([sys.executable, "-c", asked], capture_output=True, text=True, timeout=120,
                          cwd=_OWN_SHARED_DATA.parent, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    assert done.returncode == 0, done.stderr
    folders = json.loads(done.stdout.splitlines()[-1])
    assert all(Path(folder).is_relative_to(_OWN_SHARED_DATA) for folder in folders), folders


def test_every_test_process_has_a_shared_folder_of_its_own_that_begins_empty(tmp_path) -> None:
    """What one run queued or installed there decides no other's: not the next one's, not that of a run beside it."""
    import subprocess
    import sys

    own = Path(os.environ["PROGRAMDATA"])
    assert own.parent == _OWN_SHARED_DATA and own.name.startswith(f"{os.getpid()}_")

    run = ("import sys\n"
           "from pathlib import Path\n"
           "from tests._own_shared_data import shared_data_for_this_process\n"
           "own = shared_data_for_this_process(Path(sys.argv[1]))\n"
           "print(own, sorted(own.iterdir()), sep='|', flush=True)\n"
           "(own / 'queued.json').write_text('{}', encoding='utf-8')\n"
           "print('queued', flush=True)\n"
           "sys.stdin.read()\n")
    shared, running = tmp_path / "shared", []

    def begin() -> tuple[subprocess.Popen, Path]:
        process = subprocess.Popen(
            [sys.executable, "-c", run, str(shared)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
            cwd=_OWN_SHARED_DATA.parent, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        running.append(process)
        folder, holds = process.stdout.readline().strip().split("|")
        assert holds == "[]"
        assert process.stdout.readline().strip() == "queued"
        return process, Path(folder)

    (shared / "SRPSS" / "url_queue").mkdir(parents=True)      # what a run left before each had its own
    try:
        first, firsts = begin()
        second, seconds = begin()
        assert sorted(shared.iterdir()) == sorted({firsts, seconds}) and (firsts / "queued.json").is_file()
        first.communicate(timeout=60)                         # ends by itself: its folder goes with it
        second.kill()                                         # cannot clear up after itself: the next one does
        second.wait(timeout=60)
        assert list(shared.iterdir()) == [seconds]
        third, thirds = begin()
        assert list(shared.iterdir()) == [thirds]
        third.communicate(timeout=60)
        assert list(shared.iterdir()) == []
    finally:
        for process in running:
            if process.poll() is None:
                process.kill()
            process.communicate(timeout=60)
