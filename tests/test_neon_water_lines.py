"""Neon Lake's Water Lines: the water's face lines and its shoreline, with their glow, fade out and are skipped at 0.

At 0 nothing that belongs to a line can show: changing the lines' own colour alpha, Water Line Glow or Shore Glow
leaves every pixel as it was, while the water's body (shine, the Sun / Moon path) still draws. The mirrored surface
pass, which draws nothing but the water's lines, is not issued at 0. Values are test-owned, never preset values.
"""


from core.settings.visualizer_mode_settings import Slider, require_mode_settings

_KEY = "shockwave_grid_water_lines"


def test_water_lines_is_one_spec_slider_in_the_water_bucket_beside_water_detail():
    spec = require_mode_settings("shockwave_grid")
    control = spec.control(_KEY)
    assert isinstance(control, Slider) and (control.low, control.high) == (0.0, 1.0)
    water = [entry.key for entry in spec.controls if entry.bucket == "waves"]
    assert water.index(_KEY) == water.index("shockwave_grid_water_detail") + 1


