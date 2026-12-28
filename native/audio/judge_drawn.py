"""The second judge of the upper half of HE-AAC's sound, by songs whose packets were drawn at random (``judge.py``).

Such packets use what no encoder does, and FFmpeg is the one judge of them that shares nothing with the core. The core's test
program draws them (``--draw``, tests/sbr_test.cpp). Beside each song lies, eight times over, how far the format's plain formulas are
from themselves when they are rounded as FFmpeg rounds.

A wrong level in a quiet band drowns in the whole. So each of the filterbank's bands is judged by itself, packet by packet. What may
differ there, and why: Docs/Future_Work/ShittyMusicPlayer/07_HE_AAC.md, "How far two decoders may be apart".
"""
from __future__ import annotations

import numpy as np

LINES = 16        # of the spectrum, in one band of the filterbank
ROUNDS = 8        # so often each song was made with roundings
BELOW_BAND, BELOW_LOUDEST, ABOVE_ROUNDING = 1e-6, 1e-12, 1e2  # powers: 60, 120 and 20 dB
JUDGED = 10 ** -2.5     # what may differ must be 25 dB softer than the band, or the place proves nothing about its level
SOUNDING = 10 ** -9.5   # a band 95 dB softer than the packet's loudest one is empty
NO_NUMBER = 9999.0      # dB: so far off is a sound that is none, or that has no end
#: HE-AAC v2, one channel against two sides, in decibels: at one moment, which is all that the format's own mixture of a sound with its copy
#: can add; and in a band of the whole song, half of the smallest step that a level can have.
MOMENT, SONG = 3.02, 0.75
#: Powers: the copy still has a hundredth part a packet later; 60 dB; and a hundred times the noise of 16 bit sound.
RINGING, HEARD, SOFT = 1e-2, 1e-6, 1e2 * 2.0 ** -30 / 12 * 768 * LINES
#: Frames: a piece in which a stop is looked at, and how late the copy may be in full. In what FFmpeg and the format's own decoder play it
#: comes 250 to 1500 frames late. Behind that it may fall by RINGING a packet. And the part of a place that may be neither sound nor copy.
PIECE, LATE, UNEXPLAINED = 256, 1024, 0.1
#: HE-AAC v2 by its levels alone, powers. A band of the filterbank is heard in the two beside it, and so much softer in the others, by how many
#: bands lie between: 80 dB in the next, 104 in the last. No band of its window lets more through. Two pieces of a band that meet at a sound
#: have the root of two of it together. And the least that a level's step changes a side by: 2 dB between two equal sides are 0.885 dB for
#: the louder one.
BEYOND = np.concatenate([[1.0, 1.0], 10 ** -7.5 * np.arange(2.0, 64) ** -1.6])
MEETING, STEP = 2.0, (10 ** (0.885 / 20) - 1) ** 2
SETTLED = 2             # packets: FFmpeg's sides rise from silence to the first level they are told, ours have it from the beginning
UNJUDGED = 0.05         # the largest part of all places with sound in them that may prove nothing


def energies(data: np.ndarray, packet: int) -> np.ndarray:
    """By packets, bands and channels. ``packet``: frames in one, which are 64 bands at twice the lower half's rate, else 32."""
    window = np.hanning(packet)[:, None]
    blocks = np.stack([np.abs(np.fft.rfft(data[at:at + packet] * window, axis=0)) ** 2
                       for at in range(0, len(data) - packet + 1, packet // 2)])
    bands = np.add.reduceat(blocks[:, :-1], np.arange(0, packet // 2, LINES), axis=1)
    return np.add.reduceat(bands, np.arange(0, len(blocks), 2), axis=0)


def allowed(other: np.ndarray, rounded: np.ndarray | None, packet: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Of each place: its energy, how much may differ there, and whether it has sound and proves its level. ``rounded``: what
    roundings make of the song, one round behind the other. Without it only what holds for every file may differ."""
    bands = energies(other, packet)
    made = 0.0 if rounded is None else sum(energies(one, packet) for one in np.split(rounded, ROUNDS)) / ROUNDS
    loudest = bands.max(axis=(1, 2), keepdims=True)
    room = np.maximum(np.maximum(bands * BELOW_BAND, loudest * BELOW_LOUDEST), made * ABOVE_ROUNDING)
    room[~np.isfinite(room)] = np.nan  # above no number: missed
    sounding = bands > loudest * SOUNDING
    return bands, room, np.where(sounding, np.where(room > bands * JUDGED, 0, 1), -1)


def agrees(mine: np.ndarray, other: np.ndarray, rounded: np.ndarray | None, packet: int) -> dict:
    """How far the core's sound is from FFmpeg's: at how many places too far, and where the furthest one is."""
    _, room, proves = allowed(other, rounded, packet)
    over = 10 * np.log10(np.maximum(energies(mine - other, packet), 1e-300) / np.maximum(room, 1e-300))
    over = np.nan_to_num(over, nan=NO_NUMBER, posinf=NO_NUMBER)
    return {"places": int((proves >= 0).sum()), "unjudged": int((proves == 0).sum()), "missed": int((over > 0).sum()),
            "over": float(over.max()), "at": [int(one) for one in np.unravel_index(int(over.argmax()), over.shape)]}


def missed(figures: dict) -> str:
    """What ``agrees`` found, in words."""
    number, band, channel = figures["at"]
    return (f"{figures['missed']} places further from FFmpeg's than its rounding explains, by up to {figures['over']:.1f} dB: "
            f"in the packet {number}, band {band}, channel {channel}")


def softest(other: np.ndarray, rounded: np.ndarray, packet: int, number: int) -> tuple[int, int] | None:
    """The softest band of one packet, and its channel, whose level is still proven."""
    bands, _, proves = (one[number] for one in allowed(other, rounded, packet))
    bands[proves != 1] = np.inf
    band, channel = np.unravel_index(int(bands.argmin()), bands.shape)
    return (int(band), int(channel)) if np.isfinite(bands[band, channel]) else None


def louder(sound: np.ndarray, packet: int, number: int, band: int, channel: int) -> np.ndarray:
    """One band of one packet and channel one step of a level louder, which is 1.5 dB."""
    out, window = sound.copy(), np.hanning(2 * packet + 1)[:-1]
    first = min(max(number * packet - packet // 2, 0), len(sound) - 2 * packet)
    lines = np.fft.rfft(sound[first:first + 2 * packet, channel] * window)
    lines[:band * 2 * LINES] = lines[(band + 1) * 2 * LINES:] = 0
    out[first:first + 2 * packet, channel] += np.fft.irfft(lines) * (10 ** (1.5 / 20) - 1)
    return out


def beside(bands: np.ndarray, packets: int, of) -> np.ndarray:
    """Of each place the largest or the smallest number, by ``of``, of so many packets before it and behind it."""
    padded = np.pad(bands, ((packets, packets), (0, 0)), mode="edge")
    return of(np.stack([padded[at:at + len(bands)] for at in range(2 * packets + 1)]), axis=0)


def rings_on(mine: np.ndarray, two: np.ndarray, packet: int) -> np.ndarray:
    """Of each packet and band: whether all that the two sides have there can be the copy of the one channel, which comes late. For a
    moment behind a sound that stops, it can. Where the sound goes on in the two sides and has a hole in the one channel, it cannot."""
    step = PIECE // 2

    def pieces(sound: np.ndarray) -> np.ndarray:
        blocks = np.lib.stride_tricks.sliding_window_view(sound, PIECE, axis=0)[::step] * np.hanning(PIECE)
        power = (np.abs(np.fft.rfft(blocks, axis=2)) ** 2).mean(axis=1)[:, :-1]
        return np.add.reduceat(power, np.arange(0, step, PIECE * LINES // packet), axis=1)

    ours, its = pieces(mine), pieces(two)
    copy = np.maximum(ours, np.pad(ours[1:], ((0, 1), (0, 0))))  # a sound that begins inside of the next piece is in this one's window
    for late in range(1, min(4 * packet // step, len(ours))):
        copy[late:] = np.maximum(copy[late:], ours[:-late] * min(RINGING ** ((late * step - LATE) / packet), 1))
    more, each = np.maximum(its - copy * 10 ** (MOMENT / 10), 0), packet // step
    spans = [slice(at, at + each * 3 // 2) for at in range(0, len(its), each)]  # what a place of ``energies`` is made of
    return np.stack([more[span].sum(axis=0) <= its[span].sum(axis=0) * UNEXPLAINED for span in spans])


def as_two(mine: np.ndarray, two: np.ndarray, packet: int) -> dict:
    """HE-AAC v2: whether the core's sound, be it one channel or two, has the mean power of the two sides that another decoder makes of the file, in each band
    and packet and in each band of the whole song. The format makes the sides of the sound and of a late copy of it that rings on: so a
    place may have the power of the packet before it or behind it, and one that is softer than that ringing tells nothing. Behind a sound that
    stops the one channel may be softer than the two sides by as much as the copy can explain."""
    with np.errstate(all="ignore"):
        ours, its = (np.maximum(one, 1e-300) for one in (energies(mine, packet).mean(axis=2), energies(two, packet).mean(axis=2)))
        louder_one = np.maximum(ours, its)
        counts = ((louder_one > beside(its, 2, np.max) * RINGING) & (louder_one > SOFT)
                  & (louder_one > beside(its.max(axis=1, keepdims=True), 1, np.max) * HEARD))
        softer, over = (10 * np.log10(one) for one in (beside(its, 1, np.min) / ours, ours / beside(its, 1, np.max)))
        if (counts & (softer > MOMENT)).any() and np.isfinite(mine).all():
            softer[rings_on(mine, two, packet)[:len(softer)]] = -NO_NUMBER
        over = np.maximum(over, softer)
        over = np.where(np.isfinite(over), over, NO_NUMBER)
        over = np.where(counts | ~np.isfinite(ours), over, -NO_NUMBER)
        whole, its_whole = ours.sum(axis=0), its.sum(axis=0)
        live = (its_whole > its_whole.max() * HEARD) & (its_whole > SOFT * len(its))
        off = np.where(live, 10 * np.log10(whole / its_whole), 0)
    off = np.nan_to_num(off, nan=NO_NUMBER, posinf=NO_NUMBER, neginf=-NO_NUMBER)
    number, band = (int(one) for one in np.unravel_index(int(over.argmax()), over.shape))
    wrong = [] if np.isfinite(mine).all() else ["some of it is no number"]  # it may lie behind the last whole packet
    if not over.max() <= MOMENT:
        wrong.append(f"in the packet {number}, band {band}, it has {over.max():.1f} dB more or less power than the two sides")
    if not np.abs(off).max() <= SONG:
        worst = int(np.abs(off).argmax())
        wrong.append(f"in the band {worst} it has {off[worst]:+.2f} dB of the two sides' power")
    return {"places": int(counts.sum()), "bands": int(live.sum()), "moment": float(over.max()), "song": float(np.abs(off).max()),
            "loudest": int(np.where(live, its_whole, 0).argmax()), "wrong": wrong}


def by_levels(mine: np.ndarray, alike: np.ndarray, straight: np.ndarray, pieces: np.ndarray, finer: int, packet: int) -> dict:
    """HE-AAC v2: whether the core's two sides are those of another decoder that is told how loud each side is and nothing else. Two things are
    left in which they may differ. ``straight``: what the format's way between two levels adds to ours, exactly. ``pieces``: how far the lowest
    ``finer`` bands can be apart at most, because the format cuts them into pieces. All else is rounding."""
    with np.errstate(invalid="ignore"):  # a sound that is none
        apart, held = (energies(one, packet) for one in (alike - mine - straight, pieces))
    bands, room, _ = allowed(alike, None, packet)
    # The bound changes slowly. A level that does so at once is heard beside its band, too.
    heard = np.max([held, *(held[:, [k]] * BEYOND[np.abs(np.arange(held.shape[1]) - k)][:, None] for k in range(finer + 1))], axis=0)
    room = (np.sqrt(room) + np.sqrt(MEETING * heard)) ** 2
    over = np.nan_to_num(10 * np.log10(np.maximum(apart, 1e-300) / np.maximum(room, 1e-300)), nan=NO_NUMBER, posinf=NO_NUMBER)
    sounding = bands > bands.max(axis=(1, 2), keepdims=True) * HEARD  # the softer ones are held to their room as well
    blind = sounding & (room > bands * STEP)
    lowest, above = (slice(0, finer + 1), slice(finer + 1, None))
    figures = {"places": int(sounding.sum()), "over": float(over.max()), "missed": int((over > 0).sum()), "wrong": [],
               "at": [int(one) for one in np.unravel_index(int(over.argmax()), over.shape)],
               "blind in the lowest": int(blind[:, lowest].sum()), "blind above": int(blind[:, above].sum())}
    if not np.isfinite(mine).all():  # it may lie behind the last whole packet
        figures["wrong"].append("some of it is no number")
    if figures["missed"]:
        figures["wrong"].append(missed(figures))
    if figures["blind above"] > UNJUDGED * max(int(sounding[:, above].sum()), 1):
        figures["wrong"].append(f"{figures['blind above']} places above the lowest bands prove nothing about a level")
    return figures


def side_by_side(mine: np.ndarray, two: np.ndarray, packet: int) -> dict:
    """How far the loudness of each side is from another sound's, in decibels, where there is something to hear: in the mean of all bands and
    moments, at the furthest of them, and in a band of the whole song."""
    ours, its = (np.maximum(energies(one, packet), 1e-300) for one in (mine, two))
    louder_one = np.maximum(ours, its)
    counts = (louder_one > louder_one.max(axis=(1, 2), keepdims=True) * HEARD) & (louder_one > SOFT)
    off = np.abs(10 * np.log10(ours / its))[counts]
    whole, its_whole = ours.sum(axis=0), its.sum(axis=0)
    live = (its_whole > its_whole.max() * HEARD) & (its_whole > SOFT * len(its))
    song = np.abs(10 * np.log10(whole / its_whole))[live]
    return {"mean": float(off.mean()), "moment": float(off.max()), "song": float(song.max())} if len(off) and len(song) else {}


def louder_sides(two: np.ndarray, alike: np.ndarray, packet: int) -> float:
    """HE-AAC v2: by how many decibels a side of the format's stereo is louder, at the worst place, than its level and all that sounds around that
    moment make it. The late copy that is mixed in can add MOMENT and no more. How much it takes away has no limit. As in ``as_two`` a place may
    have the power of the packet before it or behind it, and what may be ringing tells nothing."""
    worst = -NO_NUMBER
    with np.errstate(all="ignore"):
        its, plain = energies(two, packet), np.maximum(energies(alike, packet), 1e-300)
        both = plain.mean(axis=2)
        for side in (0, 1):
            one, share = its[:, :, side], beside(np.pad(plain[:, :, side] / both, ((0, 0), (1, 1)), mode="edge"), 1, np.max)
            share = np.max([share[:, :-2], share[:, 1:-1], share[:, 2:]], axis=0)  # of the bands beside it, too
            counts = (one > beside(one, 2, np.max) * RINGING) & (one > SOFT) & (one > its.max(axis=(1, 2))[:, None] * HEARD)
            over = 10 * np.log10(beside(one, 1, np.min) / (share * beside(both, 1, np.max)))
            worst = max(worst, float(np.where(counts, np.nan_to_num(over, nan=NO_NUMBER, posinf=NO_NUMBER), -NO_NUMBER).max()))
    return worst


def judged(mine: np.ndarray, other: np.ndarray, rounded: np.ndarray, packet: int, spoiled: dict[str, np.ndarray]) -> dict:
    """The figures, and under "wrong" everything that is. ``spoiled``: sounds that must be refused."""
    figures = agrees(mine, other, rounded, packet)
    figures["wrong"] = [missed(figures)] if figures["missed"] else []
    figures["refused"] = {}
    for name, sound in {**spoiled, "a frame late": np.concatenate([mine[:1], mine[:-1]])}.items():
        bad = agrees(sound, other, rounded, packet)
        figures["refused"][name] = {"missed": bad["missed"], "over": bad["over"]}
        if not bad["missed"]:
            figures["wrong"].append(f"the judge would not notice: {name}")
    return figures


def too_few(results: list[dict]) -> str:
    """What is wrong with all songs together: whether they prove enough."""
    places, unjudged = (sum(one[name] for one in results if name in one) for name in ("places", "unjudged"))
    print(f"{places} places of {len(results)} drawn songs have sound in them; {unjudged} prove nothing ({unjudged / max(places, 1):.2%})")
    return f"{unjudged} of {places} places of the drawn songs prove nothing" if unjudged > UNJUDGED * places else ""
