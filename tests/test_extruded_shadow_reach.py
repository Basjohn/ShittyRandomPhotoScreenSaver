"""Target allocation and actual Edit footprint both contain admitted shadows."""
from __future__ import annotations

import itertools


from rendering.gl_programs.extruded_spectrum_program import EXTRUDED_CEILING, EXTRUDED_MAX_TILT, EXTRUDED_MAX_TURN, extruded_reach, extruded_shadow_project
from rendering.quick.scene3d.shadows import directional_shadow_vector


def test_shadow_ceiling_sweep_contains_projected_corners_and_off_bounds_are_exact():
    field, centre, half_span, fit = (0.0, 0.0, 500.0, 200.0), 250.0, 1.2, (1.0, 0.0)
    escaped_old_bound = 0
    for tilt, turn, depth, reflection, offset in itertools.product(
        (0.0, 0.3, 0.7, 1.0), (-1.0, -0.75, -0.5, 0.0, 0.5, 0.75, 1.0),
        (0.01, 0.6), (0.0, 0.5),
        ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (-1, 1), (1, -1)),
    ):
        tilt, turn = tilt * EXTRUDED_MAX_TILT, turn * EXTRUDED_MAX_TURN
        vector = directional_shadow_vector(offset, 0.22)
        args = (field, centre, half_span, depth, tilt, turn, fit, reflection)
        old = extruded_reach(*args)
        assert extruded_reach(*args, shadow_vector=(0.0, 0.0)) == old
        expanded = extruded_reach(*args, shadow_vector=vector)
        for x, z, height in itertools.product((-half_span, half_span), (-depth, 0.0), (0.0, 0.3, EXTRUDED_CEILING)):
            sx, sy, _ = extruded_shadow_project((x, height, z), tilt, turn, vector)
            px, py = centre + sx * 200.0, 200.0 - sy * 200.0
            assert expanded[0] - 1e-9 <= px <= expanded[2] + 1e-9
            assert expanded[1] - 1e-9 <= py <= expanded[3] + 1e-9
            if not (old[0] <= px <= old[2] and old[1] <= py <= old[3]):
                escaped_old_bound += 1
    assert escaped_old_bound > 100             # restoring old bounds meaningfully fails containment


