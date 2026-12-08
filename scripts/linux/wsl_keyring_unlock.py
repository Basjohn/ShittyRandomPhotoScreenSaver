"""Unlock, or the first time create, the login keyring for GODZIP Foundry's Linux RUN (Linux_Guide.md section 10).

WSL has no PAM login, so nothing unlocks the Debian user's login keyring, the Secret Service default collection SRPSS
keeps its credential key in. Foundry pipes a password, sealed by Windows DPAPI for the Windows user, to stdin. This
sends it over an encrypted Secret Service session to the daemon that owns ``org.freedesktop.secrets`` (the one SRPSS
reads) with gnome-keyring's master-password calls, which need no prompt. gnome-keyring's own ``--unlock`` is not
used: it talks to the control socket, which in WSL can belong to a different daemon than the D-Bus name (the D-Bus
activation file starts its own), and a refused password leaves a stray daemon behind.

Prints one status line; exits 0 only when the login collection is unlocked. SRPSS itself never runs this.
"""
from __future__ import annotations

import sys

from jeepney import DBusAddress, Properties, new_method_call
from jeepney.io.blocking import open_dbus_connection
from jeepney.wrappers import DBusErrorResponse, unwrap_msg
from secretstorage.util import format_secret, open_session

BUS_NAME = "org.freedesktop.secrets"
LOGIN = "/org/freedesktop/secrets/collection/login"
SERVICE = DBusAddress("/org/freedesktop/secrets", bus_name=BUS_NAME, interface="org.freedesktop.Secret.Service")
MASTER = SERVICE.with_interface("org.gnome.keyring.InternalUnsupportedGuiltRiddenInterface")
COLLECTION = DBusAddress(LOGIN, bus_name=BUS_NAME, interface="org.freedesktop.Secret.Collection")
TIMEOUT_S = 10.0
PREFIX = "[GODZIP] WSL login keyring"


def _call(connection, message):
    return unwrap_msg(connection.send_and_get_reply(message, timeout=TIMEOUT_S))


def _locked(connection) -> bool:
    return bool(_call(connection, Properties(COLLECTION).get("Locked"))[0][1])


def ensure_unlocked(connection, password: bytes) -> str:
    """Create the login collection if it is absent, unlock it if locked; returns what was done."""
    collections = _call(connection, Properties(SERVICE).get("Collections"))[0][1]
    if LOGIN in collections and not _locked(connection):
        return "already unlocked"
    session = open_session(connection)
    if not session.encrypted:
        raise RuntimeError("no encrypted Secret Service session, so the password was not sent")
    secret = format_secret(session, password, "text/plain")
    if LOGIN not in collections:
        created = _call(connection, new_method_call(
            MASTER, "CreateWithMasterPassword", "a{sv}(oayays)",
            ({"org.freedesktop.Secret.Collection.Label": ("s", "login")}, secret)))[0]
        if created != LOGIN:
            raise RuntimeError(f"gnome-keyring made {created}, not the login keyring")
        action = "created"
    else:
        _call(connection, new_method_call(MASTER, "UnlockWithMasterPassword", "o(oayays)", (LOGIN, secret)))
        action = "unlocked"
    if _locked(connection):
        raise RuntimeError("it is still locked")
    return action


def main() -> int:
    password = sys.stdin.buffer.read()
    if not password:
        print(f"{PREFIX}: no password from Foundry; saved credentials are unavailable in this run", file=sys.stderr)
        return 1
    try:
        with open_dbus_connection(bus="SESSION") as connection:
            action = ensure_unlocked(connection, password)
    except DBusErrorResponse as exc:
        print(f"{PREFIX} did not unlock ({exc.name}); saved credentials are unavailable in this run", file=sys.stderr)
        return 1
    except Exception as exc:  # no bus, no keyring daemon, a timeout: the RUN goes on without saved credentials
        print(f"{PREFIX} did not unlock ({type(exc).__name__}: {exc}); saved credentials are unavailable in this run",
              file=sys.stderr)
        return 1
    print(f"{PREFIX} {action}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
