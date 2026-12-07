"""Extruded Bubble stable wake emitters and rendering-contract checks (not visual acceptance).

No Qt, OpenGL context, environment-variable changes, alternate clocks or live settings mutations.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SIM = ROOT / 'widgets/spotify_visualizer/extruded_bubble_simulation.py'


def simulation_module():
    name = '_extruded_wake_contract_sim'
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, SIM)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return sys.modules[name]


def _gpu_reach(lead, count):
    """The GPU's trailReach (spacings behind the bubble the trail reaches)."""
    from core.constants.extruded_bubble_world import WAKE_POINTS
    return min(max(lead + count - 1.0, 0.0), WAKE_POINTS - 1.0)


def source_records(snapshot):
    from core.constants.extruded_bubble_world import WAKE_STRIDE
    assert len(snapshot.wakes) % WAKE_STRIDE == 0
    return {int(snapshot.wakes[i + 4]): snapshot.wakes[i:i + WAKE_STRIDE]
            for i in range(0, len(snapshot.wakes), WAKE_STRIDE)}


class WakeOwnershipTests(unittest.TestCase):
    def setUp(self):
        self.mod = simulation_module()
        self.sim = self.mod.ExtrudedBubbleSimulation(711)
        self.controls = self.mod.ExtrudedBubbleControls(large_count=(3, 3), mid_count=(0, 0),
                                                       collision_scope='off')
        self.tick = lambda: self.sim.advance(self.mod.MusicInput(1 / 60, False), self.controls)

    def test_source_identity_survives_pop_and_retirement_is_monotone(self):
        first = source_records(self.tick())
        self.assertEqual(len(first), 3)
        victim = self.sim._bubbles[0]
        ident = victim.ident
        self.assertEqual(first[ident][5], -1.0)
        victim.popping = 0.0
        popped = source_records(self.tick())
        self.assertIn(ident, popped)
        self.assertEqual(popped[ident][5], 0.0)
        self.assertEqual(popped[ident][:5], first[ident][:5])
        self.assertTrue(popped[ident][6] > 0.0)
        ages = []
        for _ in range(62):
            entries = source_records(self.tick())
            self.assertIn(ident, entries)
            ages.append(entries[ident][5])
        self.assertEqual(ages, sorted(ages))
        self.assertGreater(ages[-1], 0.9)
        # Retiring trail is fully gone shortly after the directional fade completes.
        for _ in range(7):
            last = source_records(self.tick())
        self.assertNotIn(ident, last)

    def test_compaction_never_rebinds_retiring_wake_to_new_bubble(self):
        self.tick()
        ident = self.sim._bubbles[0].ident
        self.sim._bubbles[0].popping = self.mod._POP_SECONDS - 1/30
        self.tick()
        self.tick()
        # Other bubbles can continue to occupy compacted shell slots, but the wake keeps its own identity.
        self.assertIn(ident, source_records(self.tick()))
        self.assertNotIn(ident, [b.ident for b in self.sim._bubbles])

    def test_reset_discards_all_retiring_emitters(self):
        self.tick()
        self.sim._bubbles[0].popping = 0.0
        self.tick()
        self.assertTrue(self.sim._wake_retiring)
        self.sim.reset()
        self.assertEqual(self.sim._wake_retiring, {})
        self.assertEqual(self.sim._wake_live, {})

    def test_nominal_radius_is_preserved_separately_from_parent_reaction_and_retirement(self):
        from dataclasses import replace
        controls = replace(self.controls, breathing=(1.,.6))      # the deepest rest
        first = source_records(self.sim.advance(self.mod.MusicInput(1/60,False),controls))
        bases = {b.ident:b.radius for b in self.sim._bubbles}
        for ident,row in first.items():
            self.assertAlmostEqual(row[7],bases[ident])
            self.assertAlmostEqual(row[3]/row[7],self.mod._LARGE_REACTION[1])
        for _ in range(90):
            snap=self.sim.advance(self.mod.MusicInput(1/60,True,1.,(),(.8,.7,.6)),controls)
        live=source_records(snap)
        ident=next(iter(live)); self.sim._find(ident).popping=0.
        retired=source_records(self.sim.advance(self.mod.MusicInput(1/60,False),controls))[ident]
        self.assertEqual(retired[7],live[ident][7])
        self.assertEqual(retired[3],live[ident][3])

    def test_a_trail_is_the_water_its_bubble_passed_through(self):
        import numpy as np
        from core.constants.extruded_bubble_world import WAKE_POINTS
        from widgets.spotify_visualizer.extruded_bubble_wake import WakeField
        field = WakeField(4)
        here = np.array([0.0, 0.0, 0.0])
        field.add(5, 0.5, tuple(here))
        for _ in range(240):                      # rising to the right ..
            here = here + (0.012, 0.0, 0.0)
            field.follow(5, tuple(here), 0.5, 1 / 60, 1.0)
            field.flow(1 / 60, 0.0)
        turn = here.copy()
        for _ in range(60):                       # .. then turned upward by the music
            here = here + (0.0, 0.012, 0.0)
            field.follow(5, tuple(here), 0.5, 1 / 60, 1.0)
            field.flow(1 / 60, 0.0)
        spacing, count, water, lead, radius, *flat = field.record(5, tuple(here))
        points = np.asarray(flat).reshape(WAKE_POINTS, 3)
        self.assertGreater(spacing, 0.0)
        self.assertGreater(count, 3.0)
        self.assertTrue(0.0 <= lead <= 1.0)
        # Near the bubble the trail runs back down its new course; farther back it lies along the old one.
        self.assertLess(abs(points[0][0] - turn[0]), 0.1)
        self.assertLess(points[0][1], here[1])
        last = points[int(count) - 1]
        self.assertLess(last[0], turn[0] - 0.3)
        self.assertLess(abs(last[1] - turn[1]), 0.15)

    def test_a_place_in_the_water_stays_put_as_the_bubble_lays_points(self):
        """Beads and the sheet are placed by water index: the water at a fixed index must not move when the bubble
        lays a new point (placing by a share of the chain's segments slid it with the bubble and jumped it back)."""
        import math
        import numpy as np
        from core.constants.extruded_bubble_world import WAKE_POINTS
        from widgets.spotify_visualizer.extruded_bubble_wake import FLOW, WakeField

        def place(record, head, index):        # the GPU's trailWater, with straight segments
            spacing, count, water, lead, _radius, *flat = record
            chain = [np.asarray(head)] + [np.asarray(flat[3 * k:3 * k + 3]) for k in range(int(count))]
            c = water - index
            f = c / max(lead, 1e-4) if c <= lead else 1.0 + (c - lead)
            f = min(max(f, 0.0), float(int(count)))
            i = min(int(f), int(count) - 1)
            return chain[i] + (chain[i + 1] - chain[i]) * (f - i)

        field = WakeField(2)
        here = np.array([0.0, 0.0, 0.0])
        field.add(3, 0.4, tuple(here))
        records = []
        for k in range(400):
            here = here + (0.004 * math.sin(k * 0.05), 0.011, 0.0)
            field.follow(3, tuple(here), 0.4, 1 / 60, 1.0)
            field.flow(1 / 60, 0.0)
            records.append((field.record(3, tuple(here)), tuple(here)))
        index = records[200][0][2] - 2.5       # water the bubble passed 2.5 spacings before tick 200
        laid = 0
        for (a, head_a), (b, head_b) in zip(records[200:300], records[201:301]):
            laid += int(b[1] != a[1] or b[2] < a[2] + 1e-9 or b[3] < a[3])
            moved = float(np.linalg.norm(place(b, head_b, index) - place(a, head_a, index)))
            # Only the water moves it: its drag and swirl over one tick, never a jump.
            self.assertLess(moved, 0.012 * 0.45 + FLOW / 60 * 3 + 1e-4)
        self.assertGreater(laid, 0)            # the window spans new points being laid

    def test_a_trail_drifts_with_the_water_after_its_bubble_is_gone(self):
        import numpy as np
        from widgets.spotify_visualizer.extruded_bubble_wake import FLOW, WakeField
        field = WakeField(2)
        field.add(9, 0.5, (0.0, 0.0, 0.0))
        for k in range(1, 121):
            field.follow(9, (0.0, 0.012 * k, 0.0), 0.5, 1 / 60, 1.0)
            field.flow(1 / 60, 0.0)
        for _ in range(90):                       # the drag of the bubble's passing dies away
            field.flow(1 / 60, 0.0)
        before = np.asarray(field.record(9, (0.0, 1.44, 0.0))[5:])
        for _ in range(6):
            field.flow(1 / 60, 0.0)
        after = np.asarray(field.record(9, (0.0, 1.44, 0.0))[5:])
        # Only the water's slow swirl (what is left of the drag, a little smoothing) moves it: no tail of its own.
        self.assertLess(float(np.abs(after - before).max()), 3.0 * FLOW * 0.1 + 2e-3)

    def test_a_long_lived_wake_stays_even_along_its_length(self):
        """The water smooths only between a wake's own points: its tail never drifts off toward unused slots."""
        import math
        from dataclasses import replace
        from core.constants.extruded_bubble_world import WAKE_COUNT, WAKE_PATH, WAKE_STRIDE
        controls = replace(self.controls, wake_trails=1.0)
        for _ in range(900):
            snap = self.sim.advance(self.mod.MusicInput(1 / 60, True, 1., (), (.8, .7, .6)), controls)
        checked = 0
        for i in range(0, len(snap.wakes), WAKE_STRIDE):
            row = snap.wakes[i:i + WAKE_STRIDE]
            n = int(row[WAKE_COUNT])
            if row[8] < 0.5 or n < 4:
                continue
            chain = [row[WAKE_PATH + 3 * k:WAKE_PATH + 3 * k + 3] for k in range(n)]
            segments = [math.dist(a, b) for a, b in zip(chain, chain[1:])]
            self.assertLess(max(segments), 2.0 * sum(segments) / len(segments))
            checked += 1
        self.assertGreater(checked, 0)

    def test_a_slow_trail_ends_where_its_water_ages_out_never_a_spacing_at_once(self):
        """A slow (idle) bubble's oldest water ages past HISTORY_SECONDS between its new points: the trail's end
        recedes with that age, continuously (trimming whole points cut it short by a spacing at once, 1D.8)."""
        import math
        from widgets.spotify_visualizer.extruded_bubble_wake import FLOW, WakeField
        field = WakeField(2)
        here = [0.0, 0.0, 0.0]
        field.add(4, 0.4, tuple(here))
        speed = 0.06                               # world units a second: a point laid every few seconds
        reaches, counts = [], []
        for _ in range(int(40 * 60)):
            here[1] += speed / 60
            field.flow(1 / 60, 0.0)
            field.follow(4, tuple(here), 0.4, 1 / 60, 1.0)
            spacing, count, _water, lead, *_rest = field.record(4, tuple(here))
            reaches.append(_gpu_reach(lead, count) * spacing)
            counts.append(count)
        self.assertTrue(any(b < a for a, b in zip(counts, counts[1:])))   # the run spans water ageing out
        steps = [abs(b - a) for a, b in zip(reaches, reaches[1:])]
        # Only the bubble's own advance, the end's retreat (about as fast) and the water's swirl moving its newest
        # point, over one tick: never a whole spacing.
        self.assertLess(max(steps), (2.0 * speed + 2.0 * FLOW) / 60 + 1e-6, max(steps))
        self.assertTrue(all(math.isfinite(r) for r in reaches))

    def test_an_idle_wake_never_jumps_in_length(self):
        """The idle detector (1D.8): at rest, every visible wake's drawn length changes by a sliver per tick."""
        from dataclasses import replace
        from core.constants.extruded_bubble_world import WAKE_COUNT, WAKE_LEAD, WAKE_SPACING
        controls = replace(self.controls, large_count=(8, 8), wake_trails=1.0)
        previous, worst, pairs = {}, 0.0, 0
        for _ in range(20 * 60):
            snap = self.sim.advance(self.mod.MusicInput(1 / 60, False), controls)
            current = source_records(snap)
            for ident, row in current.items():
                old = previous.get(ident)
                if old is None or row[8] < 0.5 or old[8] < 0.5 or row[5] >= 0.0 or old[5] >= 0.0:
                    continue
                pairs += 1
                length = _gpu_reach(row[WAKE_LEAD], row[WAKE_COUNT]) * row[WAKE_SPACING]
                before = _gpu_reach(old[WAKE_LEAD], old[WAKE_COUNT]) * old[WAKE_SPACING]
                worst = max(worst, abs(length - before) / row[7])
            previous = current
        self.assertGreater(pairs, 1000)
        self.assertLess(worst, 0.2)                # in its bubble's radii; a whole spacing is 0.7-1.5

    def test_the_gpu_path_holds_a_fractional_end(self):
        shader = (ROOT / 'rendering/gl_programs/extruded_bubble_program.py').read_text()
        self.assertIn('int last = max(int(ceil(wakeField(owner, WAKE_COUNT) - 1e-4)), 1);', shader)
        self.assertIn('wakeField(owner, WAKE_LEAD) + wakeField(owner, WAKE_COUNT) - 1.0', shader)

    def test_wake_trails_choose_trailing_bubbles_and_zero_keeps_no_history(self):
        from dataclasses import replace
        from core.constants.extruded_bubble_world import WAKE_PATH
        rows = source_records(self.tick())
        self.assertTrue(all(row[8] == 0.0 for row in rows.values()))
        self.assertEqual(len(self.sim._wake_field), 0)
        controls = replace(self.controls, wake_trails=1.0)
        for _ in range(180):                      # music moves the bubbles: their trails grow behind them
            snap = self.sim.advance(self.mod.MusicInput(1 / 60, True, 1., (), (.8, .7, .6)), controls)
        rows = {ident: row for ident, row in source_records(snap).items() if row[5] < 0.0}
        self.assertTrue(rows and all(row[8] == 1.0 and row[9] > 0.0 and row[10] >= 1.0 for row in rows.values()))
        for ident, row in rows.items():
            bubble = self.sim._find(ident)
            # The trail's head is the bubble itself (drawn from its centre plane); its newest water lies just behind.
            self.assertEqual(tuple(row[:3]), (bubble.x, bubble.y, bubble.z))
            first = row[WAKE_PATH:WAKE_PATH + 3]
            self.assertLess(sum((a - b) ** 2 for a, b in zip(first, row[:3])) ** 0.5, 15.0 / 11.0 * bubble.radius + 1e-6)

    def test_no_wake_when_no_parent_population(self):
        self.controls = self.mod.ExtrudedBubbleControls(large_count=(0, 0), mid_count=(0, 0),
                                                        collision_scope='off')
        self.assertFalse(self.tick().wakes)

    def test_wake_gpu_contract_uses_separate_stable_buffer_and_directional_wipe(self):
        shader = (ROOT / 'rendering/gl_programs/extruded_bubble_program.py').read_text()
        # The Python renderer's buffer owner went with it: the native route declares the wakes as a storage stream of
        # its own (its lifetime is the native core's stream lifetime), fed from the record's wake rows.
        program = (ROOT / 'rendering/native/extruded_bubble_program.py').read_text()
        values = (ROOT / 'rendering/native/extruded_bubble_values.py').read_text()
        self.assertIn('EbWakes { float ebWake[]; }', shader)
        self.assertNotIn('EbShells { float ebShell[]; }', shader)
        self.assertIn('retirement - 0.08, retirement + 0.12, tail', shader)
        self.assertIn('ModeStream("wakes", "wakes", "storage"', program)       # its own buffer, apart from the shells
        from rendering.native.extruded_bubble_program import INSTANCE_STREAMS, STORAGE_STREAMS
        self.assertNotIn('wakes', INSTANCE_STREAMS)
        self.assertIn('wakes', STORAGE_STREAMS)
        self.assertIn('wake_instances(state.wakes)', values)

    def test_micro_glass_stays_lit_by_scene_without_radius_dependent_random_switch(self):
        shader = (ROOT / 'rendering/gl_programs/extruded_bubble_program.py').read_text()
        self.assertIn('textureLod(uProbe, uViewToWorld * reflect(ray, normalV)', shader)
        self.assertIn('textureLod(uBackground, fragUv(uTargetSize), 0.0)', shader)   # this pixel's background (N1.4)
        self.assertIn('if (vExtra.y > 2.5 && vExtra.y < 3.5)', shader)
        self.assertIn('fract(vExtra.x * 17.31)', shader)
        self.assertIn('aExtra = vec2(beadRandom(seed, 23u), 3.0)', shader)


if __name__ == '__main__':
    unittest.main()
