"""Pure package/source selection; no native import or platform runtime required."""
from types import SimpleNamespace

import pytest

from rendering.quick import bootstrap


@pytest.mark.parametrize("platform,relative", [("win32", "native_module"), ("linux", "linux/native_module")])
def test_source_module_uses_only_its_platform_payload(monkeypatch, tmp_path, platform, relative):
    import importlib.util

    monkeypatch.setattr(importlib.util, "find_spec", lambda _: None)
    monkeypatch.setattr(bootstrap, "__file__", str(tmp_path / "rendering/quick/bootstrap.py"))
    monkeypatch.setattr(bootstrap, "sys", SimpleNamespace(platform=platform))
    windows = tmp_path / "release/native_module"
    linux = tmp_path / "release/linux/native_module"
    windows.mkdir(parents=True)
    linux.mkdir(parents=True)
    expected = tmp_path / "release" / relative
    assert bootstrap._native_module_dir() == expected
    expected.rmdir()
    assert bootstrap._native_module_dir() is None  # Never select the other platform's payload.


def test_packaged_module_keeps_priority_over_source_payload(monkeypatch, tmp_path):
    import importlib.util

    monkeypatch.setattr(importlib.util, "find_spec", lambda _: object())
    monkeypatch.setattr(bootstrap, "__file__", str(tmp_path / "rendering/quick/bootstrap.py"))
    (tmp_path / "release/native_module").mkdir(parents=True)
    assert bootstrap._native_module_dir() is None
