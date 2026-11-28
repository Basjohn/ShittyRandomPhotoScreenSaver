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
core) or ``python`` (the later cache of layer L's Python reference, ``Current_Plan.md``'s "Tooling (before Neon Lake's
L...)" box: what the Python renderer used), and its ``source_key``: None for native runs, which are tied to their
module per run, or the digest of the Python renderer's sources a python document was made from. ``check`` refuses a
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
#: takes on variant a. Extruded Bubble's layer L set (28 Nov, ``native_core/n5_6/20261128_l_<take>_<key>``): each base
#: take 60 s on variant a, and 30 s each of variant b and the three Choice offers.
_EB_TAKES = ("human_heavy1", "nightsolong_acousticsoft1", "ragdoll_quiet_intro_loud_end1")
_EB_OFFERS = (":b", ":extruded_bubble_light_type=0", ":extruded_bubble_emission_geometry=0",
              ":extruded_bubble_lighting_coverage=0")
ACCEPTED: dict[str, tuple[tuple[str, str, float], ...]] = {
    "bubble": tuple((take, "", 60.0) for take in ("ragdoll_quiet_intro_loud_end1", "human_heavy1",
                                                   "nightsolong_acousticsoft1", "anything_mixed2")),
    "extruded_bubble": tuple((take, "", 60.0) for take in _EB_TAKES)
    + tuple((take, run, 30.0) for take in _EB_TAKES for run in _EB_OFFERS),
}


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


def sizes(store: Path | None = None) -> dict[str, int]:
    """Every stored file's size in bytes."""
    folder = Path(store) if store is not None else STORE
    return {file.name: file.stat().st_size for file in sorted(folder.glob("*.json.xz"))}


__all__ = ["ACCEPTED", "DIGEST_BYTES", "FLOOR_MARGIN", "L_COLUMNS", "SIDES", "STORE", "StaleStore", "check",
           "column_names", "compare_l", "compare_p", "digest", "load", "module_identity", "path", "run_key", "save",
           "short", "sizes", "split", "store_run", "variant_label"]
