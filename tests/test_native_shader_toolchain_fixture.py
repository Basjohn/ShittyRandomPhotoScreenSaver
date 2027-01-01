"""The admission fixture must not bypass other toolchains or retain a patch."""
import pytest

from tests.test_native_cross_stage_interface import reuse_shader_toolchain
from tools import regen_qrc


def test_reuse_is_exact_and_restored_and_missing_tools_still_fail(tmp_path):
    rcc = tmp_path / "rcc.exe"
    qsb = tmp_path / "qsb.exe"
    rcc.write_bytes(b"rcc")
    qsb.write_bytes(b"qsb")
    identity = regen_qrc.QrcToolchain("test-owned", rcc)
    python = tmp_path / "python.exe"
    calls = []

    def run(*args, **kwargs):
        raise AssertionError("the identity stub owns validation")

    def validate(selected_python, selected_run):
        calls.append((selected_python, selected_run))
        if not rcc.is_file():
            raise regen_qrc.QrcRegenerationError("missing rcc")
        raise regen_qrc.QrcRegenerationError("other toolchain")

    original = regen_qrc._selected_toolchain_identity
    with pytest.MonkeyPatch.context() as patch:
        reuse_shader_toolchain.__wrapped__(patch, (python, run, validate, identity))
        assert regen_qrc.quick_shader_baker(python, run) == qsb
        assert regen_qrc.quick_shader_baker(python, run) == qsb
        assert calls == []
        with pytest.raises(regen_qrc.QrcRegenerationError, match="other toolchain"):
            regen_qrc.quick_shader_baker(tmp_path / "different.exe", run)
        other_run = lambda *a, **k: None
        with pytest.raises(regen_qrc.QrcRegenerationError, match="other toolchain"):
            regen_qrc.quick_shader_baker(python, other_run)
        assert calls == [(tmp_path / "different.exe", run), (python, other_run)]
        qsb.unlink()
        with pytest.raises(regen_qrc.QrcRegenerationError, match="qsb executable is missing"):
            regen_qrc.quick_shader_baker(python, run)
        rcc.unlink()
        with pytest.raises(regen_qrc.QrcRegenerationError, match="missing rcc"):
            regen_qrc.quick_shader_baker(python, run)
        assert calls[-1] == (python, run)
    assert regen_qrc._selected_toolchain_identity is original
