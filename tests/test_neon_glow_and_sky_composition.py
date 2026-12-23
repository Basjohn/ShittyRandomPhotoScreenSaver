"""Neon-only controls and scene compositing: no Qt, GL context or operator presets."""
from pathlib import Path

from core.settings.default_settings import DEFAULT_SETTINGS
from core.settings.visualizer_mode_settings import require_mode_settings, Slider, Toggle
from rendering.gl_programs.neon_starscape import starscape_beat_cells

ROOT=Path(__file__).resolve().parents[1]


def _framed_stars(events, tilt, turn):
    # Old orbit radians -> the shared framed camera's settings units (tilt quarter turns, turn half turns).
    from math import pi
    from rendering.gl_programs.neon_lake_basin_program import orbit_view
    return starscape_beat_cells(events, orbit_view(turn / pi, tilt / (pi / 2)))


def test_one_glow_bucket_has_canonical_closed_default_and_distinct_controls():
    spec=require_mode_settings('shockwave_grid')
    controls={control.key:control for control in spec.entries if hasattr(control,'key')}
    # Each glow lives beside what it lights: surface glow under Glow, beat stars under Sky, halo and rays
    # under Sun & Moon.
    keys={
        'shockwave_grid_glow': 'glow',
        'shockwave_grid_horizon': 'glow',
        'shockwave_grid_water_line_glow': 'glow',
        'shockwave_grid_celestial_glow_enabled': 'celestial',
        'shockwave_grid_celestial_glow_strength': 'celestial',
        'shockwave_grid_celestial_glow_reactivity': 'celestial',
        'shockwave_grid_sun_rays_enabled': 'celestial',
        'shockwave_grid_sun_rays_strength': 'celestial',
        'shockwave_grid_sun_rays_color': 'celestial',
        'shockwave_grid_starscape_beat': 'sky',
        'shockwave_grid_star_glow_strength': 'sky',
        'shockwave_grid_star_glow_reactivity': 'sky',
    }
    defaults=DEFAULT_SETTINGS['widgets']['spotify_visualizer']
    assert {b.key for b in spec.buckets if b.key=='glow'}=={'glow'}
    bucket_states=DEFAULT_SETTINGS['ui']['visualizer_bucket_states']
    assert isinstance(bucket_states['shockwave_grid:glow'], bool)
    for key, bucket in keys.items():
        assert key in controls and controls[key].bucket==bucket, key
        assert key in defaults
    assert isinstance(controls['shockwave_grid_celestial_glow_enabled'],Toggle)
    assert isinstance(defaults['shockwave_grid_celestial_glow_enabled'], bool)
    assert isinstance(controls['shockwave_grid_sun_orbit_speed'],Slider)
    assert 0.0 <= defaults['shockwave_grid_sun_orbit_speed'] <= controls['shockwave_grid_sun_orbit_speed'].high <= .025
    for key in ('shockwave_grid_celestial_glow_strength','shockwave_grid_celestial_glow_reactivity'):
        assert controls[key].when==(('shockwave_grid_sun_enabled', True),('shockwave_grid_celestial_glow_enabled',True))
    for key in ('shockwave_grid_star_glow_strength','shockwave_grid_star_glow_reactivity'):
        assert controls[key].when==(('shockwave_grid_sky_enabled',True),('shockwave_grid_starscape_beat',True))


def test_the_sky_is_drawn_only_where_no_land_stands():
    # The Python renderer is gone (5a023f75b): the native program declares the passes in a frame's order.
    renderer=(ROOT/'rendering/native/shockwave_grid_program.py').read_text()
    terrain=(ROOT/'rendering/gl_programs/neon_lake_basin_program.py').read_text()
    sky=renderer.index('scene("sky", "background"')
    prepass=renderer.index('scene("basin", "prepass"')
    colour=renderer.index('scene("basin", "surface"')
    body=renderer.index('scene("sky", "body"')
    assert prepass < sky < colour < body
    # The prepass writes the land's depth (and the lake's dark bed, no light); the sky stands at the far plane under the
    # depth test. That is the picture of the sky taken out under the land only while the land covers all it stands before.
    assert 'attachments=outputs(PassOutput(True, replace), PassOutput(False)), depth="less", write=True' in renderer
    assert 'scene("sky", "background", sky, depth="less_equal")' in renderer
    fade=terrain[terrain.index('float basinDistanceFade(vec2 uv) {'):]
    fade=fade[:fade.index('\n}\n')]
    assert [line.strip() for line in fade.splitlines() if 'return' in line]==['return 1.0;']
    assert 'gl_Position.z=gl_Position.w;' in terrain
    # A pack that writes depth is tested after its shading: no sky pass writes one, so the land hides them first.
    from rendering.native.shockwave_grid_shaders import shader_files
    skies=[text for name, text in shader_files().items() if name.startswith('neon_sky_') and name.endswith('.frag')]
    assert len(skies)==12 and not any('gl_FragDepth' in text for text in skies)
    assert 'vTerrainBase=base;' in terrain
    assert 'vTerrainBase<0.035' in terrain
    # Do not let the distant skyline fall back to the rejected flat strip.
    assert 'line_strip' not in renderer


def test_midstrength_beat_now_selects_actual_visible_panorama_star_cells():
    events=((0.08,0.25,-0.3,.55),)
    cells=_framed_stars(events,.35,.07)
    assert len(cells)==3
    assert all(0.0<c[2]<=1.0 for c in cells)
    assert abs(cells[0][0]-cells[1][0])>25
    assert not _framed_stars(((0.08,0.25,-0.3,.2),),.35,.07)
    # Stars swell in over the attack, then fade: a younger star is still rising, an older one is past its peak.
    peak=_framed_stars(((0.3,.25,-.3,.55),),.35,.07)
    assert all(a[2]<p[2] for a,p in zip(cells,peak))
    assert all(b[2]<p[2] for p,b in zip(peak,_framed_stars(((1.2,.25,-.3,.55),),.35,.07)))
    assert _framed_stars(((0.0,.25,-.3,.55),),.35,.07)[0][2]==0.0
