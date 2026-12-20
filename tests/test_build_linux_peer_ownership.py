"""Real shell uninstall fixtures; never query or change the operator's package database/home."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess

import pytest

from tools import linux_build


def _shell_path(path):
    value = path.as_posix()
    return "/" + value[0].lower() + value[2:] if os.name == "nt" else value


@pytest.mark.parametrize("ownership", ["installed", "unowned", "removed", "query_error", "query_timeout", "state_error", "state_missing", "different_owners", "partial_owner", "absent"])
def test_tar_uninstall_consults_package_owner_and_preserves_an_older_screensavers_data(tmp_path, ownership):
    bash = Path("C:/Program Files/Git/bin/bash.exe") if os.name == "nt" else Path(shutil.which("bash") or "/missing")
    if not bash.is_file():
        pytest.skip("non-WSL bash unavailable")
    home, payload, fakebin = (tmp_path / name for name in ("home", "payload", "fakebin"))
    fakebin.mkdir()
    binary, install_id = linux_build.BINARY, linux_build.INSTALL_ID
    for relative in (binary, "themes/a", "presets/visualizer_modes/a", "resources/tutuogg.ogg", "resources/jedimodeyall.mp3"):
        path = payload / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"source fixture")
    (payload / "install.sh").write_text(linux_build.install_script(), encoding="utf-8", newline="\n")
    query_log = tmp_path / "queries"
    # An older install's Screensaver package is the one whose shared-data ownership the uninstall asks dpkg about.
    peer_paths = ["/" + str(path) for path in linux_build.package_runtime_paths(linux_build.LEGACY_SCREENSAVER_BINARY)]
    # Package name comes from the query; its spelling is deliberately unrelated to profile/executable names.
    fixture = f'''#!/usr/bin/env bash
printf '%s\\n' "$*" >> {shlex.quote(_shell_path(query_log))}
case "$1" in
  --search)
    case {shlex.quote(ownership)} in
      unowned) echo 'no package owns this stale path' >&2; exit 1 ;;
      query_error) echo 'fixture database unavailable' >&2; exit 2 ;;
      query_timeout) sleep 30; exit 99 ;;
      partial_owner) [[ "$2" != {shlex.quote(peer_paths[0])} ]] || exit 1 ;;
      different_owners) [[ "$2" != {shlex.quote(peer_paths[1])} ]] || {{ printf 'different-owner: %s\\n' "$2"; exit 0; }} ;;
    esac
    printf 'fixture-owner:amd64: %s\\n' "$2" ;;
  --show)
    case {shlex.quote(ownership)} in
      state_error) echo 'fixture status query failed' >&2; exit 2 ;;
      state_missing) echo 'fixture owner disappeared before status lookup' >&2; exit 1 ;;
      removed) printf config-files ;;
      *) printf installed ;;
    esac ;;
  *) exit 99 ;;
esac
'''
    query = fakebin / "dpkg-query"
    query.write_text(fixture, encoding="utf-8", newline="\n")
    query.chmod(0o755)
    invocation = tmp_path / "invoke.sh"
    setup = ("#!/usr/bin/env bash\nset -euo pipefail\nexport HOME=" + shlex.quote(_shell_path(home))
             + '\nexport XDG_DATA_HOME="$HOME/data"\nexport PATH='
             + shlex.quote(_shell_path(fakebin)) + ':"$PATH"\n'
             + 'flock() { return 0; }; export -f flock\n')
    if ownership == "absent":
        setup += 'command() { if [[ "$1" == -v && "$2" == dpkg-query ]]; then return 1; fi; builtin command "$@"; }; export -f command\n'
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    def run(*arguments):
        invocation.write_text(setup + 'exec bash ' + shlex.quote(_shell_path(payload / "install.sh"))
                              + ' ' + ' '.join(shlex.quote(arg) for arg in arguments) + '\n', encoding="utf-8", newline="\n")
        return subprocess.run([str(bash), str(invocation)], capture_output=True, text=True, timeout=15, **flags)
    installed = run("--seed-missing-data")
    assert installed.returncode == 0, installed.stderr
    # Represent an existing per-user app without requiring Windows symlink privileges for installer launchers.
    shutil.copytree(payload, home / ".local/opt" / install_id)
    shared = home / "data/SRPSS"
    authored = [shared / "themes/a", shared / "presets/visualizer_modes/a", shared / "sounds/tutuogg.ogg"]
    for index, path in enumerate(authored):
        path.write_bytes(f"authored {index}".encode())
    settings = home / "settings-owner"
    settings.write_bytes(b"settings untouched")
    result = run("--uninstall")
    failed = ownership in {"query_error", "query_timeout", "state_error", "state_missing", "different_owners", "partial_owner"}
    assert (result.returncode != 0) == failed, result.stderr
    assert (home / ".local/opt" / install_id).exists() == failed
    preserve = ownership in {"installed", "absent"} or failed
    for index, path in enumerate(authored):
        assert path.exists() == preserve
        if preserve:
            assert path.read_bytes() == f"authored {index}".encode()
    assert settings.read_bytes() == b"settings untouched"
    if failed:
        assert "refusing shared-data cleanup" in result.stderr
    if ownership == "query_timeout":
        assert "exit 124" in result.stderr, "a stalled database lookup must be bounded by the production timeout"
    if ownership == "installed":
        calls = query_log.read_text().splitlines()
        assert calls[:3] == [f"--search {path}" for path in peer_paths]
        assert calls[3] == "--show --showformat=${db:Status-Status} fixture-owner:amd64"
    if ownership == "absent":
        assert not query_log.exists(), "non-Debian tar behavior must not invent an owner"
        assert "dpkg-query unavailable" in result.stderr
        assert "ownership is unverified" in result.stderr
