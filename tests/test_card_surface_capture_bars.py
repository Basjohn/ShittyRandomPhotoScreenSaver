"""``card_surface_capture`` draws each mode's own frame before any scene exists, and skips only a mode the capture seam
refuses: any other failure is a failure, never a "skipped" line in the report."""
from __future__ import annotations

from pathlib import Path

import pytest


def test_only_a_refused_mode_is_skipped_and_any_other_failure_surfaces(monkeypatch, tmp_path) -> None:
    from tools import card_surface_capture as capture
    from tools import onboarding_preview_foundry as foundry

    refused = capture.VISUALIZER_MODES[1]

    def render(path, *, width, height, mode, backdrop=None):
        if mode == refused:
            raise foundry.PreviewCaptureRejected(f"{mode} has no preview frame")
        return f"snapshot:{mode}"

    monkeypatch.setattr(foundry, "_render_spectrum_preview", render)
    bars = capture.render_visualizer_bars(tmp_path / "art.png")
    assert set(bars) == set(capture.VISUALIZER_MODES)
    assert bars[refused].startswith("skipped:")
    assert all(value == f"snapshot:{mode}" for mode, value in bars.items() if mode != refused)

    def broken(path, *, width, height, mode, backdrop=None):
        raise RuntimeError("the hidden host 1 is closed")

    monkeypatch.setattr(foundry, "_render_spectrum_preview", broken)
    with pytest.raises(RuntimeError, match="closed"):
        capture.render_visualizer_bars(Path(tmp_path / "art.png"))


def test_only_the_api_bound_mode_is_skipped_when_its_route_fails(monkeypatch, tmp_path) -> None:
    from rendering.quick.visualizer.native_capture import NativeRouteFailed
    from tools import card_surface_capture as capture
    from tools import onboarding_preview_foundry as foundry

    def only_bound(path, *, width, height, mode, backdrop=None):
        if mode == capture.API_BOUND_MODE:
            raise NativeRouteFailed(f"the native route failed drawing {mode}")
        return f"snapshot:{mode}"

    monkeypatch.setattr(foundry, "_render_spectrum_preview", only_bound)
    bars = capture.render_visualizer_bars(tmp_path / "art.png")
    assert bars[capture.API_BOUND_MODE].startswith("skipped:")
    assert all(value == f"snapshot:{mode}" for mode, value in bars.items() if mode != capture.API_BOUND_MODE)

    def any_mode(path, *, width, height, mode, backdrop=None):
        raise NativeRouteFailed(f"the native route failed drawing {mode}")

    monkeypatch.setattr(foundry, "_render_spectrum_preview", any_mode)
    with pytest.raises(NativeRouteFailed):                 # the first mode that is not API-bound is a real failure
        capture.render_visualizer_bars(tmp_path / "art.png")
