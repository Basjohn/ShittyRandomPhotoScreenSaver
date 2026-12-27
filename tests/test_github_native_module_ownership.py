"""``release/native_module`` belongs to the native target alone (Current_Plan.md, build output box 1), and
``release/app_sound`` to the audio core's.

A product job carries its own compile of the core in its artifact and manifest (the validator checks it there); a
product retrieval must never publish it, or the folder is last-writer-wins and can disagree with the product beside
it. Temporary trees and fake artifacts only; nothing is built or dispatched."""
from __future__ import annotations

from pathlib import Path

import pytest

from tests.test_github_remote_build import _artifact, _publish_built, _repo
from tools import github_remote_build as remote

NATIVE = remote.CARRIED_NATIVE


def _native_tree(release: Path, content: bytes) -> Path:
    folder = release / NATIVE.payload_dirs[0]
    folder.mkdir(parents=True)
    (folder / Path(NATIVE.primary).name).write_bytes(content)
    (folder / remote.MANIFEST_NAME).write_text('{"target": "native_module"}', encoding="utf-8")
    return folder


@pytest.mark.parametrize("key", sorted(remote.TARGETS))
def test_a_product_retrieval_leaves_the_native_targets_folder_alone(tmp_path, key):
    root = _repo(tmp_path)
    _publish_built(root, key)
    staging = _artifact(root, key, tmp_path / "staging")
    assert (staging / "release" / NATIVE.primary).is_file()          # the carried copy is in the artifact...
    release = tmp_path / "release"
    folder = _native_tree(release, b"the native target's own build")
    before = {path.name: path.read_bytes() for path in folder.iterdir()}
    published = remote.publish_payload(staging, release, key)
    assert (staging / "release" / remote.CARRIED_SOUND.module).is_file() and not (release / remote.CARRIED_SOUND.folder).exists()
    assert {path.name: path.read_bytes() for path in folder.iterdir()} == before
    assert folder not in published
    assert (release / remote.TARGETS[key].payload_dirs[0]).is_dir()
    assert (staging / "release" / NATIVE.primary).is_file()          # ...and stays there (its manifest lists it)


def test_a_product_retrieval_publishes_no_native_folder_of_its_own(tmp_path):
    root = _repo(tmp_path)
    _publish_built(root, "dashboard")
    staging = _artifact(root, "dashboard", tmp_path / "staging")
    release = tmp_path / "release"
    remote.publish_payload(staging, release, "dashboard")
    assert not (release / NATIVE.payload_dirs[0]).exists()


def test_the_native_target_still_publishes_its_folder(tmp_path):
    assert remote.MODULE_TARGETS[NATIVE.key].published_dirs == NATIVE.payload_dirs
    for target in remote.TARGETS.values():
        assert set(target.published_dirs) == set(target.payload_dirs) - {one.folder for one in remote.CARRIED}
        assert set(NATIVE.payload_dirs) == {remote.CARRIED[0].folder}
        assert target.payload_dirs[0] in target.published_dirs
