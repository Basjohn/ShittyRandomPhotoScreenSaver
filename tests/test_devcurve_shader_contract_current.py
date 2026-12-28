from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_quick_devcurve_renderer_requires_layer_outline_uniforms() -> None:
    source = (
        ROOT / "rendering" / "quick" / "visualizer" / "implementations" / "devcurve.py"
    ).read_text(encoding="utf-8")
    # The Python renderer's _initialize (its uniform locations) is gone (5a023f75b): the native core packs the block
    # by reflected name from these two value functions, so they must name every layer-outline and specular member.
    init_source = source[source.index("def devcurve_settings_values("):]

    assert 'f"u_devcurve_layer_{name}_outline_color"' in init_source
    assert 'f"u_devcurve_layer_{name}_outline_width"' in init_source
    assert '"u_devcurve_foreground_layer_id"' in init_source
    assert '"u_devcurve_foreground_shadow_alpha"' in init_source
    assert '"u_devcurve_foreground_specular_crest_bias"' in init_source
    assert 'f"u_devcurve_specular_slot{index}"' in init_source
    assert '"u_devcurve_outline_alpha"' not in init_source
