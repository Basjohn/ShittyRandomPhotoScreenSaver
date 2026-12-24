"""Water that is struck (N6.1, ``Docs/Tasks/Design/N6_1_Surface.md``): a height and a velocity in every cell of a grid,
stepped on the logical clock, for any mode with a sheet of water. The core steps it (``rendering/gl_programs/
surface_field.py``); this is the same arithmetic on the CPU, its reference, and the numbers both are built from.

A wave spreads by its cell's differences to its eight neighbours, each weighed by the drier of the two: nothing crosses
onto land, and a shore gives a wave back. The same spread taken twice is the water's skin: it makes short waves run ahead
of long ones, which is what draws one drop's splash out into rings within rings. A strike is a dent with its water raised
round it, so it adds none. Which cells are struck, how hard and how wide comes from a seed and the step's number alone;
the record sends only how many steps there have been, how many strikes fall a second, how strong they are, and the few
that are asked for (``HITS``)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

#: One due step is two substeps this long (seconds): the wave speeds below stay stable on the cells below.
SUBSTEP, STEPS_PER_SECOND = 1./240., 120
#: The most steps one frame makes up for (0.033 s); a longer gap is left out, never caught up.
SLOTS = 4
#: The most strikes one step begins, and how many steps of them are kept for what is drawn over them (crowns).
STRIKES, KEPT_STEPS = 4, 240
#: After how many steps their count begins again (2^24 s, a ``steady_clock``'s round: 194 days). Whole rounds of the kept
#: ring, of the slots and of every shorter count of them, so nothing notices: only what compares two counts minds it.
ROUND_STEPS = 2**24*STEPS_PER_SECOND
#: A drop is not one blow: the hollow it leaves springs back and sinks again, each time sending out another ring. How many
#: steps after it, and how much of the first dent each is.
ECHOES = ((0, 1.), (13, -.8), (28, .55), (45, -.35))
#: The most strikes asked for (not rolled) in one record; one of strength 1 is this many cells wide and this many times as
#: deep as the deepest rolled.
HITS, HIT_WIDTH, HIT_DEPTH = 2, 5.5, 1.5
#: The most strikes that stand up out of the water at once, and the least size of one that does.
STANDING, STANDING_SIZE = 64, .12
#: The most the water's skin may pull a substep (of a cell's spread taken twice): with the fastest long wave, the shortest
#: wave the cells hold stays stable.
SKIN_MOST = .055
#: What pulls a raised sheet level again (1/s^2), so nothing is left standing.
LEVELS = .4


@dataclass(frozen=True)
class SurfaceField:
    """``cells`` across x and z, each ``cell`` wide (world); ``middle``: the world x and z of the grid's middle;
    ``speed``: how fast a long wave runs (world units a second); ``skin``: how much faster the shortest run (0 .. 1, a
    share of what the cells can carry); ``damping`` (1/s); ``smoothing``: how fast its finest waves
    go (a share a substep); ``edge``: over how many cells the outer edge swallows what reaches it."""
    cells: tuple[int, int]
    cell: float
    middle: tuple[float, float] = (0., 0.)
    speed: float = .5
    skin: float = .6
    damping: float = .8
    smoothing: float = .02
    edge: float = 12.
    seed: int = 0

    def __post_init__(self):
        if self.speed*SUBSTEP/self.cell > .4:
            raise ValueError('a wave may cross at most 0.4 of a cell a substep')

    @property
    def runs(self) -> float:
        """How much of its spread a cell's velocity gains a substep."""
        return (self.speed/self.cell)**2*SUBSTEP

    @property
    def draws(self) -> float:
        """The same of the spread's own spread: all of it and the shortest wave would no longer be stable."""
        return self.skin*SKIN_MOST/SUBSTEP


def steps_due(seconds: float) -> int:
    """How many steps the field has made at a logical time: ``SLOTS`` (so a step's number is never negative) up to
    ``ROUND_STEPS`` more, and round again."""
    return SLOTS+int(max(seconds, 0.)*STEPS_PER_SECOND) % ROUND_STEPS


def steps_since(before: int, steps: int) -> int | None:
    """How many steps are due when ``steps`` follows ``before``, over the count's round too; None: the clock went back."""
    ahead = (steps-before) % ROUND_STEPS
    return ahead if ahead < ROUND_STEPS//2 else None


def slot_counts(steps: int) -> tuple[int, ...]:
    """The record's counters, one a slot of the program: a slot runs when its own changes, so any growth of ``steps`` up to
    ``SLOTS`` runs exactly that many slots, and more runs all of them. Which step each then makes is ``steps_made``'s."""
    return tuple(((steps+slot)//SLOTS-1) % (ROUND_STEPS//SLOTS)+1 for slot in range(SLOTS))     # never 0: no field at all


def steps_made(before: int | None, steps: int) -> list[tuple[int, int]]:
    """(slot, step) in the order the program runs them (the last slot first) when ``steps`` follows ``before`` (None: the
    storage is new). The first slot that runs makes the oldest step due: the same steps in the same order however the
    frames split them."""
    due = None if before is None else steps_since(before, steps)
    if due is None:
        before = None                                         # a clock that went back: as after a gap
    first = steps+1-(SLOTS if due is None else min(due, SLOTS))
    ran = [slot for slot in reversed(range(SLOTS)) if before is None or slot_counts(before)[slot] != slot_counts(steps)[slot]]
    return [(slot, first+turn) for turn, slot in enumerate(ran)]


def _hash(*parts) -> np.uint32:
    with np.errstate(over='ignore'):
        n = np.uint32(2166136261)
        for part in parts:
            n = (n ^ np.uint32(int(part) & 0xffffffff))*np.uint32(1597334673)
            n ^= n >> np.uint32(15)
        n *= np.uint32(2246822519)
        n ^= n >> np.uint32(13)
    return n


def _unit(*parts) -> np.float32:
    return np.float32(np.float32(_hash(*parts) >> np.uint32(8))/np.float32(16777215.))


def strikes(field: SurfaceField, step: int, rate: float, strength: float, taken: int = 0) -> list[tuple[float, float, float, float]]:
    """The strikes that begin at ``step``: (world x, world z, radius, depth of the dent). ``taken``: how many of its places
    hits stand in."""
    out, step = [], step % ROUND_STEPS
    for n in range(STRIKES-taken):
        if _unit(field.seed, step, n, 0) >= rate/(STEPS_PER_SECOND*STRIKES):
            continue
        across = np.array([_unit(field.seed, step, n, k)-.5 for k in (1, 2)])*(np.array(field.cells)-2.*field.edge)*field.cell
        size = float(_unit(field.seed, step, n, 3))**3        # many small ones, few large
        out.append((float(field.middle[0]+across[0]), float(field.middle[1]+across[1]),
                    field.cell*(1.8+3.2*size), strength*(.2+.8*size)))
    return out


def places(field: SurfaceField) -> tuple[np.ndarray, np.ndarray]:
    """The world x and z of every cell's middle, rows along z."""
    x, z = (field.middle[k]+(np.arange(field.cells[k])+.5-.5*field.cells[k])*field.cell for k in (0, 1))
    return tuple(np.meshgrid(x, z))


def spread(values: np.ndarray, water: np.ndarray) -> np.ndarray:
    """What each cell gains from its neighbours' differences, as much as both are water; the edge's cells have none past it."""
    rows, columns = values.shape
    row, column = np.mgrid[:rows, :columns]
    out = np.zeros_like(values)
    for dz in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dx == dz == 0:
                continue
            to = np.clip(row+dz, 0, rows-1), np.clip(column+dx, 0, columns-1)
            out += (4. if dx == 0 or dz == 0 else 1.)/6.*np.minimum(water, water[to])*(values[to]-values)
    return out


def hit_strikes(field: SurfaceField, hits, strength: float) -> list[tuple[float, float, float, float]]:
    """The strikes asked for (``hits``: world x, world z, how strong), as ``strikes`` gives its own."""
    return [(x, z, field.cell*HIT_WIDTH*(.7+.3*strong), strength*HIT_DEPTH*strong) for x, z, strong in hits]


class Reference:
    """The field on the CPU: ``water`` says how much of each cell is water (0 land .. 1), ``step`` makes one due step."""

    def __init__(self, field: SurfaceField, water: np.ndarray):
        self.field, self.water, self.state = field, water, np.zeros((*water.shape, 2))
        self._struck: dict[int, list] = {}

    def step(self, step: int, rate: float, strength: float, hits=()) -> None:
        self._struck[step % ROUND_STEPS] = [*strikes(self.field, step, rate, strength, len(hits)), *hit_strikes(self.field, hits, strength)]
        dents = [(x, z, radius, depth*share) for back, share in ECHOES for x, z, radius, depth in self._struck.get((step-back) % ROUND_STEPS, ())]
        self.state = _advance(self.field, self.state, self.water, dents)


def _advance(field: SurfaceField, state: np.ndarray, water: np.ndarray, dents) -> np.ndarray:
    """``state`` (rows, columns, height and velocity) one due step on: two substeps, the first of which puts ``dents`` in."""
    height, velocity = (state[..., k].astype(np.float64) for k in (0, 1))
    x, z = places(field)
    dent = np.zeros_like(height)
    for sx, sz, radius, depth in dents:
        away = ((x-sx)**2+(z-sz)**2)/radius**2
        dent += depth*(1.-away)*np.exp(-away)
    row, column = np.mgrid[:field.cells[1], :field.cells[0]]
    inside = np.minimum(np.minimum(column, field.cells[0]-1-column), np.minimum(row, field.cells[1]-1-row))
    kept = np.exp(-SUBSTEP*(field.damping+30.*np.clip(1.-(inside+.5)/field.edge, 0., 1.)**2))
    for substep in range(2):
        once = spread(height, water)
        velocity = (velocity+field.runs*once-field.draws*spread(once, water)-SUBSTEP*LEVELS*height
                    +field.smoothing*spread(velocity, water))*kept*(water > 0.)
        height = height+SUBSTEP*velocity-(water*dent if substep == 0 else 0.)
    return np.stack((height, velocity), axis=-1)


__all__ = ['ECHOES', 'HITS', 'HIT_DEPTH', 'HIT_WIDTH', 'KEPT_STEPS', 'LEVELS', 'ROUND_STEPS', 'Reference', 'SKIN_MOST', 'SLOTS', 'STANDING',
           'STANDING_SIZE', 'STEPS_PER_SECOND', 'STRIKES', 'SUBSTEP', 'SurfaceField', 'hit_strikes', 'places', 'slot_counts',
           'spread', 'steps_due', 'steps_made', 'steps_since', 'strikes']
