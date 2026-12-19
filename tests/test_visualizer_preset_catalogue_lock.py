"""The preset catalogue's writers take its build lock: a worker may be building a mode's list for the next click
(``DisplayManager._submit_quick_visualizer_next_steps``) while Settings or the Studio reloads it (Auditor, 19 Dec)."""

from __future__ import annotations

import threading

import pytest

from core.settings import visualizer_presets as presets_module


@pytest.mark.parametrize("write", ("reload", "replace"))
def test_a_catalogue_write_waits_for_a_build_in_progress(write, tmp_path):
    mode = presets_module.MODES[0]
    done = threading.Event()

    def writer() -> None:
        if write == "reload":
            presets_module.reload_presets(mode)
        else:
            presets_module.replace_preset_from_saved_payload(mode, 0, tmp_path / "absent.json", {}, {})
        done.set()

    with presets_module._BUILD_LOCK:                       # a build of the mode's list in progress on this thread
        thread = threading.Thread(target=writer, daemon=True)
        thread.start()
        assert not done.wait(0.3)                          # the writer waits for it
    thread.join(10)
    assert done.is_set()
