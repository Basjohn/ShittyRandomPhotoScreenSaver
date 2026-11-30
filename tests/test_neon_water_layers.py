"""Neon Lake's layered water through the production renderer: Water Shine is the water's own surface (land is
untouched); the rejected Splashes stay retired."""


from tests.test_neon_lake_renderer import _snapshot  # noqa: F401


def test_splashes_are_retired():
    """Droplets on heavy hits were rejected (2026-11-05): no control, default, preset key or program remains."""
    from core.settings.default_settings import DEFAULT_SETTINGS
    from core.settings.visualizer_mode_settings import require_mode_settings
    from core.settings.visualizer_retired_modes import strip_retired_visualizer_settings
    import rendering.gl_programs.neon_lake_basin_program as program

    assert "shockwave_grid_splashes" not in require_mode_settings("shockwave_grid").keys()
    assert "shockwave_grid_splashes" not in str(DEFAULT_SETTINGS)
    assert not any("SPLASH" in name for name in dir(program))
    assert "shockwave_grid_splashes" not in strip_retired_visualizer_settings({"shockwave_grid_splashes": 0.6})
