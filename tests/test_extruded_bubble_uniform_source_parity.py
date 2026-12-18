"""Unaccepted EB integration regression: exact shaft vec4 crash, shared physical path.

Qt-free: python tests/test_extruded_bubble_uniform_source_parity.py
The test is *not* native Windows GL 4.6 or visual acceptance.
"""
from __future__ import annotations

from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if __name__ == '__main__':
    sys.path.insert(0, str(ROOT))

from tests._eb_program_source import program_source  # noqa: E402  (after the direct run's path)

RENDER = ROOT / 'rendering/native/extruded_bubble_values.py'     # the native route's values own the stream terms


def _layout():
    # The Python uniform uploader (``_Uniforms``) went with the Python renderer (commit 5a023f75b): the native core packs
    # the blocks it draws from. What stays Python-owned is the block's layout (``Scene3DBlockLayout``: std140 offsets and
    # the packing of named members), which the native route's values are shaped by, so the contract is held there.
    from rendering.gl_programs.extruded_bubble_program import FULLSCREEN_BLOCK

    return FULLSCREEN_BLOCK


class EBSourceAndUploadTests(unittest.TestCase):
    def test_exact_four_component_ray_block_uniform_never_crashes(self):
        layout = _layout()
        exact = (-10.840106010437012, 1.3623005151748657,
                 -17.55120849609375, 0.052287131547927856)
        stored = struct.unpack('<4f', struct.pack('<4f', *exact))
        offset = next(offset for (name, _), offset in zip(layout.fields, layout.offsets)
                      if name == 'uBlock0')
        original = layout.patch(bytes(layout.size), {'uBlock0': exact})
        self.assertEqual(struct.unpack_from('<4f', original, offset), stored)
        self.assertEqual(layout.patch(original, {'uBlock0': exact}), original)
        changed = layout.patch(original, {'uBlock0': (1., 2., 3., 4.)})
        self.assertEqual(struct.unpack_from('<4f', changed, offset), (1., 2., 3., 4.))

    def test_failed_pack_never_alters_the_frame_it_patches(self):
        layout = _layout()
        offset = next(offset for (name, _), offset in zip(layout.fields, layout.offsets) if name == 'uBlock1')
        frame = layout.patch(bytes(layout.size), {'uBlock1': (1., 2., 3., 4.)})
        for _ in range(2):
            with self.assertRaises(struct.error):
                layout.patch(frame, {'uBlock1': (1., 2., 3., 4., 5.)})
            self.assertEqual(struct.unpack_from('<4f', frame, offset), (1., 2., 3., 4.))
        self.assertEqual(layout.patch(frame, {'uBlock1': (1., 2., 3., 4.)}), frame)    # a later good pack is unharmed

    def test_all_free_populations_have_authored_source_and_exit(self):
        glsl = program_source()
        render = RENDER.read_text(encoding='utf-8')
        self.assertIn('uniform vec3 uStreamSource;', glsl)
        self.assertIn('uniform vec3 uStreamEnd;', glsl)
        self.assertTrue('pathEnabled ? mix(uStreamSource, uStreamEnd, progress)' in glsl,
                        'BEAM chains must retain their authored path inside the SCENE/BEAM choice')
        self.assertTrue('sceneEntry.xyz + along * s' in glsl,
                        'SCENE chains must retain their physical upstream-face path')
        self.assertIn('p = mix(uStreamSource, uStreamEnd, progress)', glsl)
        self.assertIn('1.0 - smoothstep(0.84, 1.0, progress)', glsl)
        self.assertIn('1.0 - smoothstep(0.82, 1.0, progress)', glsl)
        self.assertIn('"uStreamSource": scene["source"],', render)
        self.assertIn('"uStreamEnd": scene["end"]', render)
        self.assertIn('"uSpeckSource": scene["source"], "uSpeckEnd": scene["end"]', render)
        self.assertIn('vec3 centre = vec3(ebWake[owner * WAKE_STRIDE]', glsl,
                      'attached fizz must retain parent source and retirement owner')
        self.assertNotIn('speck_path = admit_path', render, 'shared stream paths should have one admitted owner')


if __name__ == '__main__':
    unittest.main()
