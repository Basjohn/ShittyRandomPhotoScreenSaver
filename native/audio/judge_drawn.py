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
