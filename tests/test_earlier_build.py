"""A product takes the audio core of an earlier green build whose inputs were the same, and refuses one that is not what it
says it is (``tools/github_remote_build.py``: ``find_build``, ``fetch_build``, ``admit_build``). The repositories are real, GitHub
is pretended."""
from __future__ import annotations

import ast
import io
import json
import re
import shutil
import subprocess
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from tests.test_audio_module_build import LINUX, runners_work
from tools import carried_build
from tools import github_remote_build as remote

ROOT = Path(__file__).resolve().parents[1]
KEY = LINUX.key
GCC = {"id": "gcc", "version": 110400}
SOURCE = "native/audio/src/engine.cpp"
#: The files a fixture's repository has below the folders among the inputs.
BELOW = (SOURCE, "native/audio/src/abi.h", "native/audio/CMakeLists.txt", "native/audio/libraries.json", "native/audio/controls.json",
         "native/audio/tests/engine_test.cpp")


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout.strip()


class GitHub:
    """What the finder asks of ``GitHubCli``, answered from what a test has put up."""

    def __init__(self) -> None:
        self.runs: dict[int, dict] = {}
        self.stored: dict[int, dict] = {}
        self.jobs: dict[int, list[dict]] = {}
        self.packed: dict[int, bytes] = {}
        self.fetched: list[int] = []

    def artifacts(self, name: str) -> list[dict]:
        return sorted((one for one in self.stored.values() if one["name"] == name), key=lambda one: one["created_at"], reverse=True)

    def run_artifact(self, run_id: int, name: str) -> dict | None:
        one = self.stored.get(run_id)
        return one if one and one["name"] == name and not one["expired"] else None

    def run_record(self, run_id: int) -> dict:
        return dict(self.runs[run_id])

    def attempt_jobs(self, run_id: int, attempt: int) -> list[dict]:
        return self.jobs[run_id] if attempt == 1 else []

    def artifact_zip(self, artifact_id: int, destination: Path) -> None:
        self.fetched.append(artifact_id)
        destination.write_bytes(self.packed[artifact_id])


@pytest.fixture(scope="module")
def first_commit(tmp_path_factory) -> Path:
    """A repository with the audio core's inputs."""
    root = tmp_path_factory.mktemp("first") / "repo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    with (root / ".git/config").open("a", encoding="utf-8") as config:
        config.write("[user]\nemail = t@example.invalid\nname = t\n[core]\nautocrlf = false\n[uploadpack]\nallowAnySHA1InWant = true\n")
    (root / "versioning.py").write_text('APP_VERSION = "1.2.3"\n', encoding="utf-8")
    (root / ".gitignore").write_text("release/\nlogs/\nbuild/\n", encoding="utf-8")
    for name in (*(path for path in remote.AUDIO_INPUTS if path != "native/audio"), *BELOW, "requirements.txt", "README.md"):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        own = ROOT / name
        (root / name).write_text(own.read_text(encoding="utf-8") if name.endswith(("abi.h", "CMakeLists.txt")) else f"{name}\n",
                                 encoding="utf-8")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "the core")
    return root


@pytest.fixture
def world(first_commit, tmp_path, monkeypatch):
    """That repository, and a GitHub that keeps what its runs have built."""
    root = tmp_path / "repo"
    shutil.copytree(first_commit, root)

    class World:
        def __init__(self) -> None:
            self.root, self.github, self.work = root, GitHub(), tmp_path / "work"

        def head(self) -> str:
            return _git(root, "rev-parse", "HEAD")

        def commit(self, name: str = "README.md", text: str = "changed\n") -> str:
            (root / name).write_text(text, encoding="utf-8")
            _git(root, "add", "-A")
            _git(root, "commit", "-q", "-m", name)
            return self.head()

        def build(self, run_id: int, *, path: str = "audio-module.yml", job: str = "finish", commit: str = "", alter=None,
                  manifest: dict | None = None, reports: dict | None = None, **stored) -> None:
            """A green run at the present head: what its runner has made, packed and put up. ``alter`` damages the files
            after the manifest has listed them, ``manifest`` says something else in it."""
            token, made = f"20261227_120000_{run_id:06d}", tmp_path / f"runner{run_id}"
            runners_work(made, tmp_path / f"build{run_id}", token, monkeypatch)
            for kind, report in (reports or {}).items():
                (made / "logs" / f"{KEY}_{kind}_{token}.json").write_text(json.dumps(report), encoding="utf-8")
            shutil.copy2(root / "versioning.py", made)
            with monkeypatch.context() as here:
                here.setattr(remote, "_git", lambda _root, *args: _git(root, *args))
                listed = remote.build_manifest(made, KEY, self.head(), token, run_id=str(run_id), run_attempt="1")
            listed.update({"commit": commit} if commit else {}, **(manifest or {}))
            if alter:
                alter(made)
            packed = io.BytesIO()
            with zipfile.ZipFile(packed, "w") as archive:
                archive.writestr(remote.MANIFEST_NAME, json.dumps(listed))
                for file in [one for folder in ("release", "logs") for one in (made / folder).rglob("*") if one.is_file()]:
                    archive.write(file, file.relative_to(made).as_posix())
            now = datetime.now(timezone.utc)
            self.github.packed[run_id] = packed.getvalue()
            self.github.stored[run_id] = {
                "id": run_id, "name": LINUX.artifact, "expired": False, "created_at": f"2026-12-27T12:00:{len(self.github.stored):02d}Z",
                "expires_at": (now + timedelta(days=80)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "digest": "sha256:" + remote.hashlib.sha256(packed.getvalue()).hexdigest(),
                "workflow_run": {"id": run_id, "head_sha": self.head(), "repository_id": 1, "head_repository_id": 1}, **stored}
            self.github.runs[run_id] = {"id": run_id, "path": f".github/workflows/{path}", "event": "workflow_dispatch",
                                        "head_sha": self.head(), "repository": {"id": 1}, "head_repository": {"id": 1}}
            self.github.jobs[run_id] = [{"name": "build", "conclusion": "success"}, {"name": job, "conclusion": "success"}]

        def find(self, compiler: dict | None = None) -> dict | None:
            return remote.find_build(root, self.github, KEY, self.head(), compiler or GCC, self.work)

    return World()


def test_a_build_with_the_same_inputs_is_taken_and_the_log_names_it(world, capsys):
    world.build(7)
    built, product = world.head(), world.commit()
    found = world.find()
    assert found == {"native_commit": built, "product_commit": product, "native_run_id": "7", "native_run_attempt": "1",
                     "digest": world.github.stored[7]["digest"].removeprefix("sha256:")}
    said = capsys.readouterr().out
    assert re.search(rf"TAKEN: .*run 7, built from {built}.*{found['digest']}", said)


def test_the_newest_that_fits_is_taken_also_out_of_a_products_run(world):
    world.build(7)
    world.build(8, path="windows-build.yml", job="audio / finish")
    world.commit(SOURCE)
    world.build(9)                                            # newer, and of other sources
    world.commit(SOURCE, f"{SOURCE}\n")
    assert world.find()["native_run_id"] == "8" and set(world.github.fetched) == {8}


@pytest.mark.parametrize("changed", [SOURCE, "native/audio/tests/engine_test.cpp", "native/audio/controls.json",
                                     "native/audio/libraries.json", ".github/workflows/audio-module.yml", "smp/audio/ring.py"])
def test_one_changed_input_is_built_as_before(world, capsys, changed):
    world.build(7)
    world.commit(changed)
    assert world.find() is None and not world.github.fetched
    said = capsys.readouterr().out
    assert f"other inputs: {changed}" in said and "No build fits" in said


def _other_commit(world) -> None:
    """The run was asked for an earlier commit than its head, and its manifest says so."""
    older = world.head()
    world.commit(SOURCE)
    world.build(7, commit=older)


@pytest.mark.parametrize("why, put_up", [
    ("compiled by", lambda world: world.build(7, manifest={"compiler": {"id": "gcc", "version": 110500}})),
    ("its judge", lambda world: world.build(7, reports={"judge": {"ok": True, "files": {"a": {"agrees": True}}, "absent": ["b: 503"]}})),
    ("made by", lambda world: world.build(7, path="tried-once.yml")),
    ("other inputs", _other_commit),
    ("no longer in the repository", lambda world: world.build(7, workflow_run={"id": 7, "head_sha": "d" * 40, "repository_id": 1,
                                                                               "head_repository_id": 1})),
    ("", lambda world: world.build(7, workflow_run={"id": 7, "head_sha": world.head(), "repository_id": 1, "head_repository_id": 2})),
    ("", lambda world: world.build(7, expired=True)),
    ("", lambda world: world.build(7, expires_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))),
    ("", lambda world: None),
], ids=["another compiler", "its judge lacked files", "another workflow", "another commit", "a lost commit", "a fork",
        "expired", "expires at once", "nothing there"])
def test_what_says_itself_that_it_is_something_else_does_not_fit(world, capsys, why, put_up):
    put_up(world)
    assert world.find() is None
    said = capsys.readouterr().out
    assert "No build fits" in said and why in said and ("run 7 of " in said) == bool(why)


def _module(made: Path) -> Path:
    return made / "release/linux/app_sound/_srpss_app_sound.abi3.so"


def _digest(world) -> None:
    world.build(7)
    world.github.packed[7] += b"\0"


def _not_green(world) -> None:
    world.build(7)
    world.github.jobs[7][-1]["conclusion"] = "failure"


def _event(world) -> None:
    world.build(7)
    world.github.runs[7]["event"] = "pull_request"


def _started_later(world) -> None:
    """GitHub ran the workflow of a later head than the commit it was told to build; the other inputs are the same."""
    built = world.head()
    world.commit(".github/workflows/audio-module.yml")
    world.build(7, commit=built, workflow_run={"id": 7, "head_sha": built, "repository_id": 1, "head_repository_id": 1})
    world.commit(".github/workflows/audio-module.yml", ".github/workflows/audio-module.yml\n")


@pytest.mark.parametrize("lie", [
    _digest,
    lambda world: world.build(7, alter=lambda made: _module(made).write_bytes(b"planted")),
    lambda world: world.build(7, alter=lambda made: _module(made).unlink()),
    lambda world: world.build(7, alter=lambda made: _module(made).with_name("more.so").write_bytes(b"planted")),
    lambda world: world.build(7, manifest={"github_run_id": "8"}),
    lambda world: world.build(7, manifest={"version": "1.2.4"}),
    lambda world: world.build(7, manifest={"native_abi": 1}),
    _not_green, _event, _started_later,
], ids=["its digest", "other bytes", "a missing file", "a file too many", "another run", "another version", "another ABI",
        "not green to its end", "another trigger", "another workflow ran"])
def test_what_is_not_what_it_says_it_is_stops_the_product_and_nothing_is_built_instead(world, lie):
    world.build(6)                                            # an older whole one that would fit: it is not passed off either
    lie(world)
    with pytest.raises(remote.RemoteBuildError):
        world.find()


def test_what_was_chosen_is_what_is_placed(world):
    world.build(7)
    built, product = world.head(), world.commit()
    module, receipt = world.work / "module", world.work / "run.json"
    with pytest.raises(remote.RemoteBuildError, match="the job that chose it"):
        remote.fetch_build(world.github, KEY, "7", module, receipt, digest="0" * 64)
    assert not list(module.iterdir()) and not receipt.exists() and not list(world.work.glob("*.zip"))
    fetched = remote.fetch_build(world.github, KEY, "7", module, receipt, digest="sha256:" + world.find()["digest"])
    assert fetched["attempt"] == "1"
    (world.root / "release/linux/app_sound").mkdir(parents=True)
    (world.root / "release/linux/app_sound/stale.so").write_bytes(b"x")
    placed = remote.place_app_sound(world.root, module, product, "7", receipt, KEY, "99")
    # The one module that a product carries and never the player's two, with what a product is checked by.
    names = {path.relative_to(world.root / "release/linux").as_posix() for path in placed}
    assert names == {f"app_sound/{name}" for name in ("_srpss_app_sound.abi3.so", "licences/codec.txt", remote.MANIFEST_NAME,
                                                      remote.IDENTITY_NAME)}
    assert [path.name for path in (world.root / "release/linux").iterdir()] == ["app_sound"]
    _manifest, identity = carried_build.read_identity(world.root / "release/linux/app_sound", KEY, product)
    assert (identity["native_commit"], identity["native_run_id"]) == (built, "7")


@pytest.mark.parametrize("damage", ["another run", "another commit", "another file"])
def test_what_is_refused_leaves_the_release_tree_as_it_was(world, damage):
    world.build(7, alter=(lambda made: _module(made).write_bytes(b"planted")) if damage == "another file" else None)
    product = world.commit()
    module, receipt = world.work / "module", world.work / "run.json"
    remote.fetch_build(world.github, KEY, "7", module, receipt)
    stale = world.root / "release/linux/app_sound/stale.so"
    stale.parent.mkdir(parents=True)
    stale.write_bytes(b"x")
    with pytest.raises(remote.RemoteBuildError):
        remote.place_app_sound(world.root, module, "b" * 40 if damage == "another commit" else product,
                               "8" if damage == "another run" else "7", receipt, KEY, "99")
    assert stale.is_file()


def test_a_run_needs_no_word_on_who_made_what_it_has_built_itself(world):
    world.build(7, path="tried-once.yml")
    module, receipt = world.work / "module", world.work / "run.json"
    remote.fetch_build(world.github, KEY, "7", module, receipt)
    with pytest.raises(remote.RemoteBuildError, match="no build of ours"):
        remote.admit_build(world.root, KEY, module, world.head(), "7", "1", receipt, own_run="8")
    assert remote.admit_build(world.root, KEY, module, world.head(), "7", "1", receipt, own_run="7")["native_run_id"] == "7"


def test_a_product_that_has_only_its_own_commit_fetches_the_other_to_compare(world, tmp_path):
    world.build(7)
    built, product = world.head(), world.commit()
    alone = tmp_path / "alone"
    _git(tmp_path, "clone", "-q", "--depth=1", world.root.as_uri(), str(alone))
    module, receipt = world.work / "module", world.work / "run.json"
    remote.fetch_build(world.github, KEY, "7", module, receipt)
    assert remote.admit_build(alone, KEY, module, product, "7", "1", receipt)["native_commit"] == built


def test_the_client_names_the_newest_first_and_only_what_is_still_held():
    def stored(run_id: int, second: int, **more) -> dict:
        return {"id": run_id, "created_at": f"2026-12-27T12:00:{second:02d}Z", "expired": False, **more}

    asked = []

    def run(args, _timeout):
        asked.append(args[2])
        held = [stored(1, 10), stored(3, 30, expired=True), stored(2, 20)]
        text = json.dumps({"artifacts": held}) if "/runs/" in args[2] else "\n".join(json.dumps(one) for one in held)
        return subprocess.CompletedProcess(args, 0, text, "")

    client = remote.GitHubCli(run)
    assert [one["id"] for one in client.artifacts("srpss-x")] == [3, 2, 1]
    assert client.run_artifact(9, "srpss-x")["id"] == 2
    assert all("name=srpss-x" in path for path in asked) and "/runs/9/" in asked[1]


def _loaded(path: Path, seen: set[str]) -> None:
    """The repository's modules that a file loads, and what those load, by their files. Not what a package's own
    ``__init__`` loads besides: that has no part in the answer."""
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        names = ([node.module, *(f"{node.module}.{one.name}" for one in node.names)] if isinstance(node, ast.ImportFrom) and node.module
                 else [one.name for one in node.names] if isinstance(node, ast.Import) else [])
        for name in names:
            file = ROOT / (name.replace(".", "/") + ".py")
            relative = file.relative_to(ROOT).as_posix()
            if file.is_file() and relative not in seen:
                seen.add(relative)
                if relative != "tools/github_remote_build.py":
                    _loaded(file, seen)


def test_the_inputs_name_all_that_builds_checks_and_judges_the_core():
    workflow = (ROOT / ".github/workflows/audio-module.yml").read_text(encoding="utf-8")
    started = set(re.findall(r"python ([\w/]+\.py)", workflow))
    assert "native/audio/check.py" in started and "tools/audio_module_build.py" in started
    needed: set[str] = set(started)
    for one in started - {"tools/github_remote_build.py"}:
        _loaded(ROOT / one, needed)
    # What this tool adds to a build, the manifest, is looked at anew whenever a build is taken.
    needed.remove("tools/github_remote_build.py")
    assert {"core/audio/core_module.py", "smp/audio/ring.py"} <= needed
    outside = {name for name in needed if not any(name == one or name.startswith(one + "/") for one in remote.AUDIO_INPUTS)}
    assert outside == set()
    for earlier in remote.EARLIER.values():
        assert all((ROOT / name).exists() for name in earlier.inputs)
        assert all((ROOT / ".github/workflows" / name).is_file() for name in earlier.workflows)
