"""The glow of what stands behind an Extruded Bubble is dimmed by what the glass covers, as the scene itself is.

The glass shows what is behind it bent, in its own light. Its glow pass only added, so the bloom of a glint straight
behind a bubble lay over it a second time, as a soft patch where the glass showed something else (Night Water's top
bubble, 22 Dec). The passes come in no order, so the rule holds in every order, and no bubble dims another's highlights.

Each test follows one pixel's glow through the program's own passes and their declared blends, from the scene's clear to
what the bloom reads.
"""
from __future__ import annotations

import itertools
import sys
import types
from pathlib import Path

import pytest

from rendering.native import extruded_bubble_program as ebp, extruded_bubble_shaders as shaders
from rendering.native.mode import BloomStep, BlendState

LUMA = (0.2126, 0.7152, 0.0722)
#: Every kind of scene: traced glass, clear glass, the kelp, the shelf, and the upscaled card.
VARIANTS = ((2, False, False), (2, False, True), (2, True, False), (2, True, True), (2, True, True, "shelf:map"),
            (1, False, False, "upscale"), (1, True, False, "shelf:map", "upscale"), (1, True, True, "upscale", "fsr"))
#: What glows behind (the backdrop's, a speck's), and three layers of glass over it: (their own glow, what they cover).
#: The last only adds light.
WATER, SPECK = (0.4, 0.9, 1.5), (0.5, 0.5, 0.5)
LAYERS = (((0.0, 0.0, 0.0), 0.8), ((3.0, 2.5, 2.0), 0.6), ((0.2, 0.1, 0.4), 0.0))
NAMED = {"additive": BlendState(("add", "one", "one"), ("add", "one", "one")),
         "replace": BlendState(("add", "one", "zero"), ("add", "one", "zero"))}


def _blended(blend, source, held):
    """``source`` drawn onto ``held`` (rgba) under a declared blend."""
    blend = NAMED.get(blend, blend)
    factor = {"zero": 0.0, "one": 1.0, "src_alpha": source[3], "one_minus_src_alpha": 1.0 - source[3]}

    def one(rule, s, h):
        s, h = s * factor[rule[1]], h * factor[rule[2]]
        return {"add": s + h, "subtract": s - h}[rule[0]]

    return (*(one(blend.color, s, h) for s, h in zip(source[:3], held[:3])), one(blend.alpha, source[3], held[3]))


def _glowing(rgb):
    return (*rgb, sum(a * b for a, b in zip(rgb, LUMA)))     # as every pass writes it: its alpha its brightness


def _shown(module, variant, layers, near=0.0):
    """The glow at one pixel as the bloom reads it: ``WATER`` and ``SPECK`` behind the glass's ``layers`` (each drawn by
    a glass pass of the program, in turn), the near layer covering ``near`` of it all."""
    built = module.program(variant)
    passes, targets = built["passes"], {t.name: t for t in built["targets"]}
    glass = [p for p in passes if getattr(p, "target", None) == module.GLASS and hasattr(p, "outputs")]
    given = {"backdrop": WATER, "specks": SPECK}
    layered = dict(zip((p.name for p in glass), layers))
    assert len(layered) == len(layers)
    held = {name: next((a.clear for a in t.colour if a.name == "emission"), None)
            for name, t in targets.items() if hasattr(t, "colour")}
    glow = None
    for p in passes:
        name, outputs = p.name, getattr(p, "outputs", ()) or ()
        if name in given:
            held[p.target] = _blended(outputs[1].blend, _glowing(given[name]), held[p.target])
        elif name == "scene_lift":
            held[p.target] = held[module.SCENE]              # the scene's own, brought to the card's size
        elif name in layered:
            own, cover = layered[name]
            card = targets[module.GLASS].of
            held[card] = _blended(outputs[2].blend, (*own, cover), held[card])
        elif name in ("glow_behind", "glow_shown"):
            source = held[p.samplers[0].texture.split(".")[0]]
            source = (*source[:3], 6e4) if name == "glow_behind" else source
            glow = _blended(p.blend, source, glow or (0.0,) * 4)
        elif name == "glow_near" and near:
            glow = _blended(p.blend, (0.0, 0.0, 0.0, near), glow)
        elif isinstance(p, BloomStep):
            return glow if p.source == f"{module.GLOW}.colour" else held[p.source.split(".")[0]]
    raise AssertionError("the program blooms")


def _wanted(layers=LAYERS):
    left = 1.0
    for _own, cover in layers:
        left *= 1.0 - cover
    return [(w + s) * left + sum(own[i] for own, _ in layers) for i, (w, s) in enumerate(zip(WATER, SPECK))]


def _control_module():
    """The program with its glass's glow only added again (before the fix)."""
    source = Path(ebp.__file__).read_text(encoding="utf-8")
    new = 'lets_through = BlendState(("add", "one", "one"), ("add", "zero", "one_minus_src_alpha"))'
    assert source.count(new) == 1
    copy = types.ModuleType(ebp.__name__ + "_glow_control")
    copy.__file__ = ebp.__file__
    sys.modules[copy.__name__] = copy
    try:
        exec(compile(source.replace(new, "lets_through = light"), ebp.__file__, "exec"), copy.__dict__)
    finally:
        sys.modules.pop(copy.__name__, None)
    return copy


@pytest.mark.parametrize("variant", VARIANTS)
def test_the_glow_behind_is_dimmed_by_the_cover_and_the_glasss_own_is_whole_in_every_order(variant):
    for layers in itertools.permutations(LAYERS):
        shown = _shown(ebp, variant, layers)
        assert shown[:3] == pytest.approx(_wanted())
        assert shown[3] >= _glowing(shown[:3])[3]            # the bloom holds a glow back to its alpha's brightness


@pytest.mark.parametrize("variant", VARIANTS)
def test_with_no_glass_or_only_light_before_it_the_glow_is_whole(variant):
    assert _shown(ebp, variant, ())[:3] == pytest.approx(_wanted(()))
    assert _shown(ebp, variant, LAYERS[2:])[:3] == pytest.approx(_wanted(LAYERS[2:]))


def test_control_a_glow_only_added_shows_what_is_behind_again():
    drawn = _shown(_control_module(), VARIANTS[0], LAYERS)
    assert all(d > w + 0.5 * (a + b) for d, w, a, b in zip(drawn, _wanted(), WATER, SPECK))


def test_the_near_layer_dims_all_of_it_and_is_drawn_when_its_own_step_is():
    assert _shown(ebp, VARIANTS[0], LAYERS, near=0.75)[:3] == pytest.approx([0.25 * v for v in _wanted()])
    passes = {p.name: p for p in ebp.program(VARIANTS[0])["passes"]}
    assert passes["glow_near"].when == passes["near_defocus"].when
    order = list(passes)
    assert order.index("near_clusters") < order.index("glow_near") < order.index("scene_bloom")


def test_what_stands_solid_in_the_scene_leaves_the_glows_alpha_whole():
    """The kelp and the shelf cover the glow behind them by drawing over it; the alpha is the glass's share alone."""
    for variant in ((2, True, False), (2, True, True, "shelf:map")):
        solid = [p for p in ebp.program(variant)["passes"] if getattr(p, "target", None) == ebp.SCENE
                 and getattr(p, "depth_write", False)]
        assert solid
        for p in solid:
            assert _blended(p.outputs[1].blend, (0.0,) * 4, (*WATER, 1.0)) == (0.0, 0.0, 0.0, 1.0), p.name


def test_every_transparent_pack_gives_the_glow_the_cover_it_gives_the_scene():
    files = shaders.shader_files()
    packs = {name: text for name, text in files.items() if "out vec4 Emission;" in text and
             ("out vec4 SceneReveal;" in text or "out vec4 SceneColour;" in text)}
    sorted_packs = {name for name in packs if name.endswith("_sorted.frag")}
    assert sorted_packs and {name.replace("_sorted", "") for name in sorted_packs} == set(packs) - sorted_packs
    for name, text in packs.items():
        cover = "SceneColour.a" if name in sorted_packs else "SceneReveal.r"
        # The last thing its one main does, after every way out of the shader's own.
        assert text.rstrip().endswith(f"ebTransparentMain();\n    Emission.a = {cover};\n}}"), name
