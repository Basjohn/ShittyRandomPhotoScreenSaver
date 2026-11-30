"""The Guided Setup's Spectrum still, drawn by the native route in a hidden host (never a shown window) and recovered
on transparency (``tools/_native_snapshot_capture.straight_rgba``), without providers or cadence: the bars are opaque
and the space around them clear."""
from pathlib import Path
import subprocess
import sys

import pytest


@pytest.mark.skipif(sys.platform != "win32", reason="Spectrum preview uses the Windows QPA")
def test_spectrum_preview_is_drawn_by_the_native_route_on_transparency(tmp_path):
    source = '''
import sys
from pathlib import Path
from PIL import Image
from tools import onboarding_preview_foundry as foundry
from tools.onboarding_preview_foundry import _render_spectrum_preview
from tests._visualizer_frozen_settings import frozen_visualizer_settings
# Test-owned frozen settings, never the mutable curated preset, decide the drawn bars' alpha.
production_build = foundry._build_spectrum_preview_snapshot
foundry._build_spectrum_preview_snapshot = lambda **kw: production_build(
    **kw, settings=frozen_visualizer_settings(kw.get("mode", "spectrum")))
path = Path(sys.argv[1])
_render_spectrum_preview(path, width=192, height=80)
image = Image.open(path)
assert image.mode == "RGBA" and image.size == (192, 80)
alpha = image.getchannel("A")
assert alpha.getextrema() == (0, 255)
assert alpha.histogram()[255] > 50
'''
    result = subprocess.run([sys.executable, "-c", source, str(tmp_path / "spectrum.png")],
                            cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
