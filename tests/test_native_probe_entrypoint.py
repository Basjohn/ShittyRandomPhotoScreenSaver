"""Diagnostic dispatch must precede profile writes and ordinary startup."""
import sys

import pytest


@pytest.mark.parametrize("entry", ["main", "main_dashboard"])
def test_native_probe_dispatch_is_settings_free(entry, monkeypatch):
    import importlib
    from rendering.native import probe

    module = importlib.import_module(entry)
    calls = []

    def forbidden(*args, **kwargs):
        raise AssertionError("native diagnostic entered ordinary startup")

    monkeypatch.setattr("core.settings.settings_manager.SettingsManager.__init__", forbidden)
    monkeypatch.setattr(module, "parse_screensaver_args", forbidden)
    monkeypatch.setattr(probe, "main", lambda argv: calls.append(argv) or 17)
    monkeypatch.setattr(sys, "argv", [entry, "--native-core-probe", "receipt.json", "--platform", "offscreen"])
    assert module.main() == 17
    assert calls == [["--out", "receipt.json", "--platform", "offscreen"]]
    assert sys.argv[-1] == "offscreen"  # Dashboard must not append /s.


@pytest.mark.parametrize("entry", ["main", "main_dashboard"])
def test_the_proof_of_the_apps_sounds_is_a_worker_that_is_never_admitted(entry, monkeypatch, tmp_path):
    """Its report is written, nothing of an ordinary start runs, and nobody has asked for a way to a sound device."""
    import importlib
    import json
    from core.audio import admission, probe

    module = importlib.import_module(entry)

    def forbidden(*args, **kwargs):
        raise AssertionError("the proof entered ordinary startup")

    monkeypatch.setattr("core.settings.settings_manager.SettingsManager.__init__", forbidden)
    monkeypatch.setattr(module, "parse_screensaver_args", forbidden)
    monkeypatch.setattr(admission, "admit", forbidden)
    said = {"ok": True, "frozen": False, "checks": {"load": "ok"}}
    monkeypatch.setattr(probe, "probe", lambda: said)
    monkeypatch.setattr(sys, "argv", [entry, "--app-sound-probe", str(tmp_path / "new/report.json")])
    assert module.main() == 0 and admission.refused()
    assert json.loads((tmp_path / "new/report.json").read_text(encoding="utf-8")) == said
    said["ok"] = False
    assert module.main() == 1


@pytest.mark.parametrize('finder_error', [False, True])
def test_failure_diagnostics_report_candidates_suffixes_and_default_finder_without_loading(tmp_path, monkeypatch, finder_error):
    import importlib.machinery
    import importlib.util
    from rendering.native import loader, probe
    path = tmp_path / f'{loader.MODULE_NAME}.abi3.so'
    path.write_bytes(b'never executed')
    monkeypatch.setattr(loader, '__file__', str(tmp_path / 'loader.py'))
    monkeypatch.setattr(importlib.machinery, 'EXTENSION_SUFFIXES', ['.so'])
    def finder(name):
        assert name == loader.PACKAGE_MODULE
        if finder_error:
            raise ValueError('frozen finder fixture')
        return None
    monkeypatch.setattr(importlib.util, 'find_spec', finder)
    monkeypatch.setattr(importlib.machinery.ExtensionFileLoader, 'create_module',
                        lambda *_: pytest.fail('diagnostics must not execute a candidate'))
    diagnostics = probe._loading_diagnostics()
    assert diagnostics['packaged_candidate_files'] == [path.name]
    assert diagnostics['runtime_extension_suffixes'] == ['.so']
    assert path.name in diagnostics['accepted_linux_module_filenames']
    if finder_error:
        assert diagnostics['default_spec_error'] == 'ValueError: frozen finder fixture'
    else:
        assert diagnostics['default_spec_origin'] is None


def test_failed_probe_preserves_loader_reason_and_adds_discovery_observations(tmp_path, monkeypatch):
    import importlib.util
    from rendering import native
    from rendering.native import loader, probe
    candidate = tmp_path / f'{loader.MODULE_NAME}.abi3.so'
    candidate.write_bytes(b'not executed')
    monkeypatch.setattr(loader, '__file__', str(tmp_path / 'loader.py'))
    monkeypatch.setattr(importlib.util, 'find_spec', lambda _name: None)
    def refused(_module_dir):
        raise native.NativeCoreUnavailable('fixture ELF refusal')
    monkeypatch.setattr(native, 'load', refused)
    report = probe.probe()
    assert report['ok'] is False and report['checks']['load'] == 'FAILED: fixture ELF refusal'
    assert report['module_discovery']['packaged_candidate_files'] == [candidate.name]
    assert report['module_discovery']['default_spec_origin'] is None
