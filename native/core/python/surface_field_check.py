"""The struck water (N6.1, Docs/Tasks/Design/N6_1_Surface.md): the core's compute steps (``rendering/gl_programs/
surface_field.py``) against the same arithmetic on the CPU (``core/surface_field.py``). A field with an island is struck by a
seeded rain and read back; a ``water`` of its own stands in for a mode's.

Rounds:
  matches     after 40 steps in heavy rain, taken one, two, three and four a frame, every cell's height and velocity is
              the CPU's within float32's reach, and land holds nothing.
  partition   the same steps split differently between frames leave the same field, bit for bit; the control (one strike
              fewer a second) does not.
  gap         a long gap runs four steps and no more, and no splash of a lap ago stands in the steps left out; a frame
              with no step due dispatches nothing.
  seam        where the count of steps begins again (194 days) every cell is the CPU's, however the frames split it.
  hits        a strike asked for lands once though eight records ask for it, where and as deep as the CPU puts it, and
              stands in the list of those drawn; a clock set back starts clean.
  bounded     two seconds of the heaviest rain: nothing grows without end, nothing is not a number.

Usage (repository venv, from the checkout holding the built module):
  python native/core/python/surface_field_check.py --module-dir release/native_module --require-validation
      --layer-path D:\\SRPSS_Keep\\vulkan_validation_layers [--rounds matches]
Evidence: .artifacts/evidence/native_core/surface_field/<date>_<label>/summary.json. The verdict is the last line.
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import round_harness  # noqa: E402
from round_harness import APIS, Bench, verdict  # noqa: E402

import compute_pass_check  # noqa: E402
import compute_passes  # noqa: E402
import mesh_buffer_check  # noqa: E402

from core import surface_field as field  # noqa: E402

FIELD = field.SurfaceField((96, 64), .02, middle=(.3, -1.), speed=.6, skin=.7, damping=.9, smoothing=.01, edge=8., seed=11)
RATE, STRENGTH = 240., .01
#: An island with a sloping shore, left of the middle: land within 0.12 of it, all water past 0.2.
WATER = "float fieldWater(vec2 at) { return clamp((distance(at, vec2(0.1, -1.05)) - 0.12) / 0.08, 0.0, 1.0); }\n"
MODE_CODE = 226

DRAW = """#version 440
layout(location = 0) in vec2 v_uv;
layout(location = 0) out vec4 colour;
layout(binding = 1) uniform sampler2D uShape;
void main() { colour = vec4(0.5 + 30.0 * texture(uShape, v_uv).xyz, 1.0); }
"""


def water():
    import numpy as np

    x, z = field.places(FIELD)
    return np.clip((np.hypot(x-.1, z+1.05)-.12)/.08, 0., 1.)


def bake(folder: Path, _rounds: tuple[str, ...]) -> dict:
    import probe_rings
    from rendering.gl_programs import surface_field as text

    texts = {"strike.comp": text.strike_text(WATER), "second.comp": text.step_text(WATER), "shape.comp": text.shape_text(),
             "draw.frag": DRAW, **{f"first{slot}.comp": text.step_text(WATER, slot) for slot in range(field.SLOTS)}}
    return {name: probe_rings.bake(body, f"field_{name}", folder) for name, body in texts.items()}


class Field:
    """The field as a mode's program holds it, stepped by a record of counters."""

    def __init__(self, bench: Bench, rate: float = RATE) -> None:
        from rendering.gl_programs.surface_field import field_entries, field_storage, field_values
        from rendering.native.mode import ModePass, PassSampler

        packs = bench.packs
        buffers, images = field_storage(FIELD)
        entries = field_entries(packs["strike.comp"], [packs[f"first{slot}.comp"] for slot in range(field.SLOTS)],
                                packs["second.comp"], packs["shape.comp"])
        compute_passes.MODE_CODES["surface_field"] = MODE_CODE
        names = ("field_steps", *(f"field_slot_{slot}" for slot in range(field.SLOTS)))
        values = field_values(FIELD, rate, STRENGTH)
        del values["u_field_hits"]                      # the record's here, as a mode with music has it
        self.bench, self.steps = bench, 0
        self.host = mesh_buffer_check._host(bench.core)
        self.scene = compute_pass_check.Scene(bench.core, bench.engine, self.host, compute_passes.SceneSpec(
            "surface_field", (*entries, ModePass("draw", packs["draw.frag"], "replace", target="scene",
                                                 samplers=(PassSampler("uShape", "field_shape", "linear"),))),
            (compute_passes._target(),), (), values,
            compute_passes.schema("surface_field", (*((name, "u32", 1) for name in names), ("u_field_hits", "f64", 4*field.HITS))),
            self.record(field.SLOTS), buffers=buffers, images=images))

    @staticmethod
    def record(steps: int, hits=()) -> dict:
        asked = [v for x, z, strong in hits for v in (x, z, strong, 0.)]
        return {"u_field_hits": (*asked, *[0.]*(4*field.HITS-len(asked))), "field_steps": steps, **{f"field_slot_{k}": n for k, n in enumerate(field.slot_counts(steps))}}

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        compute_pass_check._close(self.scene, self.host, self.bench.app)
        self.host.close()                     # a host left open keeps the child from ending

    def run(self, *steps: int, hits=()) -> None:
        for due in steps:
            self.scene.draw(1, **self.record(due, hits))

    def standing(self) -> list[int]:
        import numpy as np

        data = self.scene.storage(self.bench.app)["field_strikes"][-1]
        return [int(v) for v in np.frombuffer(data, np.int32, field.STANDING, 16) if v >= 0]

    def cells(self):
        import numpy as np

        kind, form, size, data = self.scene.storage(self.bench.app)["field_a"]
        return np.frombuffer(data, np.float32).reshape(FIELD.cells[1], FIELD.cells[0], 4).copy()

    def dispatches(self) -> int:
        return int(self.bench.live("compute_dispatches"))


def on_the_cpu(*frames: int, rate: float = RATE, hits=(), hit_at: int = -1):
    """What the reference holds after the program ran ``frames`` (the step count at each)."""
    reference, before = field.Reference(FIELD, water()), None
    for due in frames:
        for _slot, step in field.steps_made(before, due):
            reference.step(step, rate, STRENGTH, hits if step == hit_at else ())
        before = due
    return reference.state


UNEVEN = (4, 5, 7, 10, 14, 15, 15, 17, 21, 24, 26, 30, 33, 34, 38, 40)


def round_matches(bench: Bench) -> dict:
    import numpy as np

    checks, facts = {}, {}
    with Field(bench) as run:
        run.run(*UNEVEN)
        got = run.cells()
    want = on_the_cpu(*UNEVEN)
    off = np.abs(got[..., :2]-want).max(axis=(0, 1))
    size = np.abs(want).max(axis=(0, 1))
    facts |= {"largest": size.tolist(), "furthest_off": off.tolist(),
              "at": [int(v) for v in np.unravel_index(np.abs(got[..., 0]-want[..., 0]).argmax(), want.shape[:2])]}
    checks["there_are_waves"] = bool(size[0] > STRENGTH/50.)
    checks["every_height_is_the_cpus"] = bool(off[0] < 2e-4*size[0])
    checks["every_velocity_is_the_cpus"] = bool(off[1] < 2e-4*size[1])
    checks["land_holds_nothing"] = bool((got[..., :2][water() <= 0.] == 0.).all())
    return verdict(checks, facts)


def round_partition(bench: Bench) -> dict:
    import numpy as np

    left = {}
    for name, frames, rate in (("fours", range(4, 41, 4), RATE), ("ones", range(4, 41), RATE), ("uneven", UNEVEN, RATE),
                               ("less_rain", UNEVEN, .5*RATE)):
        with Field(bench, rate) as run:
            run.run(*frames)
            left[name] = run.cells()
    return verdict({"ones_as_fours": bool(np.array_equal(left["ones"], left["fours"])),
                    "uneven_as_fours": bool(np.array_equal(left["uneven"], left["fours"])),
                    "control_differs": not np.array_equal(left["uneven"], left["less_rain"])}, {})


def round_gap(bench: Bench) -> dict:
    import numpy as np

    with Field(bench) as run:
        run.run(4, 6)
        before = run.dispatches()
        run.run(6)
        still = run.dispatches()-before
        run.run(60)
        got = run.cells()
        run.run(*range(64, 304, 4), 360)
        stood = [at//field.STRIKES for at in run.standing()]
    want = on_the_cpu(4, 6, 60)
    ages = [(360-place) % field.KEPT_STEPS for place in stood]
    # The drawn picture is made again by every record; the field itself is not.
    return verdict({"a_frame_with_none_due_steps_nothing": still <= 1,
                    "a_gap_makes_its_last_four": bool(np.abs(got[..., 0]-want[..., 0]).max() < 2e-4*np.abs(want[..., 0]).max()),
                    "nothing_stands_in_a_gap": bool(ages) and not [age for age in ages if 4 <= age < 60],
                    "control_what_fell_before_it_stands": any(age >= 60 for age in ages)},
                   {"still": still, "ages": ages})


def round_seam(bench: Bench) -> dict:
    import numpy as np

    late = field.ROUND_STEPS-20
    round_ = lambda steps: field.SLOTS+(steps-field.SLOTS) % field.ROUND_STEPS
    left = {}
    for name, frames in (("fours", range(0, 57, 4)), ("ones", (0, *range(1, 57))), ("uneven", (0, 1, 4, 8, 11, 13, 17, 21, 22, 26, 28, 32, 35, 39, 42, 46, 50, 53, 56))):
        with Field(bench) as run:
            run.run(*(round_(late+n) for n in frames))
            left[name] = run.cells()
    want = on_the_cpu(*(round_(late+n) for n in range(0, 57, 4)))
    off, size = (float(np.abs(v).max()) for v in (left["fours"][..., 0]-want[..., 0], want[..., 0]))
    return verdict({"every_height_is_the_cpus": off < 2e-4*size, "there_are_waves": size > STRENGTH/50.,
                    "ones_as_fours": bool(np.array_equal(left["ones"], left["fours"])),
                    "uneven_as_fours": bool(np.array_equal(left["uneven"], left["fours"]))}, {"off": off, "largest": size})


HIT = ((.62, -.8, 1.4), (-.15, -1.3, .6))


def round_hits(bench: Bench) -> dict:
    import numpy as np

    with Field(bench, 0.) as run:
        run.run(4, 6)
        run.run(8, 10, 12, 14, 16, 18, 20, 22, hits=np.float32(HIT).tolist())
        run.run(24, 40)
        got, stood = run.cells(), run.standing()
        run.run(9)
        back = run.standing()
    frames = (4, 6, *range(8, 25, 2), 40)
    want = on_the_cpu(*frames, rate=0., hits=np.float32(HIT).tolist(), hit_at=8)
    twice = on_the_cpu(*frames, rate=0., hits=np.float32(HIT).tolist(), hit_at=10)
    off, size = (float(np.abs(v).max()) for v in (got[..., 0]-want[..., 0], want[..., 0]))
    return verdict({"lands_once_where_it_is_asked": off < 2e-4*size,
                    "control_a_step_later_is_another_field": bool(np.abs(twice[..., 0]-want[..., 0]).max() > .01*size),
                    "both_stand": sorted(stood) == [9*field.STRIKES-2, 9*field.STRIKES-1],
                    "a_clock_set_back_starts_clean": back == []},
                   {"off": off, "largest": size, "stood": stood, "back": back})


def round_bounded(bench: Bench) -> dict:
    import numpy as np

    peaks = []
    with Field(bench) as run:
        for second in range(4):
            run.run(*range(4+60*second, 64+60*second, 4))
            cells = run.cells()
            peaks.append(float(np.abs(cells[..., 0]).max()))
        finite = bool(np.isfinite(cells).all())
    return verdict({"finite": finite, "bounded": max(peaks) < 6.*STRENGTH, "alive": peaks[-1] > .05*STRENGTH},
                   {"peaks": peaks})


HARNESS = round_harness.Harness(
    script=Path(__file__).resolve(), doc=__doc__, title="STRUCK WATER", evidence="surface_field", bake=bake,
    rounds={"matches": (round_matches, APIS), "partition": (round_partition, APIS), "gap": (round_gap, APIS), "seam": (round_seam, APIS),
            "hits": (round_hits, APIS),
            "bounded": (round_bounded, APIS)})


def main(argv: list[str] | None = None) -> int:
    return round_harness.main(HARNESS, argv)


if __name__ == "__main__":
    raise SystemExit(main())
