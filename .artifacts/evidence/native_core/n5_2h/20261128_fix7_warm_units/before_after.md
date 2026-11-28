# N5.2h Fix 7: warm units per transition, before and after

Fresh interpreter per transition, bytecode cached (compileall first, PYTHONDONTWRITEBYTECODE unset), offscreen,
the project's .venv python. `before.json`: the merged base before Fix 7; `after_run1/2.json`: the finished
work, two runs, the worse taken. Reproduce: `python unit_probe.py <out.json>`, then `python table.py before.json
after_run1.json after_run2.json`. Run start for Jigsaw and Glass Shatter is the probe's fallback geometry build
(the product prepares it on COMPUTE, guarded by tests/test_transition_run_geometry.py).

Shader text identity (snapshot.py, every program name and scene pass, before vs after): byte-identical.

| Transition | Before max unit (ms), unit | Before total | After max unit (ms, worse of 2 runs), unit | After total | Units before/after | OpenGL loaded before/after | Run start after (ms) |
|---|---|---|---|---|---|---|---|
| beam | 121.5 quick.scene3d.stream | 166 | 2.4 quick.transitions.run_geometry | 18 | 16/22 | True/False | 1.1 |
| blinds | 114.8 quick.scene3d.stream | 170 | 2.6 quick.scene3d.population | 22 | 16/25 | True/False | 2.2 |
| block_spins | 114.2 quick.scene3d.stream | 181 | 3.6 piece | 28 | 16/27 | True/False | 2.8 |
| burn | 112.9 quick.scene3d.stream | 159 | 2.6 gl_programs.burn_program | 18 | 16/22 | True/False | 0.6 |
| capillary_bloom | 111.2 quick.scene3d.stream | 170 | 2.3 quick.transitions.run_geometry | 24 | 16/29 | True/False | 2.0 |
| chromatic_shear | 119.7 quick.scene3d.stream | 163 | 2.3 quick.transitions.run_geometry | 17 | 16/22 | True/False | 0.6 |
| crossfade | 113.2 quick.scene3d.stream | 156 | 2.3 quick.transitions.run_geometry | 17 | 16/22 | True/False | 0.6 |
| crumble | 116.4 quick.scene3d.stream | 208 | 3.8 quick.scene3d.population | 36 | 16/31 | True/False | 9.0 |
| cube_turn | 115.6 quick.scene3d.stream | 171 | 3.5 gl_programs.cube_turn_program | 20 | 16/22 | True/False | 1.3 |
| depth_cascade | 118.4 quick.scene3d.stream | 175 | 4.6 gl_programs.depth_cards | 22 | 16/22 | True/False | 1.6 |
| disintegrate | 101.8 quick.scene3d.stream | 149 | 2.3 quick.transitions.run_geometry | 21 | 21/27 | True/False | 1.5 |
| edge_bloom | 108.4 quick.scene3d.stream | 161 | 6.1 gl_programs.analog_signal | 24 | 16/22 | True/False | 1.8 |
| exploding_tiles | 105.9 quick.scene3d.stream | 190 | 5.4 gl_programs.exploding_tiles_program | 36 | 16/31 | True/False | 2.5 |
| glass_shatter | 100.8 quick.scene3d.stream | 175 | 4.3 piece | 29 | 16/26 | True/False | 31.8 |
| jigsaw | 102.3 quick.scene3d.stream | 173 | 5.2 gl_programs.jigsaw_program | 27 | 16/24 | True/False | 87.9 |
| liquid_lens | 109.7 quick.scene3d.stream | 154 | 4.3 gl_programs.liquid_lens_program | 24 | 16/22 | True/False | 0.8 |
| melt_drip | 101.5 quick.scene3d.stream | 142 | 3.0 gl_programs.melt_drip_program | 21 | 16/22 | True/False | 0.8 |
| membrane | 107.5 quick.scene3d.stream | 159 | 4.7 gl_programs.membrane_program | 22 | 16/22 | True/False | 11.1 |
| page_curl | 106.9 quick.scene3d.stream | 162 | 5.0 gl_programs.page_curl_program | 22 | 16/22 | True/False | 10.5 |
| particle | 103.6 quick.scene3d.stream | 145 | 2.7 gl_programs.particle_program | 18 | 16/22 | True/False | 0.6 |
| pixel_accretion | 99.9 quick.scene3d.stream | 150 | 3.3 quick.scene3d.population | 26 | 16/26 | True/False | 1.9 |
| ripple | 119.4 quick.scene3d.stream | 165 | 2.4 quick.transitions.run_geometry | 18 | 16/22 | True/False | 0.6 |
| slide | 104.2 quick.scene3d.stream | 144 | 2.4 quick.transitions.run_geometry | 16 | 16/22 | True/False | 0.5 |
| surface_tension | 110.0 quick.scene3d.stream | 156 | 3.0 gl_programs.meniscus_field | 19 | 16/22 | True/False | 0.7 |
| vhs | 102.1 quick.scene3d.stream | 145 | 2.4 gl_programs.analog_signal | 18 | 16/22 | True/False | 0.6 |
| volumetric_dissolve | 100.8 quick.scene3d.stream | 154 | 2.6 quick.scene3d.population | 24 | 22/28 | True/False | 1.5 |
| warp_dissolve | 102.2 quick.scene3d.stream | 143 | 2.3 quick.transitions.run_geometry | 17 | 16/22 | True/False | 0.6 |
| wipe | 101.6 quick.scene3d.stream | 142 | 2.3 quick.transitions.run_geometry | 17 | 16/22 | True/False | 0.6 |

over 8 ms after: []
