"""The stored reactivity baselines (``tools/visualizer_replay/reactivity_store.py``; the proof guide's section 6): the
store's format and its two judgments, and layer L's native-only digests (``native_record_identity.run(native_only=True)``:
no Python renderer) on the shipped Studio clip's 5.5 s. The module-backed tests need the built native core (its GPU-free
block packer) and skip without it.

Controls (run and seen failing): one input's digest changed, a frame count changed, a frame outside the OpenGL noise
floor's margin, and a dropped frame at one input of a native-only run, each caught by the compare.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from rendering.native import loader
from tools.visualizer_replay import reactivity_store as rs

ROOT = Path(__file__).resolve().parents[1]
MODULE_DIR = ROOT / "release" / "native_module"
BUILT = (MODULE_DIR / f"{loader.MODULE_NAME}.pyd").is_file()
AT = 100

needs_module = pytest.mark.skipif(
    not BUILT, reason=f"the native core is not built in this checkout: no release/native_module/{loader.MODULE_NAME}.pyd")


def _column(count: int, seed: str) -> list[str]:
    return [rs.digest(seed, str(i)) for i in range(count)]


def _l_entry(columns: dict[str, list[str]]) -> dict:
    return {"inputs": len(next(iter(columns.values()))),
            "columns": {name: "".join(values) for name, values in columns.items()}}


def test_a_stored_run_survives_the_file_and_keys_by_take_variant_and_placement(tmp_path):
    file = rs.path("bubble", "L", store=tmp_path)
    columns = {"record": _column(40, "r"), "settings": [rs.digest("s")] * 40}
    size = rs.store_run(file, mode="bubble", layer="L", api=None, key=rs.run_key("take", ":b"),
                        entry=_l_entry(columns), reason="first baseline")
    assert size == file.stat().st_size and file.name == "bubble_L.json.xz"
    stored = rs.load(file)
    assert stored["mode"] == "bubble" and stored["digest_bytes"] == rs.DIGEST_BYTES
    run = stored["runs"]["take|b|display"]
    assert run["reason"] == "first baseline" and rs.split(run["columns"]["record"]) == columns["record"]
    # A file holds one mode, layer and backend.
    with pytest.raises(ValueError):
        rs.store_run(file, mode="extruded_bubble", layer="L", api=None, key="k", entry=_l_entry(columns))
    assert rs.path("bubble", "P", "vulkan", tmp_path).name == "bubble_P_vulkan.json.xz"


def test_layer_l_is_byte_identity_with_the_first_differing_input_and_a_count():
    columns = {"record": _column(50, "r"), "blocks": _column(50, "b")}
    stored = _l_entry(columns)
    assert rs.compare_l(stored, columns)["identical"]
    # Control: one input's block digest changed is caught there and nowhere else.
    changed = {**columns, "blocks": list(columns["blocks"])}
    changed["blocks"][17] = rs.digest("other")
    result = rs.compare_l(stored, changed)
    assert not result["identical"] and result["first_differing_input"] == 17 and result["differing_inputs"] == 1
    assert result["columns"]["blocks"] == {"first": 17, "count": 1} and result["columns"]["record"]["count"] == 0
    # Control: a run with an input fewer fails even where every digest it has is equal.
    shorter = {name: values[:-1] for name, values in columns.items()}
    result = rs.compare_l(stored, shorter)
    assert not result["identical"] and result["first_differing_input"] == 49


def test_layer_p_is_byte_identity_unless_a_noise_floor_is_stored():
    hashes = _column(30, "p")
    stored = {"hashes": "".join(hashes)}
    assert rs.compare_p(stored, hashes)["pass"]
    moved = list(hashes)
    moved[5] = rs.digest("x")
    result = rs.compare_p(stored, moved)
    assert not result["pass"] and result["first_differing_frame"] == 5 and result["differing_frames"] == 1
    # Full sha256 hashes (the player's) are judged by their stored prefix.
    assert rs.compare_p(stored, [h + "ff" * 24 for h in hashes])["pass"]


def test_an_opengl_multisampled_run_is_judged_against_twice_its_two_run_floor():
    hashes = _column(40, "p")
    repeat = list(hashes)
    repeat[3] = rs.digest("noise", "3")                     # the floor: one frame differs between the two before runs
    stored = {"hashes": "".join(hashes), "repeat": "".join(repeat)}
    # A frame equal to either stored run passes; two frames matching neither are within twice the floor.
    after = list(repeat)
    after[10], after[20] = rs.digest("noise", "10"), rs.digest("noise", "20")
    result = rs.compare_p(stored, after)
    assert result["pass"] and result["floor_frames"] == 1 and result["outside_floor"] == 2 and result["allowed"] == 2
    assert not result["vacuous"]
    # A floor whose margin covers every frame cannot fail, and says so.
    noisy = {"hashes": "".join(hashes), "repeat": "".join(_column(40, "q"))}
    assert rs.compare_p(noisy, _column(40, "z"))["vacuous"]
    # Control: a third frame outside both stored runs passes the margin.
    after[30] = rs.digest("noise", "30")
    result = rs.compare_p(stored, after)
    assert not result["pass"] and result["first_outside_frame"] == 10 and result["outside_floor"] == 3
    # A floor of zero admits nothing.
    assert not rs.compare_p({"hashes": "".join(hashes), "repeat": "".join(hashes)}, moved_one(hashes))["pass"]


def moved_one(hashes: list[str]) -> list[str]:
    out = list(hashes)
    out[0] = rs.digest("moved")
    return out


def test_one_record_serves_either_side_and_a_stale_or_other_side_store_is_refused(tmp_path):
    columns = {"record": _column(12, "r"), "blocks_read": _column(12, "b")}       # a producer's own column name
    native = rs.path("bubble", "L", store=tmp_path)
    rs.store_run(native, mode="bubble", layer="L", api=None, key="k", entry=_l_entry(columns))
    assert rs.check(rs.load(native))["side"] == "native"
    cache = rs.path("bubble", "L", store=tmp_path / "python")
    rs.store_run(cache, mode="bubble", layer="L", api=None, key="k", entry=_l_entry(columns), side="python",
                 source_key="sources-1")
    stored = rs.check(rs.load(cache), side="python", source_key="sources-1")["runs"]["k"]
    assert rs.compare_l(stored, columns)["identical"]
    # Controls: changed Python sources (a stale cache) and the other side's file are refused, never judged against.
    with pytest.raises(rs.StaleStore):
        rs.check(rs.load(cache), side="python", source_key="sources-2")
    with pytest.raises(rs.StaleStore):
        rs.check(rs.load(cache))
    with pytest.raises(rs.StaleStore):
        rs.store_run(cache, mode="bubble", layer="L", api=None, key="k2", entry=_l_entry(columns), side="python",
                     source_key="sources-2")
    with pytest.raises(ValueError):
        rs.store_run(native, mode="bubble", layer="L", api=None, key="k", entry=_l_entry(columns), side="python")
    # A column only one side names differs at every input.
    result = rs.compare_l(stored, {"record": columns["record"]})
    assert not result["identical"] and result["columns"]["blocks_read"]["count"] == 12


def test_every_accepted_run_has_a_distinct_key():
    for mode, runs in rs.ACCEPTED.items():
        keys = [rs.run_key(take, run) for take, run, _seconds in runs]
        assert runs and len(set(keys)) == len(keys), mode


@needs_module
@pytest.mark.parametrize("mode", ["bubble", "extruded_bubble"])
def test_a_native_only_run_is_repeatable_and_a_dropped_frame_is_caught_at_its_input(qt_app, mode):
    from tools.visualizer_replay import native_record_identity as layer_l

    def native(controls=()):
        return layer_l.run(mode, seconds=5.5, module_dir=MODULE_DIR, native_only=True, controls=tuple(controls))

    first = native()
    assert first["identical"] is None and first["complete"]           # nothing compared in the run itself
    assert "coverage" not in first                                    # no Python side was drawn
    digests = first["digests"]
    assert set(digests["columns"]) == set(rs.L_COLUMNS) - ({"geometry"} if mode == "bubble" else set())
    drawn = sum(1 for value in rs.split(digests["columns"]["record"]) if value != rs.ZERO)
    halves = first["halves"]
    assert drawn == sum(halves[name]["compared"] for name in halves) > 0
    again = native()
    result = rs.compare_l(digests, {name: rs.split(value) for name, value in again["digests"]["columns"].items()})
    assert result["identical"], result
    dropped = native([("drop", AT)])
    applied = dropped["controls_applied"]["drop"]
    result = rs.compare_l(digests, {name: rs.split(value) for name, value in dropped["digests"]["columns"].items()})
    assert not result["identical"] and result["first_differing_input"] == applied >= AT
    assert result["columns"]["record"]["first"] == applied
