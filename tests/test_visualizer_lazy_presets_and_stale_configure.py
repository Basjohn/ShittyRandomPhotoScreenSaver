"""Step 8 side defect: the engine worker answered its first configure late because every mode's presets were built at
import, and a configure that landed after the owner released its mapping logged an ERROR traceback.

Presets are authored, mutable content: every test here reads a synthetic folder, never the real presets.
"""
from __future__ import annotations

import json
import logging
import queue
import subprocess
import sys
from pathlib import Path

import pytest

from core.process.types import MessageType, WorkerMessage
from core.settings import visualizer_presets as vp
from core.settings.visualizer_presets import MODES
from core.visualizer_engine.engine_worker import VisualizerEngineWorker
from core.visualizer_engine.packet_mailbox import PacketMailbox

REPO = Path(__file__).resolve().parents[1]


def _write_synthetic(root: Path, modes=MODES, count: int = 2) -> None:
    for mode in modes:
        folder = root / mode
        folder.mkdir(parents=True, exist_ok=True)
        for slot in range(count):
            (folder / f"preset_{slot + 1}_slot{slot + 1}.json").write_text(json.dumps({
                "mode": mode, "name": f"Synthetic {slot + 1}", "preset_index": slot,
                "snapshot": {"widgets": {"spotify_visualizer": {"mode": mode}}},
            }), encoding="utf-8")


@pytest.fixture
def unbuilt_registry(tmp_path, monkeypatch):
    """The state right after import: every mode its Custom-only seed, reading a synthetic folder; builds counted."""
    root = tmp_path / "curated"
    _write_synthetic(root)
    monkeypatch.setattr(vp, "_presets_root", lambda: root)
    monkeypatch.setattr(vp, "_snapshot_presets_root", lambda: tmp_path / "no_overrides")
    monkeypatch.setattr(vp, "_PRESETS", {mode: [vp._custom_preset()] for mode in MODES})
    for name in ("_PRESET_SOURCE_PATHS", "_PRESET_SOURCE_SLOTS", "_LOADED_SOURCE_PATHS"):
        monkeypatch.setattr(vp, name, {mode: type(value)() for mode, value in getattr(vp, name).items()})
    monkeypatch.setattr(vp, "_LOADED_FOLDER_STATE", {mode: () for mode in MODES})
    built: list[str] = []
    real = vp._build_presets_for_mode

    def counted(mode):
        built.append(mode)
        return real(mode)

    monkeypatch.setattr(vp, "_build_presets_for_mode", counted)
    return built


def test_importing_the_module_reads_no_mode():
    script = (
        "import logging, sys\n"
        "class H(logging.Handler):\n"
        "    builds = []\n"
        "    def emit(self, record):\n"
        "        if 'Build mode=' in record.getMessage():\n"
        "            H.builds.append(record.getMessage())\n"
        "logging.getLogger().addHandler(H()); logging.getLogger().setLevel(logging.DEBUG)\n"
        "from core.settings import visualizer_presets as vp\n"
        "print(len(H.builds), all(len(vp._PRESETS[m]) == 1 for m in vp.MODES))\n"
    )
    done = subprocess.run([sys.executable, "-c", script], cwd=REPO, capture_output=True, text=True, timeout=300)
    assert done.stdout.split()[-2:] == ["0", "True"], done.stdout + done.stderr


def test_the_first_read_of_a_mode_builds_only_that_mode(unbuilt_registry):
    built = unbuilt_registry
    seeds = {mode: vp._PRESETS[mode] for mode in MODES}
    token = vp.catalogue_token()
    assert token == tuple(seeds.values())            # an unbuilt mode holds one stable list
    mode = MODES[0]
    presets = vp.get_presets(mode)
    assert built == [mode] and len(presets) > 1 and presets[-1].is_custom
    assert vp.get_presets(mode) is presets and built == [mode]           # read once
    after = vp.catalogue_token()
    assert after[0] is presets
    assert all(a is b for a, b in zip(after[1:], token[1:]))             # no other mode changed the token
    assert vp.catalogue_token() == after                                 # and nothing changes it on its own


def test_a_mode_with_no_readable_preset_stays_unbuilt_and_is_read_again(unbuilt_registry, tmp_path, monkeypatch):
    built = unbuilt_registry
    mode = MODES[0]
    good = vp._presets_root
    empty = tmp_path / "empty"
    (empty / mode).mkdir(parents=True)
    monkeypatch.setattr(vp, "_presets_root", lambda: empty)
    for _ in range(2):
        with pytest.raises(vp.NoAuthoredPresets):
            vp.get_presets(mode)
    assert built == [mode, mode]                      # nothing cached as a failure
    monkeypatch.setattr(vp, "_presets_root", good)
    assert len(vp.get_presets(mode)) > 1


# --------------------------------------------------------------------------------------- the worker's handler

def _configure(worker, mapping, **payload):
    message = WorkerMessage(msg_type=MessageType.VIS_CONFIGURE, seq_no=1, correlation_id="c1",
                            payload={"mapping": mapping, "mode": MODES[0], "runtime_generation": 1, **payload})
    return worker.handle_message(message)


_FIRST_CONFIGURE = r'''
import json, logging, queue, re, sys, time
class H(logging.Handler):
    builds = []
    def emit(self, record):
        found = re.search(r"Build mode=(\w+)", record.getMessage())
        if found:
            H.builds.append(found.group(1))
logging.getLogger().addHandler(H()); logging.getLogger().setLevel(logging.DEBUG)
started = time.perf_counter()
from core.settings import visualizer_presets as vp
from core.process.types import MessageType, WorkerMessage
from core.visualizer_engine.engine_worker import VisualizerEngineWorker
from core.visualizer_engine.packet_mailbox import PacketMailbox
from widgets.spotify_visualizer.engine_worker_link import ACTIVATION_KEYS
from widgets.spotify_visualizer.feature_replay import offline_activation_request
imported = time.perf_counter() - started
at_import = list(H.builds)
root = sys.argv[1]
vp._presets_root = lambda: __import__("pathlib").Path(root)
vp._snapshot_presets_root = lambda: __import__("pathlib").Path(root) / "no_overrides"
mode = vp.MODES[0]
request = offline_activation_request(mode, 0, None, None)      # what the main side resolves and sends
activation = {key: request[key] for key in ACTIVATION_KEYS}
for name in vp.MODES:                                           # the worker's process holds no catalogue yet
    vp._PRESETS[name] = [vp._custom_preset()]
if sys.argv[2:] == ["every-mode"]:                              # mutation: the catalogue key reads every mode
    from core.settings import visualizer_preset_indices as indices
    indices.catalogue_state = lambda: tuple(tuple(vp.get_preset_names(m)) for m in vp.MODES)
mark = len(H.builds)
worker = VisualizerEngineWorker(queue.Queue(), queue.Queue())
reader = PacketMailbox(role="reader")
began = time.perf_counter()
reply = worker.handle_message(WorkerMessage(msg_type=MessageType.VIS_CONFIGURE, seq_no=1, correlation_id="c", payload={
    "mapping": reader.mapping_name, "mode": mode, "runtime_generation": 1, "activation": activation}))
handler_s = time.perf_counter() - began
worker._close_session(); reader.close()
print("RESULT " + json.dumps({"mode": mode, "ok": bool(reply.success), "error": reply.error, "at_import": at_import,
                              "at_configure": H.builds[mark:], "import_s": imported, "handler_s": handler_s}))
'''


def _first_configure(tmp_path, *extra: str) -> dict:
    root = tmp_path / "curated"
    _write_synthetic(root)
    done = subprocess.run([sys.executable, "-c", _FIRST_CONFIGURE, str(root), *extra], cwd=REPO, capture_output=True,
                          text=True, timeout=600)
    line = next((l for l in done.stdout.splitlines() if l.startswith("RESULT ")), None)
    assert line is not None, done.stdout[-2000:] + done.stderr[-2000:]
    return json.loads(line[len("RESULT "):])


def test_the_first_configure_builds_only_the_configured_mode(tmp_path):
    """Import plus the first-configure handler, in one fresh process: no mode is read at import, and the handler
    reads at most the configured mode. The times are printed for the report (import_s, handler_s)."""
    result = _first_configure(tmp_path)
    print("first-configure timing", {k: round(result[k], 3) for k in ("import_s", "handler_s")})
    assert result["ok"], result["error"]
    assert result["at_import"] == [], result["at_import"]
    assert set(result["at_configure"]) <= {result["mode"]}, result["at_configure"]


def test_the_first_configure_check_sees_a_catalogue_key_that_reads_every_mode(tmp_path):
    """Mutation control: the first normalisation's catalogue key asking every mode for its names (the cause of the
    standing red of 19 Dec) builds the other modes at the first configure, which the check above refuses."""
    result = _first_configure(tmp_path, "every-mode")
    assert result["ok"], result["error"]
    assert set(result["at_configure"]) - {result["mode"]}, result["at_configure"]


def test_a_configure_for_a_released_mapping_is_logged_stale_not_an_error(caplog):
    worker = VisualizerEngineWorker(queue.Queue(), queue.Queue())
    reader = PacketMailbox(role="reader")
    name = reader.mapping_name
    reader.close()                                    # the owner gave up waiting and released it
    with caplog.at_level(logging.INFO):
        reply = _configure(worker, name)
    assert reply.success is False and reply.payload.get("stale") is True
    assert worker._session is None
    ours = [r for r in caplog.records if r.name == "core.visualizer_engine.engine_worker"]
    assert [r.levelno for r in ours] == [logging.INFO] and "stale" in ours[0].getMessage()
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR or r.exc_info]


def test_a_configure_that_fails_on_a_live_mapping_stays_an_error(caplog):
    worker = VisualizerEngineWorker(queue.Queue(), queue.Queue())
    reader = PacketMailbox(role="reader")
    try:
        with caplog.at_level(logging.INFO):
            reply = _configure(worker, reader.mapping_name, label_namespace=-1)   # fails after the mapping is live
    finally:
        reader.close()
    assert reply.success is False and not reply.payload.get("stale")
    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert len(errors) == 1 and errors[0].exc_info


def _read_from_two_threads(mode):
    import threading
    start = threading.Barrier(2)
    results: list = []

    def read():
        start.wait()
        results.append(vp.get_presets(mode))

    threads = [threading.Thread(target=read) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)
    return results


@pytest.fixture
def slow_build(unbuilt_registry, monkeypatch):
    """Every build takes a moment, so a second reader arrives while the first is still building."""
    import time
    inner = vp._build_presets_for_mode

    def slow(mode):
        time.sleep(0.3)
        return inner(mode)

    monkeypatch.setattr(vp, "_build_presets_for_mode", slow)
    return unbuilt_registry


def test_two_threads_reading_one_unbuilt_mode_both_get_the_built_list_from_one_build(slow_build):
    mode = MODES[0]
    results = _read_from_two_threads(mode)
    assert len(results) == 2 and all(len(presets) > 1 for presets in results)
    assert slow_build == [mode]                                   # built once, not once per reader


def test_without_the_lock_a_second_reader_builds_again_negative_control(slow_build, monkeypatch):
    import contextlib
    monkeypatch.setattr(vp, "_BUILD_LOCK", contextlib.nullcontext())
    mode = MODES[0]
    _read_from_two_threads(mode)
    assert slow_build.count(mode) > 1                             # the race the lock closes


def test_a_read_inside_a_build_of_the_same_mode_does_not_recurse(unbuilt_registry, monkeypatch):
    import contextlib
    mode = MODES[0]
    real_build = vp._catalogue_build
    seen: list[int] = []

    @contextlib.contextmanager
    def reading_inside():
        with real_build():
            seen.append(len(vp.get_presets(mode)))                # inside the build: the seed, never a second build
            yield

    monkeypatch.setattr(vp, "_catalogue_build", reading_inside)
    assert len(vp.get_presets(mode)) > 1
    assert seen and set(seen) == {1} and unbuilt_registry.count(mode) == 1
    assert vp._catalogue_build_depth() == 0
