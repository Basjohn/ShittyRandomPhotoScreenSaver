#!/bin/sh
# GODZIP Foundry's Linux RUN through WSL2 (Linux_Guide.md section 10). WSL has no PAM login, so nothing unlocks the
# Debian user's login keyring, the Secret Service default collection SRPSS keeps its credential key in. A desktop
# login unlocks it with the user's password; here Foundry passes a random password, sealed by Windows DPAPI for the
# Windows user, in GODZIP_WSL_KEYRING (its environment, never argv), and wsl_keyring_unlock.py unlocks it over D-Bus
# (creating it the first time). The variable never reaches the command this script runs.
# The helper's verdict goes to the RUN's console and to logs/linux/godzip/godzip_wsl_run.log: the console closes with
# the run, SRPSS's fresh start clears only logs/linux's own files, and the Linux logzip takes this one too.
# Usage: wsl_run.sh COMMAND [ARGS...]
root=$(cd "$(dirname "$0")/../.." && pwd)
verdict="$root/logs/linux/godzip/godzip_wsl_run.log"
if [ -n "${GODZIP_WSL_KEYRING:-}" ]; then
    mkdir -p "$(dirname "$verdict")"
    # printf is a dash builtin: the password goes to the helper's stdin, never into a process's argv.
    {
        date '+%Y-%m-%d %H:%M:%S %z'
        printf '%s' "$GODZIP_WSL_KEYRING" | "$root/.venv-linux/bin/python" -I "$root/scripts/linux/wsl_keyring_unlock.py" 2>&1
        echo "helper exit $?"
    } > "$verdict"
    cat "$verdict"
else
    rm -f "$verdict"                      # no verdict of an earlier RUN beside a run that unlocked nothing
fi
unset GODZIP_WSL_KEYRING
exec "$@"
