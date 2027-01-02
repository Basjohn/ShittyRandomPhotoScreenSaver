"""The audio core's build (``tools/audio_module_build.py``, ``.github/workflows/audio-module.yml``) and the refusal that
keeps the music player out of every Screensaver and Dashboard. No build, no import of the module, no device."""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import re
import sys
import types
import urllib.error
import urllib.parse
from pathlib import Path

import numpy as np
import pytest

from core.audio import core_module
from smp.audio import loader
from tests.test_native_linux_remote_artifact import image
from tools import audio_module_build as audio
from tools import frozen_build_audit as audit
from tools import github_remote_build as remote

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "20261223_120000_000001"
COMMIT = "a" * 40
LINUX = remote.AUDIO_TARGETS["audio_module_linux"]
WORKFLOW = ROOT / ".github" / "workflows" / remote.AUDIO_WORKFLOW_FILE
SEARCH = WORKFLOW.with_name("audio-search.yml")


#: The runner's other reports, all well.
PROOFS = {"tests": {"ok": True, "tests": {"plays": {"ok": True}, "ends": {"ok": True}}},
          "judge": {"ok": True, "files": {"song.m4a": {"agrees": True}}},
          "null_sink": {"ok": True, "tests": {"plays": {"ok": True}}},
          "tests_checked": {"ok": True, "tests": {"plays": {"ok": True}}},
          "controls": {"ok": True, "controls": {"without the code": {"caught": True}}}}


def _elf(monkeypatch, needed: tuple[str, ...], **kwargs) -> bytes:
    monkeypatch.setattr("tests.test_native_linux_remote_artifact.NAMES", needed)
    return image(**kwargs)


def runners_work(root: Path, build: Path, token: str, monkeypatch) -> tuple[dict, dict[str, Path], dict]:
    """What a runner's finished Linux build has left in ``root``: the three staged modules, a licence text, the log and the
    reports. The contract of the sources, the modules and their checks."""
    (build / audio.LICENCES_DIR).mkdir(parents=True)
    for name in audio.modules(LINUX).values():
        (build / Path(name).name).write_bytes(_elf(monkeypatch, ("libstdc++.so.6", "libc.so.6")))
    (build / audio.LICENCES_DIR / "codec.txt").write_text("licence", encoding="utf-8")
    audio.stage(root, build, LINUX)
    contract = audio.contract(lambda name: (ROOT / name).read_text(encoding="utf-8"))
    files = {kind: root / "release" / name for kind, name in audio.modules(LINUX).items()}
    checks = {kind: {"ok": True, "checks": {"loads": True, **dict.fromkeys(audio.SAYS[kind], True)},
                     "module_sha256": hashlib.sha256(file.read_bytes()).hexdigest(),
                     "runtime_info": {"module": audio.MODULES[kind], "abi": contract["native_abi"], "platform": "linux",
                                      "py_limited_api": contract["py_limited_api"], "architecture": "x86_64",
                                      "compiler": {"id": "gcc", "version": 110400}}}
              for kind, file in files.items()}
    logs = root / "logs"
    logs.mkdir()
    (logs / f"{LINUX.key}_build_{token}.log").write_text("compiled", encoding="utf-8")
    for kind, report in {**PROOFS, **checks}.items():
        (logs / f"{LINUX.key}_{kind}_{token}.json").write_text(json.dumps(report), encoding="utf-8")
    return contract, files, checks


@pytest.fixture
def built(tmp_path, monkeypatch):
    """That, with its manifest."""
    root = tmp_path / "staging"
    contract, files, checks = runners_work(root, tmp_path / "build", TOKEN, monkeypatch)
    monkeypatch.setattr(remote, "audio_contract_at_commit", lambda *_args: contract)
    monkeypatch.setattr(remote, "_git", lambda *_args: COMMIT)
    (root / "versioning.py").write_text('APP_VERSION = "1.2.3"\n', encoding="utf-8")
    manifest = remote.build_manifest(root, LINUX.key, commit=COMMIT, token=TOKEN, run_id="42", run_attempt="1")
    (root / remote.MANIFEST_NAME).write_text(json.dumps(manifest), encoding="utf-8")

    def validate(**changes):
        return remote.validate_staging(root, LINUX.key, **{
            "commit": COMMIT, "version": "1.2.3", "token": TOKEN, "audio_contract": contract,
            "expected_run_id": "42", "expected_run_attempt": "1", **changes})

    validate.root, validate.contract, validate.files, validate.checks = root, contract, files, checks
    return validate


def _rewrite(built, *, modules: dict[str, bytes] | None = None, reports: dict | None = None, **fields) -> None:
    """Alter the finished build consistently: files, their hashes and the manifest agree, only the fact differs."""
    manifest = json.loads((built.root / remote.MANIFEST_NAME).read_text(encoding="utf-8"))
    for kind, data in (modules or {}).items():
        built.files[kind].write_bytes(data)
    for kind, report in (reports or {}).items():
        (built.root / "logs" / f"{LINUX.key}_{kind}_{TOKEN}.json").write_text(json.dumps(report), encoding="utf-8")
    for name in manifest["files"]:
        data = (built.root / name).read_bytes()
        manifest["files"][name] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    manifest.update(fields)
    (built.root / remote.MANIFEST_NAME).write_text(json.dumps(manifest), encoding="utf-8")


def test_a_whole_checked_build_of_the_commit_is_accepted_with_its_licences(built):
    manifest = built()
    assert manifest["native_abi"] == built.contract["native_abi"]
    for file in built.files.values():                                       # each module, and the notices beside it
        folder = file.relative_to(built.root).parent.as_posix()
        assert {f"{folder}/{file.name}", f"{folder}/licences/codec.txt"} <= set(manifest["files"])


def test_another_commit_abi_or_run_is_refused(built):
    for changes in ({"commit": "b" * 40}, {"expected_run_id": "43"}, {"expected_run_attempt": "2"},
                    {"expected_run_id": None}, {"audio_contract": None},
                    {"audio_contract": {**built.contract, "native_abi": built.contract["native_abi"] + 1}}):
        with pytest.raises(remote.RemoteBuildError):
            built(**changes)


@pytest.mark.parametrize("kind", audio.SAYS)
def test_a_failed_check_or_a_check_of_another_file_is_refused(built, kind):
    good = built.checks[kind]
    other = next(report for name, report in built.checks.items() if name != kind)
    for check in ({**good, "ok": False}, {**good, "checks": {}},
                  {**good, "checks": {**good["checks"], "another ABI is refused": False}},
                  *({**good, "checks": {name: True for name in good["checks"] if name != said}} for said in audio.SAYS[kind]),
                  {**good, "runtime_info": other["runtime_info"]},
                  {**good, "module_sha256": "0" * 64}, {"ok": True}):
        _rewrite(built, reports={kind: check})
        with pytest.raises(remote.RemoteBuildError):
            built()
    _rewrite(built, reports={kind: good})
    built()                                                                 # the control: put back, it passes again


def test_a_build_whose_tests_judge_or_controls_did_not_all_pass_is_refused(built):
    for kind, part, field in (("tests", "tests", "ok"), ("judge", "files", "agrees"), ("null_sink", "tests", "ok"),
                              ("tests_checked", "tests", "ok"), ("controls", "controls", "caught")):
        good = PROOFS[kind]
        for bad in ({**good, "ok": False}, {**good, part: {}}, {**good, part: {**good[part], "one more": {field: False}}},
                    {"ok": True}):
            _rewrite(built, reports={kind: bad})
            with pytest.raises(remote.RemoteBuildError):
                built()
        _rewrite(built, reports={kind: good})
    built()                                                                 # the control: all put back, it passes again


def test_a_file_the_judge_cannot_fetch_is_asked_for_again_and_another_one_is_refused(monkeypatch, tmp_path):
    """The server of such files is sometimes too busy for minutes. Without them a build is red although nothing is wrong."""
    monkeypatch.setitem(sys.modules, "av", types.ModuleType("av"))      # GitHub's runner has it, this machine does not
    spec = importlib.util.spec_from_file_location("judge_files_here", ROOT / "native" / "audio" / "judge_files.py")
    judge_files = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, judge_files)
    spec.loader.exec_module(judge_files)
    pinned = {name: {"sha256": hashlib.sha256(name.encode()).hexdigest(), "judge": "same"} for name in ("busy", "changed", "gone", "there")}
    pinned["there"]["references"] = {"its sound": hashlib.sha256(b"its sound").hexdigest()}
    outside = tmp_path / "outside.json"
    outside.write_text(json.dumps({"sources": [{"from": "https://example.test/", "files": pinned}]}), encoding="utf-8")
    asked: list[str] = []

    def answer(request, timeout):
        name = urllib.parse.unquote(request.full_url.rsplit("/", 1)[1])
        asked.append(name)
        if name == "gone" or (name == "busy" and asked.count(name) < 5):
            raise urllib.error.HTTPError(request.full_url, 503, "too busy", None, None)
        return io.BytesIO(b"something else" if name == "changed" else name.encode())

    monkeypatch.setattr(judge_files, "OUTSIDE", outside)
    monkeypatch.setattr(judge_files.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(judge_files.urllib.request, "urlopen", answer)
    maker = types.SimpleNamespace(folder=tmp_path, only="", files=[], problems=[], absent=[])
    judge_files.fetch_outside(maker)
    assert sorted(file.name for file in maker.files) == ["busy", "there"]
    assert [file.references for file in maker.files if file.name == "there"] == [[tmp_path / "its sound"]]
    # Another file than the pinned one is always a failure. A server that says nothing is one in this core's own builds only.
    assert [problem.split(":")[0] for problem in maker.problems] == ["changed"]
    assert [problem.split(":")[0] for problem in maker.absent] == ["gone"]
    assert (asked.count("there"), asked.count("changed"), asked.count("busy")) == (1, 1, 5)


def test_the_judge_of_drawn_songs_hears_a_quiet_band_and_owns_up_to_what_proves_nothing(monkeypatch):
    """A loud tone, and one 60 dB softer in another band. Songs drawn at random are judged by this on GitHub's machines."""
    monkeypatch.syspath_prepend(str(ROOT / "native" / "audio"))
    import judge_drawn

    turns = 2 * np.pi * np.arange(6 * 2048) / 2048
    loud, quiet = 0.5 * np.sin(turns * 88), 0.0005 * np.sin(turns * 648)            # in the middle of bands 5 and 40
    song = (loud + quiet)[:, None]

    def heard(mine, rounding):
        return judge_drawn.agrees(mine[:, None], song, np.tile(rounding, judge_drawn.ROUNDS)[:, None], 2048)

    step = 10 ** (1.5 / 20)                                                         # the smallest one a file can tell
    assert heard(loud + quiet, 0 * quiet)["missed"] == 0
    assert heard(loud + quiet * step, 0 * quiet)["missed"] > 0
    assert heard(loud + quiet * step, quiet / 500)["missed"] > 0                      # some rounding, far below the step
    assert heard(loud + quiet * 1.01, quiet / 500)["missed"] == 0                     # and this much it explains
    too_much = heard(loud + quiet * step, quiet / 50)                                 # a step would drown in it, and that is told
    assert too_much["missed"] == 0 and too_much["unjudged"] > 0
    assert heard(loud + quiet * 2, quiet / 50)["missed"] > 0                         # but no more than it explains
    assert heard(loud * step + quiet, quiet / 50)["missed"] > 0                       # only there
    empty = 1e-5 * np.sin(turns * 900)
    assert heard(loud + quiet + empty, 0 * quiet)["missed"] > 0                       # nothing may be where nothing is
    for none in (np.nan, np.inf):                                                     # in either sound, or in the rounding
        spoiled = np.where(turns == turns[5000], none, loud + quiet)
        assert heard(spoiled, quiet / 500)["missed"] > 0
        in_rounding = heard(loud + quiet, np.where(turns == turns[5000], none, 0))
        assert in_rounding["missed"] > 0 and in_rounding["unjudged"] == 0
        assert judge_drawn.agrees(song, spoiled[:, None], np.zeros((6 * 2048 * judge_drawn.ROUNDS, 1)), 2048)["missed"] > 0

    good, weak = {"places": 1000, "unjudged": 40}, {"places": 10, "unjudged": 10}
    assert not judge_drawn.too_few([good, {"wrong": ["it could not be read"]}])
    assert judge_drawn.too_few([good, weak, weak])                                    # 60 of 1020


@pytest.fixture
def judges(monkeypatch):
    """``judge.py`` and the ones it asks, without FFmpeg, which only GitHub's machines have."""
    monkeypatch.syspath_prepend(str(ROOT / "native" / "audio"))
    monkeypatch.setitem(sys.modules, "av", types.ModuleType("av"))
    for name in ("judge", "judge_files", "judge_loudness", "judge_notes", "judge_outside"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    import judge

    yield judge
    for name in ("judge", "judge_files", "judge_loudness", "judge_notes", "judge_outside"):
        sys.modules.pop(name, None)


def test_the_judge_of_a_songs_words_misses_none(judges):
    """What was asked for, what the core finds and what FFmpeg finds: all three, each note. FFmpeg has several names in one text."""
    notes = judges.judge_notes
    wishes = notes.wished()
    mine = {**wishes, "seconds": 2.0}
    other = {name: ";".join(value) if isinstance(value, list) else value for name, value in mine.items()} | {"seconds": 2.05}
    assert notes.differences(wishes, mine, other) == []
    for name in wishes:
        for who in (mine, other):
            assert notes.differences(wishes, *({key: value for key, value in one.items() if one is not who or key != name}
                                               for one in (mine, other))), name
    assert notes.differences(wishes, mine, {**other, "seconds": 2.2})
    deaf = {name: value for name, value in other.items() if name != "comment"}
    assert notes.differences({**wishes, "unheard": ("comment",)}, mine, deaf) == []         # FFmpeg may miss it, the core may not
    assert notes.differences({**wishes, "unheard": ("comment",)}, {**mine, "comment": "another"}, deaf)
    assert notes.differences(wishes, {**mine, "artists": ["Søren Ægir; Zoë & Čapek"]}, other)
    assert notes.differences({key: value for key, value in wishes.items() if key != "disc"}, mine, other)      # and one that nobody asked for


def test_the_judge_of_a_songs_words_holds_no_guessed_length_against_ffmpegs(judges, monkeypatch, tmp_path):
    notes = judges.judge_notes
    told = {"title": "x", "seconds": 2.0, "cover": False, "fault": "", "reason": "", "estimated": False}
    monkeypatch.setattr(notes.subprocess, "run", lambda *_args, **_more: types.SimpleNamespace(returncode=0, stdout=json.dumps(told), stderr=""))
    assert notes.ours(tmp_path / "program", tmp_path / "song.mp3", tmp_path / "scratch") == {"title": "x", "seconds": 2.0}
    told["estimated"] = True
    with pytest.raises(ValueError, match="estimates"):
        notes.ours(tmp_path / "program", tmp_path / "song.mp3", tmp_path / "scratch")


@pytest.mark.parametrize("kind", ["mp3", "vorbis", "opus", "aac", "aac with noise", "vectors"])
def test_no_judge_lets_a_sound_pass_that_is_no_number(judges, kind):
    """Such a sound is above no limit. It may be the last sample of all, where nobody listens for noise or a fade ends."""
    rate, frames = 44100, 40 * 1152
    random = np.random.default_rng(1)
    turns = 2 * np.pi * np.arange(frames) / rate
    song = np.stack([0.4 * np.sin(turns * 440), 0.3 * np.sin(turns * 1000)], 1).astype(np.float32)
    song += random.normal(0, 1e-3, song.shape).astype(np.float32)                   # or a shift could not be told
    noise = random.normal(0, 1e-3, song.shape) if kind == "aac with noise" else None
    mine = judges.Unpacked(rate, 3, song, noise=noise)
    if kind == "vectors":
        file = (bytes([0xFF, 0xFB, 0x90, 0x00]) + bytes(413)) * 40                   # heads of 40 frames, 128 kbit/s in stereo
        reference = np.rint(song[1152:] * 32768).ravel()                             # which leaves out what is damaged

        def wrong(sound):
            return judges.judge_outside.vector_agrees(judges.replace(mine, data=sound), file, reference, [[0, 1152]], True)["wrong"]
    else:
        file = judges.judge_files.File("song", Path("song"), "", kind.split()[0], rate=rate)

        def wrong(sound):
            return judges.compared(file, judges.replace(mine, data=sound), judges.Unpacked(rate, 3, song))["wrong"]

        let_pass = judges.unnoticed(file, mine, judges.Unpacked(rate, 3, song), {})
        assert not [name for name in let_pass if name.startswith(tuple(judges.no_numbers(song)))]
    assert wrong(song) == []
    spoiled = judges.no_numbers(song)
    assert len(spoiled) == 2 and all(not np.isfinite(sound[-1, 0]) and wrong(sound) for sound in spoiled.values())
    assert judges.no_numbers(np.zeros((9, 2), np.int16)) == {}                       # there everything is a number


def test_the_judge_of_two_sides_knows_one_channel_with_their_power_from_every_other(judges):
    """HE-AAC v2: sides made as the format makes them, of a sound and a late copy of it, one side louder than the other."""
    random = np.random.default_rng(3)
    song = random.normal(0, 0.05, 24 * 2048 + 700)
    song[9 * 2048:12 * 2048] = 0                                                     # longer than the copy rings on
    copy = np.concatenate([np.zeros(900), song[:-900]])
    side = 10 ** (6 / 20)
    left, right = np.sqrt(2 / (1 + side ** 2)) * side, np.sqrt(2 / (1 + side ** 2))
    two = np.stack([left * (0.9 * song + 0.436 * copy), right * (0.9 * song - 0.436 * copy)], 1)
    noticed: dict[str, bool] = {}
    assert judges.two_sides(song[:, None], two, 2048, noticed)["wrong"] == []
    assert noticed and all(noticed.values()), noticed
    late = np.roll(song, 3 * 2048)[:, None]
    assert judges.judge_drawn.as_two(late, two, 2048)["wrong"]
    # Where both sides are the same, neither of them alone is wrong: that has to be seen in another song.
    noticed = {}
    assert judges.two_sides(song[:, None], np.stack([song, song], 1), 2048, noticed)["wrong"] == []
    assert not noticed["the left side alone"] and noticed["silence"]


@pytest.mark.parametrize("length", [1.0, 1.5, 2.0, 2.5, 5.0])
def test_the_judge_of_two_sides_lets_a_rest_pass_and_no_hole(judges, length):
    """In a rest the late copy still sounds on in the two sides. In a hole they have the song itself."""
    random = np.random.default_rng(5)

    def two(song):
        copy = np.concatenate([np.zeros(900), song[:-900]])
        return np.stack([1.2 * (0.9 * song + 0.436 * copy), 0.75 * (0.9 * song - 0.436 * copy)], 1)

    for _ in range(8):
        whole, begin = random.normal(0, 0.05, 20 * 2048 + 700), int(random.integers(5 * 2048, 10 * 2048))
        rests = whole.copy()
        rests[begin:begin + int(length * 2048)] = 0
        assert judges.judge_drawn.as_two(rests[:, None], two(rests), 2048)["wrong"] == []
        assert judges.judge_drawn.as_two(rests[:, None], two(whole), 2048)["wrong"]


def _by_levels(judges, packets=24):
    """Two sides of one sound that differ in their loudness only: FFmpeg's, and what the format's way between two levels adds to the core's."""
    song = np.random.default_rng(6).normal(0, 0.05, packets * 2048)
    even = np.stack([1.2 * song, 0.75 * song], 1)
    return song, even, even * np.linspace(-0.02, 0.02, len(song))[:, None], judges.judge_drawn


def _only_band(data, band):
    """What of it lies in one band of the filterbank."""
    lines = np.fft.rfft(data, axis=0)
    width = len(lines) // 64
    lines[:band * width], lines[(band + 1) * width:] = 0, 0
    return np.fft.irfft(lines, len(data), axis=0)


def test_the_judge_of_two_sides_by_their_levels_lets_pass_what_is_known_and_nothing_else(judges):
    _song, even, straight, drawn = _by_levels(judges)
    mine = even - straight
    right = drawn.by_levels(mine, even, straight, 2048)
    assert right["wrong"] == [] and right["places"] and not right["unjudged"]
    assert drawn.by_levels(mine, even, straight * 0, 2048)["wrong"], "the way between two levels is no rounding"
    for band in (0, 2, 13, 50):                                                       # the smallest step of a level, in one band of one packet
        step = _only_band(even, band) * (10 ** (0.885 / 20) - 1)
        step[:9 * 2048] = step[10 * 2048:] = 0
        assert drawn.by_levels(mine + step, even, straight, 2048)["wrong"]
    # A level that is wrong in the lowest band only is no excuse for what is heard of it above, however suddenly it begins.
    begins = _only_band(even, 1)
    begins[:9 * 2048] = 0
    assert drawn.by_levels(mine + begins, even, straight, 2048)["missed"] > 15 * 2 * 3
    last = mine[:-100].copy()                                                         # behind the last whole packet nothing is compared
    last[-1, 1] = np.nan
    assert drawn.by_levels(last, even[:-100], straight[:-100], 2048)["wrong"]


def test_the_judge_of_the_lowest_bands_hears_a_level_in_the_wrong_one_and_not_that_ffmpeg_cuts_them_finer(judges):
    _song, even, _straight, drawn = _by_levels(judges)
    second = _only_band(even, 1)

    def heard(decibels, band=second):
        return drawn.by_lowest(even + band * (10 ** (decibels / 20) - 1), even, 2048)

    assert heard(0)["lowest"] == pytest.approx(0, abs=1e-9)
    for decibels in (-0.57, 0.57):                                                    # as far as right songs lie apart
        assert heard(decibels)["wrong"] == [] and heard(decibels)["lowest"] == pytest.approx(0.57, abs=0.1)
        assert heard(2 * decibels)["wrong"]                                            # and as near as wrong ones come
    late = second.copy()
    late[:12 * 2048] = 0
    assert heard(-2, late)["wrong"] and heard(-20, _only_band(even, 9))["wrong"] == []
    begins = even.copy()
    begins[:2 * 2048] = 0                                                             # there FFmpeg rises to its first level
    assert drawn.by_lowest(begins, even, 2048)["wrong"] == []
    last = np.concatenate([even, even[:100]])
    last[-1, 1] = np.nan                                                              # behind the last whole packet
    assert drawn.by_lowest(last, np.concatenate([even, even[:100]]), 2048)["wrong"]
    for sound in (even * 0, even * np.nan):
        assert drawn.by_lowest(sound, even, 2048)["wrong"]


def test_how_far_two_sides_are_apart_is_told_in_decibels_of_their_loudness(judges):
    song, alike, _straight, drawn = _by_levels(judges)
    louder = alike * [10 ** (2 / 20), 1]
    louder[5 * 2048:6 * 2048] *= 10 ** (3 / 20)
    figures = drawn.side_by_side(louder, alike, 2048)
    assert figures["moment"] == pytest.approx(5, abs=0.3) and 2 < figures["song"] < 2.5 and 1 < figures["mean"] < 1.5
    assert set(drawn.side_by_side(alike, alike, 2048).values()) == {0.0}
    assert drawn.side_by_side(alike * 0, alike * 0, 2048) == {}


def test_a_side_may_be_louder_than_its_level_by_what_the_late_copy_can_add_and_no_more(judges):
    drawn, turns = judges.judge_drawn, 2 * np.pi * np.arange(24 * 2048) / 2048
    tone = 0.2 * np.sin(turns * 88)
    alike = np.stack([1.2 * tone, 0.75 * tone], 1)
    together = np.stack([1.2 * tone * 2 ** 0.5, 0 * tone], 1)                         # a steady tone and its copy: all on one side
    assert 3 < drawn.louder_sides(together, alike, 2048) <= drawn.MOMENT
    assert drawn.louder_sides(together * 10 ** (0.1 / 20), alike, 2048) > drawn.MOMENT
    assert drawn.louder_sides(alike[:, ::-1] * 2 ** 0.5, alike, 2048) > drawn.MOMENT


def test_a_file_of_two_sides_is_read_as_it_was_meant_or_not_judged(judges, monkeypatch, tmp_path):
    told: dict = {}
    monkeypatch.setattr(judges.subprocess, "run", lambda *_a, **_more: types.SimpleNamespace(returncode=0, stdout=json.dumps(told), stderr=""))

    def crossed(name="song.m4a", **now):
        told.update({"marks": 57, "ends": 57, "first": 3} | now)
        return judges.crossed(Path("program"), Path(name), tmp_path / "unpacked.raw")

    copies = crossed()
    assert copies.first == 3 and len({copies.one, copies.alike, copies.even, copies.later, Path("song.m4a")}) == 5
    with pytest.raises(ValueError, match="1 of 57 packets"):
        crossed(ends=56)
    with pytest.raises(ValueError, match="nothing is crossed out"):
        crossed(marks=0, ends=0)


def test_the_judge_in_two_channels_takes_the_cores_sides_and_owns_up_to_what_it_would_not_notice(judges, monkeypatch, tmp_path):
    """The core's sides are FFmpeg's but for the way between two levels. In the file itself its lowest bands are others, too, and FFmpeg's sides
    have the late copy in them."""
    song, even, straight, drawn = _by_levels(judges)
    copy = np.concatenate([np.zeros(900), song[:-900]])
    pieces = _only_band(even, 1) * [0.1, -0.1]
    alike, whole = even + pieces, np.stack([1.2 * (0.9 * song + 0.436 * copy), 0.75 * (0.9 * song - 0.436 * copy)], 1)
    off, apart = {"a_band_later": np.roll(even, 40, axis=0) - even}, {"song": 0.0, "even": 0.0}

    def program(command, **_more):
        for name, sound in {"straight": straight, **off}.items():
            sound.astype("<f4").tofile(Path(command[3]) / f"{name}.raw")
        said = {"from the formulas": apart[command[2]], "loudest": 0.5, "sounds": ["straight", *off]}
        return types.SimpleNamespace(returncode=0, stdout=json.dumps(said), stderr="")

    sounds = {"song": whole, "alike": alike, "even": even}
    monkeypatch.setattr(judges.subprocess, "run", program)
    monkeypatch.setattr(judges, "theirs", lambda path, **_more: judges.Unpacked(48000, 3, sounds[path.name]))
    first = 700                                                                       # an MP4 file's sound begins inside of a packet
    copies = judges.Copies(Path("one"), Path("alike"), Path("even"), Path("later"), 0)

    def judged(mine):
        noticed: dict[str, bool] = {}
        monkeypatch.setattr(judges, "ours", lambda *_a, **_more: judges.Unpacked(48000, 3, mine[first:].astype("<f4")))
        found = judges.in_two(Path("program"), Path("song"), tmp_path / "unpacked.raw", (even - straight)[first:].astype("<f4"), copies, first, noticed)
        return found, noticed

    figures, noticed = judged(even - straight)
    assert figures["wrong"] == [] and all(noticed.values()) and "a band later" in noticed and len(noticed) > 5
    assert figures["apart"]["by the lowest bands"]["moment"] > 0.5 and figures["apart"]["by the way between two levels"]["mean"] > 1e-3
    assert figures["apart"]["by the width"]["mean"] > 0.3 and figures["louder than FFmpeg"] <= drawn.MOMENT
    assert judged(even)[0]["wrong"], "FFmpeg's own sides are not what the core has to play"
    assert judged(even - straight + pieces)[0]["wrong"], "in the copy no band is cut, and nothing excuses a lowest one"
    off = {"a_click_at_the_edge": np.where(np.arange(len(song)) == drawn.SETTLED * 2048, 0.01, 0)[:, None] * [1, 1]}
    assert any("a click at the edge" in one for one in judged(even - straight)[0]["wrong"])  # no window sees it there
    with pytest.raises(ValueError, match="of the copy"):
        judged((even - straight)[:-1])
    for which in apart:                                                               # of the file itself, and of the copy
        for apart[which] in (1e-6, float("nan")):
            with pytest.raises(ValueError, match="from the formulas"):
                judged(even - straight)
        apart[which] = 0.0


def test_the_judge_keeps_what_it_refuses_but_nothing_of_others(judges, tmp_path):
    files = [judges.judge_files.File(name, tmp_path / name, encoder, "aac") for name, encoder in
             (("good", "fdkaac"), ("bad", "fdkaac"), ("published", "outside"), ("never made", "fdkaac"))]
    for file in files[:3]:
        file.path.write_bytes(file.name.encode())
    results = {file.name: {"wrong": [] if file.name == "good" else ["something"]} for file in files}
    judges.keep_refused(files, results, tmp_path / "refused")
    assert {path.name: path.read_bytes() for path in (tmp_path / "refused").iterdir()} == {"bad": b"bad"}
    judges.keep_refused(files[:1], results, tmp_path / "none")
    assert not (tmp_path / "none").exists()


def test_the_judge_asks_that_a_file_says_what_of_it_is_not_played(judges, monkeypatch, tmp_path):
    told = {"rate": 48000, "channels": 1, "layout": 4, "type": "f32", "bits": 32, "told": 9, "gaps": [], "next": 0, "fault": "", "reason": "", "needs": -1}

    def unpack(said, measured, **more):
        np.zeros(9, "<f4").tofile(tmp_path / "raw")
        monkeypatch.setattr(judges, "asked", lambda *_a: {**told, "not_played": said, "measured": {"frames": 9, "not_played": measured}, **more})
        return lambda **wanted: judges.ours(Path("program"), Path("song"), tmp_path / "raw", 0, False, **wanted)

    assert unpack("width", "width")(not_played="width").told == 9
    for said, measured, wanted in (("", "", "stereo"), ("stereo", "", "stereo"), ("stereo", "stereo", "")):
        with pytest.raises(ValueError, match="not played"):
            unpack(said, measured)(not_played=wanted)
    assert unpack("", "", fault="unsupported", reason="so")(says="so")
    for reason, wanted in (("so", ""), ("other", "so")):
        with pytest.raises(ValueError, match="something wrong"):
            unpack("", "", fault="unsupported", reason=reason)(says=wanted)


def test_the_judge_lets_an_encoders_file_differ_by_its_own_rounding_and_by_nothing_else(judges, monkeypatch):
    """Loud music stops, and the packet behind it holds what is left of FFmpeg's rounding of the loud one."""
    random = np.random.default_rng(8)
    packets, stop = 8, 5 * 2048
    song = np.stack([np.sin(2 * np.pi * np.arange(packets * 2048) * turns / 2048) for turns in (88, 104)], 1) * 0.3
    song += random.normal(0, 1e-3, song.shape)
    song[stop:] *= 1e-3
    there = np.zeros((len(song), 1))
    there[stop:stop + 2048] = 3e-9
    there[stop - 40:stop - 30] = 1e-6                                                # and one sharp place in the loud part
    rounds = random.normal(0, 1, (8, *song.shape)) * (there + 1e-12)
    file = judges.judge_files.File("song.aac", Path("song.aac"), "", "he_aac", rate=48000, original=song)
    monkeypatch.setattr(judges, "beside_original", lambda file, mine, other, figures: other)
    asked = []
    mine = judges.Unpacked(48000, 3, song, rounds=lambda: asked.append(1) or rounds)

    def judged(off, mine=mine):
        return judges.compared(file, judges.replace(mine, data=song + off), judges.Unpacked(48000, 3, song))

    right = random.normal(0, 1, song.shape) * there
    right[stop - 35] = 3e-6                                                          # beyond the furthest that any file may differ
    assert not judged(right / 1e4)["wrong"] and not asked                            # within every limit: nobody asks
    figures = judged(right)
    assert not figures["wrong"] and figures["rounded"]["samples"] and figures["rounded"]["places"] and asked
    assert figures["rounded"]["packet"] == stop // 2048
    assert len(judged(right, judges.replace(mine, rounds=None))["wrong"]) == 2       # by the limits for every file it is wrong twice
    assert judged(right * 30)["wrong"]                                               # so much no rounding explains
    assert judged(np.roll(right, 2048 + 100, axis=0))["wrong"]                       # nor the same in another place
    kinds = judges.unnoticed(file, judges.replace(mine, data=song + right), judges.Unpacked(48000, 3, song), {**figures, "in FFmpeg's from": 0})
    assert kinds == []                                                               # one step of a level in that very packet among them
    deaf = {**figures["rounded"], "softest": None}
    assert judges.unnoticed(file, mine, judges.Unpacked(48000, 3, song), {"rounded": deaf})
    loose = judges.compared(file, judges.replace(mine, data=song + right, rounds=lambda: random.normal(0, 1e-5, rounds.shape)), judges.Unpacked(48000, 3, song))
    assert any("prove nothing" in one for one in loose["wrong"])                     # a rounding so large excuses too much


def test_an_exact_file_may_not_begin_a_frame_early_or_late_and_only_fdkaacs_a_little_early(judges):
    random = np.random.default_rng(4)
    steps = random.normal(0, 1, (30000, 2)).cumsum(axis=0)                           # most of it is low
    whole = (steps - steps.mean(0)) / np.abs(steps).max() / 2
    original, first = whole[2000:26000], 2000

    def said(encoder, step, units=22050):
        file = judges.judge_files.File("song.m4a", Path("song.m4a"), encoder, "he_aac", rate=44100, original=original)
        return judges.out_of_place(file, judges.lateness(whole[first + step:first + step + len(original)], original), 44100, units)

    assert not said("afconvert -f m4af -d aach", 0) and not said("fdkaac -S", 0)
    for step in (-1, 1):
        assert said("afconvert -f m4af -d aach", step) and said("fdkaac -S", step, 44100)
    assert not said("fdkaac -S", 1) and said("fdkaac -S", 2) and said("fdkaac -S", -1)  # one frame more cut off is early by one
    file = judges.judge_files.File("song.m4a", Path("song.m4a"), "afconvert", "he_aac", rate=44100, original=original)
    mine, other = judges.Unpacked(44100, 3, whole[first:first + len(original)]), judges.Unpacked(44100, 3, whole)
    figures = {"in FFmpeg's from": first, "units": 22050}
    assert judges.cut_wrongly(file, mine, other, figures) == []
    assert len(judges.cut_wrongly(judges.replace(file, path=Path("song.aac")), mine, other, figures)) == 2


def test_what_the_core_itself_is_off_from_the_formulas_is_no_rounding(judges, monkeypatch, tmp_path):
    def program(command, **_more):
        np.zeros((8, 4096, 2), "<f4").tofile(command[3])
        return types.SimpleNamespace(returncode=0, stdout=json.dumps({"from the formulas": apart, "loudest": 0.5}), stderr="")

    monkeypatch.setattr(judges.subprocess, "run", program)
    apart = 2.0 ** -25
    assert judges.rounded(Path("program"), Path("song.aac"), tmp_path / "unpacked.raw", 2).shape == (8, 4096, 2)
    for apart in (1e-6, float("nan")):
        with pytest.raises(ValueError, match="from the format's formulas"):
            judges.rounded(Path("program"), Path("song.aac"), tmp_path / "unpacked.raw", 2)


def test_the_judge_of_noise_hears_the_very_end_and_a_second_time_that_is_no_number(judges):
    """How far two sounds may be apart is told by what the core gives the second time: were that no number, all would pass."""
    rate, random = 44100, np.random.default_rng(1)
    song = random.normal(0, 0.1, (40 * 1152 + 700, 2)).astype(np.float32)
    file = judges.judge_files.File("song", Path("song"), "", "aac", rate=rate)
    other, good = judges.Unpacked(rate, 3, song), judges.Unpacked(rate, 3, song, noise=random.normal(0, 1e-3, song.shape))
    assert judges.compared(file, good, other)["wrong"] == []
    for place in (0, len(song) // 2, -1):
        for none in (np.nan, np.inf, -np.inf):
            noise = good.noise.copy()
            noise[place, 1] = none
            assert judges.compared(file, judges.replace(good, noise=noise), other)["wrong"]
    for end in (np.zeros((700, 2)), random.normal(0, 0.3, (700, 2))):
        spoiled = np.concatenate([song[:-700], end.astype(np.float32)])
        assert judges.compared(file, judges.replace(good, data=spoiled), other)["wrong"]


def test_the_judge_of_loudness_refuses_a_height_that_is_no_number(judges):
    song, other = {"loudness": -20.0, "peak": 0.5}, ((-20.05, -19.95), -6.0)
    assert judges.judge_loudness.wrong(song, other) == []
    for spoiled in ({"peak": np.nan}, {"peak": np.inf}, {"loudness": np.nan}, {"loudness": np.inf}):
        assert judges.judge_loudness.wrong({**song, **spoiled}, other)
    assert judges.judge_loudness.wrong(song, (other[0], np.nan))
    quiet = (other[0], judges.judge_loudness.LOWEST - 4.0)                           # there FFmpeg only says that it is no higher
    assert judges.judge_loudness.wrong({**song, "peak": 0.001}, quiet) == []
    for spoiled in (0.5, np.nan, np.inf):
        assert judges.judge_loudness.wrong({**song, "peak": spoiled}, quiet)


def test_both_systems_bring_the_judges_report_and_each_its_own():
    for target in remote.AUDIO_TARGETS.values():
        assert f"{target.key}_judge_{TOKEN}.json" in target.report_names(TOKEN)
        for kind, linux in (("null_sink", True), ("controls", True), ("listing", False)):
            assert (f"{target.key}_{kind}_{TOKEN}.json" in target.report_names(TOKEN)) == (target.key.endswith("linux") == linux)


@pytest.fixture
def controls(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "native" / "audio"))
    import controls

    return controls


def test_every_control_names_code_that_is_there_and_a_test_that_exists(controls):
    """Read from the sources, nothing is compiled. The runner takes each piece out and lets the test fail."""
    table = json.loads(controls.TABLE.read_text(encoding="utf-8"))
    assert table and controls.problems(table) == []
    broken = [{**table[0], "code": "code that is nowhere"}, {**table[0], "test": "no_such_test"}]
    assert len(controls.problems(broken)) == 3                              # both, and the name used twice


@pytest.mark.parametrize("first", [True, False])
def test_a_machine_stops_at_the_first_control_that_is_not_caught_only_where_that_is_asked(controls, tmp_path, monkeypatch, first):
    class Tools:
        generator: list[str] = []

        def run(self, *_args) -> None: ...

        def configure(self, *_args) -> None: ...

    tried = []
    monkeypatch.setattr(controls, "Tools", Tools)
    monkeypatch.setattr(controls.libraries, "prepare", lambda *_args, **_how: [])
    monkeypatch.setattr(controls.shutil, "copytree", lambda _source, copy: [
        (copy / entry["file"]).parent.mkdir(parents=True, exist_ok=True) or (copy / entry["file"]).write_text(entry["code"], encoding="utf-8")
        for entry in json.loads(controls.TABLE.read_text(encoding="utf-8"))])
    monkeypatch.setattr(controls, "run_test", lambda _program, test, _scratch: (tried.append(test) or 0, "nothing noticed"))
    report = tmp_path / "report.json"
    monkeypatch.setattr(sys, "argv", ["controls.py", "--work", str(tmp_path / "work"), "--libraries", str(tmp_path), "--json", str(report),
                                      "--part", "1/100", *(["--first"] if first else [])])
    assert controls.main() == 1
    assert (len(json.loads(report.read_text(encoding="utf-8"))["controls"]) == 1) == first and len(set(tried)) >= 1


def test_a_control_counts_only_where_its_own_change_fails_a_test_that_passed_before(controls, tmp_path, monkeypatch):
    """The compiler and the test program are pretended: a test needs a word in what was compiled last."""
    source, work, report = tmp_path / "core", tmp_path / "work", tmp_path / "report.json"
    source.mkdir()
    pieces = {"one.cpp": "first second", "two.cpp": "third fourth"}
    for name, text in pieces.items():
        (source / name).write_text(text, encoding="utf-8")
    needs = {"first?": "first", "second?": "second", "third?": "third", "never": "a word that is nowhere"}
    tried = [("one.cpp", "first", "", "first?", True),
             ("two.cpp", "third", "", "first?", False),         # the change before this one is gone again
             ("one.cpp", "second", "broken", "second?", False),  # does not compile, which proves nothing
             ("two.cpp", "fourth", "", "second?", False),       # nor does it for the next one
             ("one.cpp", "second", "", "second?", True),
             ("one.cpp", "first", "", "second?", False),        # in the same file as the one before
             ("two.cpp", "fourth", "", "never", False),         # fails with everything in place
             ("two.cpp", "third", "", "third?", True)]
    table = [{"name": str(i), "file": file, "code": code, "without": without, "test": test}
             for i, (file, code, without, test, _caught) in enumerate(tried)]
    (tmp_path / "table.json").write_text(json.dumps(table), encoding="utf-8")
    compiled, builds, runs = {}, [], []

    class Tools:
        generator: list[str] = []

        def configure(self, *_args) -> None: ...

        def run(self, _command) -> None:
            now = {name: (work / "source" / name).read_text(encoding="utf-8") for name in pieces}
            builds.append([name for name in pieces if now[name] != pieces[name]])
            if any("broken" in text for text in now.values()):
                raise controls.subprocess.CalledProcessError(1, "a compiler")
            compiled.update(now)

    def run_test(_program, test, _scratch):
        runs.append((len(builds), test))
        return int(needs[test] not in " ".join(compiled.values())), "said"

    asked = []
    monkeypatch.setattr(controls, "SOURCE", source)
    monkeypatch.setattr(controls, "TABLE", tmp_path / "table.json")
    monkeypatch.setattr(controls, "problems", lambda _table: [])
    monkeypatch.setattr(controls, "Tools", Tools)
    monkeypatch.setattr(controls, "run_test", run_test)
    monkeypatch.setattr(controls.libraries, "prepare", lambda *_args, **how: asked.append(how) or [])
    monkeypatch.setattr(sys, "argv", ["controls.py", "--work", str(work), "--libraries", str(tmp_path / "libraries"), "--json", str(report)])
    assert controls.main() == 1
    results = json.loads(report.read_text(encoding="utf-8"))["controls"]
    assert {name: result["caught"] for name, result in results.items()} == {str(i): one[-1] for i, one in enumerate(tried)}
    assert builds == [[]] + [[file] for file, _code, _without, test, _caught in tried if test != "never"]
    assert sorted(test for built, test in runs if built == 1) == sorted(needs)          # each once, before the first change
    assert asked == [{"programs": False}]


def test_libraries_with_the_judges_encoders_serve_who_needs_none_but_not_the_other_way(controls, tmp_path, monkeypatch):
    libraries, commands = controls.libraries, []
    prefix, work = tmp_path / "libraries", tmp_path / "work"

    def run(command):
        commands.append(command)
        if "--build" in command:
            Path(command[2]).mkdir(parents=True, exist_ok=True)
            (Path(command[2]) / "encoder").write_text("a program", encoding="utf-8")

    monkeypatch.setattr(libraries, "os", types.SimpleNamespace(name="posix"))
    monkeypatch.setattr(libraries, "table", lambda: {"one": {"program": "encoder", "only_licence": True}})
    monkeypatch.setattr(libraries, "_fetch", lambda name, _pin, folder: folder / name)
    monkeypatch.setattr(libraries, "_licence", lambda *_args: None)
    for programs, builds in ((False, False), (False, False), (True, True), (True, False), (False, False)):
        commands.clear()
        assert libraries.prepare(prefix, work, run, [], programs=programs) == []
        assert bool(commands) == builds
    assert (prefix / "bin" / "encoder").is_file()


def test_what_several_machines_have_tried_is_one_whole_list_or_none(controls, tmp_path):
    table = json.loads(controls.TABLE.read_text(encoding="utf-8"))
    machines = [int(one) for one in re.findall(r'"controls (\d+)/\d+"', WORKFLOW.read_text(encoding="utf-8"))]
    assert machines == list(range(1, len(machines) + 1)) and len(machines) > 1

    def verdict(spoil=lambda parts: None) -> tuple[int, dict]:
        parts = [{"ok": True, "controls": {entry["name"]: {"caught": True} for entry in controls.share(table, one, len(machines))}}
                 for one in machines]
        spoil(parts)
        files = [tmp_path / f"part_{i}.json" for i in range(len(parts))]
        for file, part in zip(files, parts):
            file.write_text(json.dumps(part), encoding="utf-8")
        code = controls.merge(files, tmp_path / "all.json")
        return code, json.loads((tmp_path / "all.json").read_text(encoding="utf-8"))

    code, whole = verdict()
    assert code == 0 and whole["ok"] and list(whole["controls"]) == [entry["name"] for entry in table]
    first = table[0]["name"]
    for spoil in (lambda parts: parts.pop(),                                                # a machine that never answered
                  lambda parts: parts[0]["controls"].pop(first),                            # one it has left out
                  lambda parts: parts[1]["controls"].update({first: {"caught": True}}),     # one that was tried twice
                  lambda parts: parts[0]["controls"].update({first: {"caught": False}}),
                  lambda parts: parts[0]["controls"].update({"of another table": {"caught": True}})):
        code, spoiled = verdict(spoil)
        assert code == 1 and not spoiled["ok"]


#: The systems' and the compilers' own headers. Every other one is a library's and stays in the folder of its codec.
SYSTEM_HEADERS = {"windows.h", "sddl.h", "dirent.h", "fcntl.h", "sys/eventfd.h", "sys/file.h", "sys/mman.h", "sys/stat.h", "unistd.h",
                  "dlfcn.h", "Python.h", "emmintrin.h"}
#: What reaches a sound device, each in the one file that may.
DEVICE_HEADERS = {
    "device/wasapi.cpp": {"mmreg.h", "objbase.h", "propidl.h", "audioclient.h", "audiopolicy.h", "avrt.h", "mmdeviceapi.h", "propsys.h"},
    "io/behind.cpp": {"pthread.h", "sched.h"},
    "device/pulse.cpp": {"pthread.h", "sched.h", "sys/time.h", "pulse/pulseaudio.h"},
}
LIBRARY_HEADERS = {"flac": "FLAC/", "mp3": "minimp3", "opus": "opus", "vorbis": "vorbis/", "wavpack": "wavpack"}


def _strays(sources: Path) -> list[str]:
    """Includes of a library outside its own codec's folder, or of one the product does not have at all."""
    found = []
    for path in sorted(sources.rglob("*")):
        if path.suffix not in (".h", ".cpp"):
            continue
        parts = path.relative_to(sources).parts
        own = LIBRARY_HEADERS.get(parts[1]) if parts[0] == "codecs" and len(parts) > 2 else None
        known = SYSTEM_HEADERS | DEVICE_HEADERS.get("/".join(parts), set())
        for name in re.findall(r"^\s*#\s*include\s*<([^>]+\.h)>", path.read_text(encoding="utf-8"), re.MULTILINE):
            if name not in known and not (own and name.startswith(own)):
                found.append(f"{'/'.join(parts)}: {name}")
    return found


def test_no_library_is_seen_outside_the_folder_of_its_codec(tmp_path):
    assert _strays(ROOT / "native" / "audio" / "src") == []
    for place, header in (("engine/deck.cpp", "FLAC/stream_decoder.h"), ("codecs/codec.h", "opus.h"),
                          ("codecs/mp3/mp3_codec.cpp", "mpg123.h"), ("containers/ogg_file.cpp", "ogg/ogg.h"),
                          ("device/device_output.cpp", "audioclient.h"), ("engine/engine.cpp", "pulse/pulseaudio.h")):
        source = tmp_path / place
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text(f"#include <vector>\n#include <{header}>\n", encoding="utf-8")
        assert _strays(tmp_path) == [f"{place}: {header}"]                  # the control: planted, it is found
        source.unlink()


@pytest.mark.parametrize("kind", audio.SAYS)
def test_a_module_that_needs_more_than_the_system_has_is_refused(built, monkeypatch, kind):
    for data, reason in ((_elf(monkeypatch, ("libc.so.6", "libavcodec.so.61")), "libavcodec"),
                         (_elf(monkeypatch, ("libc.so.6",), version="GLIBC_2.38"), "GLIBC_2.38"),
                         (_elf(monkeypatch, ("libc.so.6",), runpath="/home/runner/lib"), "search path"),
                         (b"no library at all", "no linux-x86_64 library")):
        _rewrite(built, modules={kind: data},
                 reports={kind: {**built.checks[kind], "module_sha256": hashlib.sha256(data).hexdigest()}})
        with pytest.raises(remote.RemoteBuildError, match=reason):
            built()


def test_a_windows_module_may_import_only_what_every_windows_has(monkeypatch, tmp_path):
    module = tmp_path / "m.pyd"
    monkeypatch.setattr(audio, "read_imports", lambda _path: {"kernel32.dll": (), "python3.dll": ()})
    assert audio.file_problems(module, "windows-x86_64") == []
    monkeypatch.setattr(audio, "read_imports", lambda _path: {"kernel32.dll": (), "msvcp140.dll": ()})
    assert audio.file_problems(module, "windows-x86_64") == ["it needs msvcp140.dll"]
    monkeypatch.undo()
    module.write_bytes(b"no library at all")
    assert audio.file_problems(module, "windows-x86_64")


def test_the_module_and_its_loader_speak_the_same_abi():
    assert audio.contract(lambda name: (ROOT / name).read_text(encoding="utf-8"))["native_abi"] == core_module.EXPECTED_ABI


def test_the_targets_are_their_own_and_place_the_module_where_the_loader_looks():
    from tools import build_runner

    assert not set(remote.AUDIO_TARGETS) & (set(remote.TARGETS) | set(remote.MODULE_TARGETS))
    offered = {job.key for mode in ("github", "venv", "normal") for job in build_runner.jobs_for_mode(mode, ROOT)}
    assert not offered & set(remote.AUDIO_TARGETS)
    # Of the three only the app's own sounds are in a product.
    for target in remote.TARGETS.values():
        assert not {Path(name).name for name in target.artifacts} & {f"{name}.pyd" for name in loader.FOLDERS}
        assert f"app_sound/{core_module.APP_SOUND}.pyd" in target.artifacts
    looked = {**loader.FOLDERS, core_module.APP_SOUND: core_module.app_sound_folder().relative_to(ROOT).as_posix()}
    assert set(audio.MODULES.values()) == set(looked)
    placed = {f"release/{file}" for target in remote.AUDIO_TARGETS.values() for file in audio.modules(target).values()}
    for name, folder in looked.items():
        assert any(file.startswith(f"{folder}/{name}") for file in placed)
    for target in remote.AUDIO_TARGETS.values():
        assert {str(Path(file).parent.as_posix()) for file in audio.modules(target).values()} == set(target.payload_dirs)
        assert f"target={target.key}" in target.dispatch_inputs(COMMIT, TOKEN)


def _block(text: str, head: str) -> str:
    """The lines indented under the first line that starts with ``head``."""
    lines = text[text.index("\n" + head) + 1:].splitlines()
    depth = len(lines[0]) - len(lines[0].lstrip())
    inside = []
    for line in lines[1:]:
        if line.strip() and len(line) - len(line.lstrip()) <= depth:
            break
        inside.append(line)
    return "\n".join(inside)


def _by_hand_and_pinned(text: str, *others: str) -> None:
    assert re.findall(r"^  (\w+):", _block(text, "on:"), re.MULTILINE) == ["workflow_dispatch", *others]
    assert _block(text, "permissions:").strip() == "contents: read"
    # A workflow input reaches a script only through the environment, never as text inside it; every action is pinned.
    scripts = re.findall(r"^        run: .*\n(?:(?: {9,}.*)?\n)*", text, re.MULTILINE)
    assert len(scripts) > 4 and not any("${{" in script for script in scripts)
    uses = re.findall(r"uses: (\S+)", text)
    assert uses and all(re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", name) for name in uses)


def test_the_workflow_is_started_by_hand_or_by_a_product_and_builds_exactly_the_targets():
    text = WORKFLOW.read_text(encoding="utf-8")
    _by_hand_and_pinned(text, "workflow_call")
    options = re.search(r"options: \[(.+)\]", text)[1]
    assert {name.strip() for name in options.split(",")} == {*remote.AUDIO_TARGETS, "apple_files"}
    title = re.search(r"^run-name: (.+)$", text, re.MULTILINE)[1]
    for target in remote.AUDIO_TARGETS.values():
        assert (title.replace("${{ inputs.target }}", target.key).replace("${{ inputs.token }}", TOKEN)
                == f"SRPSS native {target.source} ({target.key}-{TOKEN})")
    others = {path.name: path.read_text(encoding="utf-8") for path in WORKFLOW.parent.glob("*.yml") if path not in (WORKFLOW, SEARCH)}
    assert others and not any("native/audio" in other for other in others.values())
    # A product calls all of it, for its own system. A foreign server that does not answer stops the core's own builds, which
    # have no such input, and no product.
    callers = {name: re.search(rf"uses: \./\.github/workflows/{WORKFLOW.name}\n    with:\n(?:      .+\n)*?      target: (\w+)\n", other)
               for name, other in others.items() if WORKFLOW.name in other}
    assert {name: found and found[1] for name, found in callers.items()} == {
        "windows-build.yml": "audio_module", "linux-build.yml": "audio_module_linux"}
    called, by_hand = text.split("  workflow_call:\n")[1].split("\npermissions:")[0], text.split("  workflow_call:\n")[0]
    assert "      product:\n" in called and "        default: true" in called and "product:" not in by_hand
    assert "ABSENT: ${{ inputs.product && '--absent-allowed' || '' }}" in text and text.count("--absent-allowed") == 1
    # What is downloaded comes from the last job, which waits for all the others and fails with them.
    last = _block(text, "  finish:")
    assert "needs: parts\n" in last and "needs.parts.result == 'success'" in last
    assert "controls.py --merge" in last and "name: srpss-${{ inputs.target }}\n" in last
    assert text.count("name: srpss-${{ inputs.target }}\n") == 1


def test_a_product_looks_for_an_earlier_build_first_and_a_build_by_hand_never_does():
    text = WORKFLOW.read_text(encoding="utf-8")
    find, parts, last = (_block(text, f"  {job}:") for job in ("find", "parts", "finish"))
    assert "if: ${{ inputs.product &&" in find and "find-build --target" in find and "build.py --compiler" in find
    # Asked where it would be built: the compiler comes with the machine.
    runs_on = re.findall(r"runs-on: (.+)", find + parts)
    assert len(runs_on) == 2 and runs_on[0] == runs_on[1]
    # Built only where nothing was found, and never where the search itself has refused.
    condition = re.sub(r"\s+", " ", re.search(r"if: >-\n(.+?)\}\}", parts, re.DOTALL)[1])
    assert "needs.find.result == 'skipped' || (needs.find.result == 'success' && needs.find.outputs.run_id == '')" in condition
    # Both ways end in the same two words for the product: which run, and what digest.
    for word, source in (("run_id", "${{ github.run_id }}"), ("digest", "${{ steps.artifact.outputs.artifact-digest }}")):
        assert f"value: ${{{{ jobs.find.outputs.{word} || jobs.finish.outputs.{word} }}}}" in text
        assert f"{word}: ${{{{ steps.find.outputs.{word} }}}}" in find and f"{word}: {source}" in last


def test_the_first_failure_ends_a_products_audio_build_and_a_build_by_hand_tells_all():
    parts = _block(WORKFLOW.read_text(encoding="utf-8"), "  parts:")
    # GitHub ends the other machines of one matrix only: the build and its controls are in one.
    assert "fail-fast: ${{ inputs.product == true }}" in parts
    listed = [json.loads(one) for one in re.findall(r"'(\[.+?\])'", re.search(r"part: (.+)", parts)[1])]
    shares = [name.removeprefix("controls ") for name in listed[0][1:]]
    assert listed == [["build", *(f"controls {share}" for share in shares)], ["build"]]
    assert shares == [f"{number}/{len(shares)}" for number in range(1, len(shares) + 1)]
    # Within the build every step behind the compiler goes on after a failure for a hand's build alone.
    behind = parts[parts.index("id: compile\n"):parts.index("- uses: actions/cache/save")]
    going_on = [one for one in re.findall(r"if: (.+)", behind) if "!cancelled()" in one]
    assert len(going_on) >= 8
    assert all("(success() || !inputs.product)" in one or "steps.judge.outcome == 'success'" in one for one in going_on)
    assert "--first" in parts and "FIRST: ${{ inputs.product && '--first' || '' }}" in parts


@pytest.fixture
def search(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "native" / "audio"))
    import search

    return search


def test_the_search_that_learns_knows_every_kind_of_file_and_hands_out_only_what_fails(search):
    text = SEARCH.read_text(encoding="utf-8")
    _by_hand_and_pinned(text)
    kinds = [name.strip() for name in re.search(r"options: \[(.+)\]", text)[1].split(",")]
    assert kinds == ["all", *search.FORMATS] and json.loads(re.search(r"'kinds=(\[.+\])'", text)[1]) == list(search.FORMATS)
    # The folders into which the tests put what the search begins with are named by the codec.
    codecs = (ROOT / "native/audio/src/codecs/codec.h").read_text(encoding="utf-8")
    assert [name.strip().lower() for name in re.search(r"enum class CodecId .*?\{(.+?)\}", codecs)[1].split(",")] == list(search.FORMATS)
    support = (ROOT / "native/audio/tests/support.h").read_text(encoding="utf-8")
    assert re.findall(r'"(\w+)"', re.search(r"kFolders\[\] = \{(.+)\}", support)[1]) == list(search.FORMATS)
    # Every test that damages files by chance gives its files, so a new kind of file cannot be forgotten.
    damaging = set()
    for path in (ROOT / "native/audio/tests").glob("*_test.cpp"):
        for one in re.split(r"^TEST\(", path.read_text(encoding="utf-8"), flags=re.MULTILINE)[1:]:
            if re.search(r"\bsurvive\(", one):
                damaging.add(one[:one.index(")")])
    assert damaging == set(search.TESTS)
    # What leaves the machines: the program for the next job, and what fails.
    assert re.findall(r"^ +name: (parts-\S+|failing-.+)$", text, re.MULTILINE) == ["parts-search", "parts-search", "failing-${{ matrix.kind }}"]
    assert text.count("actions/upload-artifact@") == 2


def test_the_search_ends_before_the_machine_is_taken_away_and_saves_what_it_has(search):
    text = SEARCH.read_text(encoding="utf-8")
    job = text[text.index("\n  search:"):]
    longest = int(re.search(r"10#\$MINUTES <= (\d+)", text)[1])
    all_of_it, its_own = (int(one) for one in re.findall(r"^ +timeout-minutes: (\d+)", job, re.MULTILINE))
    # One more file may have begun in each of the three when its time is over.
    assert longest + 2 * search.MINUTES_AFTER + 3 * 2 * search.SECONDS_OF_A_FILE / 60 < its_own <= all_of_it - 10
    # Saved and handed out however the search has ended: a step that is stopped counts as failed, a job as cancelled.
    behind = job[job.index("id: search\n"):]
    assert re.findall(r"^ +if: (.+)$", behind, re.MULTILINE) == ["${{ always() && steps.search.outcome != 'skipped' }}"] * 2


@pytest.mark.parametrize("what, code, tried, kept, fails, merged, wrong", [
    ("all is well", 0, 900, True, False, 0, ""),
    ("a file fails", 77, 900, True, True, 0, "a cause"),
    ("the program does not start", 1, 0, True, False, 0, "no file says why"),
    ("it stops by itself", 1, 900, True, False, 0, "no file says why"),
    ("nothing was tried", 0, 0, True, False, 0, "tried no file"),
    ("nothing is kept", 0, 900, False, False, 0, "nothing is kept"),
    ("what is kept cannot be made fewer", 0, 900, True, False, 1, "could not be made fewer"),
])
def test_a_run_that_has_not_searched_is_no_success(search, tmp_path, monkeypatch, capsys, what, code, tried, kept, fails, merged, wrong):
    folders = {name: tmp_path / name for name in ("starts", "kept", "failing")}
    (folders["starts"] / "flac").mkdir(parents=True)
    (folders["starts"] / "flac" / "one").write_bytes(b"12")

    def searching(command):
        assert command[-2:] == [str(folders["kept"]), str(folders["starts"] / "flac")]
        if kept:
            for name in ("new", "same"):
                (folders["kept"] / name).write_bytes(b"123")
        if fails:
            found = next(word for word in command if word.startswith("-artifact_prefix=")).split("=", 1)[1]
            Path(found + "crash-1").write_bytes(b"1")
        return code, tried

    def merging(command, **_):
        if kept and not merged:
            (Path(command[-2]) / "new").write_bytes((Path(command[-1]) / "new").read_bytes())
        return search.subprocess.CompletedProcess(command, merged, "", "it stopped")

    monkeypatch.setattr(search, "_search", searching)
    monkeypatch.setattr(search, "_ask", lambda program, file: ("a cause", "all of it"))
    monkeypatch.setattr(search.subprocess, "run", merging)
    assert search.run(tmp_path / "program", "flac", folders["starts"], folders["kept"], folders["failing"], 1, 2) == (1 if wrong else 0), what
    assert wrong in capsys.readouterr().out
    # What is kept is made fewer, or all of it stays; and only what fails is left to be handed out.
    assert {file.name for file in folders["kept"].iterdir()} == (set() if not kept else {"new"} if not merged else {"new", "same"})
    assert [file.name for file in folders["failing"].iterdir()] == (["01"] if fails else [])


def test_the_search_shows_what_its_program_says_and_counts_what_it_has_tried(search, capsys):
    says = "import sys; print('#7: cov: 3 ft: 4\\nINFO: #99 of them\\n#1200: cov: 5 ft: 6\\nover', file=sys.stderr); sys.exit(3)"
    assert search._search([sys.executable, "-c", says]) == (3, 1200)
    assert capsys.readouterr().out.splitlines()[-1] == "over"


def test_the_search_sorts_as_long_as_there_is_time_and_the_slow_files_last(search, tmp_path, monkeypatch):
    files = []
    for name, size in (("timeout-a", 1), ("crash-b", 9), ("crash-c", 5), ("oom-d", 7)):
        files.append(tmp_path / name)
        files[-1].write_bytes(b"1" * size)
    asked = []
    monkeypatch.setattr(search, "_ask", lambda program, file: asked.append(file.name) or (f"cause of {file.name}", ""))
    assert len(search.sort_out(tmp_path, files, tmp_path / "all", 1)) == 4 and asked == ["crash-c", "oom-d", "crash-b", "timeout-a"]
    # Without time nothing is asked any more, but what there is is told and handed out all the same.
    asked.clear()
    told = search.sort_out(tmp_path, files, tmp_path / "none", 1, minutes=0)
    assert not asked and told == [f"01: 4 files: {search.NOT_ASKED}"] and (tmp_path / "none" / "01" / "file").read_bytes() == b"1" * 5


def test_the_search_sorts_what_it_has_found_by_its_cause(search):
    """Control: other numbers are the same cause, another place in the code is another one."""
    def stopped(size: int, place: str) -> str:
        return (f"INFO: Seed: {size}\n==7==ERROR: AddressSanitizer: heap-buffer-overflow on address 0x{size:x}\n"
                f"    #0 0x5ac250c76aa1 in read /w/native/audio/{place}\n    #1 0x1 in LLVMFuzzerTestOneInput /w/native/audio/tests/search/main.cpp:90\n")

    one, two = search.said(stopped(17, "src/containers/mp4_file.cpp:402:11")), search.said(stopped(99, "src/containers/mp4_file.cpp:402:11"))
    assert one[0] == two[0] and "src/containers/mp4_file.cpp:402" in one[0] and one[1].startswith("==7==ERROR")
    assert search.said(stopped(17, "src/containers/ogg_file.cpp:12:1"))[0] != one[0]
    assert search.said("Running\nWRONG: behind a jump to frame 12 frame 40 is another one\n")[0] == "WRONG: behind a jump to frame N frame N is another one"
    assert search.said("Executed file in 3 ms\n")[0] == "nothing any more"
    # What is undefined names its place itself; the way there may begin elsewhere.
    undefined = ("/w/build/libraries_searched_work/flac/src/libFLAC/fixed.c:594:44: runtime error: index 17 out of bounds\n"
                 "    #0 0x5 in read /w/build/libraries_searched_work/flac/src/libFLAC/other.c:3:1\n")
    assert search.said(undefined)[0] == "index N out of bounds flac/src/libFLAC/fixed.c:594"


# ------------------------------------------------------------------------------------- the player stays out of products

def _report(folder: Path, *elements: str) -> Path:
    path = folder / "nuitka-report.xml"
    path.write_text("<nuitka-compilation-report>\n"
                    '<module name="core.smp" source_path="${cwd}/core/smp.py" />\n'
                    '<module name="numpy.core" source_path="${sys.prefix}/numpy/core/__init__.py" />\n'
                    '<data_file name="themes/Midnight.json" source="${cwd}/themes/Midnight.json" />\n'
                    + "\n".join(elements) + "\n</nuitka-compilation-report>\n", encoding="utf-8")
    return path


PLANTED = {
    "package": '<module name="smp" source_path="${cwd}/smp/__init__.py" />',
    "loader": '<module name="smp.audio.loader" source_path="${cwd}/smp/audio/loader.py" />',
    "link": '<module name="core.music_link.client" source_path="${cwd}/core/music_link/client.py" />',
    "link's package": '<module name="core.music_link" source_path="${cwd}/core/music_link/__init__.py" />',
    "entry point": '<module name="main_player" source_path="${cwd}/main_player.py" />',
    "module": '<module name="_srpss_audio_core" source_path="${cwd}/release/audio_module/_srpss_audio_core.pyd" />',
    "extension": '<included_extension name="x" dest_path="_srpss_audio_core.pyd" source_path="${cwd}/x" />',
    "library": '<included_dll name="x" dest_path="rendering/_srpss_audio_core.abi3.so" source_path="${cwd}/x" />',
    "test player": '<included_extension name="x" dest_path="_srpss_audio_listener.pyd" source_path="${cwd}/x" />',
    "test player's module": '<module name="_srpss_audio_listener" source_path="${cwd}/x" />',
    "data": '<data_file name="smp/icons/play.svg" source="${cwd}\\smp\\icons\\play.svg" />',
}


@pytest.mark.parametrize("what", PLANTED)
def test_a_product_that_contains_any_of_the_player_is_refused(tmp_path, what):
    clean = _report(tmp_path)
    audit.refuse_player(clean)                                              # the gate itself may ship
    planted = _report(tmp_path, PLANTED[what])
    with pytest.raises(ValueError, match="music player"):
        audit.refuse_player(planted)


def test_the_windows_audit_of_both_products_refuses_the_player(tmp_path, monkeypatch):
    """``verify_report`` is what both Windows workers call before they publish (``tests/test_frozen_build_audit.py``)."""
    monkeypatch.setattr(audit, "source_fingerprint", lambda _root: ("f" * 64, 1))
    monkeypatch.setattr(audit, "_REQUIRED_MODULES", frozenset())
    with pytest.raises(ValueError, match="music player"):
        audit.verify_report(tmp_path, _report(tmp_path, PLANTED["loader"]), "f" * 20)


@pytest.mark.parametrize("name", loader.FOLDERS)
def test_the_scan_of_a_finished_dashboard_refuses_the_audio_core(tmp_path, monkeypatch, name):
    """The files on disk, whatever the report says: one list in ``build_layout.ps1`` for the Windows and the Linux
    Dashboard, applied here by the Linux build's half. Control: the same folder without the file passes."""
    from tools import linux_build, linux_payload_inventory

    monkeypatch.setattr(linux_payload_inventory, "inventory", lambda _dist: {"external_soname_requirements": []})
    dist = tmp_path / "dist"
    (dist / "lib").mkdir(parents=True)
    (dist / "srpss-dashboard").write_bytes(b"")
    linux_build.assert_payload_contract(dist, tmp_path / "proof.json")
    (dist / "lib" / f"{name}.abi3.so").write_bytes(b"")
    with pytest.raises(ValueError, match=name):
        linux_build.assert_payload_contract(dist, tmp_path / "proof.json")
