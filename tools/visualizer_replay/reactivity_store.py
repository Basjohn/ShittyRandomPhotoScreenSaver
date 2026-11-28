"""The stored reactivity baselines (``Docs/Guides/Native_Parity_And_Timing_Proof.md`` section 6): per accepted run of
a mode, layer L's per-input digests and layer P's per-frame pixel hashes per backend, from native-only runs, kept
compressed under ``tools/baselines/reactivity/`` (never shipped: no build or installer script names ``tools``).

Written and read by the two tools that make the digests, never by a tool of its own:

- layer L: ``native_record_identity.py --store capture|compare`` (native only, no Python renderer: the product's
  owner ticks, its route delivers to a recording core, and the native module packs the blocks; ``--stored`` runs
  every run of ``ACCEPTED[mode]`` and, with ``--layers L P``, plays each run's delivery stream for P);
- layer P: ``native_stream_player.py --store capture|compare`` (the delivery stream drawn by the native item alone,
  hashes only, on each API; started by the former per run).

**Layout.** One file per mode and layer, and per backend for P: ``<mode>_L.json.xz``, ``<mode>_P_<api>.json.xz``
(LZMA/xz over one JSON document). The document's ``runs`` are keyed ``<take>|<variant>|<placement>`` (``run_key``),
each with the module that made it (``abi``, ``commit``, ``sha256``) and its take length. A run's columns are one hex
string each, ``DIGEST_BYTES`` per input (BLAKE2b, truncated; an input the native path does not draw holds zeros):

- L: ``record`` (the record the core holds), ``settings`` (the settings JSON the core is given), ``card`` (the card,
  the target sizes and the program variant), ``blocks`` (every pass's packed block, in program order, from the
  module's GPU-free packer) and, for a mode with a geometry arena, ``geometry`` (the arena writes made for the input);
- P: ``hashes`` (each frame's readback); an OpenGL multisampled run also ``repeat`` (a second "before" run, its
  noise floor: OpenGL's multisampled translucent blends differ by a level between identical runs on this driver).

**Compare.** Byte identity on L and on every P run that is single-sampled or on Vulkan. An OpenGL multisampled run is
judged against its stored floor: a frame passes when its hash is either stored run's; the frames that match neither
may number at most twice the floor's (the frames where the two stored runs differ), the guide's 2x margin. The pixel
levels of the guide's rule need the before pixels, which the store does not keep: a run past its floor is a change.
Each run reports its first differing input or frame and the count; a run with a different input count fails.

**Re-baselining** is a lead decision, recorded with its reason in ``reason`` (``--reason``) and in the guide.

**One digest record for either side.** A document names its ``side``: ``native`` (these baselines: what reached the
core) or ``python`` (layer L's cached Python reference, ``native_record_identity.PythonReference``, kept in its
``L_CACHE`` folder, never here: what the Python renderer used), and its ``source_key``: None for native runs, which are
tied to their module per run, or the digest of the Python renderer's sources a python document was made from
(``native_record_identity.l_source_key``; the document's ``drawing`` names the files). ``check`` refuses a
document of the other side or another source key (a stale cache). The columns are any per-input digests a producer
names (``L_COLUMNS`` first, in that order, then the rest by name); ``compare_l`` judges any two such column sets, byte
identity per column with the first differing input and a count.
"""
from __future__ import annotations

import hashlib
import json
import lzma
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STORE = ROOT / "tools" / "baselines" / "reactivity"
FORMAT = 1
DIGEST_BYTES = 8
SIDES = ("native", "python")
ZERO = "00" * DIGEST_BYTES
L_COLUMNS = ("record", "settings", "card", "blocks", "geometry")
#: The guide's margin over the two-run noise floor (OpenGL multisampled frames).
FLOOR_MARGIN = 2

#: The accepted runs per mode: (take, run key of ``conventions_identity.mode_runs``, seconds), all at the rig's own
#: placement. Bubble's acceptance (17 Nov, ``native_core/n5_1_bubble/20261117_rule_a_60s_<take>``): its four 60 s
#: takes on variant a. Extruded Bubble's (28 Nov, from its layer L set ``native_core/n5_6/20261128_l_<take>_<key>``,
#: the lead's cut): each of the three takes 60 s on variant a, and on two songs 30 s each of variant b and the three
#: Choice offers, so every key is stored on two songs.
_EB_TAKES = ("human_heavy1", "nightsolong_acousticsoft1", "ragdoll_quiet_intro_loud_end1")
_EB_OFFER_TAKES = ("human_heavy1", "nightsolong_acousticsoft1")
_EB_OFFERS = (":b", ":extruded_bubble_light_type=0", ":extruded_bubble_emission_geometry=0",
              ":extruded_bubble_lighting_coverage=0")
ACCEPTED: dict[str, tuple[tuple[str, str, float], ...]] = {
    "bubble": tuple((take, "", 60.0) for take in ("ragdoll_quiet_intro_loud_end1", "human_heavy1",
                                                   "nightsolong_acousticsoft1", "anything_mixed2")),
    "extruded_bubble": tuple((take, "", 60.0) for take in _EB_TAKES)
    + tuple((take, run, 30.0) for take in _EB_OFFER_TAKES for run in _EB_OFFERS),
}
#: The backends each mode's P is stored and judged on. Extruded Bubble's OpenGL is multisampled and its two-run floor
#: covers most frames (no judge, ``compare_p``'s ``vacuous``): Vulkan's byte identity is its P judge. Bubble's OpenGL
#: floor is 0 frames, so both are byte identity.
P_APIS: dict[str, tuple[str, ...]] = {"bubble": ("opengl", "vulkan"), "extruded_bubble": ("vulkan",)}


def digest(*parts: bytes | str) -> str:
    """The stored digest of ``parts`` (each length-prefixed, so a boundary cannot move), hex."""
    h = hashlib.blake2b(digest_size=DIGEST_BYTES)
    for part in parts:
        data = part.encode("utf-8") if isinstance(part, str) else bytes(part)
        h.update(len(data).to_bytes(8, "little"))
        h.update(data)
    return h.hexdigest()


def short(full_hex: str | None) -> str:
    """A full pixel hash (the player's sha256) as stored: its first ``DIGEST_BYTES``; an undrawn frame, zeros."""
    return ZERO if not full_hex else str(full_hex)[:2 * DIGEST_BYTES]


def variant_label(run: str) -> str:
    """``conventions_identity.mode_runs``' key suffix as the store names it: "" is a, ":b" b, an offer its key."""
    return "a" if not run else run.lstrip(":")


def run_key(take: str, run: str = "", placement: str = "display") -> str:
    return f"{take}|{variant_label(run)}|{placement}"


def path(mode: str, layer: str, api: str | None = None, store: Path | None = None) -> Path:
    folder = Path(store) if store is not None else STORE
    name = f"{mode}_{layer}" if layer == "L" else f"{mode}_{layer}_{api}"
    return folder / f"{name}.json.xz"


class StaleStore(ValueError):
    """A stored document of another side or source key than the run asks for (a stale cache, or the wrong file)."""


def load(file: Path) -> dict:
    with lzma.open(Path(file), "rt", encoding="utf-8") as stream:
        document = json.load(stream)
    if document.get("format") != FORMAT:
        raise ValueError(f"{file}: stored format {document.get('format')!r}, this tool reads {FORMAT}")
    document.setdefault("side", "native")
    document.setdefault("source_key", None)
    return document


def check(document: dict, *, side: str = "native", source_key: str | None = None) -> dict:
    """``document`` if it is ``side``'s, made from ``source_key``; else ``StaleStore`` (never judged against)."""
    found = (document.get("side", "native"), document.get("source_key"))
    if found != (side, source_key):
        raise StaleStore(f"the store holds side {found[0]!r} from sources {found[1]!r}, "
                         f"this run is side {side!r} from sources {source_key!r}")
    return document


def save(file: Path, document: dict) -> int:
    """Write ``document`` (xz, preset 9 extreme); its size in bytes."""
    file = Path(file)
    file.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(document, sort_keys=True, separators=(",", ":"))
    data = lzma.compress(text.encode("utf-8"), preset=9 | lzma.PRESET_EXTREME)
    temporary = file.with_suffix(file.suffix + ".tmp")
    temporary.write_bytes(data)
    temporary.replace(file)
    return len(data)


def module_identity(info: dict, module_dir: Path | None) -> dict:
    """The module a run was made on: its ABI, the commit its build manifest names, and its pyd's sha256."""
    found = {"abi": info.get("abi")}
    manifest = Path(module_dir) / "remote_build_manifest.json" if module_dir is not None else None
    if manifest is not None and manifest.is_file():
        built = json.loads(manifest.read_text(encoding="utf-8"))
        found["commit"] = built.get("commit")
        found["sha256"] = next((entry.get("sha256") for name, entry in (built.get("files") or {}).items()
                                if name.endswith(".pyd")), None)
    return found


def store_run(file: Path, *, mode: str, layer: str, api: str | None, key: str, entry: dict,
              reason: str | None = None, side: str = "native", source_key: str | None = None) -> int:
    """Put one run into ``file`` (created if missing), replacing a run of the same key; the file's size. A file holds
    one mode, layer, backend, side and source key (``check``)."""
    if side not in SIDES or (side == "python") != (source_key is not None):
        raise ValueError(f"side {side!r} with source key {source_key!r}: a python side needs its sources' key, "
                         "a native side has none")
    file = Path(file)
    document = load(file) if file.is_file() else {"format": FORMAT, "mode": mode, "layer": layer, "api": api,
                                                    "side": side, "source_key": source_key,
                                                    "digest_bytes": DIGEST_BYTES, "runs": {}}
    if document["mode"] != mode or document["layer"] != layer or document.get("api") != api:
        raise ValueError(f"{file} holds {document['mode']} {document['layer']} {document.get('api')}, "
                         f"not {mode} {layer} {api}")
    check(document, side=side, source_key=source_key)
    entry = dict(entry, stored=time.strftime("%Y-%m-%d %H:%M:%S"))
    if reason:
        entry["reason"] = reason
    document["runs"][key] = entry
    return save(file, document)


def split(column: str) -> list[str]:
    width = 2 * DIGEST_BYTES
    return [column[i:i + width] for i in range(0, len(column), width)]


def _first_and_count(old: list[str], new: list[str]) -> tuple[int | None, int]:
    differing = [i for i, (a, b) in enumerate(zip(old, new)) if a != b]
    return (differing[0] if differing else None), len(differing)


def column_names(*column_sets) -> list[str]:
    """Every column named in ``column_sets``: ``L_COLUMNS`` first, in their order, then the rest by name."""
    names = set().union(*(set(c) for c in column_sets))
    return [n for n in L_COLUMNS if n in names] + sorted(names - set(L_COLUMNS))


def compare_l(stored: dict, columns: dict[str, list[str]]) -> dict:
    """A run's per-input columns against a stored run's (either side's): byte identity on every column either names;
    a column only one names differs at every input."""
    inputs = int(stored["inputs"])
    counts = {name: len(values) for name, values in columns.items()}
    result: dict = {"inputs": [inputs, max(counts.values(), default=0)], "columns": {}}
    differing: set[int] = set()
    for name in column_names(stored["columns"], columns):
        old = split(stored["columns"].get(name, ""))
        new = list(columns.get(name, ()))
        first, count = _first_and_count(old, new)
        if len(old) != len(new):
            count += abs(len(old) - len(new))
            first = min(len(old), len(new)) if first is None else first
        result["columns"][name] = {"first": first, "count": count}
        differing.update(i for i, (a, b) in enumerate(zip(old, new)) if a != b)
        if len(old) != len(new):
            differing.update(range(min(len(old), len(new)), max(len(old), len(new))))
    result["first_differing_input"] = min(differing) if differing else None
    result["differing_inputs"] = len(differing)
    result["identical"] = not differing and inputs == result["inputs"][1] and inputs > 0
    return result


def compare_p(stored: dict, hashes: list[str]) -> dict:
    """A native-only layer P run's frame hashes against its stored run: byte identity, or for an OpenGL
    multisampled run (``repeat`` stored) the two-run floor with the guide's margin."""
    old = split(stored["hashes"])
    new = [short(h) if h is None or len(h) != 2 * DIGEST_BYTES else h for h in hashes]
    repeat = split(stored["repeat"]) if stored.get("repeat") else None
    result: dict = {"frames": [len(old), len(new)], "rule": "byte identity" if repeat is None else "noise floor"}
    if repeat is None:
        differing = [i for i, (a, b) in enumerate(zip(old, new)) if a != b]
        result.update(first_differing_frame=differing[0] if differing else None, differing_frames=len(differing))
        result["pass"] = not differing and len(old) == len(new) and any(h != ZERO for h in new)
        return result
    floor = sum(1 for a, b in zip(old, repeat) if a != b)
    outside = [i for i, (a, b, c) in enumerate(zip(old, repeat, new)) if c != a and c != b]
    differing = [i for i, (a, c) in enumerate(zip(old, new)) if a != c]
    result.update(floor_frames=floor, allowed=FLOOR_MARGIN * floor, outside_floor=len(outside),
                  first_outside_frame=outside[0] if outside else None, differing_frames=len(differing),
                  first_differing_frame=differing[0] if differing else None)
    result["pass"] = (len(outside) <= FLOOR_MARGIN * floor and len(old) == len(new)
                      and any(h != ZERO for h in new))
    # A floor whose margin covers every frame cannot fail: such a run is no judge (Vulkan's byte identity is).
    result["vacuous"] = FLOOR_MARGIN * floor >= len(old)
    return result


def vacuous(stored_p: dict) -> bool:
    """A stored OpenGL multisampled P run whose margin over its two-run floor covers every frame: it cannot fail, so
    it judges nothing (``compare_p``'s ``vacuous``)."""
    if not stored_p.get("repeat"):
        return False
    old = split(stored_p["hashes"])
    floor = sum(1 for a, b in zip(old, split(stored_p["repeat"])) if a != b)
    return FLOOR_MARGIN * floor >= len(old)


#: A stored-baseline invocation estimated past this needs ``full`` (``--full``): the whole set runs once, at the end
#: of an optimisation pass; a check during one is one take the change can touch.
FULL_LIMIT_S = 600.0


class Refused(ValueError):
    """A stored-baseline invocation the tools will not start; its message says why and what to run instead."""


class NoJudge(Refused):
    """A run that cannot judge anything: a backend outside the mode's ``P_APIS``, or a stored floor run that is
    ``vacuous``."""


class TooCostly(Refused):
    """Past ``FULL_LIMIT_S`` (or of unknown cost) without ``full``."""


def _stored_runs(file: Path) -> dict:
    return check(load(file))["runs"] if Path(file).is_file() else {}


def refuse_unjudged(mode: str, action: str, keys, apis, store: Path | None = None) -> None:
    """``NoJudge`` for a P backend the mode is not judged on, or (compare) a stored run on it that is ``vacuous``."""
    judged = P_APIS.get(mode, ())
    for api in apis:
        if api not in judged:
            raise NoJudge(f"{mode}'s {api} P cannot judge a change (its runs are judged on {', '.join(judged)}): "
                          f"run P on --apis {' '.join(judged)}")
        if action == "compare":
            stored = _stored_runs(path(mode, "P", api, store))
            for key in keys:
                if key in stored and vacuous(stored[key]):
                    raise NoJudge(f"{mode} {key} {api}: its stored two-run floor covers every frame, so it cannot "
                                  "fail: not run")


def estimate(mode: str, action: str, runs, layers, apis, store: Path | None = None) -> dict:
    """Each run's estimated seconds from the measured times stored with its baselines (``wall_s``: its native-only L
    run, which every invocation makes, and one P draw per backend; a capture draws OpenGL twice). A run not stored is
    estimated at the mode's measured rate per take second; ``total_s`` None when the store has nothing to go by."""
    files = {"L": _stored_runs(path(mode, "L", store=store))}
    if "P" in layers:
        files.update({api: _stored_runs(path(mode, "P", api, store)) for api in apis})

    def rate(stored: dict) -> float | None:
        timed = [(r["wall_s"], r.get("seconds")) for r in stored.values() if r.get("wall_s") and r.get("seconds")]
        return sum(w for w, _s in timed) / sum(s for _w, s in timed) if timed else None

    rates = {name: rate(stored) for name, stored in files.items()}
    plan: dict = {"mode": mode, "action": action, "layers": list(layers), "apis": list(apis) if "P" in layers else [],
                  "runs": [], "total_s": 0.0, "limit_s": FULL_LIMIT_S}
    for take, run, seconds in runs:
        key = run_key(take, run)
        parts: dict = {}
        for name, stored in files.items():
            measured = (stored.get(key) or {}).get("wall_s")
            if measured is None and rates[name] is not None:
                measured = rates[name] * float(seconds)
            draws = 2 if action == "capture" and name == "opengl" else 1
            parts[name] = None if measured is None else round(draws * float(measured), 1)
        total = None if None in parts.values() else round(sum(parts.values()), 1)
        plan["runs"].append({"key": key, "take": take, "run": run, "seconds": seconds, "parts_s": parts,
                             "total_s": total})
        plan["total_s"] = None if total is None or plan["total_s"] is None else round(plan["total_s"] + total, 1)
    return plan


def describe(plan: dict) -> str:
    """The runs an invocation will make and their estimated minutes."""
    lines = [f"[BASELINE] {plan['mode']} {plan['action']} {'+'.join(plan['layers'])}"
             + (f" on {', '.join(plan['apis'])}" if plan["apis"] else "") + f": {len(plan['runs'])} runs, "
             + ("cost unknown (nothing measured is stored)" if plan["total_s"] is None
                else f"about {plan['total_s'] / 60:.1f} min")]
    for entry in plan["runs"]:
        minutes = "unknown" if entry["total_s"] is None else f"{entry['total_s'] / 60:.1f} min"
        lines.append(f"  {entry['key']} ({entry['seconds']:g} s): {minutes} "
                     + json.dumps({k: v for k, v in entry["parts_s"].items()}))
    return "\n".join(lines)


def scoped_command(plan: dict) -> str:
    """The cheapest check of ``plan``'s runs: its least costly run, layer L only (the default during an
    optimisation)."""
    known = [e for e in plan["runs"] if e["parts_s"].get("L") is not None] or plan["runs"]
    entry = min(known, key=lambda e: e["parts_s"].get("L") or 0.0)
    command = (f"python tools/visualizer_replay/native_record_identity.py --mode {plan['mode']} "
               f"--recording {entry['take']}" + (f" --run {entry['run']}" if entry["run"] else "")
               + f" --seconds {entry['seconds']:g} --store {plan['action']} --layers L --out <evidence folder>")
    cost = entry["parts_s"].get("L")
    return command + ("" if cost is None else f"  (about {cost / 60:.1f} min)")


def guard(mode: str, action: str, runs, layers, apis, store: Path | None = None, full: bool = False) -> dict:
    """The plan of an invocation (``estimate``), refused before anything runs: ``NoJudge`` for a run that cannot
    judge, ``TooCostly`` past ``FULL_LIMIT_S`` or of unknown cost without ``full`` (naming the scoped command)."""
    runs = tuple(runs)
    if "P" in layers:
        refuse_unjudged(mode, action, [run_key(take, run) for take, run, _s in runs], apis, store)
    plan = estimate(mode, action, runs, layers, apis, store)
    total = plan["total_s"]
    if not full and (total is None or total > FULL_LIMIT_S):
        why = ("its cost is unknown (no measured run is stored)" if total is None
               else f"it is estimated at {total / 60:.1f} min, past {FULL_LIMIT_S / 60:.0f} min")
        raise TooCostly(f"{describe(plan)}\n[BASELINE] refused: {why}; the full set runs once, at the end of an "
                        f"optimisation pass, with --full. The scoped check:\n  {scoped_command(plan)}")
    return plan


def sizes(store: Path | None = None) -> dict[str, int]:
    """Every stored file's size in bytes."""
    folder = Path(store) if store is not None else STORE
    return {file.name: file.stat().st_size for file in sorted(folder.glob("*.json.xz"))}


__all__ = ["ACCEPTED", "DIGEST_BYTES", "FLOOR_MARGIN", "FULL_LIMIT_S", "L_COLUMNS", "NoJudge", "P_APIS", "Refused",
           "SIDES", "STORE", "StaleStore", "TooCostly", "check", "column_names", "compare_l", "compare_p", "describe",
           "digest", "estimate", "guard", "load", "module_identity", "path", "refuse_unjudged", "run_key", "save",
           "scoped_command", "short", "sizes", "split", "store_run", "vacuous", "variant_label"]
