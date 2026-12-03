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

    monkeypatch.setattr(module, "SettingsManager", forbidden)
    monkeypatch.setattr(module, "parse_screensaver_args", forbidden)
    monkeypatch.setattr(probe, "main", lambda argv: calls.append(argv) or 17)
    monkeypatch.setattr(sys, "argv", [entry, "--native-core-probe", "receipt.json", "--platform", "offscreen"])
    assert module.main() == 17
    assert calls == [["--out", "receipt.json", "--platform", "offscreen"]]
    assert sys.argv[-1] == "offscreen"  # Dashboard must not append /s.
