"""The private service proof refuses invalid invocation before starting services."""
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'tools/linux_media_service_proof.py'


def test_mode_is_required_and_pulse_root_is_mode_specific(tmp_path):
    for arguments in (['--output', str(tmp_path / 'one')],
                      ['--mode', 'mpris', '--output', str(tmp_path / 'two'), '--pulse-root', str(tmp_path)]):
        result = subprocess.run([sys.executable, str(SCRIPT), *arguments], capture_output=True, text=True, timeout=10)
        assert result.returncode != 0
    assert not (tmp_path / 'one').exists() and not (tmp_path / 'two').exists()
