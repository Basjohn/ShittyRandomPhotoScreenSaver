"""The Qt Quick shader packs are baked for every target and draw on both backends (Current_Plan.md item 8b, N2.7
leftovers: the bake before N2.8).

Every ``.vert``/``.frag`` under ``rendering/quick/qml/shaders`` is discovered (never listed) and its committed pack must
be exactly what ``tools/regen_qrc.py --shaders`` bakes from it: SPIR-V (Vulkan), the product's OpenGL GLSL and the
shipped targets. The drawing proof renders the product's own QML (MaterialSurface, WidgetInteractionGlow,
TextLegibilityPlate) in the native core's hidden host (never shown) on Vulkan and on OpenGL; the negative control is
the same scene with SPIR-V erased from the packs, which draws nothing on Vulkan.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from rendering.native import loader
from tools import regen_qrc

ROOT = Path(__file__).resolve().parents[1]
QML = ROOT / "rendering" / "quick" / "qml"
from tests._native_module import BUILT as MODULE_BUILT  # noqa: E402
BUILT = MODULE_BUILT


@pytest.mark.parametrize("windows", [True, False])
def test_shader_baker_uses_selected_toolchain_layout(tmp_path, monkeypatch, windows):
    from types import SimpleNamespace

    package = tmp_path / "PySide6"
    rcc = package / ("rcc.exe" if windows else "Qt/libexec/rcc")
    qsb = package / ("qsb.exe" if windows else "qsb")
    rcc.parent.mkdir(parents=True, exist_ok=True)
    rcc.touch()
    monkeypatch.setattr(regen_qrc, "_selected_toolchain_identity",
                        lambda python, run: SimpleNamespace(rcc_executable=rcc))
    with pytest.raises(regen_qrc.QrcRegenerationError, match="qsb executable is missing"):
        regen_qrc.quick_shader_baker("selected-python")
    qsb.touch()
    assert regen_qrc.quick_shader_baker("selected-python") == qsb


def _qsb() -> Path:
    try:
        return regen_qrc.quick_shader_baker(sys.executable)
    except regen_qrc.QrcRegenerationError as exc:
        pytest.skip(f"no pinned PySide6 qsb here: {exc}")


def _target_names(targets: tuple[str, ...]) -> set[str]:
    """``("--glsl", "460,430", "--hlsl", "50")`` -> {"GLSL 460", "GLSL 430", "HLSL 50"}, as ``qsb -d`` names them."""
    return {f"{flag[2:].upper()} {version.strip()}"
            for flag, versions in zip(targets[0::2], targets[1::2]) for version in versions.split(",")}


def _held(qsb: Path, pack: Path) -> set[str]:
    """The languages ``pack`` carries, as ``qsb -d`` names them."""
    dump = subprocess.run([str(qsb), "-d", str(pack)], capture_output=True, text=True, timeout=120).stdout
    return {line.split(":", 1)[1].split("[", 1)[0].strip() for line in dump.splitlines() if line.startswith("  Shader ")}


def test_every_quick_shader_pack_is_current_and_holds_what_draws_it():
    qsb = _qsb()
    sources = regen_qrc.quick_shader_sources()
    assert sources, "no Qt Quick shader source was found"
    stale = [f"{status.pack.name}: {status.reason}" for status in regen_qrc.quick_shader_status(qsb=qsb)
             if not status.current]
    assert not stale, "run tools/regen_qrc.py --shaders:\n" + "\n".join(stale)
    # N5.2a: the fullscreen transitions' packs (baked from their Python renderers' fragments) are among them, and
    # (N5.2b's leftover) the instanced passes' two stages.
    transitions = [regen_qrc.transition_shader_dir() / f"{name}.qsb" for name in regen_qrc.transition_shader_sources()]
    assert set(regen_qrc.transition_pack_path(tid) for tid in regen_qrc.transition_fragment_sources()) <= set(transitions)
    assert any(name.endswith(".vert") for name in regen_qrc.transition_shader_sources())
    assert transitions and all(p.is_file() for p in transitions)
    packs = {source.with_name(source.name + ".qsb"): regen_qrc.source_targets(source) for source in sources}
    packs.update(dict.fromkeys(transitions, regen_qrc.transition_pack_targets()))
    for pack, targets in packs.items():
        wanted, held = _target_names(targets) | {"SPIR-V 100"}, _held(qsb, pack)
        assert held == wanted, f"{pack.name}: {sorted(held)}, not {sorted(wanted)}"


def test_a_pack_carries_only_the_languages_of_what_draws_it(monkeypatch, tmp_path):
    """24 Dec (the drawing core's audit, finding 2): a third of every mode's and transition's pack was Direct3D and
    Metal, which the product does not offer, and Qt unpacks a pack whole on the GUI thread. Qt Quick's own keep every
    target; the core's carry OpenGL's where OpenGL draws them, a Vulkan-only mode's SPIR-V alone."""
    from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor

    monkeypatch.setattr(regen_qrc, "PACKS_BY_BACKEND", True, raising=False)
    every, glsl = _target_names(regen_qrc.quick_shader_targets()), {"GLSL 460", "GLSL 430"}
    sources = regen_qrc.quick_shader_sources()
    quick = {source for source in sources if f"{source.name}.qsb" in regen_qrc.qt_quick_pack_names()}
    assert quick and all(source.parent == regen_qrc.quick_shader_dir() for source in quick) and len(quick) < len(sources)
    for source in sources:
        assert _target_names(regen_qrc.source_targets(source)) == (every if source in quick else glsl), source.name
    assert _target_names(regen_qrc.transition_pack_targets()) == glsl
    for mode_id in ("extruded_bubble", "concrete_rain"):
        on_opengl = "opengl" in get_visualizer_mode_descriptor(mode_id).renderer_backends
        assert _target_names(regen_qrc.mode_pack_targets(mode_id)) == (glsl if on_opengl else set()), mode_id
    text = "#version 440\nlayout(location=0) out vec4 c;\nvoid main() { c = vec4(1.0); }\n"
    (tmp_path / "one.frag").write_text(text, encoding="utf-8")
    qsb = _qsb()
    for backends, held in ((("vulkan",), set()), (("opengl", "vulkan"), glsl), (None, every)):
        regen_qrc._bake_quick_shader(qsb, tmp_path / "one.frag", tmp_path / "one.qsb", regen_qrc.pack_targets(backends),
                                     subprocess.run)
        assert _held(qsb, tmp_path / "one.qsb") == held | {"SPIR-V 100"}, backends


def test_the_product_opengl_glsl_comes_first_and_the_shipped_targets_follow():
    from rendering.quick.bootstrap import QUICK_GLSL_VERSION
    from tools.vulkan_shader_readiness import QSB_TARGETS

    targets = regen_qrc.quick_shader_targets()
    glsl = targets[targets.index("--glsl") + 1].split(",")
    assert glsl[0] == f"{QUICK_GLSL_VERSION[0]}{QUICK_GLSL_VERSION[1]:02d}"   # the variant OpenGL keeps drawing with
    assert _target_names(QSB_TARGETS) <= _target_names(targets)


def test_a_transition_fragment_changed_without_a_bake_is_stale(monkeypatch):
    """N5.2a: a fullscreen transition's pack is checked against its Python renderer's fragment (the one source)."""
    qsb = _qsb()
    sources = regen_qrc.transition_fragment_sources()
    transition_id = sorted(sources)[0]
    targets = regen_qrc.transition_pack_targets()
    # Only this transition is baked here: every other pack's currency is test_every_quick_shader_pack_is_current...
    name = f"{transition_id}.frag"
    monkeypatch.setattr(regen_qrc, "transition_shader_sources", lambda: {name: sources[transition_id]})
    current = regen_qrc._transition_shader_status(qsb, targets, subprocess.run, bake=False)
    assert [status.current for status in current] == [True]
    text = sources[transition_id]
    start = text.index("void main()")
    literal = re.search(r"\b\d+\.\d+\b", text[start:])
    changed = text[:start + literal.start()] + f"{float(literal.group(0)) + 0.25:.4f}" + text[start + literal.end():]
    monkeypatch.setattr(regen_qrc, "transition_shader_sources", lambda: {name: changed})
    stale = regen_qrc._transition_shader_status(qsb, targets, subprocess.run, bake=False)
    assert [(status.pack.name, status.current) for status in stale] == [(f"{name}.qsb", False)]


def test_a_source_changed_without_a_bake_is_stale_until_baked(tmp_path):
    qsb = _qsb()
    source = regen_qrc.quick_shader_sources()[0]
    copy = tmp_path / source.name
    copy.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    pack = copy.with_name(copy.name + ".qsb")
    shutil.copyfile(source.with_name(source.name + ".qsb"), pack)
    assert [s.current for s in regen_qrc.quick_shader_status(qsb=qsb, shader_dir=tmp_path)] == [True]
    # A changed constant in main (the first float literal there) changes what the source bakes to.
    text = copy.read_text(encoding="utf-8")
    start = text.index("void main()")
    literal = re.search(r"\b\d+\.\d+\b", text[start:])
    assert literal is not None
    at = start + literal.start()
    copy.write_text(text[:at] + f"{float(literal.group(0)) + 0.25:.4f}" + text[start + literal.end():],
                    encoding="utf-8")
    before = pack.read_bytes()
    assert [s.current for s in regen_qrc.quick_shader_status(qsb=qsb, shader_dir=tmp_path)] == [False]
    assert [s.current for s in regen_qrc.bake_quick_shaders(qsb=qsb, shader_dir=tmp_path)] == [True]
    assert pack.read_bytes() != before


# ------------------------------------------------------------------------------------- the drawing proof, subprocesses

_CARDS = r'''
import json
import sys
from pathlib import Path

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QGuiApplication, QImage
from PySide6.QtQml import QQmlComponent, QQmlEngine
from rendering.quick import bootstrap

backend, state_dir, qml_dir = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
bootstrap.configure_quick_graphics(reason="quick-shader-packs", backend=backend, start_state_dir=state_dir)
app = QGuiApplication(sys.argv[:1])
chosen = bootstrap.start_quick_backend()
host = bootstrap.native_hidden_host(240, 120)          # the core's hidden host: never shown
SCENE = """
import QtQuick
Item {
    width: 240; height: 120
    Rectangle { anchors.fill: parent; color: "#203040" }
    Rectangle { id: backdrop; width: 240; height: 120; color: "#e0d8c8"; layer.enabled: true; layer.mipmap: true
                visible: false }
    MaterialSurface { x: 10; y: 10; width: 60; height: 60; backdrop: backdrop; material: "acrylic"; cornerRadius: 8
                      normalColor: "#ff101010"; tintColor: "#b3101010"; textColor: "#ffffffff" }
    WidgetInteractionGlow { x: 100; y: 24; width: 32; height: 32; glowColor: "#ffff4020"; cornerRadius: 6
                            hoverLevel: 0.8; intensityScale: 1.0 }
    Item {
        id: card
        x: 160; y: 10; width: 70; height: 60
        property var surfaceBackdrop: backdrop
        property color backgroundColor: "#00101010"
        property color surfaceTextColor: "#ffffffff"
        property real cornerRadius: 8
        property real padding: 8
        property real borderWidth: 0
        property var surfaceMaterialParameters: [Qt.vector4d(0, 0, 0, 1), Qt.vector4d(0, 0, 0, 0), Qt.vector4d(0, 0, 0, 1)]
        property real surfaceOpacityAdjust: 0.0
        property vector4d surfaceMaterialLimits: Qt.vector4d(0, 1, 1, 1)
        property real surfaceMaterialCeiling: 1.0
        TextLegibilityPlate { x: 6; y: 20; width: 58; height: 20; card: card; cardOrigin: Qt.point(6, 20)
                              runColor: "#ffffffff"; runPixelSize: 14 }
    }
}
"""
REGIONS = {"background": (90, 80, 140, 110), "material": (25, 25, 55, 55), "glow": (88, 18, 98, 62),
           "plate": (172, 33, 218, 47)}
engine = QQmlEngine()
component = QQmlComponent(engine)
component.setData(SCENE.encode("utf-8"), QUrl.fromLocalFile(str(qml_dir / "QuickShaderPacksProbe.qml")))
item = component.create()
assert item is not None, [error.toString() for error in component.errors()]
host.set_content(item)
host.frames(3)
frame = host.read()
image = QImage(frame.rgba, frame.width, frame.height, frame.width * 4, QImage.Format.Format_RGBA8888).copy()
if frame.y_up_in_framebuffer:
    from PySide6.QtCore import Qt
    image = image.flipped(Qt.Orientation.Vertical)
means = {}
for name, (x0, y0, x1, y1) in REGIONS.items():
    pixels = [image.pixelColor(x, y) for y in range(y0, y1) for x in range(x0, x1)]
    means[name] = [sum(getattr(c, channel)() for c in pixels) / len(pixels) for channel in ("red", "green", "blue")]
x0, y0, x1, y1 = REGIONS["material"]
material = [[c.red(), c.green(), c.blue()] for c in (image.pixelColor(x, y) for y in range(y0, y1) for x in range(x0, x1))]
report = {"backend": chosen.api, "api": host.state().get("graphics_api"), "means": means, "material": material}
host.set_content(None)
item.deleteLater()
QTimer.singleShot(0, app.quit)
app.exec()                           # the clean quit: the owner closes the kept hidden host
print("PROBE " + json.dumps(report), flush=True)
'''


def _render(backend: str, state_dir: Path, qml_dir: Path) -> dict:
    completed = subprocess.run([sys.executable, "-c", _CARDS, backend, str(state_dir), str(qml_dir)], cwd=ROOT,
                               env=os.environ.copy(), text=True, capture_output=True, check=False, timeout=120)
    lines = [line for line in completed.stdout.splitlines() if line.startswith("PROBE ")]
    assert completed.returncode == 0 and lines, completed.stdout + completed.stderr
    report = json.loads(lines[-1][len("PROBE "):])
    assert report["backend"] == report["api"] == backend
    return dict(report["means"], material_pixels=report["material"])


def _distance(a, b) -> float:
    return max(abs(x - y) for x, y in zip(a, b))


@pytest.mark.skipif(not BUILT, reason="the native core is not built in this checkout: no release/native_module/"
                                      f"{loader.MODULE_NAME}.pyd (only GitHub builds it)")
def test_the_cards_draw_on_vulkan_as_on_opengl_and_not_without_spirv(tmp_path):
    qsb = _qsb()
    on_opengl = _render("opengl", tmp_path / "state_gl", QML)
    on_vulkan = _render("vulkan", tmp_path / "state_vk", QML)
    for name in ("material", "glow", "plate"):
        assert _distance(on_opengl[name], on_opengl["background"]) > 8.0, name     # each element draws (OpenGL)
        assert _distance(on_vulkan[name], on_vulkan["background"]) > 8.0, name     # ... and on Vulkan
        assert _distance(on_vulkan[name], on_opengl[name]) < 1.0, name
    # The card's static grain is read from the fragment's pixel in one row convention (N1.4's fragPixel), so the
    # material matches pixel for pixel, not only on average. Raw gl_FragCoord (row origin differs by backend) put
    # 2,547 of 2,704 card pixels up to 8 levels apart. The grain is an integer hash of the pixel (N5.2b's way), so no
    # pixel may pass one level between the backends (the float hash flipped at its fract's wrap, up to 12 levels).
    pairs = list(zip(on_vulkan["material_pixels"], on_opengl["material_pixels"]))
    level = [max(abs(a - b) for a, b in zip(vk, gl)) for vk, gl in pairs]
    assert sum(d > 1 for d in level) == 0, sorted(level)[-10:]

    # Negative control: the same QML with SPIR-V erased from its packs draws none of them on Vulkan.
    stripped = tmp_path / "qml"
    (stripped / "shaders").mkdir(parents=True)
    for name in ("MaterialSurface.qml", "SurfaceContrast.js", "WidgetInteractionGlow.qml", "TextLegibilityPlate.qml"):
        shutil.copyfile(QML / name, stripped / name)
    for pack in (QML / "shaders").glob("*.qsb"):
        erased = stripped / "shaders" / pack.name
        shutil.copyfile(pack, erased)          # qsb's erase mode rewrites its input in place: only ever the copy
        subprocess.run([str(qsb), "-e", "spirv,100", str(erased), "-o", str(erased)], check=True,
                       capture_output=True, timeout=120)
    assert all(b"SPIR-V" in subprocess.run([str(qsb), "-d", str(pack)], capture_output=True, timeout=120).stdout
               for pack in (QML / "shaders").glob("*.qsb")), "the product's packs were changed"
    without_spirv = _render("vulkan", tmp_path / "state_vk_control", stripped)
    for name in ("material", "glow", "plate"):
        assert _distance(without_spirv[name], without_spirv["background"]) < 1.0, name
