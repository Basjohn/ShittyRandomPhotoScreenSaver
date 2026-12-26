"""The app's own list of pipelines (``shader_recipes.json``): makes it by playing what ships, and says when it is stale.

    python tools/run_turn.py --what "shader recipes" -- python tools/shader_recipes.py            what is stale
    ... tools/shader_recipes.py --plan                    only says what it would play, in how many runs and minutes
    ... tools/shader_recipes.py --only extruded_bubble    one Visualizer (or ``transitions``) anyway
    ... tools/shader_recipes.py --check                   no graphics: exit 1 with the reasons if the list is stale

The hidden saver (``tools/d1_run.py --shader-session``, ``tools/shader_recipes_session.py``) plays every shipped preset and
every transition for ``PLAY_S`` seconds at each 3D Quality, with Variable Rate Shading and without, and its own notes of
what it asked the driver for become the list. Its shaders are salted, so every one is new to the driver and the list
holds what a compile really takes; ``ready`` and the bar in Settings go by those times.

- **Once each.** A mode whose own code never reads the 3D Quality is played at one, and a transition whose resolved values
  are the same at two of them once.
- **Parts.** Each Visualizer is one, all transitions together another. A part carries the fingerprint of its packs, its
  Python programs and its presets, and of what all share: the core's source with its own shaders, and the rest of
  ``rendering/native``. A changed one is played again, all of it; the others' entries stay.
- **What it is not:** an upscaler's pipelines and a Custom's are the user's own list's.

The whole list takes long (``--plan`` says how long): it is made before a release, on the idle machine.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import secrets
import shutil
import sys
import time
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.shader_preparation import lists  # noqa: E402
from core.shader_preparation.labels import PHOTO, TRANSITION, VISUALIZER, parts, transition_label, visualizer_label  # noqa: E402
from core.shader_preparation.lists import Entries, Entry  # noqa: E402
from core.shader_preparation.shader_index import PACK_SUFFIXES, ShaderIndex  # noqa: E402
from rendering.quick.shader_notes import FOLDER  # noqa: E402
from tools import artifact_paths  # noqa: E402

TRANSITIONS = "transitions"
PLAY_S = 2.0
#: A saver's start and end, and a change of preset or picture, in seconds: for the estimate.
RUN_OVERHEAD_S = 45.0
CHANGE_S = 2.5
#: What a pack has cost on average, of all its variants, as long as no list tells better; and how many compile at once.
PACK_S = 1.5
COMPILES_AT_ONCE = 3
DEFAULT_CLIP = Path("logs") / "visualizer_recordings" / "anything_mixed2.jsonl"

TRANSITION_PACKS = "rendering/quick/qml/shaders/transitions"
MODE_PACKS = "widgets/spotify_visualizer/shaders"             # a mode's folder, or files that begin with its first word
NATIVE = "rendering/native"
IMPLEMENTATIONS = "rendering/quick/visualizer/implementations"
#: What a program is written in. A built module may lie beside the sources, and is another file on every machine.
SOURCES = frozenset((*PACK_SUFFIXES, ".py", ".cpp", ".h", ".vert", ".frag", ".comp", ".glsl"))
#: What every pipeline depends on, whoever asks for it.
SHARED_FOLDERS = ("native/core/src", "native/core/shaders", NATIVE)
SHARED_FILES = ("rendering/quick/visualizer/native_route.py", "rendering/quick/render/native_background.py",
                "rendering/gl_programs/scene3d.py")


@dataclass(frozen=True)
class Cell:
    """One thing the saver shows: a preset or a transition, under settings of its own."""

    label: str
    settings: Mapping[str, Any] = field(default_factory=dict)
    preset: int = -1
    transition: str = ""

    def as_row(self) -> dict[str, Any]:
        row = {"label": self.label, "settings": dict(self.settings)}
        return {**row, "transition": self.transition} if self.transition else {**row, "preset": self.preset}


# -- what belongs to a part ---------------------------------------------------------------------------------------------

def modes() -> list[str]:
    from core.settings.visualizer_mode_registry import iter_all_visualizer_mode_descriptors

    return [descriptor.mode_id for descriptor in iter_all_visualizer_mode_descriptors()]


def all_parts() -> list[str]:
    return [*modes(), TRANSITIONS]


def own_files(part: str, root: Path = ROOT) -> list[Path]:
    """Its packs, the Python that makes its programs, and its presets."""
    if part == TRANSITIONS:
        found = [*(root / TRANSITION_PACKS).rglob("*"), *(root / "rendering/quick/transitions").rglob("*.py")]
    else:
        first = part.split("_")[0]
        found = [*(root / MODE_PACKS / part).rglob("*"),
                 *(path for path in (root / MODE_PACKS).glob("*") if path.name.split(".")[0].split("_")[0] == first),
                 *_programs(part, root), *(root / "presets/visualizer_modes" / part).rglob("*.json")]
    return sorted({path for path in found if path.is_file()
                   and path.suffix in (*PACK_SUFFIXES, ".py", ".json")})


def _programs(mode: str, root: Path) -> list[Path]:
    return [path for folder in (NATIVE, IMPLEMENTATIONS) for path in (root / folder).glob(f"{mode}*.py")]


def shared_files(root: Path = ROOT) -> list[Path]:
    owned = {path for mode in modes() for path in _programs(mode, root)}
    found = [*(path for folder in SHARED_FOLDERS for path in (root / folder).rglob("*")),
             *(root / name for name in SHARED_FILES)]
    return sorted(path for path in found if path.suffix in SOURCES and path.is_file() and path not in owned)


def digest(files: Iterable[Path], root: Path = ROOT, more: str = "") -> str:
    """Of names and contents; the same whichever line ends a checkout has."""
    whole = hashlib.blake2b(more.encode("utf-8"), digest_size=16)
    for path in files:
        content = path.read_bytes()
        if path.suffix not in PACK_SUFFIXES:
            content = content.replace(b"\r\n", b"\n")
        whole.update(f"{path.relative_to(root).as_posix()}\0{len(content)}\0".encode("utf-8"))
        whole.update(content)
    return whole.hexdigest()


def fingerprints(wanted: Collection[str] | None = None) -> dict[str, str]:
    """Each part's: what a list made now would say of it."""
    shared = digest(shared_files())
    return {part: digest(own_files(part), more=shared + json.dumps([cell.as_row() for cell in cells(part)]))
            for part in (all_parts() if wanted is None else wanted)}


# -- what is played -----------------------------------------------------------------------------------------------------

def cells(part: str) -> list[Cell]:
    return transition_cells() if part == TRANSITIONS else visualizer_cells(part)


def follows_quality(mode: str) -> bool:
    """Whether what draws ``mode`` reads the 3D Quality at all."""
    return any("scene3d_detail" in path.read_text(encoding="utf-8") for path in _programs(mode, ROOT))


def visualizer_cells(mode: str) -> list[Cell]:
    """Every shipped preset, one 3D Quality after the other: two cells in a row are never the same preset, since the app
    changes to a preset it does not show."""
    from core.settings.scene3d_quality import has_own_tier, scene3d_entry_key
    from core.settings.scene3d_quality_features import mode_quality_features, scene3d_feature_key
    from core.settings.visualizer_presets import get_presets
    from rendering.gl_programs.scene3d import SCENE3D_DETAIL_NAMES

    features = dict(mode_quality_features(mode))
    presets = [(index, preset.name) for index, preset in enumerate(get_presets(mode)) if not preset.is_custom]
    found: list[Cell] = []
    for detail in SCENE3D_DETAIL_NAMES if follows_quality(mode) else ("High",):
        for shading in ("On", "Off") if "vrs" in features else ("",):
            settings: dict[str, Any] = {"scene3d.visualizers_detail": detail}
            if has_own_tier(mode):
                settings[f"scene3d.{scene3d_entry_key(mode)}"] = detail
            if shading:
                settings[f"scene3d.{scene3d_feature_key(mode, 'vrs')}"] = shading
            if "render_method" in features:
                settings[f"scene3d.{scene3d_feature_key(mode, 'render_method')}"] = "Native"
            found += [Cell(visualizer_label(mode, name), settings, index) for index, name in presets]
    return found


def transition_cells() -> list[Cell]:
    """Every transition with its shipped values, at each 3D Quality that changes what they resolve to."""
    from rendering.gl_programs.scene3d import SCENE3D_DETAIL_NAMES
    from rendering.transition_registry import iter_transition_descriptors

    found = []
    for descriptor in iter_transition_descriptors():
        seen = set()
        for detail in SCENE3D_DETAIL_NAMES:
            resolved = _resolved_transition(descriptor.setting_name, detail)
            if resolved not in seen:
                seen.add(resolved)
                found.append(Cell(transition_label(descriptor.stable_id), {"scene3d.transitions_detail": detail},
                                  transition=descriptor.setting_name))
    return found


class _Shipped:
    """The settings as they ship, but for one transition and one 3D Quality."""

    def __init__(self, transition: str, detail: str) -> None:
        self._transition, self._detail = transition, detail

    def get(self, key: str, default: Any = None) -> Any:
        from core.settings.defaults import get_default_setting

        if key == "transitions":
            shipped = get_default_setting(key)
            return {**shipped, "type": self._transition, "random_always": False,
                    "activation": {**shipped["activation"], self._transition: True}}
        return self._detail if key == "scene3d.transitions_detail" else get_default_setting(key, missing=default)

    def get_bool(self, key: str, default: bool = False) -> bool:
        return bool(self.get(key, default))


def _resolved_transition(name: str, detail: str) -> str:
    from rendering.quick.transitions.request_resolution import resolve_quick_transition_spec

    spec = resolve_quick_transition_spec(_Shipped(name, detail), random_source=random.Random(0))
    return repr((spec.transition_id, spec.direction, spec.parameters))


# -- the list -----------------------------------------------------------------------------------------------------------

def belongs(label: str, part: str) -> bool:
    kind, name, _ = parts(label)
    return kind == TRANSITION if part == TRANSITIONS else kind == VISUALIZER and name == part


def with_part(old: Mapping[bytes, Entry], noted: Mapping[bytes, Entry], part: str) -> Entries:
    """``old`` with everything ``part`` asked for replaced by what a run of it noted. What that run showed besides says
    nothing, as it showed only some of it; what the display draws by itself (no label, or the photo's) every run
    shows whole."""
    def everybodys(label: str) -> bool:
        return label == PHOTO

    kept = {}
    for key, entry in old.items():
        labels = tuple(label for label in entry.labels if not belongs(label, part) and not everybodys(label))
        if labels:
            kept[key] = Entry(key, entry.recipe, entry.shaders, labels, entry.ms)
    fresh = {}
    for key, entry in noted.items():
        labels = tuple(label for label in entry.labels if belongs(label, part) or everybodys(label))
        if labels or not entry.labels:
            fresh[key] = Entry(key, entry.recipe, entry.shaders, labels, entry.ms)
    return lists.join(fresh, kept)


def write(path: Path, entries: Mapping[bytes, Entry], prints: Mapping[str, str]) -> None:
    from core.utils.atomic_files import atomic_write_text

    atomic_write_text(path, lists.entries_text(dict(sorted(entries.items())), parts=dict(sorted(prints.items()))))


def stale_parts(path: Path) -> list[str]:
    held = lists.read_facts(path).get("parts", {})
    return [part for part, print_ in fingerprints().items() if held.get(part) != print_]


def problems(path: Path, index: ShaderIndex) -> list[str]:
    """Why ``path`` is not the list of this build; none, and it is."""
    entries = lists.read_entries(path)
    if not entries:
        return [f"{path.name} is not there"]
    found = [f"{part}: something it depends on has changed since it was played" for part in stale_parts(path)]
    told = {label for entry in entries.values() for label in entry.labels}
    found += [f"{label} has no entry" for part in all_parts()
              for label in dict.fromkeys(cell.label for cell in cells(part)) if label not in told]
    gone = len(entries) - len(lists.drawable(entries, index))
    if gone:
        found.append(f"{gone} entries name a shader this build does not have")
    return found


def index_with_core() -> ShaderIndex:
    from rendering.quick.bootstrap import load_native_core

    return ShaderIndex.shipped(load_native_core().pipelines.core_shader_names().values())


# -- the runs -----------------------------------------------------------------------------------------------------------

def seconds_of(part: str, chosen: Sequence[Cell], known: Mapping[bytes, Entry]) -> float:
    """A guess: from the list there is, else by how many packs the part has."""
    compiles = sum(entry.ms for entry in known.values() if any(belongs(label, part) for label in entry.labels)) / 1000.0
    if not compiles:
        compiles = PACK_S * sum(path.suffix in PACK_SUFFIXES for path in own_files(part))
    everything = len(cells(part))
    return len(chosen) * (PLAY_S + CHANGE_S) + compiles / COMPILES_AT_ONCE * len(chosen) / everything


def runs_of(seconds: float) -> int:
    from tools.d1_run import MAX_SECONDS

    return max(1, math.ceil(seconds / (MAX_SECONDS - RUN_OVERHEAD_S)))


def play(part: str, chosen: Sequence[Cell], *, clip: Path, salt: int, work: Path) -> Entries:
    """The notes of all ``chosen``, in as many runs as it takes."""
    left, core_files, number = list(chosen), work / "core_files", 0
    while left:
        number += 1
        done = run(part, left, clip=clip, salt=salt, core_files=core_files, out=work / f"run{number}")
        if not done:
            raise RuntimeError(f"{part}: a run played nothing of what is left ({left[0].label}); see {work / f'run{number}'}")
        print(f"[RECIPES] {part}: {len(chosen) - len(left) + done} of {len(chosen)} played", flush=True)
        left = left[done:]
    return noted_in(core_files)


def noted_in(core_files: Path) -> Entries:
    """What the savers that had their core's files there have noted."""
    return lists.read_entries(core_files / FOLDER / "noted.json")


def run(part: str, left: Sequence[Cell], *, clip: Path, salt: int, core_files: Path, out: Path, play_s: float = PLAY_S,
        more: Mapping[str, Any] | None = None, ahead: Mapping[str, Any] | None = None, as_display: str = "") -> int:
    """One hidden saver that plays ``left`` from its first on, with the settings ``more`` besides; how many it played.
    ``as_display``: the size and scale it takes its display for (``d1_run --as-display``).
    ``ahead``: what the session does after that (``shader_recipes_session``)."""
    from tools import d1_run
    from tools.shader_recipes_session import REPORT_NAME

    out.parent.mkdir(parents=True, exist_ok=True)
    plan = out.with_suffix(".json")
    plan.write_text(json.dumps({"cells": [cell.as_row() for cell in left], "play_s": play_s, "ahead": ahead,
                                "begin_until_s": d1_run.MAX_SECONDS - 2 * RUN_OVERHEAD_S}), encoding="utf-8")
    settings: dict[str, Any] = {"timing.interval": 3600, "sources.folders": [str(_pictures(out.parent))],
                                "sources.rss_feeds": [], "sources.wallpaper_pools.enabled": False,
                                "accessibility.pause.auto_enabled": False, "accessibility.pause.auto_idle_enabled": False,
                                "accessibility.pause.auto_display_enabled": False, **left[0].settings}
    what = []
    if part == TRANSITIONS:
        settings["widgets.spotify_visualizer.enabled"] = False
    else:
        what = ["--mode", part, "--preset", str(left[0].preset + 1)]
        settings.update({"widgets.media.monitor": "1", "widgets.spotify_visualizer.monitor": "1"})
    settings.update(more or {})
    d1_run.main(["--private-desktop", "--display", "1", "--seconds", f"{d1_run.MAX_SECONDS:g}", "--clip", str(clip),
                 "--salt", str(salt), "--core-files", str(core_files), "--out", str(out), f"--shader-session={plan}", *what,
                 *([f"--as-display={as_display}"] if as_display else []),
                 *(f"--setting={key}={json.dumps(value)}" for key, value in settings.items())])
    report_path = out / REPORT_NAME
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.is_file() else {"done": [], "failure": None}
    if report["failure"]:
        print(f"[RECIPES] {report['failure']}", file=sys.stderr, flush=True)
    return len(report["done"])


def _pictures(folder: Path) -> Path:
    """Photos of its own, so nothing of the user's is read; a transition needs two."""
    from PySide6.QtGui import QColor, QImage

    pictures = folder / "pictures"
    if not pictures.is_dir():
        pictures.mkdir(parents=True)
        for number, colour in enumerate(("#203050", "#503020", "#205030")):
            image = QImage(1920, 1080, QImage.Format.Format_RGB32)
            image.fill(QColor(colour))
            image.save(str(pictures / f"{number}.png"))
    return pictures


# -- the command line ---------------------------------------------------------------------------------------------------

def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="no graphics: say why the list is stale")
    parser.add_argument("--plan", action="store_true", help="say what would be played, and play nothing")
    parser.add_argument("--only", action="append", default=[], choices=all_parts(), metavar="PART",
                        help="this Visualizer (or 'transitions'), stale or not; may be repeated")
    parser.add_argument("--cell", action="append", default=[], metavar="TEXT",
                        help="only labels and settings with this text in them (a trial list: needs --out)")
    parser.add_argument("--out", type=lambda text: Path(text).resolve(), default=lists.SHIPPED_PATH,
                        help="the list to make or check (default: the one that ships)")
    parser.add_argument("--clip", type=Path, default=artifact_paths.main_checkout() / DEFAULT_CLIP,
                        help="the recorded music it plays to")
    options = parser.parse_args(argv)
    if options.check:
        found = problems(options.out, index_with_core())
        print("\n".join(found) if found else f"{options.out.name} is the list of this build")
        return 1 if found else 0
    if options.cell and options.out == lists.SHIPPED_PATH:
        parser.error("--cell makes a trial list: name it with --out")
    known = lists.read_entries(options.out)
    wanted = options.only or stale_parts(options.out)
    chosen = {part: [cell for cell in cells(part) if _named(cell, options.cell)] for part in wanted}
    chosen = {part: found for part, found in chosen.items() if found}
    if not chosen:
        print("[RECIPES] Nothing is stale.")
        return 0
    total = runs = 0.0
    for part, found in chosen.items():
        seconds = seconds_of(part, found, known)
        total, runs = total + seconds + RUN_OVERHEAD_S * runs_of(seconds), runs + runs_of(seconds)
        print(f"[RECIPES] {part}: {len(found)} to play, about {seconds / 60:.0f} minutes")
    print(f"[RECIPES] {runs:.0f} hidden runs of the saver, about {total / 60:.0f} minutes together", flush=True)
    if options.plan:
        return 0
    if not options.clip.is_file():
        parser.error(f"no recorded music at {options.clip}: name one with --clip")
    index, salt, began = index_with_core(), secrets.randbelow(0xFFFFFFFF) + 1, time.monotonic()
    with artifact_paths.scratch("shader_recipes") as work:
        for part, found in chosen.items():
            print_ = fingerprints([part])[part]              # of what is played, not of what it is by the end
            noted = play(part, found, clip=options.clip, salt=salt, work=work / part)
            shutil.rmtree(work / part, ignore_errors=True)
            entries = lists.drawable(with_part(lists.read_entries(options.out), noted, part), index)
            facts = lists.read_facts(options.out).get("parts", {})
            if not options.cell:                             # part of a part is no answer for the whole
                facts = {**facts, part: print_}
            write(options.out, entries, facts)               # each as it is done: what follows may fail
            print(f"[RECIPES] {part} is in {options.out} ({len(entries)} pipelines in all)", flush=True)
    print(f"[RECIPES] Done in {(time.monotonic() - began) / 60:.0f} minutes.")
    return 0


def _named(cell: Cell, texts: Sequence[str]) -> bool:
    row = json.dumps(cell.as_row()).lower()
    return all(text.lower() in row for text in texts)


if __name__ == "__main__":
    raise SystemExit(main())
