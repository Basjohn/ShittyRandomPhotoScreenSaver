"""The GPU drift solver integrates the logical step log like the CPU reference (MaterialPaths/ProceduralOffsets).

Test-owned controls only; the comparison reads the solver's output back, which production never does.
"""



def test_no_compute_program_declares_a_64_bit_float():
    import re
    from rendering.quick.visualizer.implementations.extruded_bubble_drift_solver import PROGRAMS
    for _name, source in PROGRAMS:
        assert not re.search(r"\b(double|dvec[234]|dmat[234]|uint64_t|int64_t)\b|\d(LF|lf)\b", source), _name


