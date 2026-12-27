"""Files from Apple's own encoders, made by hand on a GitHub macOS runner (job apple_files of ``audio-module.yml``).

macOS alone has ``afconvert``, which packs AAC and ALAC as iTunes does. The music is computed (``judge_files.py``). What
comes out is kept in ``native/audio/tests/apple`` with ``apple.json``, which tells the encoder's settings and, for ALAC,
the SHA-256 of the sound that must come out. ``judge.py`` compares the core with FFmpeg on these files.

    python native/audio/apple_files.py --out DIR
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from judge_files import Music, music, write_wav


def wishes() -> list[tuple[str, str, Music, list[str]]]:
    """Name, judge, sound and afconvert's options."""
    cd, mono, small = music(44100, 2, 16, 2.5), music(22050, 1, 16, 2.5), music(8000, 1, 16, 2.5)
    round_, high = music(48000, 6, 16, 2.5), music(96000, 2, 24, 1.5)
    aac = ["-f", "m4af", "-d", "aac"]
    return [
        ("aac_constant.m4a", "aac", cd, [*aac, "-b", "128000", "-s", "0"]),
        ("aac_itunes_plus.m4a", "aac", cd, [*aac, "-u", "pgcm", "2", "-b", "256000", "-q", "127", "-s", "2"]),
        ("aac_changing.m4a", "aac", cd, [*aac, "-s", "3", "-u", "vbrq", "90", "-q", "127"]),
        ("aac_low.m4a", "aac", cd, [*aac, "-b", "64000", "-s", "0"]),
        ("aac_mono.m4a", "aac", mono, [*aac, "-b", "48000"]),
        ("aac_8k.m4a", "aac", small, [*aac, "-b", "16000"]),
        ("aac_96k.m4a", "aac", high, [*aac, "-b", "256000"]),
        ("aac_round.m4a", "aac", round_, [*aac, "-b", "320000", "-l", "MPEG_5_1_A", "-l", "AAC_5_1"]),
        ("aac_adts.aac", "aac", cd, ["-f", "adts", "-d", "aac", "-b", "160000"]),
        ("he_aac.m4a", "he_aac", cd, ["-f", "m4af", "-d", "aach", "-b", "64000"]),
        ("he_aac_mono.m4a", "he_aac_mono", music(44100, 1, 16, 2.5), ["-f", "m4af", "-d", "aach", "-b", "32000"]),
        ("he_aac_v2.m4a", "he_aac_v2", cd, ["-f", "m4af", "-d", "aacp", "-b", "32000"]),
        ("he_aac_adts.aac", "he_aac", cd, ["-f", "adts", "-d", "aach", "-b", "64000"]),
        # ALAC's flag is the depth of the source: 1 for 16 bit, 3 for 24.
        ("alac_cd.m4a", "same", music(44100, 2, 16, 1.0), ["-f", "m4af", "-d", "alac/1"]),
        ("alac_mono.m4a", "same", mono, ["-f", "m4af", "-d", "alac/1"]),
        ("alac_deep.m4a", "same", music(96000, 2, 24, 0.5), ["-f", "m4af", "-d", "alac/3"]),
        ("alac_round.m4a", "same", music(48000, 6, 24, 0.5), ["-f", "m4af", "-d", "alac/3"]),
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    system = subprocess.run(["sw_vers"], capture_output=True, text=True, check=True).stdout.split()
    files, failed = {}, []
    for name, judge, sound, options in wishes():
        source = write_wav(args.out / "source.wav", sound)
        done = subprocess.run(["afconvert", *options, str(source), str(args.out / name)], capture_output=True, text=True)
        source.unlink()
        if done.returncode:
            failed.append(f"{name}: {(done.stdout + done.stderr).strip()}")
            continue
        files[name] = {"judge": judge, "encoder": "afconvert " + " ".join(options), "rate": sound.rate,
                       "channels": sound.channels, "frames": len(sound.data)}
        if judge == "same":
            files[name]["sha256"] = hashlib.sha256(sound.stored().tobytes()).hexdigest()
        print(f"{name}: {(args.out / name).stat().st_size} bytes")
    (args.out / "apple.json").write_text(json.dumps({"system": " ".join(system), "files": files}, indent=2) + "\n",
                                         encoding="utf-8")
    print("\n".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
