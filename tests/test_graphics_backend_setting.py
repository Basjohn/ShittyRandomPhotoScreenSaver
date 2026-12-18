"""The Graphics Backend setting (Settings -> Display -> Quality; D10's flip): ``display.render_backend_mode``.

The key's default and admitted values (``core.settings.render_backend``), the bridge for profiles from before the
setting was a choice, the backend owner's one read of it at the product start (``rendering.quick.bootstrap``), and
the real SettingsDialog's row, including the start-up fallback's reason beside the choice. No Qt graphics API is
changed and no window is shown.
"""
from __future__ import annotations

import gc
import json
import sys
from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication, QEvent

from core.diagnostics import experiment_flags as ef
from core.settings import SettingsManager
from core.settings.render_backend import (
    RENDER_BACKEND_CHOICE_METADATA_KEY,
    RENDER_BACKEND_KEY,
    RENDER_BACKENDS,
    read_render_backend_setting,
    render_backend_default,
)
from rendering.quick import bootstrap

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _fresh_owner():
    saved = bootstrap._owner
    bootstrap.reset_quick_backend_for_testing()
    yield
    bootstrap._owner = saved


def _manager(base: Path) -> SettingsManager:
    return SettingsManager(storage_base_dir=base)


def _not_the_default() -> str:
    default = render_backend_default()
    return next(backend for backend in RENDER_BACKENDS if backend != default)


def _write_profile(base: Path, display: dict, metadata: dict | None = None) -> Path:
    """A settings file as an older build left it (TEST INPUT, NOT A DEFAULT GOLDEN)."""
    path = base / "SRPSS" / "settings_v2.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"snapshot": {"display": display}}
    if metadata is not None:
        payload["metadata"] = metadata
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


# --------------------------------------------------------------------------------------------- default and admitted


def test_the_default_is_an_admitted_backend_and_the_admitted_values_are_the_owners():
    assert render_backend_default() in RENDER_BACKENDS
    assert set(RENDER_BACKENDS) == set(bootstrap.QUICK_BACKENDS) == set(ef.GRAPHICS_BACKENDS)
    assert len(RENDER_BACKENDS) == len(set(RENDER_BACKENDS)) >= 2


def test_a_fresh_profile_stores_the_default_and_is_stamped(tmp_path):
    manager = _manager(tmp_path)
    assert manager.get(RENDER_BACKEND_KEY) == render_backend_default()
    assert manager._settings.metadata().get(RENDER_BACKEND_CHOICE_METADATA_KEY)


@pytest.mark.parametrize("backend", RENDER_BACKENDS)
def test_every_admitted_value_is_kept_by_the_repair(tmp_path, backend):
    manager = _manager(tmp_path)
    manager.set(RENDER_BACKEND_KEY, backend)
    repairs = manager.validate_and_repair()
    assert RENDER_BACKEND_KEY not in repairs
    assert manager.get(RENDER_BACKEND_KEY) == backend


@pytest.mark.parametrize("stored", ["software", "SOFTWARE", "", None, 3])
def test_an_unadmitted_value_is_repaired_to_the_default(tmp_path, stored):
    manager = _manager(tmp_path)
    manager._settings.setValue(RENDER_BACKEND_KEY, stored)
    assert RENDER_BACKEND_KEY in manager.validate_and_repair()
    assert manager.get(RENDER_BACKEND_KEY) == render_backend_default()
    assert manager.validate_and_repair().get(RENDER_BACKEND_KEY) is None


def test_a_profile_from_before_the_setting_was_a_choice_reads_as_the_default_once(tmp_path):
    # Before the row existed the key was repaired at every start, so its stored value was never chosen.
    _write_profile(tmp_path, {"render_backend_mode": _not_the_default()})
    assert read_render_backend_setting(storage_base_dir=tmp_path) == render_backend_default()
    manager = _manager(tmp_path)
    assert manager.get(RENDER_BACKEND_KEY) == render_backend_default()
    assert manager._settings.metadata().get(RENDER_BACKEND_CHOICE_METADATA_KEY)
    # From now on the stored value is a choice, kept by every later repair.
    manager.set(RENDER_BACKEND_KEY, _not_the_default())
    assert manager.validate_and_repair().get(RENDER_BACKEND_KEY) is None
    assert manager.get(RENDER_BACKEND_KEY) == _not_the_default()


# ------------------------------------------------------------------------------------- the bootstrap's one read of it


def test_the_bootstrap_reads_the_profiles_choice_from_its_file(tmp_path):
    manager = _manager(tmp_path)
    manager.set(RENDER_BACKEND_KEY, _not_the_default())
    assert manager.flush(timeout=5.0)
    del manager
    gc.collect()
    assert read_render_backend_setting(storage_base_dir=tmp_path) == _not_the_default()


def test_a_missing_profile_reads_as_the_default(tmp_path):
    assert read_render_backend_setting(storage_base_dir=tmp_path / "none") == render_backend_default()


@pytest.mark.parametrize("backend", RENDER_BACKENDS)
def test_without_a_switch_the_product_start_runs_the_setting_read_once(tmp_path, backend):
    reads = []

    def reader():
        reads.append(backend)
        return backend

    chosen = bootstrap._choose_quick_backend(None, tmp_path, setting_reader=reader)
    assert reads == [backend]
    assert (chosen.requested, chosen.requested_by) == (backend, "setting")
    assert chosen is bootstrap.active_quick_backend()


@pytest.mark.parametrize("token", [f"{ef.GRAPHICS_BACKEND_FLAG}=opengl",
                                   f"{ef.GRAPHICS_BACKEND_FLAG}=vulkan"])
def test_the_switch_overrides_the_setting_and_nothing_reads_it(tmp_path, token):
    expected = ef.parse_experiment_flags(["main.py", token]).graphics_backend
    ef.activate_experiment_flags(ef.parse_experiment_flags(["main.py", token]))
    try:
        chosen = bootstrap._choose_quick_backend(
            None, tmp_path, setting_reader=lambda: pytest.fail("the setting was read despite the switch"))
    finally:
        ef.override_active_flags_for_testing(None)
    assert (chosen.requested, chosen.requested_by) == (expected, "argument")


def test_callers_other_than_the_product_start_never_read_the_setting(monkeypatch):
    monkeypatch.setattr(bootstrap, "_read_backend_setting",
                        lambda: pytest.fail("a harness read the operator's profile"))
    chosen = bootstrap._choose_quick_backend(None, None)
    assert (chosen.api, chosen.requested_by) == ("vulkan", "default")          # the default, not the profile's


def test_the_product_start_asks_the_bootstrap_for_the_setting_once_before_the_application():
    source = (ROOT / "main.py").read_text(encoding="utf-8")
    assert source.count("from_setting=") == 1
    # PREVIEW (/p) shows nothing and is not a product start: it reads no setting and no Vulkan start record, and
    # starts the cheapest backend (OpenGL), never a Vulkan instance for nothing.
    assert "preview = mode is ScreensaverMode.PREVIEW" in source
    call = source.index('configure_quick_graphics(reason="startup", from_setting=not preview,\n'
                        '                                                   backend="opengl" if preview else None)')
    assert source.index("mode, preview_hwnd = parse_screensaver_args()") < call < source.index(
        "app = QApplication(sys.argv)")


@pytest.mark.skipif(sys.platform != "win32", reason="the failed-Vulkan-start fallback is Windows-only; Linux never "
                    "changes the selected API (tests/test_linux_native_vulkan_admission.py)")
def test_a_fallback_keeps_who_asked(tmp_path):
    _write_unfinished = tmp_path / bootstrap.START_RECORD_FOLDER
    _write_unfinished.mkdir(parents=True)
    (_write_unfinished / f"{bootstrap.START_RECORD_PREFIX}1.json").write_text(json.dumps(
        {"state": "failed", "started": "2026-11-29T00:00:00+00:00", "reason": "TEST INPUT"}), encoding="utf-8")
    chosen = bootstrap._choose_quick_backend(None, tmp_path, setting_reader=lambda: "vulkan")
    assert chosen.fell_back and chosen.api == "opengl" and chosen.requested_by == "setting"
    assert "TEST INPUT" in chosen.reason


# ------------------------------------------------------------------------------------------------------ the tools


def test_the_live_check_resolves_a_runs_backend_as_its_saver_does(tmp_path):
    from tools.visualizer_live_check import run_backend_request

    profile = tmp_path / "profile"
    _write_profile(profile, {"render_backend_mode": _not_the_default()},
                   {RENDER_BACKEND_CHOICE_METADATA_KEY: 1})
    assert run_backend_request([], tmp_path) == _not_the_default()
    assert run_backend_request([f"{ef.GRAPHICS_BACKEND_FLAG}=vulkan"], tmp_path) == "vulkan"
    assert run_backend_request([f"{ef.GRAPHICS_BACKEND_FLAG}=opengl"], tmp_path) == "opengl"


def test_preflip_rows_without_a_backend_token_stay_on_opengl():
    from tools.preflip_pack import pinned_backend_args

    pinned = pinned_backend_args([])
    assert ef.parse_experiment_flags(["x", *pinned]).graphics_backend == "opengl"
    for tokens in ([f"{ef.GRAPHICS_BACKEND_FLAG}=opengl"], [f"{ef.GRAPHICS_BACKEND_FLAG}=vulkan", "--viz-in-process"]):
        assert pinned_backend_args(list(tokens)) == list(tokens)


# ------------------------------------------------------------------------------------------ the real SettingsDialog


def _dialog(manager):
    from core.animation import AnimationManager
    from ui.settings_dialog import SettingsDialog

    dialog = SettingsDialog(manager, AnimationManager())
    dialog.isVisible = lambda: False
    QCoreApplication.processEvents()
    dialog._switch_tab(dialog._tab_index_for_key("display"), animate=False)
    QCoreApplication.processEvents()
    return dialog


def _close(dialog):
    dialog.close()
    QCoreApplication.processEvents()
    dialog.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QCoreApplication.processEvents()


def test_the_display_row_offers_the_admitted_backends_and_writes_only_its_choice(qt_app, tmp_path):
    manager = _manager(tmp_path)
    manager.set(RENDER_BACKEND_KEY, _not_the_default())
    dialog = _dialog(manager)
    try:
        tab = dialog.display_tab
        combo = tab.render_backend_combo
        assert [combo.itemData(i) for i in range(combo.count())] == list(RENDER_BACKENDS)
        assert all(combo.itemText(i).strip() for i in range(combo.count()))
        assert combo.currentData() == _not_the_default()
        assert tab.render_backend_note.text().strip()          # the row says when a change applies

        # An unrelated Display save never writes the backend.
        manager.set(RENDER_BACKEND_KEY, render_backend_default())
        tab._save_settings()
        assert manager.get(RENDER_BACKEND_KEY) == render_backend_default()

        # Choosing writes the choice and leaves this process's backend alone (it applies at the next start).
        running = bootstrap.active_quick_backend()
        for backend in (render_backend_default(), _not_the_default()):
            combo.setCurrentIndex(combo.findData(backend))
            assert manager.get(RENDER_BACKEND_KEY) == backend
        assert bootstrap.active_quick_backend() is running
    finally:
        _close(dialog)
    assert manager.flush(timeout=5.0)


def test_the_row_shows_the_fallback_reason_beside_the_choice_only_when_this_start_fell_back(qt_app, tmp_path):
    manager = _manager(tmp_path)
    reason = "TEST INPUT: the Vulkan start of an earlier run did not complete"
    bootstrap._owner.backend = bootstrap.QuickBackend("opengl", "vulkan", reason, "setting")
    dialog = _dialog(manager)
    try:
        label = dialog.display_tab.render_backend_fallback_label
        assert not label.isHidden() and reason in label.text()
    finally:
        _close(dialog)

    bootstrap._owner.backend = bootstrap.QuickBackend("vulkan", "vulkan", "", "setting")
    dialog = _dialog(manager)
    try:
        assert dialog.display_tab.render_backend_fallback_label.isHidden()
    finally:
        _close(dialog)
    assert manager.flush(timeout=5.0)
