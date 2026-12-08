#!/bin/sh
# GODZIP Foundry's Linux RUN through WSL2 (Linux_Guide.md section 10). WSL has no PAM login, so nothing unlocks the
# Debian user's login keyring, the Secret Service default collection SRPSS keeps its credential key in. A desktop
# login unlocks it with the user's password; here Foundry passes a random password, sealed by Windows DPAPI for the
# Windows user, in GODZIP_WSL_KEYRING (its environment, never argv), and wsl_keyring_unlock.py unlocks it over D-Bus
# (creating it the first time). The variable never reaches the command this script runs.
# Usage: wsl_run.sh COMMAND [ARGS...]
if [ -n "${GODZIP_WSL_KEYRING:-}" ]; then
    root=$(cd "$(dirname "$0")/../.." && pwd)
    # printf is a dash builtin: the password goes to the helper's stdin, never into a process's argv.
    printf '%s' "$GODZIP_WSL_KEYRING" | "$root/.venv-linux/bin/python" -I "$root/scripts/linux/wsl_keyring_unlock.py"
fi
unset GODZIP_WSL_KEYRING
exec "$@"
