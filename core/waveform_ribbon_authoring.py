"""Plain authoring contracts for ribbon routing, ribbon cards and colour nodes."""
from __future__ import annotations
import math
import copy
from collections.abc import Mapping, Sequence

SOURCES = ('Bass', 'Mids', 'Highs', 'Loudness', 'Onsets', 'Head Wave')
TARGETS = ('height', 'width', 'bend', 'torsion', 'twist', 'stretch', 'lift', 'spread', 'depth',
           'rotation', 'light', 'sparkle', 'colour', 'highlights')
RIBBON_CAPACITY = 4
# A routing cell's admitted gain and curve power (the one owner of these bounds).
GAIN_LIMITS = (0., 2.)
CURVE_LIMITS = (.25, 4.)
# The routing sources that are music levels: Sensitivity reshapes their curves. Onsets are events (sized at
# admission) and the Head Wave is the authored oscillator: neither is a level Sensitivity may reshape.
SENSITIVE_SOURCES = ('Bass', 'Mids', 'Highs', 'Loudness')
# A ribbon card's numeric fields and their admitted (low, high); the one owner of these bounds.
CARD_LIMITS = {'height': (.1, 2.), 'width': (.1, 2.), 'rate': (.25, 2.), 'phase': (-math.pi*2, math.pi*2),
               'light': (0., 4.)}


def number(value, low, high):
    if isinstance(value, bool):
        raise ValueError('A finite number is required')
    result = float(value)
    if not math.isfinite(result) or not low <= result <= high:
        raise ValueError(f'Value must be finite in {low}..{high}')
    return result


def admit_routing(value):
    """Every target has six [gain, curve-power] cells. No hidden routing or per-track normalization."""
    if not isinstance(value, Mapping) or set(value) != set(TARGETS):
        raise ValueError('Ribbon routing must contain exactly the declared targets')
    output = {}
    for target in TARGETS:
        row = value[target]
        if len(row) != len(SOURCES) or any(len(cell) != 2 for cell in row):
            raise ValueError('Each ribbon target needs six gain/curve cells')
        output[target] = [[number(gain, *GAIN_LIMITS), number(power, *CURVE_LIMITS)] for gain, power in row]
    return output


def sensitive_routing(routing, sensitivity):
    """Waveform Sensitivity over an admitted matrix: every cell's curve on a ``SENSITIVE_SOURCES`` row becomes
    curve / Sensitivity, clamped to ``CURVE_LIMITS``; gains and the other sources are untouched. Sources sit on 0..1,
    so a smaller power lifts a quiet source far more than a loud one (1 stays 1): a reshaping of the existing mapping,
    never a gain. 1.0 returns every cell as it was."""
    sensitivity = float(sensitivity)
    if not math.isfinite(sensitivity) or sensitivity <= 0.:
        raise ValueError('Sensitivity must be a finite positive number')
    low, high = CURVE_LIMITS
    reshaped = tuple(source in SENSITIVE_SOURCES for source in SOURCES)
    return {target: [[gain, min(high, max(low, power / sensitivity)) if reshape else power]
                     for (gain, power), reshape in zip(row, reshaped)]
            for target, row in routing.items()}


def route(row, sources, *, passage=1.):
    # Independent gains add; the target's normalized domain is the explicit upper bound.
    # Fast bands articulate inside sustained passage weight. Loudness already IS that weight; admitted
    # events have their own shared passage reward, and Head Wave is an explicitly authored idle source.
    return route_clamped(row, clamp_sources(sources), passage=passage)


def clamp_sources(sources):
    """Each source on its unit domain, as ``route`` reads it (shared by every target routed from the same sources)."""
    return tuple(max(0., min(1., source)) for source in sources)


def route_clamped(row, clamped, *, passage=1.):
    """``route`` from already clamped sources (``clamp_sources``): the same terms, summed in the same order."""
    return min(1., sum(gain * source ** power * (passage if index<3 else 1.)
                       for index,((gain, power), source) in enumerate(zip(row, clamped))))


def admit_ribbons(value):
    """Four retained identities; forward-migrate former three-card state without changing its visible count."""
    if isinstance(value,Sequence) and len(value)==RIBBON_CAPACITY-1:
        from core.settings.default_contract import require_canonical_default
        fourth=require_canonical_default('widgets.spotify_visualizer.waveform_ribbon_ribbons')[-1]
        value=[*value,copy.deepcopy(fourth)]
    if not isinstance(value, Sequence) or len(value) != RIBBON_CAPACITY:
        raise ValueError('Four ribbon cards are required')
    result = []
    for card in value:
        if not isinstance(card, Mapping) or set(card) != {'band','height','width','rate','phase','light','quiet','peak'}:
            raise ValueError('Malformed ribbon card')
        if card['band'] not in ('All','Bass','Mids','Highs'):
            raise ValueError('Unknown ribbon band')
        out = {'band': card['band']}
        for key, limits in CARD_LIMITS.items():
            out[key] = number(card[key], *limits)
        for key in ('quiet','peak'):
            if len(card[key]) != 2 or any(len(c) != 3 for c in card[key]):
                raise ValueError('Ribbon colours require centre and edge RGB')
            out[key] = [[number(channel,0.,1.) for channel in colour] for colour in card[key]]
        result.append(out)
    return result


def admit_palette(value):
    if not isinstance(value, Mapping) or set(value) != {'low','high'}:
        raise ValueError('A quiet and peak gradient are required')
    result = {}
    positions = set()
    for key in ('low','high'):
        nodes = value[key]
        if not 1 <= len(nodes) <= 6:
            raise ValueError('A gradient needs one to six nodes')
        out = []
        for position, colour in nodes:
            position = number(position,0.,1.)
            if len(colour) != 3 or (out and position <= out[-1][0]):
                raise ValueError('Gradient nodes must be ordered with three colour channels')
            out.append([position,[number(channel,0.,1.) for channel in colour]])
            positions.add(position)
        result[key] = out
    if len(positions) > 6:
        raise ValueError('Quiet and peak gradients may use at most six shared positions')
    return result
