"""Actual route resource capture/replay seams; no native module, GPU, authored defaults or synthetic resource factory."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from rendering.native.mode import MeshAttribute, RecordLayout
from tools.visualizer_replay import native_record_identity as identity
from tools.visualizer_replay import native_stream_resources as resources


class Item:
    def __init__(self):
        self.calls = []

    def mesh(self, name, data, layout, **kwargs):
        self.calls.append(("mesh", name, data, layout.declaration(), kwargs))

    def texture(self, name, data, size, **kwargs):
        self.calls.append(("texture", name, data, size, kwargs))

    def remove_mesh(self, name):
        self.calls.append(("remove_mesh", name))

    def remove_texture(self, name):
        self.calls.append(("remove_texture", name))


def _read(folder):
    from tools.visualizer_replay.native_stream_player import read_deliveries

    header, rows, _ = read_deliveries(folder)
    return header, rows, resources.ResourceReplay(folder, header, rows)


def _native(drawn=False, owner=1):
    return {"drawn": drawn, "resource_owner": owner, "record": b"record", "settings": {}, "card": {}, "sizes": {},
            "programs": {str(owner): 1}}


def _layout():
    return RecordLayout(16, (MeshAttribute("position", 3, 0), MeshAttribute("weight", 1, 12)))


def test_capture_actual_calls_in_order_including_undrawn_and_instance_data(tmp_path):
    stream = identity.DeliveryStream(tmp_path, "shockwave_grid")
    core = identity._Core(stream.resources.record)
    item = core.mode(None)
    declaration = _layout()
    item.mesh("terrain", bytes(range(32)), declaration, instances=bytes(range(16)),
              instance_layout=declaration, storage=True)
    item.texture("height", bytes(16), (1, 1), format="rgba32f", in_frame=True)
    item.remove_mesh("terrain")
    item.mesh("terrain", bytes(range(16)), declaration)
    stream.add(0, _native())
    stream.add(1, _native(True))
    stream.close()
    header, rows, replay = _read(tmp_path)
    assert header["format"] == 3 and not rows[0]["drawn"]
    assert [v["op"] for v in rows[0]["resources"]] == ["mesh", "texture", "remove_mesh", "mesh"]
    actual = Item()
    replay.attach(actual, item.resource_owner)
    replay.advance(rows[0])
    replay.advance(rows[1])
    assert [v[0] for v in actual.calls] == ["mesh", "texture", "remove_mesh", "mesh"]
    assert actual.calls[0][2:4] == (bytes(range(32)), declaration.declaration())
    assert actual.calls[0][4] == {"instances": bytes(range(16)), "instance_layout": declaration, "storage": True,
                                  "weld": False}
    assert actual.calls[1] == ("texture", "height", bytes(16), (1, 1),
                               {"format": "rgba32f", "mips": False, "in_frame": True})


def test_preroll_and_recreation_restore_prior_live_state_then_current_calls_without_resurrection(tmp_path):
    stream = identity.DeliveryStream(tmp_path, "sphere")
    item = identity._Core(stream.resources.record).mode(None)
    item.texture("removed", b"old!", (1, 1))
    item.texture("held", b"live", (1, 1), mips=True)
    stream.add(0, _native())
    item.remove_texture("removed")
    stream.add(1, _native())
    item.texture("held", b"next", (1, 1), in_frame=True)
    item.texture("new", b"new!", (1, 1))
    stream.add(2, _native(True))
    stream.close()
    _header, rows, replay = _read(tmp_path)
    replay.advance(rows[0])
    replay.advance(rows[1])
    fresh = Item()
    replay.attach(fresh, 1)
    replay.advance(rows[2])
    assert [(c[1], c[2]) for c in fresh.calls] == [("held", b"live"), ("held", b"next"), ("new", b"new!")]
    replay.detach()
    recreated = Item()
    replay.attach(recreated, 1)
    assert [(c[1], c[2]) for c in recreated.calls] == [("held", b"next"), ("new", b"new!")]


def test_trimmed_stream_captures_initial_uploads_before_its_first_kept_input(tmp_path):
    stream = identity.DeliveryStream(tmp_path, "sphere", keep=(2, 3))
    item = identity._Core(stream.resources.record).mode(None)
    item.texture("held", b"live", (1, 1))
    item.texture("removed", b"gone", (1, 1))
    stream.add(0, _native())
    item.remove_texture("removed")
    stream.add(1, _native())
    item.texture("held", b"next", (1, 1))
    stream.add(2, _native(True))
    stream.close()
    _, rows, replay = _read(tmp_path)
    actual = Item()
    replay.attach(actual, 1)
    replay.advance(rows[0])
    assert [c[2] for c in actual.calls] == [b"live", b"next"]
    assert all(c[1] != "removed" for c in actual.calls)


def test_item_resource_identities_stay_separate(tmp_path):
    stream = identity.DeliveryStream(tmp_path, "sphere")
    core = identity._Core(stream.resources.record)
    first, second = core.mode(None), core.spectrum(None)
    first.texture("held", b"one!", (1, 1))
    second.texture("held", b"two!", (1, 1))
    stream.add(0, _native())
    stream.close()
    _, rows, replay = _read(tmp_path)
    replay.advance(rows[0])
    actual = Item()
    replay.attach(actual, second.resource_owner)
    assert [c[2] for c in actual.calls] == [b"two!"]


@pytest.mark.parametrize("damage", ["missing", "truncate", "mutate", "tail", "layout", "instances", "size", "remove"])
def test_refuse_corrupt_resources_before_native_work(tmp_path, damage):
    stream = identity.DeliveryStream(tmp_path, "sphere")
    item = identity._Core(stream.resources.record).mode(None)
    item.mesh("box", bytes(16), _layout())
    item.texture("picture", b"rgba", (1, 1))
    stream.add(0, _native(True))
    stream.close()
    path = tmp_path / "resources.bin"
    if damage == "missing":
        path.unlink()
    elif damage == "truncate":
        path.write_bytes(path.read_bytes()[:-1])
    elif damage == "mutate":
        path.write_bytes(b"x" + path.read_bytes()[1:])
    elif damage == "tail":
        path.write_bytes(path.read_bytes() + b"tail")
    else:
        lines = (tmp_path / "deliveries.jsonl").read_text().splitlines()
        row = json.loads(lines[1])
        if damage == "layout":
            row["resources"][0]["layout"]["attributes"][0]["offset"] = -4
        elif damage == "instances":
            row["resources"][0]["instance_layout"] = _layout().declaration()
        elif damage == "size":
            row["resources"][1]["size"] = [2, 1]
        else:
            row["resources"].insert(0, {"op": "remove_texture", "owner": 1, "name": "missing"})
        (tmp_path / "deliveries.jsonl").write_text(lines[0] + "\n" + json.dumps(row) + "\n")
    with pytest.raises(ValueError):
        _read(tmp_path)


def test_revalidates_the_exact_bytes_applied_without_retaining_historical_payloads(tmp_path):
    stream = identity.DeliveryStream(tmp_path, "sphere")
    item = identity._Core(stream.resources.record).mode(None)
    item.texture("picture", b"rgba", (1, 1))
    stream.add(0, _native(True))
    stream.close()
    _, rows, replay = _read(tmp_path)
    assert isinstance(replay.operations[0][0]["pixels"], dict)
    (tmp_path / "resources.bin").write_bytes(b"oops")
    with pytest.raises(ValueError, match="corrupt"):
        replay.advance(rows[0])


def test_later_changed_span_refuses_the_whole_input_before_any_native_resource_call(tmp_path):
    stream = identity.DeliveryStream(tmp_path, "sphere")
    item = identity._Core(stream.resources.record).mode(None)
    item.texture("first", b"rgba", (1, 1))
    item.texture("last", b"rgba", (1, 1))
    stream.add(0, _native(True))
    stream.close()
    _, rows, replay = _read(tmp_path)
    actual = Item()
    replay.attach(actual, 1)
    (tmp_path / "resources.bin").write_bytes(b"rgbaoops")
    with pytest.raises(ValueError, match="corrupt"):
        replay.advance(rows[0])
    assert actual.calls == [] and replay.live == {}


@pytest.mark.parametrize("mode", sorted(resources.RESOURCE_MODES))
def test_old_resourceful_streams_refuse_with_regeneration_message(tmp_path, mode):
    with pytest.raises(ValueError, match="regenerate.*native_record_identity"):
        resources.ResourceReplay(tmp_path, {"mode": mode, "format": 1}, [])


@pytest.mark.parametrize("selector", [["--recording", "selected"], ["--window", "window"], ["--role", "role"],
                                      ["--run", ":variant"], ["--variant", "b"]])
def test_stored_cannot_silently_broaden_explicit_selection(tmp_path, capsys, monkeypatch, selector):
    monkeypatch.setattr(identity.artifact_paths, "evidence_arg", lambda value: value)
    with pytest.raises(SystemExit) as result:
        identity.main(["--mode", "bubble", "--stored", "--store", "compare", "--out", str(tmp_path), *selector])
    assert result.value.code == 2
    assert "--stored selects the full mode material" in capsys.readouterr().err


@pytest.mark.parametrize("selector", [["--window", "selected"], ["--role", "role"], ["--layers", "P"],
                                      ["--apis", "vulkan"], ["--store-dir", "selected"],
                                      ["--scratch", "selected"], ["--milestone-reason", "reason"]])
def test_acceptance_selectors_without_store_cannot_silently_run_full_diagnostics(tmp_path, capsys, monkeypatch, selector):
    monkeypatch.setattr(identity.artifact_paths, "evidence_arg", lambda value: value)
    with pytest.raises(SystemExit) as result:
        identity.main(["--mode", "sphere", "--out", str(tmp_path), *selector])
    assert result.value.code == 2
    assert "need --store" in capsys.readouterr().err


@pytest.mark.parametrize("selector", [["--seconds", "5.5"], ["--placement", "odd"],
                                      ["--deliveries", "selected"], ["--no-blocks"]])
def test_store_cannot_silently_ignore_diagnostic_scope(tmp_path, capsys, monkeypatch, selector):
    monkeypatch.setattr(identity.artifact_paths, "evidence_arg", lambda value: value)
    with pytest.raises(SystemExit) as result:
        identity.main(["--mode", "sphere", "--store", "compare", "--recording", "selected", "--out", str(tmp_path), *selector])
    assert result.value.code == 2
    assert "--store uses admitted material" in capsys.readouterr().err


def test_zero_length_mesh_and_instance_streams_are_preserved(tmp_path):
    stream = identity.DeliveryStream(tmp_path, "sphere")
    item = identity._Core(stream.resources.record).mode(None)
    item.mesh("empty", b"", _layout(), instances=b"", instance_layout=_layout())
    item.texture("not_empty", b"rgba", (1, 1))
    stream.add(0, _native(True))
    stream.close()
    _, rows, replay = _read(tmp_path)
    actual = Item()
    replay.attach(actual, 1)
    replay.advance(rows[0])
    assert actual.calls[0][2] == b"" and actual.calls[0][4]["instances"] == b""
    assert actual.calls[1][2] == b"rgba"


def test_program_reinstall_epoch_is_recorded_on_undrawn_input_even_with_same_variant(tmp_path):
    stream = identity.DeliveryStream(tmp_path, "sphere")
    item = identity._Core(stream.resources.record).mode(None)
    item.program(b"same program")
    stream.add(0, _native(True))
    item.program(b"same program")
    stream.add(1, dict(_native(False), programs={"1": item.program_epoch}))
    stream.add(2, dict(_native(True), programs={"1": item.program_epoch}))
    stream.close()
    _, rows, replay = _read(tmp_path)
    assert rows[0]["programs"] == {"1": 1}
    assert rows[1]["programs"] == {"1": 2} and not rows[1]["drawn"]
    assert "programs" not in rows[2]
    from tools.visualizer_replay.native_stream_adapters import scene_key

    assert scene_key({"dpr": 1}, ["same"], 1, rows[0]["programs"]) != scene_key(
        {"dpr": 1}, ["same"], 1, rows[1]["programs"])


def test_undrawn_program_edge_detaches_before_new_resources_can_reach_old_program(tmp_path):
    stream = identity.DeliveryStream(tmp_path, "sphere")
    item = identity._Core(stream.resources.record).mode(None)
    item.texture("photo", b"old!", (1, 1), mips=True)
    stream.add(0, _native(True))
    item.texture("photo", b"new!", (1, 1), mips=False)
    stream.add(1, dict(_native(False), programs={"1": 2}))
    stream.add(2, dict(_native(True), programs={"1": 2}))
    stream.close()
    _, rows, replay = _read(tmp_path)
    old = Item()
    replay.attach(old, 1, 1)
    replay.advance(rows[0])
    def cannot_apply_new_program_texture(*args, **kwargs):
        pytest.fail("undrawn epoch change sent resources to the old program")
    old.texture = cannot_apply_new_program_texture
    replay.fence_programs(rows[1]["programs"])
    replay.advance(rows[1])
    assert replay.item is None and len(old.calls) == 1
    fresh = Item()
    replay.attach(fresh, 1, 2)
    replay.advance(rows[2])
    assert len(fresh.calls) == 1 and fresh.calls[0][2] == b"new!" and not fresh.calls[0][4]["mips"]
