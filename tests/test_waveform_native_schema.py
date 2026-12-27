"""Waveform Ribbon's native schema (N5.4; ``core.visualizer_engine.waveform_native_schema``): one field per pass-file
member the frame decides, holding ``waveform_pass_values``'s value; the card's members are the settings'; the streams
and counts as the draws read them; a frame without a framed view is refused. Test-owned frames only."""
from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

from tests.test_waveform_pulse_rim import _settled, _state


def _logical(state):
    return SimpleNamespace(mode_id="waveform_ribbon", mode_state=state)


def _frame_state():
    values, configuration, _model, snapshot = _settled(floor_give=.6, strands_enabled=True)
    return replace(_state(values, configuration, snapshot), framed_view=(1.6, 1.0, 1.0))


@pytest.mark.parametrize(('value', 'expected'), [
    (3, (3.0,)),
    (np.float32(2.5), (2.5,)),
    ((), ()),
    ([True, np.int32(8)], (1.0, 8.0)),
    ((1, [2.5, np.array([[3, 4], [5, 6]])]), (1.0, 2.5, 3.0, 4.0, 5.0, 6.0)),
])
def test_numeric_fields_flatten_scalars_and_nested_sequences_in_order(value, expected):
    from core.visualizer_engine.waveform_native_schema import flat_numbers

    assert flat_numbers(value) == expected


@pytest.mark.parametrize('value', [b'1234', bytearray(b'1234'), [b'1234']])
def test_numeric_fields_refuse_byte_payloads(value):
    from core.visualizer_engine.native_schema import NativeSchemaError
    from core.visualizer_engine.waveform_native_schema import flat_numbers

    with pytest.raises(NativeSchemaError, match='not bytes'):
        flat_numbers(value)


@pytest.mark.parametrize(('member', 'value'), [
    ('uFloor', (1, 2, 3)),
    ('uFloor', (1, 2, float('nan'), 4)),
    ('uFloor', (1, 2, float('inf'), 4)),
    ('uFogLit', -1),
    ('uFogLit', 0.5),
    ('uFogLit', 1 << 31),
])
def test_project_preserves_numeric_count_finite_and_integer_range_checks(monkeypatch, member, value):
    from core.visualizer_engine import waveform_native_schema as schema
    from core.visualizer_engine.native_schema import NativeSchemaError
    from rendering.quick.visualizer.implementations import waveform_ribbon

    monkeypatch.setattr(waveform_ribbon, 'waveform_pass_values', lambda *_: ({'floor': {member: value}}, {}))
    with pytest.raises(NativeSchemaError):
        schema.project(_logical(SimpleNamespace(framed_view=(1, 1, 1))))


def test_the_fields_are_the_pass_files_members_but_the_cards():
    from core.visualizer_engine import waveform_native_schema as schema
    from rendering.gl_programs.waveform_shader_files import member_name, pass_numbers

    expected = {member_name(pass_id, member): numbers for pass_id, members in pass_numbers().items()
                for member, numbers in members.items()}
    # Each field holds its member's numbers: an f64x4 field four per element, an f64 or u32 field one.
    record = {name: count * (4 if kind == "f64x4" else 1) for name, kind, count in schema.MEMBER_ENTRIES}
    # A core member (the core fills it itself) is neither a field nor a setting.
    assert set(record) == set(expected) - schema.SETTINGS_MEMBERS - schema.CORE_MEMBERS
    assert schema.CORE_MEMBERS <= set(expected)
    assert all(record[name] == expected[name] for name in record)
    # The kinds follow the member types the core fills (an int member u32 under its range rule).
    from rendering.gl_programs.waveform_shader_files import pass_types

    types = {member_name(pass_id, member): kind for pass_id, members in pass_types().items()
             for member, kind in members.items()}
    kinds = {name: kind for name, kind, _count in schema.MEMBER_ENTRIES}
    assert all((kinds[name] == "f64x4") == types[name].startswith("vec4") for name in kinds)
    assert all((kinds[name] == "u32") == types[name].startswith(("int", "ivec")) for name in kinds)
    checked = {name for name, rule, _limit in schema.FIELD_CHECKS if rule == "at_most"}
    assert {name for name, kind in kinds.items() if kind == "u32"} <= checked
    assert schema.SETTINGS_MEMBERS <= set(expected)
    assert schema.LAYOUT.size % 16 == 0 and schema.LAYOUT.size <= (1 << 21)


def test_the_record_holds_the_pass_values_streams_and_counts():
    from core.visualizer_engine import waveform_native_schema as schema
    from rendering.gl_programs.waveform_shader_files import member_name
    from rendering.quick.visualizer.implementations.waveform_ribbon import waveform_pass_values

    state = _frame_state()
    decoded = schema.decode(schema.encode(_logical(state)))
    from rendering.gl_programs.waveform_shader_files import pass_numbers

    passes, counts = waveform_pass_values(state, (1, 1))
    blocks = pass_numbers()
    for pass_id, members in passes.items():
        for member, value in members.items():
            name = member_name(pass_id, member)
            if name in schema.SETTINGS_MEMBERS or member not in blocks[pass_id]:
                continue                 # a card member, or a sampler's unit the Python draw sets beside its block
            got = np.atleast_1d(np.asarray(decoded[name], float)).ravel()
            want = np.asarray(schema.flat_numbers(value), float)
            np.testing.assert_array_equal(got, want, err_msg=name)
    assert decoded["ribbon_knots"][:len(state.packet.payload)] == state.packet.payload
    assert decoded["ribbon_knot_floats"] == len(state.packet.payload) // 4
    assert decoded["ribbon_pulse_floats"] == len(state.pulse) // 4
    assert decoded["ribbon_instances"] == state.packet.instances
    assert decoded["ribbon_vertices"] == counts["ribbon_vertices"] > 0
    assert decoded["give_groups"] == -(-counts["give_samples"] // 64) > 0
    assert decoded["u_hdr_exposure"] == state.scene.exposure
    # Negative control: another frame's record differs in its per-frame members.
    later = replace(state, time=state.time + .5)
    age = member_name("medium", "uAtmosphereMotion")
    assert schema.decode(schema.encode(_logical(later)))[age] != decoded[age]


def test_a_frame_with_no_ribbon_yet_encodes():
    """Layer L's first run: the record is encoded for every frame, and the first frames carry an empty packet (no
    ribbon yet); its continuation bounds are empty and it encodes with no ribbon drawn."""
    from core.ribbon_packet import RibbonPacket
    from core.visualizer_engine import waveform_native_schema as schema

    state = _frame_state()
    empty = replace(state, packet=RibbonPacket(b"", 0, 0, state.packet.world_origin, state.packet.coordinate_origin))
    decoded = schema.decode(schema.encode(_logical(empty)))
    assert int(np.asarray(decoded["ribbon_instances"]).ravel()[0]) == 0
    # Negative controls: the reshape the bounds used to do on an empty packet raises, and a packet claiming a ribbon
    # it does not hold is still refused (by the frame's own contract).
    with pytest.raises(ValueError):
        np.frombuffer(b"", np.float32).reshape(0, -1, 4)
    with pytest.raises(ValueError):
        replace(state, packet=RibbonPacket(b"", 1, 0, state.packet.world_origin, state.packet.coordinate_origin))


def test_a_frame_without_its_framed_view_is_refused():
    from core.visualizer_engine import waveform_native_schema as schema
    from core.visualizer_engine.native_schema import NativeSchemaError

    with pytest.raises(NativeSchemaError):
        schema.encode(_logical(replace(_frame_state(), framed_view=())))


def test_the_floor_cache_key_is_a_pure_function_of_its_inputs():
    """8.W: the floor cache's key (ABI 60) holds across frames of a still camera and changes with the camera, the
    floor's tile and its maps (its pass then draws again); it is the record's own field. Off (Auto-Zoom's zoom moving
    the projection, Follow Pulse's truck moving the eye, or the yielding floor moving the hit) the key holds at 0 and
    the floor does not read the cache."""
    from core.visualizer_engine import waveform_native_schema as schema
    from rendering.gl_programs.waveform_shader_files import member_name

    switch = member_name("floor", "uFloorCache")
    given = _frame_state()                     # the yielding floor on
    assert schema.project(_logical(given))["floor_cache_key"] == 0 == schema.project(_logical(given))[switch]
    values, configuration, _model, snapshot = _settled(floor_give=0., strands_enabled=True)
    state = replace(_state(values, configuration, snapshot), framed_view=(1.6, 1.0, 1.0), zoom=1.0)
    decoded = schema.decode(schema.encode(_logical(state)))
    key = decoded["floor_cache_key"]
    assert key != 0 and decoded[switch] == 1
    zoomed = schema.project(_logical(replace(state, zoom=1.02)))
    assert zoomed["floor_cache_key"] == 0 == zoomed[switch]
    # The truck alone (the zoom exactly 1) turns it off too: the gate reads the truck, not only the zoom.
    trucked = schema.project(_logical(replace(state, zoom=1.0, truck=.5)))
    assert trucked["floor_cache_key"] == 0 == trucked[switch]
    assert key == schema.project(_logical(replace(state, time=state.time + .5)))["floor_cache_key"]
    floor = state.scene.floor
    for changed in (replace(state, framed_view=(1.2, 1.0, 1.0)),
                    replace(state, scene=replace(state.scene, floor=replace(floor, tile=floor.tile * 1.5))),
                    replace(state, scene=replace(state.scene, floor=replace(floor, albedo=floor.albedo + "?")))):
        assert schema.project(_logical(changed))["floor_cache_key"] != key
    # Negative control: a value the cache does not read (the reflection gain) keeps the key.
    unread = replace(state, scene=replace(state.scene, floor=replace(floor, reflection=floor.reflection * 2)))
    assert schema.project(_logical(unread))["floor_cache_key"] == key


def _switched(text, on):
    """``text`` as its compiler sees it with the names ``on`` defined: each ``#ifdef`` and ``#ifndef`` of ours resolved, any
    other condition kept with both its sides."""
    import re

    kept, open_ = [], []                       # each open condition: its line is kept, which side of it is compiled
    for line in text.splitlines(keepends=True):
        word = line.split()[:2] if line.lstrip().startswith("#") else []
        if word and word[0] in ("#ifdef", "#ifndef") and re.match(r"SRPSS_", word[1]):
            open_.append([False, (word[1] in on) == (word[0] == "#ifdef")])
            continue
        if word and word[0].startswith("#if"):
            open_.append([True, True])
        elif word and word[0] == "#else" and not open_[-1][0]:
            open_[-1][1] = not open_[-1][1]
            continue
        elif word and word[0] == "#endif" and not open_.pop()[0]:
            continue
        if all(compiled for _whole, compiled in open_):
            kept.append(line)
    assert not open_
    return "".join(kept)


def _floor_cache_reads(fragment, file="waveform_floor_cache.frag", write="vec3 cache="):
    """Every uniform a floor cache's program (``file``) reads on its way to its write, in the floor's main and in every
    helper it calls, followed transitively."""
    import re

    from rendering.gl_programs.waveform_shader_files import FILE_DEFINES

    text = _switched(fragment, FILE_DEFINES[file])

    def body(name):
        match = re.search(r"\n\s*\w+\s+" + name + r"\s*\([^)]*\)\s*\{", text)
        if match is None:
            return None
        depth, i = 0, match.end() - 1
        for j in range(i, len(text)):
            depth += {"{": 1, "}": -1}.get(text[j], 0)
            if depth == 0:
                return text[i:j]
        raise AssertionError(name)

    # The pass's own code: the floor's main from its start through the cache's write (its `return`).
    start = text.index("void main() {") + len("void main() {")
    path = text[start:text.index("return;", text.index(write, start))]
    # Gated: the cache is off (never read) while the yielding floor is on (uFloorGive.y > 0), so its helpers' values
    # need no key.
    gated = {"floorGiveGradient", "floorGiveDepth"}
    seen, pending = {"main"}, [path]
    while pending:
        chunk = pending.pop()
        for name in set(re.findall(r"\b([A-Za-z_]\w*)\s*\(", chunk)) - seen - gated:
            seen.add(name)
            found = body(name)
            if found is not None:
                pending.append(found)
    return set(re.findall(r"\bu[A-Z]\w*\b|\bu_target_px\b", path + "".join(body(n) or "" for n in seen - {"main"})))


#: What the cache's pass reads that needs no key, and why.
_FLOOR_CACHE_NEEDS_NONE = {
    "uViewport", "u_target_px",        # a content size or allocation change redraws the target in the core
    "uSpecMode",                       # the gate itself (the cache variant's `cached` is constant false)
    "uAlbedo", "uSlope", "uRoughness",  # the maps: keyed by their paths (fixed assets; see floor_cache_key)
    "uCacheRise",                      # the cache's own output: FLOOR_CACHE_READ is 0.0 in the program that writes it
}


def test_the_floor_cache_key_covers_every_value_its_pass_reads():
    """8.W (audit): every uniform the floor cache's program reads is in its key (``FLOOR_CACHE_INPUTS``) or named above
    with why it needs none, so a shader edit that reads a new value cannot leave a kept cache stale. What the program
    leaves out by its own switches (the water, which moves) is not read."""
    from core.visualizer_engine import waveform_native_schema as schema
    from rendering.gl_programs.waveform_ribbon import FLOOR_FRAGMENT

    read = _floor_cache_reads(FLOOR_FRAGMENT)
    keyed = {member for member, _components in schema.FLOOR_CACHE_INPUTS}
    assert read - keyed - _FLOOR_CACHE_NEEDS_NONE == set(), read - keyed - _FLOOR_CACHE_NEEDS_NONE
    assert keyed <= read | {"uMvp"}        # uMvp: the hit's depth only; keyed, never stale
    # The pre-pass's cache holds by the same key: it may read nothing that key leaves out.
    beside_it = _floor_cache_reads(FLOOR_FRAGMENT, "waveform_floor_prepass_cache.frag", "KeptSlopeX=")
    assert {"uSlope", "uRoughness"} <= beside_it and beside_it - keyed - _FLOOR_CACHE_NEEDS_NONE == set(), beside_it
    # Negative controls: the water's reads let into the cache's program, and one on the side it alone compiles.
    guard, other = "#ifndef SRPSS_NO_WATER\n", "#else\n    const bool puddled=false;"
    main = FLOOR_FRAGMENT.index("void main() {")
    assert FLOOR_FRAGMENT.count(guard, main) == 1 == FLOOR_FRAGMENT.count(other, main)
    unguarded = FLOOR_FRAGMENT[:main] + FLOOR_FRAGMENT[main:].replace(guard, "#ifndef SRPSS_NEVER_DEFINED\n")
    assert _floor_cache_reads(unguarded) - keyed - _FLOOR_CACHE_NEEDS_NONE == {"uPuddles", "uRippleDrift"}
    beside = FLOOR_FRAGMENT.replace(other, other + " float now=uRippleDrift.x;")
    assert _floor_cache_reads(beside) - keyed - _FLOOR_CACHE_NEEDS_NONE == {"uRippleDrift"}
