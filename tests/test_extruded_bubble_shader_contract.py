"""Dependency-free shader-interface guard for Extruded Bubble.

The GL renderer's programs must also compile/link on the operator's OpenGL 4.6 context. This guard catches
vertex output assignments without a corresponding declaration before any Qt/OpenGL imports or visual capture.
"""
from __future__ import annotations

import ast
import re
import unittest

from tests._eb_program_source import program_paths, program_source


def _literal_fragments(expression: ast.expr, named: dict[str, str]) -> str:
    """Extract a vertex shader's own GLSL literal text, with the program modules' own named texts (``X_BODY``) joined in;
    linked GLSL helper imports aren't relevant to output declarations."""
    if isinstance(expression, ast.Constant) and isinstance(expression.value, str):
        return expression.value
    if isinstance(expression, ast.Name):
        return named.get(expression.id, '')
    if isinstance(expression, ast.BinOp) and isinstance(expression.op, ast.Add):
        return _literal_fragments(expression.left, named) + _literal_fragments(expression.right, named)
    return ''


def _vertex_stages() -> dict[str, str]:
    """Each vertex stage's literal text, over the assembler and the GLSL modules its bodies live in."""
    named = {}
    for path in reversed(program_paths()):   # the modules the assembler imports from first, the assembler last
        for node in ast.parse(path.read_text(encoding='utf-8')).body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        named[target.id] = _literal_fragments(node.value, named)
    stages = {name: named[name] for name in ('FULL_VERTEX', 'BUBBLE_VERTEX', 'CLUSTER_VERTEX', 'PARTICLE_VERTEX')}
    # A body resolved out of order (a module read after the one that joins it in) would leave a stage empty, and every
    # check below would pass on nothing: each stage has to carry its own main and position.
    for name, text in stages.items():
        assert 'void main()' in text and 'gl_Position' in text, f'{name}: its body did not resolve'
    return stages


class ExtrudedBubbleShaderContractTests(unittest.TestCase):
    def test_each_vertex_varying_assignment_has_an_output_declaration(self):
        stages = _vertex_stages()
        self.assertEqual(set(stages), {'FULL_VERTEX', 'BUBBLE_VERTEX', 'CLUSTER_VERTEX', 'PARTICLE_VERTEX'})
        for stage, source in stages.items():
            writes = set(re.findall(r'\b(v[A-Z]\w*)\s*(?:\[[^]]+\])?\s*=(?!=)', source))
            declarations = set(re.findall(r'\b(?:flat\s+)?out\s+\w+\s+(v[A-Z]\w*)\b', source))
            self.assertFalse(writes - declarations, f'{stage}: undeclared vertex outputs {writes - declarations}')

    def test_bead_fade_output_is_not_written_by_cluster_or_particle_shaders(self):
        stages = _vertex_stages()
        self.assertIn('flat out float vOpacity;', stages['BUBBLE_VERTEX'])
        self.assertIn('vOpacity = aOpacity;', stages['BUBBLE_VERTEX'])
        self.assertNotIn('vOpacity', stages['CLUSTER_VERTEX'])
        self.assertNotIn('vOpacity', stages['PARTICLE_VERTEX'])


    def test_near_dof_uses_one_depth_and_footprint_policy_not_an_identity_cohort(self):
        stages = _vertex_stages()
        vertex = stages['BUBBLE_VERTEX']
        self.assertIn('ebLens(vec4(centre, aLensRadius), uProjection, uFrameSize,', vertex)
        self.assertIn('aExtra.y < 0.5 && coc > 1.5', vertex)
        self.assertNotIn('aExtra.y > 2.5 ||', vertex)
        source = program_source()
        self.assertIn('sceneNearCircle(depth - sphere.w, focus, aperture, circleScale)', source)
        self.assertIn('alpha * uNearGain, vLensCircle)', source)
        self.assertIn('sceneDefocusWrite(', source)



if __name__ == '__main__':
    unittest.main()
