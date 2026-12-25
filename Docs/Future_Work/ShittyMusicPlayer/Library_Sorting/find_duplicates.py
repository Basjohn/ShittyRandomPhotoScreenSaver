"""Find songs that are the same recording, whatever their names, tags or bitrates say. Read-only: prints and writes JSON.

    python find_duplicates.py MUSIC_FOLDER --ffmpeg PATH [--out duplicates.json]

Needs numpy, mutagen and an ffmpeg program. About 8 songs a second on a hard disk with 8 workers.
"""
import argparse
import collections
import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor

import mutagen
import numpy as np

from names import key, load_aliases, primary, title_key

AUDIO = (".mp3", ".m4a", ".flac", ".wma", ".ogg", ".opus")
RATE, SIZE, HOP = 5512, 2048, 689  # 8 frames a second
EDGES = np.round(np.geomspace(300, 2000, 34) * SIZE / RATE).astype(int)
SAME = 0.35  # share of differing bits: the same recording stays under this, different ones sit near 0.47
BITS = np.array([bin(i).count("1") for i in range(256)], "u1")


def decode(ffmpeg, path, rate, extra=(), fmt="s16le"):
    command = [ffmpeg, "-v", "error", "-threads", "1", *extra, "-i", path, "-map", "0:a:0", "-ac", "1", "-ar", str(rate),
               "-f", fmt, "-"]
    return subprocess.run(command, capture_output=True).stdout


def fingerprint(samples):
    """32 bits a frame: does the energy step between neighbouring bands rise or fall? Survives bitrate and loudness."""
    window, parts = np.hanning(SIZE).astype("f4"), []
    frames = (len(samples) - SIZE) // HOP + 1
    for start in range(0, frames, 512):
        index = np.arange(start, min(frames, start + 512))[:, None] * HOP + np.arange(SIZE)[None]
        total = np.cumsum(np.abs(np.fft.rfft(samples[index] * window, axis=1)) ** 2, 1)
        parts.append(total[:, np.maximum(EDGES[1:], EDGES[:-1] + 1)] - total[:, EDGES[:-1]])
    energy = np.log(np.concatenate(parts) + 1)
    step = energy[:, 1:] - energy[:, :-1]
    return np.packbits((step[1:] - step[:-1])[:, :32] > 0, axis=1)


def distance(a, b, reach=160):
    """(share of differing bits at the best offset, share of the longer song that overlaps)."""
    best = (1.0, 0.0)
    for offset in range(-reach, reach + 1):
        start, end = max(0, offset), min(len(a), len(b) + offset)
        if end - start >= 120:
            bits = BITS[a[start:end] ^ b[start - offset:end - offset]].mean() / 8
            best = min(best, (float(bits), (end - start) / max(len(a), len(b))))
    return best


def drifting_distance(a, b, width=120, reach=120):
    """Median distance of 15-second pieces that may each sit elsewhere: catches a master that runs slightly faster."""
    pieces = []
    for start in range(80, len(a) - width - 80, width):
        places = range(max(0, start - reach), min(len(b) - width, start + reach) + 1)
        pieces.append(min((BITS[a[start:start + width] ^ b[p:p + width]].mean() / 8 for p in places), default=1.0))
    return float(np.median(pieces)) if pieces else 1.0


def shared_words(prints, least=5):
    """Pairs that share several rare 32-bit frames: the way to find copies whose titles do not match."""
    words = [np.ascontiguousarray(p).view(">u4").ravel() for p in prints]
    owner = np.concatenate([np.full(len(w), i, "i4") for i, w in enumerate(words)])
    pairs = np.unique(np.stack([np.concatenate(words).astype("i8"), owner.astype("i8")], 1), axis=0)
    edges = np.flatnonzero(np.r_[True, np.diff(pairs[:, 0]) != 0, True])
    votes = collections.Counter()
    for start, end in zip(edges[:-1], edges[1:]):
        if 1 < end - start <= 12:  # a frame shared by many songs is silence, not evidence
            group = pairs[start:end, 1].tolist()
            votes.update((x, y) for i, x in enumerate(group) for y in group[i + 1:])
    return {pair for pair, count in votes.items() if count >= least}


def treble_limit(ffmpeg, path):
    """Highest frequency (Hz) that still holds sound. A "320k" file that stops at 16000 was made from a 128k one."""
    sound = np.frombuffer(decode(ffmpeg, path, 44100, ("-ss", "40", "-t", "40"), "f32le"), "f4")
    if len(sound) < 44100:
        return 0
    block = sound[:len(sound) // 4096 * 4096].reshape(-1, 4096) * np.hanning(4096)
    power = 10 * np.log10((np.abs(np.fft.rfft(block)) ** 2).mean(0) + 1e-12)
    hertz = np.fft.rfftfreq(4096, 1 / 44100)
    middle = power[(hertz > 1000) & (hertz < 4000)].mean()
    return max((low for low in range(10000, 21500, 500)
                if power[(hertz >= low) & (hertz < low + 500)].mean() > middle - 65), default=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder")
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--out", default="duplicates.json")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    aliases, songs, prints = load_aliases(), [], []
    paths = sorted(os.path.join(d, f) for d, _, fs in os.walk(args.folder) for f in fs if f.lower().endswith(AUDIO))

    def read(path):
        sound = np.frombuffer(decode(args.ffmpeg, path, RATE), "<i2").astype("f4")
        try:
            info = mutagen.File(path, easy=True)
            tags = info.tags or {}
            title = str((tags.get("title") or tags.get("Title") or [""])[0])
            artist = str((tags.get("artist") or tags.get("Author") or [""])[0])
            rate = getattr(info.info, "bitrate", 0) or 0
        except Exception:
            title, artist, rate = "", "", 0
        act = primary(artist)
        act = aliases.get(key(act), act)
        base, markers = title_key(title or os.path.splitext(os.path.basename(path))[0])
        song = dict(path=path, act=key(act), base=base, markers=markers, bitrate=rate, seconds=len(sound) / RATE)
        return song, fingerprint(sound) if len(sound) > SIZE * 8 else None

    with ThreadPoolExecutor(args.workers) as pool:
        for song, mark in pool.map(read, paths):
            if mark is None:
                print("too short or unreadable:", song["path"])
            else:
                songs.append(song)
                prints.append(mark)
    named = collections.defaultdict(list)
    for i, song in enumerate(songs):
        named[(song["act"], song["base"])].append(i)
    pairs = shared_words(prints) | {(x, y) for g in named.values() for n, x in enumerate(g) for y in g[n + 1:]}
    same, review = [], []
    for x, y in sorted(pairs):
        a, b = songs[x], songs[y]
        bits, overlap = distance(prints[x], prints[y])
        if bits >= 0.36 and a["base"] == b["base"]:
            bits = min(bits, drifting_distance(prints[x], prints[y]))
        entry = dict(first=a["path"], second=b["path"], difference=round(bits, 3), overlap=round(overlap, 2))
        alike = (a["act"], a["base"], a["markers"]) == (b["act"], b["base"], b["markers"])
        if bits < SAME and alike and overlap > 0.85:
            for name, song in (("first", a), ("second", b)):
                entry[name + "_quality"] = [treble_limit(args.ffmpeg, song["path"]), song["bitrate"]]
            same.append(entry)
        elif bits < SAME or alike:
            review.append(entry)
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(dict(same=same, review=review), handle, ensure_ascii=False, indent=1)
    print(f"{len(songs)} songs: {len(same)} certain pairs, {len(review)} for a person to judge -> {args.out}")


if __name__ == "__main__":
    main()
