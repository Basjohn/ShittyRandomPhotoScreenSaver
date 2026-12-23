"""The built audio core's check, on GitHub's runner and on any machine that has the module: it loads through its one
importer, behind the gate, is refused where it must be, and plays a computed sound into memory, number for number. It
opens no device and makes no sound.

    python native/audio/check.py --smp --module-dir DIR --json FILE

Exit 0 when every check passes. The build's manifest is written from the JSON (``tools/audio_module_build.py``).
"""
from __future__ import annotations

import argparse
import array
import hashlib
import json
import math
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def play(core, folder: Path) -> dict[str, bool]:
    """A second of sound from a file of the check's own through the whole engine, and a file that is not there."""
    rate, file = 44100, folder / "audio_check.wav"
    samples = array.array("h", (round(12000 * math.sin(i * 0.03 * (1 + i % 2))) for i in range(2 * rate)))
    if sys.byteorder != "little":
        samples.byteswap()
    with wave.open(str(file), "wb") as song:
        song.setnchannels(2)
        song.setsampwidth(2)
        song.setframerate(rate)
        song.writeframes(samples.tobytes())
    engine = core.module.Engine()
    try:
        engine.command(1, "track", track=7, path=str(file))
        engine.command(2, "play")
        sound = engine.advance(rate + 4410)
        state = engine.state()
        engine.command(3, "track", track=8, path=str(folder / "there is no such file.wav"))
        engine.advance(4410)
        after = engine.state()["results"][-1]
    finally:
        engine.close()
        file.unlink()
    try:
        engine.state()
        closed = False
    except RuntimeError:
        closed = True
    return {
        "plays every number": sound == samples.tobytes() + bytes(4410 * 4),
        "tells how it ended": [(r["kind"], r["of"], r["fault"]) for r in state["results"]][-1] == ("track_ended", 7, ""),
        "the render thread keeps its rule": state["breaches"] == 0 and state["late"] == 0,
        "a missing file has its reason": (after["kind"], after["of"], after["fault"]) == ("track_failed", 8, "cannot_read"),
        "a closed engine refuses": closed,
    }


def check(module_dir: Path, folder: Path) -> dict:
    from core.smp import SMP_FLAG
    from smp.audio import loader

    checks: dict[str, bool] = {}
    report: dict = {"python": sys.version, "checks": checks, "ok": False}

    argv, sys.argv = sys.argv, [arg for arg in sys.argv if arg != SMP_FLAG]
    try:
        loader.load(module_dir)
        checks["closed gate refuses"] = False
    except loader.AudioCoreUnavailable:
        checks["closed gate refuses"] = loader.MODULE_NAME not in sys.modules
    finally:
        sys.argv = argv

    try:
        core = loader.load(module_dir)
    except loader.AudioCoreUnavailable as exc:
        checks["loads"] = False
        report["reason"] = exc.reason
        return report
    checks["loads"] = True
    checks["loads once"] = loader.load(module_dir).module is core.module
    file = loader.module_file(module_dir)
    checks["another ABI is refused"] = (loader.refusal(core.info, file) is None
                                        and loader.refusal(core.info, file, loader.EXPECTED_ABI + 1) is not None)
    checks["no Qt in the process"] = not any(name.split(".")[0] in ("PySide6", "shiboken6") for name in sys.modules)
    checks.update(play(core, folder))
    report["runtime_info"] = dict(core.info)
    report["module_sha256"] = hashlib.sha256(file.read_bytes()).hexdigest()
    report["ok"] = all(checks.values())
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--smp", action="store_true", required=True, help="open the player's gate for this process")
    parser.add_argument("--module-dir", type=Path, required=True)
    parser.add_argument("--json", type=Path, required=True)
    args = parser.parse_args()
    args.json.parent.mkdir(parents=True, exist_ok=True)
    report = check(args.module_dir.resolve(), args.json.resolve().parent)
    text = json.dumps(report, indent=2) + "\n"
    print(text, end="")
    args.json.write_text(text, encoding="utf-8")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
