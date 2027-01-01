"""Phase-D fade-authority guard.

There is exactly ONE authored temporal fade authority for the whole visualizer
presentation (the single animation/progress owned by ``presentation_fade``).
``ResolvedVisualizerPresentation`` exposes two DERIVED per-layer values of that
one authority:

    scene_fade   -> presentation-root authoredSceneOpacity
    content_fade -> GL content opacity fed to shader ``u_fade`` (the Quick-era
                    successor of the authored bars-stagger fade)

These bars must fail if any Quick visualizer renderer diverts ``u_fade`` away
from the shared ``content_fade`` contract, if the scene root stops deriving its
opacity from ``scene_fade``, or if any Quick visualizer render-path module
introduces a second fade clock (its own animation/timer) for content.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from core.settings.visualizer_mode_registry import (
    VisualizerShellPolicy,
    iter_visualizer_mode_descriptors,
)


from tests._visualizer_mode_sources import mode_source_path

ROOT = Path(__file__).resolve().parents[1]
_MODE_FILES = {
    descriptor.mode_id: mode_source_path(descriptor.mode_id)
    for descriptor in iter_visualizer_mode_descriptors()
    if descriptor.presentation_policy.shell_policy is VisualizerShellPolicy.CARD
}
#: The native route's card owners (the one renderer): every mode's content fade crosses to the core in the card.
_NATIVE_CARD = ("rendering/native/spectrum.py", "rendering/native/mode.py", "rendering/quick/visualizer/native_route.py")


def test_the_native_card_carries_the_shared_content_fade():
    # The Python renderers fed ``u_fade`` from ``presentation.content_fade``; the native route carries that one value
    # in every mode's card (``MODE_CARD_KEYS``), never a per-mode constant or a separately animated scalar.
    from rendering.native.mode import MODE_CARD_KEYS

    assert "content_fade" in MODE_CARD_KEYS
    card = (ROOT / _NATIVE_CARD[0]).read_text(encoding="utf-8")
    assert '"content_fade": float(presentation.content_fade)' in card


@pytest.mark.parametrize("mode_id", sorted(_MODE_FILES))
def test_no_mode_or_native_card_owner_owns_a_fade_clock(mode_id):
    sources = [_MODE_FILES[mode_id], *(ROOT / path for path in _NATIVE_CARD)]
    for path in sources:
        source = path.read_text(encoding="utf-8")
        for banned in ("QVariantAnimation", "QPropertyAnimation", "QTimer"):
            assert banned not in source, f"{path.name} must not own a fade clock ({banned})"


def test_scene_root_opacity_derives_from_scene_fade_without_owning_startup_gate():
    source = (
        ROOT / "rendering" / "quick" / "scene_controller.py"
    ).read_text(encoding="utf-8")
    qml = (
        ROOT / "rendering" / "quick" / "qml" / "VisualizerPresentation.qml"
    ).read_text(encoding="utf-8")
    assert 'setProperty("authoredSceneOpacity", presentation.scene_fade)' in source, (
        "the presentation root authored opacity must derive from scene_fade"
    )
    # The scene opacity is the authored fade times the startup gate; the chrome's layers fade with it, and the root
    # itself (and so the content host) never does: both renderers fold it into u_fade (test_visualizer_scene_fade_once).
    assert "readonly property real sceneOpacity: authoredSceneOpacity * startupRevealOpacity" in qml
    assert qml.count("opacity: visualizerPresentationRoot.sceneOpacity") == 2
    assert "\n    opacity:" not in qml, "the presentation root must not fade its content host"
    assert "QVariantAnimation" not in qml


def test_no_quick_visualizer_render_module_owns_a_second_fade_clock():
    render_dir = ROOT / "rendering" / "quick" / "visualizer"
    offenders: list[str] = []
    for path in render_dir.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for banned in ("QVariantAnimation", "QPropertyAnimation"):
            if banned in text:
                offenders.append(f"{path.relative_to(ROOT)}::{banned}")
    assert not offenders, (
        "Quick visualizer render path must not introduce a second fade "
        f"animation/clock: {offenders}"
    )


def test_render_node_folds_inherited_opacity_into_content_fade():
    """The GL content must fade with the QML root, not ignore its opacity.

    The visualizer render node draws raw GL, so the scene graph cannot apply the
    inherited item opacity (authored scene fade x generation startup-reveal gate)
    for it. Before this was folded into ``content_fade``, the GL bars rendered at
    full opacity through the coordinated startup reveal and popped in while the
    card faded. This guards that the fold stays in place.
    """

    # The one renderer: the Python render node is gone; the item hands its scene opacity to the native route, which
    # folds it into the drawn content fade (the content host the native item lies in carries none of it).
    item = (ROOT / "rendering" / "quick" / "visualizer" / "item.py").read_text(encoding="utf-8")
    route = (ROOT / "rendering" / "quick" / "visualizer" / "native_route.py").read_text(encoding="utf-8")
    contract = (
        ROOT / "rendering" / "quick" / "visualizer" / "render_contract.py"
    ).read_text(encoding="utf-8")
    assert "scene_opacity=self._scene_opacity" in item, "the item must hand its scene opacity to the route"
    # The scene opacity (the startup reveal gate times the authored scene fade) is folded through the one fold.
    assert "scene_faded_snapshot(drawn, scene_opacity)" in route, (
        "scene opacity must be folded into the authored content fade so the "
        "coordinated startup reveal fades the GL content, not just the card"
    )
    assert "content_fade=max(0.0, presentation.content_fade * scene_opacity)" in contract


def test_owner_scene_fade_eases_from_zero_on_activation():
    """The Quick owner eases ``scene_fade`` 0 -> 1 once per activation.

    This is the visualizer's own authored first-appearance fade in the Qt Quick
    path: it must start hidden the moment it is armed and land exactly on full
    opacity, so a heavy first frame that arrives outside the coordinated reveal
    window never snaps the whole scene in. Before arming it must be fully opaque
    so no pre-start metrics resolve can hide the scene.
    """

    from dataclasses import dataclass, replace as _replace  # noqa: F401
    from types import SimpleNamespace

    from widgets.spotify_visualizer.quick_display_visualizer_owner import (
        QuickDisplayVisualizerOwner,
        ACTIVATION_SCENE_FADE_DURATION_S,
    )

    @dataclass(frozen=True)
    class _StubPresentation:
        scene_fade: float = 1.0
        content_fade: float = 1.0
        resume_mix: float = 1.0

    clock = {"now": 100.0}
    from tests._display_manager_doubles import bare_visualizer_owner

    owner = bare_visualizer_owner()
    # The mode id is read first, whichever path resolves the presentation.
    owner._controller = SimpleNamespace(mode_id="spectrum")
    owner._presentation_resolver = lambda: _StubPresentation()
    owner._mode_transition_fade = 1.0
    owner._activation_fade_started_at = None
    owner._transition_clock = lambda: clock["now"]

    # Not yet armed -> fully opaque (never hidden by the fade before start).
    assert owner.resolve_ordinary_presentation().scene_fade == 1.0

    # Armed -> starts hidden, eases up, lands exactly on 1.0 and stays there.
    owner._activation_fade_started_at = 100.0
    assert owner.resolve_ordinary_presentation().scene_fade == 0.0
    clock["now"] = 100.0 + ACTIVATION_SCENE_FADE_DURATION_S / 2.0
    midway = owner.resolve_ordinary_presentation().scene_fade
    assert 0.0 < midway < 1.0
    clock["now"] = 100.0 + ACTIVATION_SCENE_FADE_DURATION_S + 5.0
    assert owner.resolve_ordinary_presentation().scene_fade == 1.0
    # content_fade stays the mode-transition layer, untouched by the scene fade.
    assert owner.resolve_ordinary_presentation().content_fade == 1.0
