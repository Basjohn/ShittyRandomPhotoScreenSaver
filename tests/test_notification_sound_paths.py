"""Notification sound path resolution guardrails."""
from __future__ import annotations


def test_relative_default_sound_resolves_to_programdata(monkeypatch, tmp_path, windows_platform):
    from core.audio.sound_paths import (
        DEFAULT_NOTIFICATION_SOUND_RELATIVE,
        DEFAULT_NOTIFICATION_SOUND_NAME,
        resolve_notification_sound_path,
    )

    programdata = tmp_path / "ProgramData"
    installed = programdata / "SRPSS" / "sounds" / DEFAULT_NOTIFICATION_SOUND_NAME
    installed.parent.mkdir(parents=True)
    installed.write_bytes(b"ogg")
    monkeypatch.setenv("PROGRAMDATA", str(programdata))

    assert resolve_notification_sound_path(
        DEFAULT_NOTIFICATION_SOUND_RELATIVE, root=tmp_path
    ) == installed
