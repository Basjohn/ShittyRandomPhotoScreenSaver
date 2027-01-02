"""The Linux build derives its Nuitka declarations from the Windows build scripts.

Pure text checks, so they run on every platform: the Windows scripts are edited on Windows, where the Linux-only
``tests/test_linux_*.py`` files never run (8 Nov 2026: a comment with an apostrophe in ``build_nuitka.ps1`` dropped
every declaration from the Linux build, presets included, and nothing on Windows noticed)."""
from __future__ import annotations

from pathlib import Path
import re

import pytest

from tools import linux_build

ROOT = Path(__file__).resolve().parents[1]


def test_nothing_is_installed_any_more_that_qt_multimedia_alone_needed() -> None:
    setup = (ROOT / 'scripts/linux/setup.sh').read_text(encoding='utf-8')
    workflow = (ROOT / '.github/workflows/linux-build.yml').read_text(encoding='utf-8')
    assert re.search(r'APT_RUNTIME=\(([^)]*)\)', setup, re.DOTALL) and 'DEB_LINKED_LIBRARIES' in workflow
    assert 'libva' not in setup and 'libva' not in workflow and 'libpulse0' not in workflow


def test_portable_windows_declarations_reach_linux_without_windows_payload() -> None:
    arguments = linux_build.portable_windows_arguments()
    for required in (
        "--enable-plugin=pyside6",
        "--include-data-dir=presets=presets",
        "--include-data-dir=themes=themes",
        "--include-data-dir=rendering/quick/qml=rendering/quick/qml",
        "--include-data-files=ui/resources/assets.rcc=ui/resources/assets.rcc",
        "--include-package=rendering.quick",
        "--noinclude-default-mode=error",
    ):
        assert required in arguments
    lowered = " ".join(arguments).lower()
    for windows_only in ("winrt", "pyaudiowpatch", "--msvc", "--onefile", "--windows-", "$"):
        assert windows_only not in lowered
    assert not any(value.startswith(("--jobs=", "--standalone")) for value in arguments)


def test_every_quoted_declaration_of_the_windows_list_is_read() -> None:
    # Every "--..." literal on a code line of the Windows $argsList (comments removed) is either taken or deliberately
    # filtered; none is lost to quote pairing.
    text = (ROOT / "scripts" / "venv" / "build_nuitka.ps1").read_text(encoding="utf-8")
    block = linux_build._ps1_array(linux_build._strip_ps1_comments(text), "$argsList = @(")
    literals = [line.strip().rstrip(",").strip("\"'") for line in block.splitlines()
                if line.strip().startswith(("\"--", "'--"))]
    taken = set(linux_build.portable_windows_arguments())
    lost = [value for value in literals if value not in taken and "$" not in value
            and not any(marker in value.lower() for marker in linux_build._WINDOWS_ONLY_MARKERS)
            and not value.startswith(linux_build._DRIVER_OWNED)]
    assert literals and not lost


def test_comments_with_quotes_never_shift_the_extraction(tmp_path) -> None:
    script = tmp_path / "build.ps1"
    script.write_text(
        "<# a block comment's \"quotes\" #>\n"
        "$argsList = @(\n"
        "    \"-m\", \"nuitka\",\n"
        "    # Nuitka's one-time prompt: its default \"no\" (and a paren) is fatal\n"
        "    \"--include-data-dir=presets=presets\",  # trailing note, isn't it\n"
        "    '--include-package=rendering.quick',\n"
        "    \"--include-data-files=a#b=a#b\"\n"
        ")\n",
        encoding="utf-8",
    )
    assert linux_build.portable_windows_arguments(script) == [
        "--include-data-dir=presets=presets", "--include-package=rendering.quick", "--include-data-files=a#b=a#b"]


def test_powershell_escapes_and_here_strings_are_read_as_powershell_reads_them() -> None:
    # Checkpoint audit 11, A11-L8: the stripper paired quotes and cut at any "#" outside them, so it passed today's
    # scripts only by parity. A backtick-escaped quote, a "<# #>" inside a string and a here-string's own text are now
    # read as PowerShell reads them: nothing inside a string is a comment, every real comment goes. Negative control
    # (the toggle-per-quote stripper): six of the twelve lines misread (the escaped quote's string, the escaped "#",
    # both here-strings' text and the string holding "<# #>" cut; the comment after a here-string's closer kept).
    source = [
        ("$a = \"x `\" # in the string\"  # a comment, isn't it", "$a = \"x `\" # in the string\"  "),
        ("$b = 'it''s # in the string'  # a comment", "$b = 'it''s # in the string'  "),
        ("$c = \"say \"\"hi\"\" # in\" # a comment", "$c = \"say \"\"hi\"\" # in\" "),
        ("$d = `#not-a-comment", "$d = `#not-a-comment"),
        ("$e = @'", "$e = @'"),
        ("  # the here-string's own text, isn't it", "  # the here-string's own text, isn't it"),
        ("'@  # a comment after the closer", "'@  "),
        ("$f = @\"", "$f = @\""),
        ("  \"quoted\" # the here-string's text", "  \"quoted\" # the here-string's text"),
        ("\"@", "\"@"),
        ("<# a block \"comment\" #> $g = 'after the block'  # gone", " $g = 'after the block'  "),
        ("$h = \"<# not a block #>\"", "$h = \"<# not a block #>\""),
    ]
    text = "\n".join(line for line, _expected in source) + "\n"
    stripped = linux_build._strip_ps1_comments(text).split("\n")
    assert stripped[:len(source)] == [expected for _line, expected in source]


def test_qt_size_exclusions_translate_to_shared_objects() -> None:
    arguments = linux_build.qt_prune_arguments()
    assert "--noinclude-data-files=PySide6/qml/QtWebEngine/**" in arguments
    assert "--noinclude-dlls=*Qt6WebEngine*.so*" in arguments
    assert "--nofollow-import-to=pytz" in arguments
    assert "--nofollow-import-to=smp" in arguments
    assert "--nofollow-import-to=core.music_link" in arguments
    assert not any(value.endswith(".dll") for value in arguments)


def test_linux_leaves_out_all_of_qt_multimedia_and_translates_literal_plugin_exclusion(tmp_path):
    # Exercise the same translation owner for array and literal exclusions, not the
    # current authorable QML-family list. The Windows source declaration must remain untouched.
    shared = tmp_path / 'layout.ps1'
    declaration = '''function Get-SRPSSNuitkaQmlPruneArguments {
    $unusedQmlFamilies = @('UnusedFixture')
    foreach ($dllPattern in @('*Qt6Concurrent.dll', '*UnusedFixture.dll')) {}
    $arguments.Add('--noinclude-dlls=*qpdf.dll')
    $arguments.Add('--nofollow-import-to=fixture')
}
function Next-Function {}
'''
    shared.write_text(declaration, encoding='utf-8')
    arguments = linux_build.qt_prune_arguments(shared)
    assert '--noinclude-dlls=*Qt6Concurrent.so*' in arguments
    assert '--noinclude-dlls=*UnusedFixture.so*' in arguments
    assert '--noinclude-dlls=*qpdf.so*' in arguments
    assert '--nofollow-import-to=fixture' in arguments
    assert shared.read_text(encoding='utf-8') == declaration
    # Neither Qt's module nor FFmpeg nor Qt Concurrent, which only Qt Multimedia needed on Linux.
    actual = linux_build.nuitka_arguments(tmp_path / 'output', 1)
    assert not any(value.startswith('--include') and 'multimedia' in value.lower() for value in actual)
    assert '--nofollow-import-to=PySide6.QtMultimedia' in actual
    for library in ('Qt6Multimedia*', 'Qt6Concurrent', 'avcodec*', 'avformat*', 'avutil*', 'swresample*', 'swscale*'):
        assert f'--noinclude-dlls=*{library}.so*' in actual
    assert '--noinclude-dlls=*qpdf.so*' in actual


def test_build_entry_points_and_workflow_reference_existing_files() -> None:
    workflow = (ROOT / ".github" / "workflows" / "linux-build.yml").read_text(encoding="utf-8")
    for path in ("scripts/linux/setup.sh", "tools/linux_build.py", "tools/linux_smoke_dist.py"):
        assert path in workflow and (ROOT / path).is_file()
    assert "workflow_dispatch" in workflow and "native_run_id" in workflow
    windows = (ROOT / "scripts" / "linux" / "build_from_windows.ps1").read_text(encoding="utf-8")
    assert "linux-build.yml" in windows and "srpss-linux" in workflow and "srpss-linux" in windows


def test_qml_preflight_uses_shared_allowlist_and_rejects_new_family(tmp_path):
    script = tmp_path / 'layout.ps1'
    script.write_text("$allowedImports = @('QtQuick', 'QtFixture.Allowed')", encoding='utf-8')
    first = tmp_path / 'rendering/quick/qml'
    second = tmp_path / 'ui/studio/qml'
    first.mkdir(parents=True)
    second.mkdir(parents=True)
    (first / 'Scene.qml').write_text('import QtQuick\nItem {}')
    scene = second / 'Studio.qml'
    scene.write_text('import QtFixture.Allowed as F\nItem {}')
    linux_build.assert_qml_import_contract(tmp_path, script)
    scene.write_text('import QtFixture.Unreviewed\nItem {}')
    with pytest.raises(ValueError, match='QtFixture.Unreviewed'):
        linux_build.assert_qml_import_contract(tmp_path, script)


@pytest.mark.parametrize('missing', [[], ['libc.so.6'], ['libQt6Concurrent.so.6']])
def test_payload_private_qt_must_be_bundled_and_receipt_is_retained(tmp_path, monkeypatch, missing):
    from tools import linux_payload_inventory
    dist = tmp_path / 'dist'
    dist.mkdir()
    (dist / 'libQt6Core.so.6').touch()
    receipt = {'external_soname_requirements': missing}
    monkeypatch.setattr(linux_payload_inventory, 'inventory', lambda *args: receipt)
    proof = tmp_path / 'proof/inventory.json'
    if any(name.startswith('libQt6') for name in missing):
        with pytest.raises(ValueError, match='unresolved private Qt'):
            linux_build.assert_payload_contract(dist, proof)
    else:
        linux_build.assert_payload_contract(dist, proof)
    assert proof.is_file()


@pytest.mark.parametrize('relative', [
    'PySide6/qml/QtQuick/Scene2D/plugin.so', 'PySide6/qml/QtQuick/Scene3D/plugin.so',
    'PySide6/qml/QtGraphs2D/impl/plugin.so', 'PySide6/qml/QtQuick/Controls/Native/plugin.so',
    'PySide6/qml/QtWayland/Compositor/plugin.so', 'libQt6WaylandCompositor.so.6',
    'libQt6QuickControls2Native.so.6', 'libQt6Concurrent.so.6', 'libQt6Multimedia.so.6', 'PySide6/QtMultimedia.abi3.so',
    'PySide6/qt-plugins/multimedia/libffmpegmediaplugin.so', 'libavcodec.so.63', 'libswscale.so.10',
])
def test_shared_forbidden_payload_paths_are_refused_on_linux(tmp_path, relative):
    target = tmp_path / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.touch()
    with pytest.raises(ValueError, match='Unused frozen payload'):
        linux_build.assert_payload_contract(tmp_path, tmp_path / 'proof.json')


def test_linux_frozen_smoke_opens_the_installed_product(tmp_path, monkeypatch):
    from tools import linux_smoke_dist

    class ReachedDisplayProbe(Exception):
        pass

    binary, install_id = linux_build.BINARY, linux_build.INSTALL_ID
    product = tmp_path / f"SRPSS-test-linux-{linux_build.PRODUCT}-x86_64"
    product.mkdir()
    (product / binary).touch()
    install_script = product / "install.sh"
    install_script.touch()
    out = tmp_path / "run" / "out"

    def install(command, *, env, check):
        assert command == [str(install_script)] and check
        installed = Path(env["HOME"]) / ".local" / "opt" / install_id / binary
        installed.parent.mkdir(parents=True)
        installed.touch()
        shared = Path(env["XDG_DATA_HOME"]) / "SRPSS"
        for folder in ("themes", "presets/visualizer_modes", "sounds"):
            (shared / folder).mkdir(parents=True)

    def start_xvfb(_display):
        raise ReachedDisplayProbe

    monkeypatch.setattr(linux_smoke_dist.lh, "require_linux", lambda: None)
    monkeypatch.setattr(linux_smoke_dist.lh, "child_env",
                        lambda _display, profile, _logs: {"XDG_DATA_HOME": str(profile / "data")})
    monkeypatch.setattr(linux_smoke_dist.lh, "start_xvfb", start_xvfb)
    monkeypatch.setattr(linux_smoke_dist.evidence_media, "redirect_output", lambda *_args: out)
    monkeypatch.setattr(linux_smoke_dist.subprocess, "run", install)

    with pytest.raises(ReachedDisplayProbe):
        linux_smoke_dist.main([str(product)])


def _workflow_steps():
    """Read bounded step blocks without adding a YAML parser dependency to the build test lane."""
    workflow = (ROOT / ".github/workflows/linux-build.yml").read_text(encoding="utf-8")
    return ["      - " + block for block in workflow.split("      - ")[1:]]


@pytest.mark.parametrize("compiled", [False, True])
def test_failed_compiled_payload_quarantine_is_the_product_and_never_accepted(tmp_path, monkeypatch, compiled):
    profile = linux_build.PRODUCT
    import json
    import subprocess
    import sys
    import textwrap
    steps = _workflow_steps()
    identify = next(step for step in steps if "linux-product-quarantine.json" in step and "run: |" in step)
    assert "        if: failure()\n" in identify
    inline = identify.split("<<'PY'\n", 1)[1].rsplit("\n          PY", 1)[0]
    # A stray sibling payload (an older Screensaver's) is never swept into the quarantine.
    peer_payload = tmp_path / "release/linux/SRPSS-fixture-linux-screensaver-x86_64"
    peer_payload.mkdir(parents=True)
    (peer_payload / "peer").write_bytes(b"peer retained")
    selected = tmp_path / f"release/linux/SRPSS-fixture-linux-{profile}-x86_64"
    if compiled:
        selected.mkdir()
        (selected / "compiled").write_bytes(b"failed-proof compiled bytes")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["-", profile, "123", "2", "456"])
    def git(args, **kwargs):
        assert args == ["git", "rev-parse", "HEAD"] and kwargs == {"text": True}
        return "c" * 40 + "\n"
    monkeypatch.setattr(subprocess, "check_output", git)
    exec(compile(textwrap.dedent(inline), "workflow-quarantine", "exec"), {})
    receipt_path = tmp_path / "build/linux-product-quarantine.json"
    assert receipt_path.exists() == compiled
    if compiled:
        receipt = json.loads(receipt_path.read_text())
        assert receipt["accepted"] is False and receipt["eligible_for_product_publication"] is False
        assert receipt["profile"] == profile and receipt["product_commit"] == "c" * 40
        assert (receipt["run_id"], receipt["run_attempt"], receipt["native_run_id"]) == ("123", "2", "456")
        assert [Path(value).resolve() for value in receipt["payloads"]] == [selected]
        assert (selected / "compiled").read_bytes() == b"failed-proof compiled bytes"
    assert (peer_payload / "peer").read_bytes() == b"peer retained"
    assert not list(tmp_path.rglob("*.tar.gz")), "quarantine must not manufacture accepted product archives"
    retained = next(step for step in steps if "uses: actions/upload-artifact@" in step and "quarantine-" in step)
    assert "        if: failure()\n" in retained
    assert "-quarantine-" in retained and "x86_64.tar.gz" not in retained
    accepted = next(step for step in steps if "uses: actions/upload-artifact@" in step and "x86_64.tar.gz" in step)
    # With no status override the runner's default success() guard skips publication after failed proof.
    assert "        if:" not in accepted or "        if: success()\n" in accepted
    proof_tools = ("tools/linux_build.py", "tools/linux_smoke_dist.py", "tools/linux_package_stage.py",
                   "tools/linux_appimage_package.py", "tools/linux_deb_dependencies.py", "run_probe(")
    proof_steps = [step for step in steps if any(tool in step for tool in proof_tools)]
    # Build, its smoke, staging, the AppImage (assembled, unpacked, smoked), the DEB and its installed probe.
    assert len(proof_steps) == 6
    for step in proof_steps:
        assert "continue-on-error: true" not in step, "proof failure must remain a job failure"


def test_compilation_cache_reuses_restore_key_and_saves_after_proof_failure():
    import re
    steps = _workflow_steps()
    restore = next(step for step in steps if "uses: actions/cache/restore@" in step)
    save = next(step for step in steps if "uses: actions/cache/save@" in step)
    restore_id = re.search(r"(?m)^        id: (.+)$", restore).group(1)
    condition = re.search(r"(?m)^        if: (.+)$", save).group(1)
    assert "always()" in condition and "success()" not in condition
    assert steps.index(restore) < min(index for index, step in enumerate(steps) if "tools/linux_build.py" in step)
    assert steps.index(save) > max(index for index, step in enumerate(steps)
                                  if "tools/linux_build.py" in step or "tools/linux_smoke_dist.py" in step)
    assert f"key: ${{{{ steps.{restore_id}.outputs.cache-primary-key }}}}" in save
    assert "        continue-on-error: true\n" in save  # cache service failure must not mask the original proof result
    def paths(step):
        return step.split("          path: |\n", 1)[1].split("          key:", 1)[0].splitlines()
    assert paths(restore) == paths(save)
    for primary, hit, expected in (("resolved-primary", "false", True), ("resolved-primary", "", True),
                                   ("resolved-primary", "true", False), ("", "false", False)):
        expression = condition.replace("always()", "True").replace("&&", " and ")
        expression = expression.replace(f"steps.{restore_id}.outputs.cache-primary-key", repr(primary))
        expression = expression.replace(f"steps.{restore_id}.outputs.cache-hit", repr(hit))
        # Evaluate only the extracted boolean condition; there is no success-status input to override a proof failure.
        assert bool(eval(expression, {"__builtins__": {}}, {})) is expected
