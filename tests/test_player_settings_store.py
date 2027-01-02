"""The one owner of the player's settings (``smp/host/settings_store.py``), without a process: what it keeps, what it leaves
alone and how little it writes. The files lie on the big disk where this PC has one, never on an SSD and never in the user's
own folders."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from core.product import PLAYER, PRODUCTS
from core.settings import storage_paths
from core.settings.controls import Choice, Slider, Text
from core.settings.json_store import determine_storage_path
from smp.host import kept, settings_store
from smp.host.settings_store import NOTHING, SettingsStore, Step
from smp.settings.table import TABLE, PlayerSection, Table

ROOT = Path(__file__).resolve().parents[1]
BIG_DISK = Path("D:/Temp")
#: Any keys do, as long as one is everybody's, one a device's and one rests: nothing here is about a particular setting.
PLAIN, CHOICE, OF_DEVICE, ALONE, RESTS = "sound.crossfade_s", "sound.gain", "playback.later", "playback.alone", "playback.volume"
#: Names as the system gives them, and worse.
DEVICES = ["{0.0.0.00000000}.{7f3c1a52-9d1b-4e5c-8a35-0a7b6b1f0f11}", "alsa_output.pci-0000_00_1f.3.analog-stereo", "sound.gain", "a.b.c",
           'He said "loud"\\n', "'; --", "Lautsprecher (Größe)", "スピーカー", "מסך", "سماعة", "🎧", "é", "e\u0301", " ", "\0", "\udcff\ud800",
           "values", "device"]


@pytest.fixture
def folder(tmp_path):
    if os.name != "nt" or not BIG_DISK.is_dir():
        yield tmp_path
        return
    made = BIG_DISK / "SRPSS" / "SMP_Settings_Tests" / uuid.uuid4().hex
    made.mkdir(parents=True)
    yield made
    shutil.rmtree(made)
    if not any(made.parent.iterdir()):
        made.parent.rmdir()


def _now(write) -> None:
    write()


def _open(folder: Path, submit=_now, told=lambda _said: None, table: Table = TABLE) -> SettingsStore:
    return SettingsStore(settings_store.player_file(folder), submit, told, table)


def _file(folder: Path) -> Path:
    return folder / settings_store.FILE


def _in_it(folder: Path) -> dict:
    return json.loads(_file(folder).read_bytes())


def _put(folder: Path, record: object) -> bytes:
    data = record if isinstance(record, bytes) else json.dumps(record).encode()
    _file(folder).write_bytes(data)
    return data


@pytest.fixture
def writes(monkeypatch):
    """Every file that is written, by name."""
    seen, write = [], kept.atomic_write_bytes

    def counted(path, data, **how):
        seen.append(path.name)
        write(path, data, **how)

    monkeypatch.setattr(kept, "atomic_write_bytes", counted)
    return seen


def _another(key: str):
    """A value that is not the default."""
    default, control = TABLE.defaults[key], TABLE.controls[key]
    if isinstance(control, Slider):
        return control.low if default != control.low else control.high
    return next(one for one in getattr(control, "choices", (False, True)) if one != default)


# what stands ------------------------------------------------------------------------------------------------------------------
def test_without_a_file_the_defaults_hold_and_nothing_is_written(folder):
    store = _open(folder)
    assert all(store.value(key) == default and store.stored(key) is NOTHING for key, default in TABLE.defaults.items())
    assert store.fault == "" and store.devices() == () and not list(folder.iterdir())


def test_only_what_somebody_changed_is_stored_and_the_next_start_has_it(folder):
    answer = _open(folder).set([Step(PLAIN, 7), Step(CHOICE, _another(CHOICE))])
    assert [(one.before, one.now) for one in answer.done] == [(NOTHING, 7.0), (NOTHING, _another(CHOICE))] and not answer.left
    assert type(answer.done[0].now) is float and _in_it(folder)["values"] == {PLAIN: 7.0, CHOICE: _another(CHOICE)}
    store = _open(folder)
    assert store.value(PLAIN) == 7.0 and store.value(CHOICE) == _another(CHOICE) and store.value("sound.night") == TABLE.defaults["sound.night"]


def test_a_value_set_to_what_is_the_default_stays_stored(folder):
    """So a better default of a later version does not move what somebody chose, and it does reach who chose nothing."""
    chosen, other = "sound.night", "sound.voice"
    _open(folder).set([Step(chosen, TABLE.defaults[chosen])])
    later = Table(TABLE.sections, {section.section_id: {key: not value if f"{section.section_id}.{key}" in (chosen, other) else value
                                                        for key in section.keys
                                                        for value in (TABLE.defaults[f"{section.section_id}.{key}"],)}
                                   for section in TABLE.sections})
    store = _open(folder, table=later)
    assert store.value(chosen) == TABLE.defaults[chosen] and store.value(other) != TABLE.defaults[other]


def test_what_the_store_hands_out_cannot_be_changed(folder):
    store = _open(folder)
    store.set([Step("sound.equalizer", {"sliders": [1] * 10})])
    for value in (store.value("sound.equalizer"), store.stored("sound.equalizer"), store.value("sound.speakers")):
        with pytest.raises(TypeError, match="read-only"):
            value["kind"] = "mine"
    with pytest.raises(TypeError, match="read-only"):
        store.value("sound.equalizer")["sliders"].append(1)


# nothing ------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("device", ("", "a.b"))
def test_nothing_set_undone_and_redone_is_nothing_again(folder, device):
    store = _open(folder)
    store.set([Step(CHOICE, _another(CHOICE))])
    before = _file(folder).read_bytes()

    def step(one, other) -> Step:
        return Step(OF_DEVICE, one, device, only_if=other)

    did, = store.set([step(7, NOTHING)]).done
    assert (did.before, did.now) == (NOTHING, 7)
    for _round in range(2):
        undone, = store.set([step(did.before, did.now)]).done                                   # Undo
        assert undone.now is NOTHING and store.stored(OF_DEVICE, device) is NOTHING
        assert _file(folder).read_bytes() == before and not store.devices()         # no default, and no empty row, is left
        redone, = store.set([step(did.now, did.before)]).done                                   # and Redo
        assert redone.now == 7 and store.value(OF_DEVICE, device) == 7
    store.set([step(NOTHING, 7)])                                                               # Reset
    assert _file(folder).read_bytes() == before
    store.set([Step(OF_DEVICE, None, device)])                              # the control: None is a value, and none of this key's
    assert _file(folder).read_bytes() == before and store.set([Step(OF_DEVICE, None, device)]).left


def test_an_undo_after_another_hand_changed_it_is_refused_and_changes_nothing(folder, writes):
    store = _open(folder)
    did, = store.set([Step(PLAIN, 7)]).done
    store.set([Step(PLAIN, 8)])
    count, revision = len(writes), store.revision
    answer = store.set([Step(PLAIN, did.before, only_if=did.now)])
    assert answer.left and not answer.done and store.value(PLAIN) == 8 and len(writes) == count and store.revision == revision
    assert store.set([Step(PLAIN, did.before, only_if=8.0)]).done                       # the control: what stands there now


def test_all_or_each(folder):
    store = _open(folder)
    steps = [Step(PLAIN, 7), Step(PLAIN, 999), Step("sound.nobodys", 1), Step(OF_DEVICE, 3, "x"), Step(CHOICE, _another(CHOICE), "x"),
             Step(ALONE, True)]
    refused = store.set(steps)
    assert not refused.done and len(refused.left) == 4 and store.revision == 0 and not _file(folder).exists()
    answer = store.set(steps, every=False)
    assert [one.key for one in answer.done] == [PLAIN, OF_DEVICE] and len(answer.left) == 4 and all(why for _step, why in answer.left)
    assert answer.revision == store.revision == 1 and store.value(PLAIN) == 7 and store.value(OF_DEVICE, "x") == 3


# devices ------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", DEVICES, ids=ascii)
def test_a_device_comes_back_as_it_was_whatever_it_is_called(folder, name):
    store = _open(folder)
    store.set([Step(OF_DEVICE, -7, name, name=f"The one called {name}"), Step("playback.device", name)])
    store.set([Step(OF_DEVICE, 9, "another")])
    again = _open(folder)
    assert again.devices() == ((name, f"The one called {name}"), ("another", ""))
    assert again.value(OF_DEVICE, name) == -7 and again.value("playback.device") == name and again.value(OF_DEVICE, name + ".") == TABLE.defaults[OF_DEVICE]
    assert again.stored(OF_DEVICE) is NOTHING and set(_in_it(folder)["values"]) == {"playback.device"}


def test_a_device_nobody_has_said_anything_of_has_the_general_values(folder):
    store = _open(folder)
    store.set([Step(OF_DEVICE, 40), Step(OF_DEVICE, -40, "x"), Step(ALONE, True, "x")])
    assert store.value(OF_DEVICE, "new") == 40 and store.value(OF_DEVICE, "x") == -40 and store.value(OF_DEVICE) == 40
    assert store.value(ALONE, "x") is True and store.value(ALONE, "new") == store.value(ALONE) == TABLE.defaults[ALONE]
    _put(folder, {"form": 1, "values": {ALONE: True}})                      # written by a hand: to have one alone is never everybody's
    assert _open(folder).value(ALONE, "new") == TABLE.defaults[ALONE]


def test_so_many_devices_are_remembered_and_the_one_in_use_never_goes(folder):
    most = settings_store.DEVICES_MOST
    store = _open(folder)
    store.in_use = "0"
    for number in range(most):
        assert store.set([Step(OF_DEVICE, 1, str(number))]).gone == ()
    store.set([Step(OF_DEVICE, 2, "1")])                                    # touched again: it is the newest now
    assert store.set([Step(OF_DEVICE, 1, "new")]).gone == ("2",)            # not the one in use, and not the one touched again
    known = [device for device, _name in store.devices()]
    assert len(known) == most and known[0] == "0" and known[-2:] == ["1", "new"]
    store.in_use = ""
    assert store.set([Step(OF_DEVICE, 1, "newer")]).gone == ("0",)          # the control


# what this version does not know ----------------------------------------------------------------------------------------------------
NEWER_THINGS = {
    "form": 1,
    "values": {"radio.station": {"a.b": [1, None]}, CHOICE: "by the moon", PLAIN: 99.5, "sound.night": "sometimes"},
    "devices": [
        {"device": "x", "name": "X", "values": {OF_DEVICE: 5, "sound.width": 3}, "colour": {"is": "red"}},
        {"device": "x.y", "values": {OF_DEVICE: 6}}, {"name": "nameless"}, 7, {"device": "odd", "values": 3}],
    "equalizers": [{"id": "1", "name": "Mine", "since": 4}],
    "more": {"deep": {"er": [True, 1.5, "\u00e9"]}},
}


@pytest.mark.parametrize("step", [Step("sound.join", "fade"), Step(OF_DEVICE, 8, "x"), Step(OF_DEVICE, 1, "a new one"),
                                  Step("sound.join", NOTHING)], ids=("a key", "a device's", "a new device's", "nothing"))
def test_what_is_not_known_survives_a_change_of_something_else(folder, step):
    _put(folder, NEWER_THINGS)
    store = _open(folder)
    store.set([Step("sound.join", "crossfade")])
    store.set([step])
    now, was = _in_it(folder), json.loads(json.dumps(NEWER_THINGS))
    assert {name: one for name, one in now.items() if name not in ("values", "devices")} == {
        name: one for name, one in was.items() if name not in ("values", "devices")}
    assert {key: one for key, one in now["values"].items() if key != "sound.join"} == was["values"]
    rows = [row for row in now["devices"] if row != {"device": "a new one", "name": "", "values": {OF_DEVICE: 1}}]
    changed = {**was["devices"][0], "values": {**was["devices"][0]["values"], OF_DEVICE: 8}}
    assert all(row in rows for row in (was["devices"][1:] + [changed if step.device == "x" else was["devices"][0]])) and len(rows) == 5


def test_a_value_that_is_not_known_is_not_used_and_stays_until_somebody_changes_it(folder):
    _put(folder, NEWER_THINGS)
    store = _open(folder)
    assert store.value(CHOICE) == TABLE.defaults[CHOICE] and store.stored(CHOICE) == "by the moon"
    assert store.value(PLAIN) == TABLE.controls[PLAIN].high and store.stored(PLAIN) == 99.5
    did, = store.set([Step(CHOICE, _another(CHOICE))]).done
    assert did.before == "by the moon"
    assert store.set([Step(CHOICE, did.now, only_if=did.now)]).done and store.stored(CHOICE) == _another(CHOICE)


def test_an_undo_gives_back_even_a_value_that_is_not_known(folder):
    """A newer version's choice, changed here and undone here, is the newer version's choice again."""
    _put(folder, NEWER_THINGS)
    store = _open(folder)
    for key, device in ((CHOICE, ""), (PLAIN, ""), (OF_DEVICE, "x")):
        if device:
            _put(folder, {"form": 1, "devices": [{"device": device, "values": {key: "late"}}]})
            store = _open(folder)
        odd = store.stored(key, device)
        assert store.set([Step(key, "what never stood there", device)]).left        # the control: nobody can choose such a value
        did, = store.set([Step(key, TABLE.defaults[key], device)]).done
        undone, = store.set([Step(key, did.before, device, only_if=did.now)]).done
        assert undone.now == did.before == odd == _open(folder).stored(key, device)


# versions and faults -------------------------------------------------------------------------------------------------------------
def test_a_newer_form_is_untouched_to_the_byte_and_changes_hold_in_memory(folder, writes):
    data = _put(folder, b'{ "form" : 2,\n "values": {"sound.crossfade_s": {"seconds": 3}} }\n\n')
    told: list[str] = []
    store = _open(folder, told=told.append)
    assert "newer version" in store.fault and store.value(PLAIN) == TABLE.defaults[PLAIN]
    store.set([Step(PLAIN, 7), Step(OF_DEVICE, 7, "x")])
    store.save()
    assert store.value(PLAIN) == 7 and store.value(OF_DEVICE, "x") == 7
    assert "newer version" in store.fault and not told                      # and nobody hears that the disk is full
    file = settings_store.player_file(folder)
    file.read()
    file.owe({"values": {}})
    assert not file.write()                                                 # the file refuses it by itself, whoever asks
    assert _file(folder).read_bytes() == data and not writes and len(list(folder.iterdir())) == 1
    _put(folder, data.replace(b"2", b"1"))                                  # the control: with the form it knows it is written
    _open(folder).set([Step(PLAIN, 7)])
    assert _file(folder).read_bytes() != data and writes


def test_an_older_form_is_brought_up_once_and_the_file_from_before_stays_beside_it(folder):
    data = _put(folder, {"form": 1, "values": {"sound.fade": 3}, "more": 1})

    def one_to_two(record: dict) -> dict:
        return {**record, "values": {PLAIN: record["values"]["sound.fade"]}}

    def opened() -> SettingsStore:
        return SettingsStore(kept.KeptFile(_file(folder), form=2, older={1: one_to_two}), _now, lambda _said: None)

    assert opened().value(PLAIN) == 3 and _file(folder).read_bytes() == data and len(list(folder.iterdir())) == 1      # looking writes nothing
    opened().set([Step(CHOICE, _another(CHOICE))])
    assert _in_it(folder) == {"form": 2, "values": {PLAIN: 3, CHOICE: _another(CHOICE)}, "devices": [], "more": 1}
    assert (folder / "player.form-1.json").read_bytes() == data
    assert opened().value(PLAIN) == 3


@pytest.mark.parametrize("data", [b"", b"\0" * 400, b'{"form": 1, "values": {"sound.ga', b"[]", b"7", b'{"values": {}}', b'{"form": true}',
                                  b'{"form": 0}', b'{"form": 1, "values": []}', b'{"form": 1, "devices": {}}', b"[" * 100_000, b"\xff\xfe"],
                         ids=lambda data: ascii(data[:24]))
def test_a_file_of_no_use_is_put_aside_and_never_written_over(folder, data):
    for _again in range(2):                                                 # the second within the same second: both stay
        _put(folder, data)
        store = _open(folder)
        assert store.fault == "" and store.value(PLAIN) == TABLE.defaults[PLAIN] and store.aside.read_bytes() == data
        store.set([Step(PLAIN, 7)])
        assert _in_it(folder)["values"] == {PLAIN: 7}
    assert [path.read_bytes() for path in folder.glob("*.unreadable-*")] == [data] * 2
    assert _open(folder).aside is None                                      # the control: a good one is not put aside


def test_a_file_that_cannot_be_read_just_now_is_left_alone(folder, monkeypatch, writes):
    data = _put(folder, {"form": 1, "values": {PLAIN: 7}})

    def locked(_self):
        raise PermissionError("somebody has it")

    monkeypatch.setattr(Path, "read_bytes", locked)
    store = _open(folder)
    monkeypatch.undo()
    monkeypatch.setattr(kept, "atomic_write_bytes", lambda *_args, **_how: pytest.fail("written over"))
    store.set([Step(PLAIN, 8)])
    assert store.fault and store.value(PLAIN) == 8 and _file(folder).read_bytes() == data


def test_what_could_not_be_saved_is_said_holds_and_is_saved_with_the_next_change(folder, monkeypatch):
    told, write, full = [], kept.atomic_write_bytes, [True]

    def writes(*args, **how):
        if full:
            raise OSError("the disk is full")
        write(*args, **how)

    monkeypatch.setattr(kept, "atomic_write_bytes", writes)
    store = _open(folder, told=told.append)
    store.set([Step(PLAIN, 7)])
    store.set([Step(CHOICE, _another(CHOICE))])
    assert told == [settings_store.UNSAVED] == [store.fault] and store.value(PLAIN) == 7 and not _file(folder).exists()
    full.clear()
    store.set([Step("sound.join", "fade")])
    assert told == [settings_store.UNSAVED, ""] and set(_in_it(folder)["values"]) == {PLAIN, CHOICE, "sound.join"}
    full.append(True)
    store.set([Step(PLAIN, 8)])
    full.clear()
    store.save()                                                            # at the end, without another change
    assert _in_it(folder)["values"][PLAIN] == 8 and store.fault == ""


# how little it writes ------------------------------------------------------------------------------------------------------------
def test_a_value_that_is_the_same_writes_nothing(folder, writes):
    store = _open(folder)
    store.set([Step(PLAIN, 7), Step(OF_DEVICE, 1, "x")])
    data, revision = _file(folder).read_bytes(), store.revision
    assert len(writes) == 1 and revision == 1                               # one change, one write, one revision
    for same in ([Step(PLAIN, 7)], [Step(PLAIN, 7.0), Step(OF_DEVICE, 1, "x")], [Step(CHOICE, NOTHING)], [Step(OF_DEVICE, NOTHING, "y")],
                 [Step(OF_DEVICE, 1, "x", name="merely using it")], []):
        answer = store.set(same)
        store.save()
        assert all(one.before is one.now or one.before == one.now for one in answer.done) and not answer.left
    assert len(writes) == 1 and store.revision == revision and _file(folder).read_bytes() == data
    store.set([Step(OF_DEVICE, 2, "y")])
    store.set([Step(OF_DEVICE, 1, "x"), Step(PLAIN, 8)])
    assert len(writes) == 3                                                 # the control
    assert [device for device, _name in store.devices()] == ["x", "y"]      # and a row that stays as it is counts as untouched


def test_many_changes_in_a_row_are_as_many_writes_as_the_disk_finds_time_for(folder, writes, monkeypatch):
    """The newest record that waits takes the place of an older one that was not written yet."""
    gate, begun, counted = threading.Event(), threading.Event(), kept.atomic_write_bytes

    def slow(*args, **how):
        begun.set()
        assert gate.wait(10)
        counted(*args, **how)

    monkeypatch.setattr(kept, "atomic_write_bytes", slow)
    with ThreadPoolExecutor(1) as writer:
        store = _open(folder, writer.submit)
        store.set([Step(PLAIN, 0)])
        assert begun.wait(10)                                               # the first is under way
        for step in range(1, 50):
            store.set([Step(PLAIN, step / 10)])
        gate.set()
    assert writes == [settings_store.FILE] * 2 and _in_it(folder)["values"] == {PLAIN: 4.9} and store.revision == 50


def test_what_a_wheel_turns_is_heard_at_once_and_saved_when_it_rests(folder, writes):
    store = _open(folder)
    for step in range(50):
        store.set([Step(RESTS, step / 50, "x")])
        assert store.value(RESTS, "x") == step / 50 and store.unsaved
    assert not writes
    store.save()
    store.save()
    assert len(writes) == 1 and not store.unsaved and _in_it(folder)["devices"][0]["values"] == {RESTS: 0.98}
    store.set([Step(RESTS, 0.5, "x")])
    store.set([Step(PLAIN, 7)])                                             # any other change takes it along
    assert len(writes) == 2 and not store.unsaved and _in_it(folder)["devices"][0]["values"] == {RESTS: 0.5}


# killed in the middle ---------------------------------------------------------------------------------------------------------------
_CHILD = """
import os, sys
sys.path.insert(0, {root!r})
from pathlib import Path
from core.utils import atomic_files
from smp.host import kept
from smp.host.settings_store import SettingsStore, Step, player_file
if {bare}:
    def bare(path, data, *, durable=False):             # the control: a file that is written where it stands
        with open(path, "wb") as file:
            file.write(data[:len(data) // 2])
            file.flush()
            file.write(data[len(data) // 2:])
    bare.__globals__["__file__"] = atomic_files.__file__
    kept.atomic_write_bytes = bare
store = SettingsStore(player_file(Path({folder!r})), lambda write: write(), lambda _said: None)
left = [int(sys.argv[1])]
def lines(frame, event, _arg):
    if frame.f_code.co_filename == atomic_files.__file__ or frame.f_code.co_name == "bare":
        if event == "line":
            if left[0] == 0:
                os._exit(9)
            left[0] -= 1
        return lines
sys.settrace(lines)
store.set([Step({key!r}, 8)])
sys.settrace(None)
"""


def _killed_at_every_line(folder: Path, bare: bool) -> tuple[list[object], int]:
    """What the next start finds after a kill before each line of the write, and how many lines there are. The last run is
    let through."""
    found = []
    for line in range(200):
        for path in folder.iterdir():
            path.unlink()
        _open(folder).set([Step(PLAIN, 7)])
        code = _CHILD.format(root=str(ROOT), folder=str(folder), key=PLAIN, bare=bare)
        ended = subprocess.run([sys.executable, "-c", code, str(line)], capture_output=True, text=True, timeout=60,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        assert ended.returncode in (0, 9), ended.stderr
        store = _open(folder)
        found.append(store.value(PLAIN) if store.aside is None else "nothing of use")
        assert bare or [path.name for path in folder.iterdir()] == [settings_store.FILE]        # and its leavings are gone
        if ended.returncode == 0:
            return found, line
    raise AssertionError("it never came to its end")


def test_a_write_that_is_killed_leaves_the_old_file_or_the_new_one(folder):
    """Killed before every single line of the safe write, one after the other, and not by luck."""
    found, lines = _killed_at_every_line(folder, bare=False)
    assert set(found) == {7, 8} and found == sorted(found) and found[-1] == 8 and lines > 15


def test_the_control_a_file_that_is_written_where_it_stands_is_lost(folder):
    assert "nothing of use" in _killed_at_every_line(folder, bare=True)[0]


# where it lies -----------------------------------------------------------------------------------------------------------------------
def test_the_folder_is_the_one_of_the_players_own_profile_and_asking_for_it_makes_none(tmp_path, monkeypatch):
    for name in ("APPDATA", "XDG_CONFIG_HOME"):
        monkeypatch.setenv(name, str(tmp_path))
    folders = {product.name: storage_paths.resolve_settings_dir(product) for product in PRODUCTS}
    assert not list(tmp_path.iterdir())
    assert folders == {product.name: determine_storage_path(product.name).parent for product in PRODUCTS}
    assert len(set(folders.values())) == len(PRODUCTS) and folders[PLAYER.name].is_relative_to(tmp_path.resolve())


def test_any_section_can_have_such_a_store(folder):
    """The store knows no key by name."""
    mine = PlayerSection("mine", "Mine", None, rows=(Text("motto", "Motto"), Choice("kind", "Kind", ("a", "b"))), of_device=("kind",))
    table = Table((mine,), {"mine": {"motto": "none", "kind": "a"}})
    store = _open(folder, table=table)
    store.set([Step("mine.motto", "a.b"), Step("mine.kind", "b", "x")])
    again = _open(folder, table=table)
    assert again.value("mine.motto") == "a.b" and again.value("mine.kind", "x") == "b" and again.value("mine.kind") == "a"
