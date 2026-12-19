"""Response capture shares accepted L; only failed L spends one ordinary no-packing diagnostic replay."""
from pathlib import Path

import pytest

from tools.visualizer_replay import native_record_identity as identity
from tools.visualizer_replay.response_view import compare_views, ResponseView


def test_real_ordinary_response_capture_and_no_l_diagnostic_agree(qt_app, tmp_path, monkeypatch):
    import tools.expanded_visualizer_evidence as evidence
    import rendering.native.mode as mode_api

    clip = evidence.shipped_clip(0.2)
    monkeypatch.setattr(evidence, 'load_recording', lambda *_args: clip)
    end = len(clip.frames) - 2  # the loaded recording also has an unrequested suffix
    captured = identity.run('oscilloscope', recording='owned', seconds=0.2, acceptance=True,
                            collect_response=True, window=(2, end))
    assert captured['complete']

    def forbidden(*args, **kwargs):
        pytest.fail('response-only invoked an L packer/digest or renderer JSON serializer')

    with monkeypatch.context() as patch:
        for name in ('NativeBlocks', 'NativeDigests'):
            patch.setattr(identity, name, forbidden)
        for name in ('_card', '_settings'):
            patch.setattr(mode_api, name, forbidden)
        patch.setattr(evidence, 'frame_digest', forbidden)
        current = identity.run('oscilloscope', recording='owned', seconds=0.2, response_only=True,
                               window=(2, end), out=tmp_path)
    assert current['complete'] and 'digests' not in current
    assert compare_views(captured['response_view'], current['response_view'])['identical']
    assert current['inputs'] == end and current['response_view']['end_input'] == end


def test_missing_or_malformed_accepted_view_never_starts_replay(monkeypatch, tmp_path):
    monkeypatch.setattr(identity, 'run', lambda *a, **k: pytest.fail('unusable reference started a replay'))
    kwargs = dict(recording='take', seconds=1, run_key='', window=(4, 8), fixture=Path('fixture'),
                  controls=(), out=tmp_path)
    missing = identity._response_failure('bubble', None, **kwargs)
    assert not missing['available'] and 'no diagnostic replay' in missing['reason']
    bad = identity._response_failure('bubble', {'raw': 'forbidden'}, **kwargs)
    assert bad['refused'] and not bad['available']


def test_failure_replays_only_selected_material_and_filters_packing_controls(monkeypatch, tmp_path):
    view = ResponseView('bubble', 4, 8)
    for index in range(4, 8):
        view.add(index, {'drawn': False})
    accepted = view.entry()
    seen = []

    def run(mode, **kwargs):
        seen.append((mode, kwargs))
        assert kwargs == dict(recording='take', seconds=2, run_key=':branch', window=(4, 8),
            settings_file=Path('fixture'), controls=(('drop', 5),), response_only=True, out=tmp_path)
        return {'complete': True, 'response_view': accepted}

    monkeypatch.setattr(identity, 'run', run)
    result = identity._response_failure('bubble', accepted, recording='take', seconds=2, run_key=':branch',
        window=(4, 8), fixture=Path('fixture'), controls=(('drop', 5), ('block', 5)), out=tmp_path)
    assert len(seen) == 1 and result['available'] and result['identical']
    assert result['excluded_packing_controls'] == [['block', 5]]


@pytest.mark.parametrize('extra', [dict(delivery_only=True), dict(module_dir=Path('module')),
    dict(controls=(('block', 1),)), dict(deliveries=Path('delivery')), dict(expect={}), dict(variant='b')])
def test_response_only_refuses_ignored_selections_before_loading_recording(monkeypatch, extra):
    import tools.expanded_visualizer_evidence as evidence
    monkeypatch.setattr(evidence, 'load_recording', lambda *_: pytest.fail('invalid request reached audio'))
    with pytest.raises(ValueError):
        identity.run('bubble', recording='owned', response_only=True, **extra)


@pytest.mark.parametrize('extra', [['--store', 'compare'], ['--delivery-only'], ['--module-dir', 'other'],
                                  ['--control', 'block@1'], ['--dpr', '1']])
def test_response_cli_refuses_conflicting_selectors_before_replay(monkeypatch, extra):
    monkeypatch.setattr(identity, 'run', lambda *a, **k: pytest.fail('invalid selection started replay'))
    with pytest.raises(SystemExit) as error:
        identity.main(['--mode', 'bubble', '--recording', 'owned', '--response-only', '--out',
            str(identity.ROOT / '.artifacts/scratch/response_cli'), *extra])
    assert error.value.code == 2


def test_a_plain_run_refuses_a_settings_fixture_it_would_ignore(tmp_path):
    """A plain run takes the code variant's settings; a fixture there was silently dropped (19 Dec), so it refuses."""
    with pytest.raises(ValueError, match="settings-file"):
        identity.run("bubble", recording="take", seconds=2, settings_file=tmp_path / "fixture.json")


# --- the identity run starts the Vulkan backend (SideDefects, 19 Dec): Vulkan-only controls are drawn, not off -------
def _vulkan_only_stored(monkeypatch, abilities):
    """Extruded Bubble's Atmosphere stored on (a frozen canonical section with the control at its high end), drawn by a
    run with ``abilities``."""
    from core.settings.default_contract import require_canonical_default
    from core.settings.visualizer_drawable import drawn_settings
    from core.settings.visualizer_mode_settings import require_mode_settings
    import rendering.quick.bootstrap as bootstrap

    key = "extruded_bubble_atmosphere"
    control = require_mode_settings("extruded_bubble").control(key)
    stored = dict(require_canonical_default("widgets.spotify_visualizer"))
    stored[key] = control.high
    monkeypatch.setattr(bootstrap, "quick_backend_abilities", lambda: frozenset(abilities))
    return drawn_settings("extruded_bubble", stored)[key], control.high, control.needs.off


def test_a_vulkan_only_control_is_drawn_at_its_stored_value_when_the_run_is_vulkan(monkeypatch):
    drawn, stored, _off = _vulkan_only_stored(monkeypatch, ("vulkan", "mesh_shaders"))
    assert drawn == stored


def test_a_run_without_vulkan_draws_it_off_negative_control(monkeypatch):
    drawn, stored, off = _vulkan_only_stored(monkeypatch, ("opengl",))      # what every identity run was before
    assert drawn == off != stored


def test_the_identity_backend_starts_through_its_owner_on_the_loaded_core(monkeypatch, tmp_path):
    import rendering.native as native
    import rendering.quick.bootstrap as bootstrap

    core = object()
    seen = {}
    monkeypatch.setattr(native, "load", lambda directory: seen.setdefault("dir", directory) and core)
    monkeypatch.setattr(bootstrap, "native_core", lambda: core)

    def start(*, load_core):
        seen["core"] = load_core()
        return type("Backend", (), {"api": "vulkan"})()

    assert identity.start_identity_backend(tmp_path, start=start) == "vulkan"
    assert seen["core"] is core and seen["dir"] == tmp_path


@pytest.mark.parametrize("api, owned", [("opengl", True), ("vulkan", False)], ids=["fell back", "another core"])
def test_the_identity_backend_refuses_a_start_that_is_not_vulkan_on_its_core(monkeypatch, tmp_path, api, owned):
    import rendering.native as native
    import rendering.quick.bootstrap as bootstrap

    core = object()
    monkeypatch.setattr(native, "load", lambda directory: core)
    monkeypatch.setattr(bootstrap, "native_core", lambda: core if owned else object())
    with pytest.raises(RuntimeError, match="Vulkan backend did not start"):
        identity.start_identity_backend(tmp_path, start=lambda *, load_core: type("B", (), {"api": api})())


def _main_with_stubs(monkeypatch, extra, start, mode_args=()):
    calls = []
    monkeypatch.setattr(identity, "start_identity_backend", lambda directory: calls.append(directory) or start())
    half = {"judged": 0, "expected": 0, "compared": 0, "both_undrawn": 0}
    monkeypatch.setattr(identity, "run", lambda *args, **kwargs: calls.append("run") or {
        "response_view": {"buckets": []}, "complete": True, "elapsed_s": 0, "clip": "c", "digests": {"inputs": 0},
        "halves": {"first": half, "second": half, "switch": half}, "captured_inputs": 0, "drawn_inputs": 0,
        "undrawn_inputs": 0, "route_failures": 0, "resource_failures": 0})
    code = identity.main(["--mode", "oscilloscope", "--recording", "owned", "--out",
                          str(identity.ROOT / ".artifacts/scratch/response_cli"), *mode_args, *extra])
    return code, calls


def test_a_drawing_run_starts_the_vulkan_backend_before_it_replays(qt_app, monkeypatch):
    code, calls = _main_with_stubs(monkeypatch, [], lambda: "vulkan")
    assert code == 0 and len(calls) == 2 and calls[1] == "run"


@pytest.mark.parametrize("extra", [["--response-only"], ["--no-blocks"]], ids=["response-only", "no-blocks"])
def test_the_routes_that_draw_nothing_stay_free_of_the_native_module(qt_app, monkeypatch, extra):
    code, calls = _main_with_stubs(monkeypatch, extra, lambda: "vulkan")
    assert code == 0 and calls == ["run"]                         # no backend, no module: they never exit 2 without it


def test_the_opengl_route_starts_no_backend(qt_app, monkeypatch):
    code, calls = _main_with_stubs(monkeypatch, ["--backend", "opengl"], lambda: "vulkan")
    assert code == 0 and calls == ["run"]


def test_a_backend_that_does_not_start_refuses_before_any_replay(qt_app, monkeypatch):
    def fails():
        raise RuntimeError("the Vulkan backend did not start on the native module")

    code, calls = _main_with_stubs(monkeypatch, [], fails)
    assert code == 2 and "run" not in calls


# --- one real run: the owner starts Vulkan on the module and a Vulkan-only control reaches the drawn settings -------------
_CHILD = """
import sys
from pathlib import Path
from PySide6.QtWidgets import QApplication
from rendering.quick.bootstrap import configure_quick_graphics, quick_backend_api
configure_quick_graphics(backend=sys.argv[1], reason="identity-test")
app = QApplication(["identity-test"])
from tools.visualizer_replay import native_record_identity as identity
if sys.argv[1] == "vulkan":
    identity.start_identity_backend(Path(sys.argv[2]))
from core.settings.default_contract import require_canonical_default
from core.settings.visualizer_drawable import drawn_settings
from core.settings.visualizer_mode_settings import require_mode_settings
key = "extruded_bubble_atmosphere"
control = require_mode_settings("extruded_bubble").control(key)
stored = dict(require_canonical_default("widgets.spotify_visualizer"))
stored[key] = control.high
print(quick_backend_api(), drawn_settings("extruded_bubble", stored)[key] == control.high)
"""
_MODULE = identity.ROOT / "release" / "native_module"


def _child(backend):
    import os
    import subprocess
    import sys

    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    done = subprocess.run([sys.executable, "-c", _CHILD, backend, str(_MODULE)], cwd=str(identity.ROOT),
                          capture_output=True, text=True, timeout=240, creationflags=flags)
    if "NativeCoreUnavailable" in done.stderr:
        pytest.skip("release/native_module was built from another commit than this checkout")
    assert done.returncode == 0, done.stderr[-800:]
    return done.stdout.split()[-2:]


@pytest.mark.skipif(not _MODULE.is_dir(), reason="no release/native_module in this checkout")
def test_the_started_vulkan_backend_draws_a_vulkan_only_control_at_its_stored_value():
    assert _child("vulkan") == ["vulkan", "True"]


@pytest.mark.skipif(not _MODULE.is_dir(), reason="no release/native_module in this checkout")
def test_the_opengl_route_draws_it_off_negative_control():
    assert _child("opengl") == ["opengl", "False"]


# --- a capture replaces a store of another backend only when it covers the whole material, and only on request --------
def _item(name):
    return {"role": "r", "recording": name, "window": None, "run": ""}


def test_completeness_is_the_set_of_material_keys_not_a_count():
    material = [_item("a"), _item("b"), _item("c")]
    assert identity.covers_all_material(list(material), material)
    assert identity.covers_all_material([_item("a"), _item("a"), *material], material)          # a duplicate is harmless
    assert not identity.covers_all_material([_item("a"), _item("a"), _item("b")], material)     # same count, c missing
    assert not identity.covers_all_material(material[:2], material)


def _store(tmp_path, drawn_on):
    from tools.visualizer_replay import reactivity_store as rs

    file = rs.path("bubble", "L", store=tmp_path)
    rs.store_run(file, mode="bubble", layer="L", api=None, key="k", reason="first", drawn_on=drawn_on,
                 entry={"inputs": 1, "columns": {"record": rs.digest("r")}})
    return file


def _stage(tmp_path, monkeypatch, *, complete, replace_backend, drawn_on):
    import rendering.quick.bootstrap as bootstrap

    monkeypatch.setattr(bootstrap, "quick_backend_api", lambda: "vulkan")
    file = _store(tmp_path / "store", drawn_on)
    staged, out = tmp_path / "staged", tmp_path / "out"
    staged.mkdir()
    replaced = identity.stage_store_files([file], staged, out, complete=complete, replace_backend=replace_backend)
    return file, staged, out, replaced


def test_a_whole_material_capture_under_another_backend_is_refused_without_the_flag(tmp_path, monkeypatch):
    from tools.visualizer_replay import reactivity_store as rs

    with pytest.raises(rs.BackendMismatch, match="--replace-backend"):
        _stage(tmp_path, monkeypatch, complete=True, replace_backend=False, drawn_on=None)       # OpenGL-made


def test_the_replacement_keeps_the_old_file_as_before_and_names_the_backend_it_replaced(tmp_path, monkeypatch):
    file, staged, out, replaced = _stage(tmp_path, monkeypatch, complete=True, replace_backend=True, drawn_on="opengl")
    assert replaced == {file.name: "opengl"}
    assert not (staged / file.name).exists()                         # the capture starts the store afresh
    assert (out / file.name.replace(".json.xz", ".before.json.xz")).read_bytes() == file.read_bytes()


def test_a_scoped_capture_or_the_same_backend_keeps_the_store(tmp_path, monkeypatch):
    file, staged, out, replaced = _stage(tmp_path, monkeypatch, complete=False, replace_backend=True, drawn_on="opengl")
    assert replaced == {} and (staged / file.name).is_file()         # copied: ``check`` refuses a mixed capture into it
    file, staged, out, replaced = _stage(tmp_path / "again", monkeypatch, complete=True, replace_backend=False,
                                         drawn_on="vulkan")
    assert replaced == {} and (staged / file.name).is_file()


def test_a_standalone_player_capture_without_drawn_on_warns(tmp_path, monkeypatch, capsys):
    from tools.visualizer_replay import native_stream_player as player

    with pytest.raises(BaseException):                               # it stops after the warning (no deliveries)
        player.main(["--store", "capture", "--reason", "x", "--out", str(identity.ROOT / ".artifacts/scratch/response_cli")])
    assert "read as OpenGL-made" in capsys.readouterr().err


@pytest.mark.skipif(not _MODULE.is_dir(), reason="no release/native_module in this checkout")
@pytest.mark.parametrize("mode", ["spectrum", "extruded_bubble"])
def test_a_vulkan_identity_run_exits_cleanly(mode):
    """The owner replay's display window is deleted before the process ends: its deletion is deferred, and a window
    still alive at interpreter exit on Vulkan, its device the native core's, was an access violation after COMPLETE."""
    import os
    import subprocess
    import sys

    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    done = subprocess.run(
        [sys.executable, str(identity.ROOT / "tools/visualizer_replay/native_record_identity.py"), "--mode", mode,
         "--seconds", "4", "--variant", "a", "--module-dir", str(_MODULE),
         "--out", str(identity.ROOT / ".artifacts/scratch/identity_exit")],
        cwd=str(identity.ROOT), capture_output=True, text=True, timeout=400, creationflags=flags)
    if "NativeCoreUnavailable" in done.stderr or "ABI" in done.stdout[-400:] and done.returncode == 2:
        pytest.skip("release/native_module was built from another commit than this checkout")
    assert "COMPLETE" in done.stdout, done.stdout[-600:] + done.stderr[-600:]
    assert done.returncode == 0                                      # a native crash at exit is -1073741819 / 139


def test_whole_store_files_judges_each_file_by_its_own_layer(tmp_path, monkeypatch):
    """A P-only capture of every P run re-draws the P files wholly and leaves the L file scoped (19 Dec: the Waveform P
    re-baseline was refused because the L-only windows were not in a P capture); a conversion re-draws nothing."""
    def item(name, layers):
        return {"role": "window", "recording": "r", "window": name, "run": "", "layers": list(layers)}
    a, b, c = item("a", "LP"), item("b", "L"), item("c", "LP")
    material = [a, b, c]
    l_file, p_file = tmp_path / "m_L.json.xz", tmp_path / "m_P_vulkan.json.xz"
    layers = {l_file: ("L", None), p_file: ("P", "vulkan")}
    assert identity.whole_store_files(layers, [a, c], material, convert=False) == {l_file: False, p_file: True}
    assert identity.whole_store_files(layers, [a, b, c], material, convert=False) == {l_file: True, p_file: True}
    assert identity.whole_store_files(layers, [a], material, convert=False) == {l_file: False, p_file: False}
    assert identity.whole_store_files(layers, [a, b, c], material, convert=True) == {l_file: False, p_file: False}
    # Mutation control: judging the P file against the whole material (the old rule) refuses the P-only capture.
    assert not identity.covers_all_material([a, c], material)

