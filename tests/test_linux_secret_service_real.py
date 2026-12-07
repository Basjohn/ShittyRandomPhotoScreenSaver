"""The Linux credential port against a real Secret Service: gnome-keyring on a test-owned private bus.

Each test owns everything it touches: a private D-Bus session bus with no service activation, its own
gnome-keyring whose login collection the test unlocks outside SRPSS with a generated password, and XDG
directories under tmp_path. The operator's own session bus and keyrings are never reached. dbus-monitor
records every method call on the bus: SRPSS never unlocks, answers a prompt, creates a collection or sets
an alias (Linux_Plan Phase 2, the credential validation box).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
from importlib import metadata
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    not all(shutil.which(tool) for tool in ("gnome-keyring-daemon", "dbus-daemon", "dbus-monitor")),
    reason="needs gnome-keyring-daemon, dbus-daemon and dbus-monitor",
)

secretstorage = pytest.importorskip("secretstorage")

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN_CALLS = {"Unlock", "Prompt", "Dismiss", "CreateCollection", "SetAlias"}
SESSION_COLLECTION = "/org/freedesktop/secrets/collection/session"
BUS_CONFIG = """<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig>
  <type>session</type>
  <listen>unix:dir={socket_dir}</listen>
  <auth>EXTERNAL</auth>
  <policy context="default">
    <allow send_destination="*" eavesdrop="true"/>
    <allow eavesdrop="true"/>
    <allow own="*"/>
  </policy>
</busconfig>
"""


def _wait(condition, what, timeout=10.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return
        time.sleep(0.02)
    raise AssertionError(f"timed out waiting for {what}")


class PrivateKeyring:
    """A private session bus, a dbus-monitor on it, and (once started) gnome-keyring."""

    def __init__(self, root: Path):
        self.root = root
        # Sockets (the bus, gnome-keyring's control socket) live in a short private directory: a Unix socket
        # path is limited to 108 bytes, which a deep pytest tmp_path can exceed.
        self.sockets = Path(tempfile.mkdtemp(prefix="srpss-kr-"))
        self.runtime = self.sockets / "run"
        self.data = root / "data"
        self.home = root / "home"
        for directory in (self.runtime, self.data, self.home):
            directory.mkdir(parents=True, mode=0o700)
        # Generated per test: unlocks the test collection outside SRPSS and nothing else.
        self.password = secrets.token_hex(16).encode("ascii")
        config = root / "bus.conf"
        config.write_text(BUS_CONFIG.format(socket_dir=self.sockets), encoding="utf-8")
        self.bus = subprocess.Popen(["dbus-daemon", "--config-file", str(config), "--nofork", "--print-address=1"],
                                    stdout=subprocess.PIPE, text=True)
        self.address = self.bus.stdout.readline().strip()
        assert self.address.startswith("unix:"), "the private bus did not start"
        self.daemon: subprocess.Popen | None = None
        self.connection = None
        self.monitor = None
        self.monitor_log = root / "monitor.log"

    def attach(self) -> None:
        """Open the test's own inspection connection and start recording method calls (env already points here)."""
        from jeepney import DBusAddress, new_method_call

        self.connection = secretstorage.dbus_init()
        self._monitor_out = self.monitor_log.open("w", encoding="utf-8")
        self.monitor = subprocess.Popen(["dbus-monitor", "--address", self.address, "type='method_call'"],
                                        stdout=self._monitor_out, stderr=subprocess.STDOUT)
        self._ping = new_method_call(DBusAddress("/org/freedesktop/DBus", bus_name="org.freedesktop.DBus",
                                                 interface="org.freedesktop.DBus.Peer"), "Ping")

        def recorded():
            self.connection.send_and_get_reply(self._ping, timeout=2)
            return "member=Ping" in self._log()

        _wait(recorded, "dbus-monitor to record calls")

    def start(self, *, unlock: bool) -> None:
        env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY")}  # no prompter anywhere
        env.update(DBUS_SESSION_BUS_ADDRESS=self.address, HOME=str(self.home), XDG_DATA_HOME=str(self.data),
                   XDG_RUNTIME_DIR=str(self.runtime))
        args = ["gnome-keyring-daemon", "--foreground", "--components=secrets"] + (["--unlock"] if unlock else [])
        self.daemon = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL, env=env)
        if unlock:
            self.daemon.stdin.write(self.password)
        self.daemon.stdin.close()
        _wait(self.service_present, "gnome-keyring to own org.freedesktop.secrets")
        if unlock:
            _wait(lambda: self.default_collection_state() == "unlocked", "the unlocked login collection")

    def stop(self) -> None:
        if self.daemon is not None and self.daemon.poll() is None:
            self.daemon.kill()
            self.daemon.wait(5)
        _wait(lambda: not self.service_present(), "org.freedesktop.secrets to leave the bus")

    def restart_unlocked(self) -> None:
        """Unlocked again outside SRPSS: a new daemon opens the same login keyring with the test password."""
        self.stop()
        self.start(unlock=True)

    def service_present(self) -> bool:
        return bool(secretstorage.check_service_availability(self.connection))

    def default_collection_state(self) -> str:
        try:
            return "locked" if secretstorage.Collection(self.connection).is_locked() else "unlocked"
        except secretstorage.exceptions.ItemNotFoundException:
            return "absent"

    def collection_paths(self) -> list[str]:
        return sorted(c.collection_path for c in secretstorage.get_all_collections(self.connection))

    def lock(self) -> None:
        secretstorage.Collection(self.connection).lock()  # Service.Lock: no prompt

    def add_key_item(self, secret: bytes) -> None:
        from core.secret_service_key import KEY_ATTRIBUTES, KEY_LABEL

        secretstorage.Collection(self.connection).create_item(KEY_LABEL, KEY_ATTRIBUTES, secret,
                                                              content_type="application/octet-stream")

    def key_items(self) -> list:
        from core.secret_service_key import KEY_ATTRIBUTES

        return list(secretstorage.search_items(self.connection, KEY_ATTRIBUTES))

    def _log(self) -> str:
        return self.monitor_log.read_text(encoding="utf-8", errors="replace")

    def calls(self) -> set[str]:
        """Every method name called on the bus so far (a Ping sent now marks the end of the log)."""
        pings = self._log().count("member=Ping")
        self.connection.send_and_get_reply(self._ping, timeout=2)
        _wait(lambda: self._log().count("member=Ping") > pings, "dbus-monitor to catch up")
        return set(re.findall(r"member=(\w+)", self._log()))

    def method_calls(self, member: str) -> list[str]:
        """The monitor's full record (header and arguments) of every call to *member*."""
        self.calls()
        blocks = re.split(r"\n(?=method call )", self._log())
        return [block for block in blocks if block.split("\n", 1)[0].endswith(f"; member={member}")]

    def close(self) -> None:
        for process in (self.daemon, self.monitor):
            if process is not None and process.poll() is None:
                process.kill()
                process.wait(5)
        if self.connection is not None:
            self.connection.close()
        if self.monitor is not None:
            self._monitor_out.close()
        self.bus.kill()
        self.bus.wait(5)
        self.bus.stdout.close()
        shutil.rmtree(self.sockets, ignore_errors=True)


@pytest.fixture
def private_bus(tmp_path, monkeypatch):
    bus = PrivateKeyring(tmp_path / "keyring")
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", bus.address)
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    try:
        bus.attach()
        yield bus
        assert not bus.calls() & FORBIDDEN_CALLS
    finally:
        bus.close()


@pytest.fixture
def keyring(private_bus):
    private_bus.start(unlock=True)
    return private_bus


def test_pinned_dependencies_are_the_ones_under_test():
    requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    pins = dict(re.findall(r'^(jeepney|secretstorage|cryptography)==([\w.]+); sys_platform == "linux"$',
                           requirements, re.MULTILINE))
    assert set(pins) == {"jeepney", "secretstorage", "cryptography"}
    assert {name: metadata.version(name) for name in pins} == pins


def test_first_save_creates_one_binary_key_and_owner_only_files(keyring, tmp_path):
    from core import secret_service_key as ssk
    from core.windows import dpapi

    assert dpapi.protected_storage_available()
    with pytest.raises(ssk.SecretServiceUnavailable):
        ssk.user_key(create=False)                                  # a read never creates a key
    assert keyring.key_items() == []

    target = tmp_path / "creds" / "steam.bin"
    target.parent.mkdir()
    umask = os.umask(0o022)
    try:
        dpapi.save_encrypted(target, b'{"api_key": "test-steam-value"}', purpose="steam")
    finally:
        os.umask(umask)
    blob = target.read_bytes()
    assert blob.startswith(dpapi.KEYRING_PREFIX) and b"test-steam-value" not in blob
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    assert stat.S_IMODE((tmp_path / "state" / "SRPSS" / "credential-key.lock").stat().st_mode) == 0o600
    assert [p.name for p in target.parent.iterdir()] == ["steam.bin"]  # no temporary sibling left behind

    item, = keyring.key_items()
    assert item.get_label() == ssk.KEY_LABEL
    assert ssk.KEY_ATTRIBUTES.items() <= item.get_attributes().items()
    # gnome-keyring keeps no content type (every secret reads back as text/plain), so the wire record shows what
    # SRPSS sent: binary content, never replacing an item. The stored bytes are exactly the key SRPSS uses.
    create, = keyring.method_calls("CreateItem")
    assert 'string "application/octet-stream"' in create and f'string "{ssk.KEY_LABEL}"' in create
    assert create.rstrip().endswith("boolean false")
    stored = bytes(item.get_secret())
    assert len(stored) == ssk.KEY_BYTES and stored == ssk.user_key(create=False)

    assert dpapi.load_encrypted(target, purpose="steam") == b'{"api_key": "test-steam-value"}'
    with pytest.raises(Exception):
        dpapi.load_encrypted(target, purpose="gmail-oauth")         # the purpose is authenticated
    dpapi.save_encrypted(target, b"second", purpose="steam")
    assert len(keyring.key_items()) == 1 and dpapi.load_encrypted(target, purpose="steam") == b"second"


def test_imap_credentials_save_and_load_through_the_real_keyring(keyring, tmp_path):
    from core.gmail import imap_credentials as imap
    from core.windows import dpapi

    path = tmp_path / "gmail" / "imap.bin"
    umask = os.umask(0o022)
    try:
        imap.persist_imap_credentials(imap.ImapSaveRequest(path, "reader@example.invalid", "test-app-password")).release()
    finally:
        os.umask(umask)
    blob = path.read_bytes()
    assert blob.startswith(dpapi.KEYRING_PREFIX) and b"test-app-password" not in blob and b"reader@" not in blob
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert not [p for p in path.parent.iterdir() if p.name.endswith(".tmp")]
    assert imap.load_imap_credentials(path) == ("reader@example.invalid", "test-app-password")


def test_locked_keyring_fails_closed_and_srpss_never_unlocks_it(keyring, tmp_path):
    from core import secret_service_key as ssk
    from core.gmail import imap_credentials as imap
    from core.windows import dpapi

    protected = tmp_path / "steam.bin"
    dpapi.save_encrypted(protected, b"before-lock", purpose="steam")
    before = protected.read_bytes()
    legacy = tmp_path / "imap.bin"
    legacy_bytes = b"plain::" + json.dumps({"email": "reader@example.invalid",
                                            "app_password": "test-app-password"}).encode("utf-8")
    legacy.write_bytes(legacy_bytes)

    keyring.lock()                                                  # locked outside SRPSS
    assert keyring.default_collection_state() == "locked"
    assert dpapi.protected_storage_available()                      # the service runs; only the collection is locked
    for create in (False, True):
        with pytest.raises(ssk.SecretServiceUnavailable):
            ssk.user_key(create=create)
    with pytest.raises(Exception):
        dpapi.load_encrypted(protected, purpose="steam")
    with pytest.raises(Exception):
        dpapi.save_encrypted(protected, b"overwritten", purpose="steam")
    with pytest.raises(Exception):
        dpapi.save_encrypted(tmp_path / "new.bin", b"new", purpose="steam")
    assert protected.read_bytes() == before and not (tmp_path / "new.bin").exists()
    assert imap.load_imap_credentials(legacy) == (None, None)       # the legacy file stays unused and untouched
    assert legacy.read_bytes() == legacy_bytes

    # Even the creation seam aimed straight at the locked collection is refused by the service; no prompt runs.
    from secretstorage.util import open_session
    locked = secretstorage.Collection(keyring.connection, session=open_session(keyring.connection))
    with pytest.raises(Exception):
        ssk._create_key(locked, secrets.token_bytes(ssk.KEY_BYTES))
    assert keyring.default_collection_state() == "locked" and len(keyring.key_items()) == 1
    assert not keyring.calls() & FORBIDDEN_CALLS

    keyring.restart_unlocked()
    assert dpapi.load_encrypted(protected, purpose="steam") == b"before-lock"
    assert imap.load_imap_credentials(legacy) == ("reader@example.invalid", "test-app-password")
    assert legacy.read_bytes().startswith(dpapi.KEYRING_PREFIX)     # migrated once protection was available


def test_ambiguous_or_malformed_keys_are_refused_not_chosen(keyring):
    from core import secret_service_key as ssk

    keyring.add_key_item(secrets.token_bytes(16))
    for create in (False, True):
        with pytest.raises(ssk.SecretServiceUnavailable):
            ssk.user_key(create=create)                             # malformed, and never replaced
    keyring.add_key_item(secrets.token_bytes(ssk.KEY_BYTES))
    for create in (False, True):
        with pytest.raises(ssk.SecretServiceUnavailable):
            ssk.user_key(create=create)                             # two keys: neither is chosen
    assert len(keyring.key_items()) == 2


def test_absent_service_or_default_collection_is_refused_and_nothing_is_created(private_bus, tmp_path):
    from core import secret_service_key as ssk
    from core.windows import dpapi

    target = tmp_path / "steam.bin"
    assert not private_bus.service_present()                        # nothing on this bus can activate one
    assert not dpapi.protected_storage_available()
    with pytest.raises(Exception):
        dpapi.save_encrypted(target, b"value", purpose="steam")
    with pytest.raises(ssk.SecretServiceUnavailable):
        ssk.user_key(create=False)
    assert not target.exists() and not private_bus.service_present()

    private_bus.start(unlock=False)                                 # a keyring nobody has unlocked: no default
    assert dpapi.protected_storage_available()
    assert private_bus.default_collection_state() == "absent"
    for create in (False, True):
        with pytest.raises(ssk.SecretServiceUnavailable):
            ssk.user_key(create=create)
    with pytest.raises(Exception):
        dpapi.save_encrypted(target, b"value", purpose="steam")
    assert not target.exists()
    assert private_bus.collection_paths() == [SESSION_COLLECTION]  # no collection was created
    assert private_bus.default_collection_state() == "absent"


def test_a_stalled_or_vanished_keyring_fails_closed_within_the_bound(keyring, tmp_path):
    from core import secret_service_key as ssk
    from core.windows import dpapi

    target = tmp_path / "steam.bin"
    dpapi.save_encrypted(target, b"kept", purpose="steam")
    before = target.read_bytes()

    os.kill(keyring.daemon.pid, signal.SIGSTOP)                     # owns its name but never answers
    try:
        started = time.monotonic()
        with pytest.raises(ssk.SecretServiceUnavailable):
            ssk.user_key(create=False)
        elapsed = time.monotonic() - started
        assert ssk.BUS_TIMEOUT - 1.0 <= elapsed <= ssk.BUS_TIMEOUT + 2.0
        with pytest.raises(Exception):
            dpapi.save_encrypted(target, b"replaced", purpose="steam")
        assert target.read_bytes() == before
    finally:
        os.kill(keyring.daemon.pid, signal.SIGCONT)
    assert dpapi.load_encrypted(target, purpose="steam") == b"kept"  # the same process recovers

    keyring.stop()                                                  # the daemon dies
    started = time.monotonic()
    assert not dpapi.protected_storage_available()
    with pytest.raises(Exception):
        dpapi.load_encrypted(target, purpose="steam")
    with pytest.raises(Exception):
        dpapi.save_encrypted(target, b"replaced", purpose="steam")
    assert time.monotonic() - started < 2.0
    assert target.read_bytes() == before


FIRST_USE_CHILD = """
import hashlib, sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[3])
from core import secret_service_key as ssk
real_create = ssk._create_key
def widened(collection, key):
    time.sleep(0.4)  # widen the read-then-create window: an unserialised first use would make several keys
    return real_create(collection, key)
ssk._create_key = widened
Path(sys.argv[2]).touch()
gate = Path(sys.argv[1])
while not gate.exists():
    time.sleep(0.002)
print(hashlib.sha256(ssk.user_key(create=True)).hexdigest(), flush=True)
"""


def test_simultaneous_first_use_in_separate_processes_makes_one_key(keyring, tmp_path):
    from core import secret_service_key as ssk

    script = tmp_path / "first_use.py"
    script.write_text(FIRST_USE_CHILD, encoding="utf-8")
    gate = tmp_path / "go"
    ready = [tmp_path / f"ready-{index}" for index in range(4)]
    children = [subprocess.Popen([sys.executable, str(script), str(gate), str(flag), str(ROOT)], cwd=ROOT,
                                 env=os.environ.copy(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                for flag in ready]
    try:
        _wait(lambda: all(flag.exists() for flag in ready), "the saver and Dashboard stand-ins", timeout=60)
        gate.touch()
        results = [child.communicate(timeout=60) for child in children]
    finally:
        for child in children:
            if child.poll() is None:
                child.kill()
                child.wait(5)
    assert [child.returncode for child in children] == [0] * 4, [err[-400:] for _, err in results]
    digests = {out.strip() for out, _ in results}
    assert len(digests) == 1
    assert len(keyring.key_items()) == 1
    assert hashlib.sha256(ssk.user_key(create=False)).hexdigest() in digests
