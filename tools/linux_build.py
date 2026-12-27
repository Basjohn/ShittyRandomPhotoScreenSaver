"""Build the SRPSS Linux Dashboard product (the Linux Screensaver is never built, operator 20 Dec): Nuitka
standalone folder, installer and tarball.

Linux only. Entry point: ``scripts/linux/build.sh`` (or this file directly with the
``.venv-linux`` interpreter). From Windows: ``scripts/linux/build_from_windows.ps1``.

Single source of truth: the portable Nuitka declarations (data trees, packages, Qt
plugins/modules, resource packs, strict no-include mode) and the Qt/QML size
exclusions are **read from the Windows build scripts** (``scripts/venv/build_nuitka.ps1``
and ``tools/build_layout.ps1``) and filtered to what exists on Linux. A new include
added for Windows therefore reaches Linux automatically; ``tests/test_build_linux_declarations.py``
(which runs on Windows too, where these scripts are edited) fails if the extraction stops finding them.

Linux differences, all deliberate:

* standalone folder (``srpss-dashboard``), not onefile;
* no Windows-only payload (WinRT, PyAudioWPatch, ``.scr``, Reddit secure-desktop helper);
* the curated trees the Windows installer places in ``%ProgramData%\\SRPSS`` are installed by
  the bundled ``install.sh`` into ``~/.local/share/SRPSS`` (``core/platform_paths.py``),
  with the same rules for the shared presets and themes (a theme the user made is never removed).

Output (default ``release/linux``): ``SRPSS-<version>-linux-dashboard-x86_64`` with a matching ``.tar.gz``.
glibc compatibility follows the build machine: a binary built on glibc 2.39 needs >= 2.39.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path, PurePosixPath

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

WINDOWS_BUILD_SCRIPT = REPO / "scripts" / "venv" / "build_nuitka.ps1"
WINDOWS_LAYOUT_SCRIPT = REPO / "tools" / "build_layout.ps1"
# The third field is the established install-directory name used for in-place upgrades.
# The Dashboard is the one Linux product (the Linux Screensaver is never built, operator 20 Dec). Receipts and manifests still
# carry ``"profile": PRODUCT`` as the product's name.
PRODUCT = "dashboard"
ENTRYPOINT = "main_dashboard.py"
BINARY = "srpss-dashboard"
INSTALL_ID = "srpss-dashboard"
# What an older Screensaver install left behind: the install and uninstall steps keep its shared data and its launchers
# consistent when the Dashboard is installed or removed beside it.
LEGACY_SCREENSAVER_ID = "srpss"
LEGACY_SCREENSAVER_BINARY = "srpss-screensaver"


# Windows-only payload or options that have no Linux meaning.
_WINDOWS_ONLY_MARKERS = ("winrt", "pyaudiowpatch", "--msvc", "--onefile", "--windows-", "--remove-output")
# Set by the Linux driver itself.
_DRIVER_OWNED = ("--jobs=", "--standalone")


_HERE_STRING_OPENER = re.compile(r"[ \t]*\r?\n")


def _strip_ps1_comments(text: str) -> str:
    """PowerShell source without its comments (``<# ... #>`` blocks and ``#`` to the end of a line), outside strings.

    The quoted-value extraction below pairs quotes, so an apostrophe or quote inside a comment (``Nuitka's``) would
    shift every later pair and silently drop every declaration after it (8 Nov 2026: 0 of the Windows declarations
    reached the Linux build, presets included, and its install.sh failed).

    Strings are read as PowerShell reads them (checkpoint audit 11, A11-L8), so nothing inside one starts a comment
    or ends the string early: single-quoted (``''`` is an escaped quote), double-quoted (a backtick escapes the next
    character, ``""`` is an escaped quote), and here-strings (``@'`` / ``@"`` ending a line, to ``'@`` / ``"@`` at the
    start of a line), which are kept verbatim. Outside strings a backtick escapes the next character (`` `# `` starts
    no comment). Not modelled: a double quote inside a ``$( )`` subexpression of a double-quoted string, and a ``#``
    inside an unquoted bareword (``a#b`` is no comment in PowerShell, but is cut here); the declarations are quoted,
    and ``tests/test_build_linux_declarations.py``'s every-literal check is the guard for anything else."""
    out: list[str] = []
    index, length = 0, len(text)
    while index < length:
        char = text[index]
        if text.startswith("<#", index):
            end = text.find("#>", index + 2)
            index = length if end < 0 else end + 2
            continue
        if char == "#":
            end = text.find("\n", index)
            index = length if end < 0 else end            # the line break stays
            continue
        if char == "`":
            out.append(text[index:index + 2])
            index += 2
            continue
        if char == "@" and text[index + 1:index + 2] in ("'", '"'):
            opener = _HERE_STRING_OPENER.match(text, index + 2)
            if opener is not None:
                closer = re.compile("^" + re.escape(text[index + 1]) + "@", re.MULTILINE).search(text, opener.end())
                end = length if closer is None else closer.end()
                out.append(text[index:end])
                index = end
                continue
        if char in ("'", '"'):
            end = index + 1
            while end < length:
                inner = text[end]
                if char == '"' and inner == "`":
                    end += 2
                    continue
                if inner == char:
                    if text[end + 1:end + 2] == char:     # doubled: an escaped quote
                        end += 2
                        continue
                    end += 1
                    break
                end += 1
            out.append(text[index:end])
            index = end
            continue
        out.append(char)
        index += 1
    return "".join(out)


def _ps1_quoted(block: str) -> list[str]:
    return re.findall(r"""['"]([^'"]*)['"]""", block)


def _ps1_array(text: str, opener: str) -> str:
    start = text.index(opener) + len(opener)
    depth, index = 1, start
    while depth:
        char = text[index]
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        index += 1
    return text[start:index - 1]


def portable_windows_arguments(script: Path = WINDOWS_BUILD_SCRIPT) -> list[str]:
    """Return the Windows Nuitka declarations that also apply on Linux."""

    block = _ps1_array(_strip_ps1_comments(script.read_text(encoding="utf-8")), "$argsList = @(")
    arguments = []
    for value in _ps1_quoted(block):
        if not value.startswith("--") or "$" in value:
            continue
        if any(marker in value.lower() for marker in _WINDOWS_ONLY_MARKERS):
            continue
        if value.startswith(_DRIVER_OWNED):
            continue
        arguments.append(value)
    return arguments


def qt_prune_arguments(script: Path = WINDOWS_LAYOUT_SCRIPT) -> list[str]:
    """Return the Windows Qt/QML size exclusions translated to Linux shared objects."""

    text = _strip_ps1_comments(script.read_text(encoding="utf-8"))
    function = text[text.index("function Get-SRPSSNuitkaQmlPruneArguments"):]
    function = function[:function.index("\nfunction ")]
    families = _ps1_quoted(_ps1_array(function, "$unusedQmlFamilies = @("))
    dll_patterns = _ps1_quoted(_ps1_array(function, "foreach ($dllPattern in @("))
    arguments: list[str] = []
    for family in families:
        arguments += [f"--noinclude-data-files=PySide6/qml/{family}/**", f"--noinclude-dlls=PySide6/qml/{family}/**"]
    for pattern in dll_patterns:
        if pattern.endswith(".dll"):
            arguments.append(f"--noinclude-dlls={pattern[:-4]}.so*")
    for literal in re.findall(r"\$arguments\.Add\('([^']+)'\)", function):
        if literal.startswith("--noinclude-dlls=") and literal.endswith(".dll"):
            arguments.append(literal[:-4] + ".so*")
        elif not literal.endswith(".dll"):
            arguments.append(literal)
    return arguments


def assert_qml_import_contract(repo: Path = REPO, script: Path = WINDOWS_LAYOUT_SCRIPT) -> None:
    """Apply the shared authored-QML allowlist without requiring PowerShell on Linux."""
    from tools.qml_import_contract import allowed_imports, qt_imports

    allowed = allowed_imports(script)
    roots = tuple(repo / relative for relative in ("rendering/quick/qml", "ui/studio/qml"))
    for root in roots:
        if not root.is_dir():
            raise ValueError(f"QML source root missing: {root}")
    found = qt_imports(roots)
    for name in found.keys() - allowed:
        raise ValueError(f"QML import outside shared packaging contract: {found[name]}: {name}")
    seen = set(found)
    if seen != allowed:
        raise ValueError(f"shared QML packaging contract no longer used: {sorted(allowed - seen)}")


def assert_payload_contract(dist: Path, proof: Path) -> None:
    """Refuse shared forbidden debris and unresolved private Qt before probe/archive."""
    text = _strip_ps1_comments(WINDOWS_LAYOUT_SCRIPT.read_text(encoding="utf-8"))
    tokens = _ps1_quoted(_ps1_array(text, "$forbiddenTokens = @("))
    for path in dist.rglob("*"):
        relative = path.relative_to(dist).as_posix().lower()
        if any(token in relative for token in tokens):
            raise ValueError(f"Unused frozen payload survived packaging: {relative}")
    from tools.linux_payload_inventory import inventory
    receipt = inventory(dist)
    proof.parent.mkdir(parents=True, exist_ok=True)
    proof.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    missing = [name for name in receipt["external_soname_requirements"] if name.startswith("libQt6")]
    if missing:
        raise ValueError(f"unresolved private Qt dependencies in frozen payload: {', '.join(missing)}")


def nuitka_report_path(output_dir: Path) -> Path:
    return output_dir / "nuitka-report.xml"


def write_product_notices(dist: Path, output_dir: Path, version: str) -> Path:
    """The payload's third_party_notices folder, from this build's Nuitka report (bzip2 joins it)."""
    from tools.third_party_notices import assert_notices, write_notices
    notices = write_notices(dist, nuitka_report_path(output_dir), version=version,
                            extra={"bzip2": dist / "runtime_inputs" / "bzip2" / "copyright"})
    assert_notices(dist)
    return notices


def nuitka_arguments(output_dir: Path, jobs: int) -> list[str]:
    assert_qml_import_contract()
    entrypoint, binary = ENTRYPOINT, BINARY
    return [
        "-m", "nuitka",
        "--standalone",
        f"--jobs={jobs}",
        "--assume-yes-for-downloads",
        f"--output-dir={output_dir}",
        f"--output-filename={binary}",
        # The report names every shipped file; third_party_notices reads it (nuitka_report_path).
        f"--report={nuitka_report_path(output_dir)}",
        *portable_windows_arguments(),
        *qt_prune_arguments(),
        entrypoint,
    ]


def _app_version() -> str:
    namespace: dict = {}
    exec((REPO / "versioning.py").read_text(encoding="utf-8"), namespace)  # noqa: S102 - repo-owned constant file
    return str(namespace["APP_VERSION"])


INSTALL_SH = r"""#!/usr/bin/env bash
# Install this SRPSS Linux build for the current user.
#   ./install.sh            install to the product’s existing ~/.local/opt directory, create CLI links and menu entries
#   ./install.sh --keep-presets      preserve the existing presets
#   ./install.sh --uninstall
#   ./install.sh --seed-missing-data   initialize missing shared data without installing the app
# Curated presets/themes/sounds share ~/.local/share/SRPSS across Screensaver/Dashboard.
# Replacing the presets is the default, like Windows' checked installer task; the switch opts out without merging.
# The Appearance Themes (*.srappearance) are the theme list, so they are always the bundled ones, as is the list of
# older files that were ever shipped (shipped-older-themes.txt); what else is in the themes folder can be the user's own
# and stays (the next launch carries it over).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/__PAYLOAD_RELATIVE__" && pwd -P)"
DATA="${XDG_DATA_HOME:-}"
DATA="${DATA#"${DATA%%[![:space:]]*}"}"
DATA="${DATA%"${DATA##*[![:space:]]}"}"
[[ "$DATA" == /* ]] || DATA="$HOME/.local/share"
APP="__APP_BINARY__"
APP_LABEL="__APP_LABEL__"
INSTALL_ID="__INSTALL_ID__"
# An older release also shipped a Screensaver (never built any more); its install, if still present, shares this data.
LEGACY_SCREENSAVER_ID="__LEGACY_SCREENSAVER_ID__"
PREFIX="$HOME/.local/opt/$INSTALL_ID"
LEGACY_DASHBOARD="$HOME/.local/opt/srpss-mc"
BIN="$HOME/.local/bin"
APPS="$DATA/applications"
REPLACE_PRESETS=1
UNINSTALL=0
SEED_ONLY=0
for arg in "$@"; do
  case "$arg" in
    --keep-presets) REPLACE_PRESETS=0 ;;
    --uninstall) UNINSTALL=1 ;;
    --seed-missing-data) SEED_ONLY=1 ;;
    --help|-h)
      echo "Usage: ./install.sh [--keep-presets] [--uninstall] | --seed-missing-data"
      echo "  Default: replace the preset catalogue. The bundled themes are always the current ones."
      echo "  --seed-missing-data: initialize absent shared catalogues and sounds only."
      exit 0 ;;
    *) echo "[INSTALL] Unknown option: $arg" >&2; exit 2 ;;
  esac
done
if (( SEED_ONLY && (UNINSTALL || !REPLACE_PRESETS) )); then
  echo '[INSTALL] --seed-missing-data cannot be combined with install options' >&2
  exit 2
fi
if (( UNINSTALL && !REPLACE_PRESETS )); then
  echo '[INSTALL] --uninstall cannot be combined with --keep-presets' >&2
  exit 2
fi
# Check the complete input before creating a lock or any user data for seed mode.
if (( SEED_ONLY )); then
  [[ -f "$HERE/$APP" && -d "$HERE/themes" && -d "$HERE/presets/visualizer_modes" && -f "$HERE/resources/tutuogg.ogg" && -f "$HERE/resources/jedimodeyall.mp3" ]] || {
    echo '[INSTALL] Incomplete release payload; cannot seed data' >&2; exit 2;
  }
fi
# One stable lock serializes this installer, an older Screensaver install's and regular installation/removal.
if [[ -L "$DATA/SRPSS" || ( -e "$DATA/SRPSS" && ! -d "$DATA/SRPSS" ) ]]; then
  echo "[INSTALL] Invalid shared data root: $DATA/SRPSS" >&2
  exit 2
fi
mkdir -p "$DATA/SRPSS"
lock="$DATA/SRPSS/.deployment.lock"
if [[ -L "$lock" || ( -e "$lock" && ! -f "$lock" ) ]]; then
  echo "[INSTALL] Invalid shared data deployment lock: $lock" >&2
  exit 2
fi
exec 9>>"$lock"
if ! flock -x -w 30 9; then
  echo '[INSTALL] Could not acquire shared data deployment lock within 30 seconds' >&2
  exit 1
fi
if (( SEED_ONLY )); then
  for dir in "$DATA/SRPSS/presets" "$DATA/SRPSS/sounds"; do
    if [[ -L "$dir" || ( -e "$dir" && ! -d "$dir" ) ]]; then
      echo "[INSTALL] Invalid shared data directory: $dir" >&2; exit 2
    fi
  done
  for target in "$DATA/SRPSS/themes" "$DATA/SRPSS/presets/visualizer_modes"; do
    if [[ -L "$target" || ( -e "$target" && ! -d "$target" ) ]]; then
      echo "[INSTALL] Invalid catalogue: $target" >&2; exit 2
    fi
  done
  for sound in tutuogg.ogg jedimodeyall.mp3; do
    target="$DATA/SRPSS/sounds/$sound"
    if [[ -L "$target" || ( -e "$target" && ! -f "$target" ) ]]; then
      echo "[INSTALL] Invalid sound: $target" >&2; exit 2
    fi
  done
  mkdir -p "$DATA/SRPSS/presets" "$DATA/SRPSS/sounds"
  stage="$(mktemp -d -- "$DATA/SRPSS/.srpss-seed.XXXXXXXX")"
  declare -a SEED_TARGETS=() SEED_SOURCES=() SEED_APPLIED=()
  seed_cleanup() {
    local status=$? target
    trap - EXIT
    if (( status != 0 )); then
      for target in "${SEED_APPLIED[@]}"; do
        rm -rf -- "$target" || echo "[INSTALL] Failed to roll back seed: $target" >&2
      done
    fi
    rm -rf -- "$stage" || { echo "[INSTALL] Failed to clean seed stage: $stage" >&2; status=1; }
    exit "$status"
  }
  trap seed_cleanup EXIT
  for pair in "themes:themes" "presets/visualizer_modes:presets/visualizer_modes" "sounds/tutuogg.ogg:resources/tutuogg.ogg" "sounds/jedimodeyall.mp3:resources/jedimodeyall.mp3"; do
    target="$DATA/SRPSS/${pair%%:*}"
    if [[ ! -e "$target" ]]; then
      index=${#SEED_TARGETS[@]}
      cp -a -- "$HERE/${pair#*:}" "$stage/$index"
      SEED_TARGETS+=("$target") SEED_SOURCES+=("$stage/$index")
    fi
  done
  # A themes folder of an earlier version gets the Appearance Themes it lacks; nothing in it changes.
  if [[ -d "$DATA/SRPSS/themes" ]]; then
    for document in "$HERE/themes"/*.srappearance "$HERE/themes/shipped-older-themes.txt"; do
      target="$DATA/SRPSS/themes/${document##*/}"
      [[ -f "$document" && ! -e "$target" && ! -L "$target" ]] || continue
      index=${#SEED_TARGETS[@]}
      cp -a -- "$document" "$stage/$index"
      SEED_TARGETS+=("$target") SEED_SOURCES+=("$stage/$index")
    done
  fi
  for ((i=0; i<${#SEED_TARGETS[@]}; ++i)); do
    target="${SEED_TARGETS[i]}"
    [[ ! -e "$target" && ! -L "$target" ]] || { echo "[INSTALL] Seed target appeared: $target" >&2; exit 1; }
    mv -T -n -- "${SEED_SOURCES[i]}" "$target"
    [[ ! -e "${SEED_SOURCES[i]}" && ! -L "${SEED_SOURCES[i]}" ]] || { echo "[INSTALL] Seed target appeared: $target" >&2; exit 1; }
    SEED_APPLIED+=("$target")
    echo "[INSTALL] Seeded $target"
  done
  exit 0
fi
remove_launchers() {
  rm -f "$BIN/$1" "$APPS/$1.desktop" "$APPS/$1-settings.desktop"
}
system_peer_needs_shared_data() {
  # Files left in /usr do not prove installed ownership. Debian's database is authoritative.
  command -v dpkg-query >/dev/null 2>&1 || {
    echo '[INSTALL] dpkg-query unavailable; peer ownership is unverified, preserving shared curated data.' >&2
    return 0
  }
  command -v timeout >/dev/null 2>&1 || {
    echo '[INSTALL] Cannot bound package ownership checks; refusing shared-data cleanup' >&2; return 2;
  }
  local path owner='' current result status code missing=0
  for path in __PEER_SYSTEM_FILES__; do
    if result="$(timeout --signal=TERM --kill-after=1s 5s dpkg-query --search "$path" 2>&1)"; then
      current="${result%": $path"}"
      if [[ "$current" == "$result" || "$current" == *$'\n'* || ! "$current" =~ ^[a-z0-9][a-z0-9+.-]*(:[a-z0-9][a-z0-9-]*)?$ ]]; then
        echo "[INSTALL] Uncertain package ownership for $path; refusing shared-data cleanup: $result" >&2
        return 2
      fi
      if [[ -n "$owner" && "$current" != "$owner" ]]; then
        echo '[INSTALL] Peer runtime paths have different package owners; refusing shared-data cleanup' >&2
        return 2
      fi
      owner="$current"
    else
      code=$?
      if (( code == 1 )); then missing=1; continue; fi  # no owner, regardless of stale file presence
      echo "[INSTALL] Package ownership query failed for $path (exit $code); refusing shared-data cleanup: $result" >&2
      return 2
    fi
  done
  [[ -n "$owner" ]] || return 1
  if (( missing )); then
    echo '[INSTALL] Peer runtime has partial package ownership; refusing shared-data cleanup' >&2
    return 2
  fi
  if status="$(timeout --signal=TERM --kill-after=1s 5s dpkg-query --show --showformat='${db:Status-Status}' "$owner" 2>&1)"; then
    case "$status" in
      installed) return 0 ;;
      not-installed|config-files) return 1 ;;
      *) echo "[INSTALL] Uncertain peer package state '$status'; refusing shared-data cleanup" >&2; return 2 ;;
    esac
  else
    code=$?
    echo "[INSTALL] Peer package state query failed (exit $code); refusing shared-data cleanup: $status" >&2
    return 2
  fi
}
# Both recognised Dashboard installations must have the expected release structure.
known_dashboard() {
  local dir="$1"
  [[ ! -L "$dir" && -d "$dir" && ! -L "$dir/$APP" && -f "$dir/$APP" &&
     -f "$dir/install.sh" && -d "$dir/themes" && -d "$dir/presets/visualizer_modes" &&
     -f "$dir/resources/tutuogg.ogg" && -f "$dir/resources/jedimodeyall.mp3" ]]
}
if [[ "$APP" == "srpss-dashboard" ]]; then
  if [[ ( -e "$PREFIX" || -L "$PREFIX" ) && ( -e "$LEGACY_DASHBOARD" || -L "$LEGACY_DASHBOARD" ) ]]; then
    echo '[INSTALL] Dashboard install conflict: both canonical and legacy directories exist' >&2
    exit 2
  fi
  for existing in "$PREFIX" "$LEGACY_DASHBOARD"; do
    if [[ -e "$existing" || -L "$existing" ]] && ! known_dashboard "$existing"; then
      echo "[INSTALL] Unrecognised Dashboard directory; refusing: $existing" >&2
      exit 2
    fi
  done
fi
if (( UNINSTALL )); then
  KEEP_SHARED=0
  # An older Screensaver install (or package) still needs the shared themes, presets and sounds: keep them.
  if [[ -d "$HOME/.local/opt/$LEGACY_SCREENSAVER_ID" ]]; then
    KEEP_SHARED=1
  elif system_peer_needs_shared_data; then
    KEEP_SHARED=1
  else
    peer_status=$?
    (( peer_status == 1 )) || exit 1  # ownership uncertainty precedes every destructive change
  fi
  rm -rf "$PREFIX"
  if [[ "$APP" == "srpss-dashboard" && -d "$LEGACY_DASHBOARD" ]]; then
    rm -rf "$LEGACY_DASHBOARD"
    remove_launchers "srpss-mc"
  fi
  remove_launchers "$APP"
  remove_launchers "$INSTALL_ID"
  if (( ! KEEP_SHARED )); then
    rm -rf "$DATA/SRPSS/presets/visualizer_modes" "$DATA/SRPSS/themes" "$DATA/SRPSS/sounds"
  else
    echo '[INSTALL] Shared curated data retained.'
  fi
  echo "[INSTALL] $APP removed (user settings kept)."
  exit 0
fi
# Refuse a damaged/incomplete release before deleting existing application files.
[[ -f "$HERE/$APP" && -d "$HERE/themes" && -d "$HERE/presets/visualizer_modes" && -f "$HERE/resources/tutuogg.ogg" && -f "$HERE/resources/jedimodeyall.mp3" ]] || {
  echo '[INSTALL] Incomplete release payload (executable, themes or presets missing)' >&2
  exit 2
}
# Never delete the source payload when an installed installer is invoked in place.
PHYSICAL_PREFIX="$(readlink -m -- "$PREFIX")"
if [[ "$HERE" == "$PHYSICAL_PREFIX" || "$HERE" == "$PHYSICAL_PREFIX/"* ]]; then
  echo '[INSTALL] Cannot install from inside the target directory' >&2
  exit 2
fi
mkdir -p "$(dirname "$PREFIX")" "$BIN" "$APPS" "$DATA/SRPSS/presets" "$DATA/SRPSS/sounds"
# Each prepared replacement and backup is beside its target, so moves stay on that filesystem.
declare -a TX_TARGETS=() TX_STAGES=() TX_APPLIED=() TX_HAD_OLD=() TX_DELETE=()
COMMITTED=0
rollback_install() {
  local status=$? i
  trap - EXIT
  if (( ! COMMITTED )); then
    for ((i=${#TX_TARGETS[@]}-1; i>=0; --i)); do
      if [[ "${TX_APPLIED[i]}" == 1 ]]; then
        if ! rm -rf -- "${TX_TARGETS[i]}"; then
          echo "[INSTALL] Rollback could not remove ${TX_TARGETS[i]}; backup retained at ${TX_STAGES[i]}/old" >&2
          continue
        fi
        if [[ "${TX_HAD_OLD[i]}" == 1 ]]; then
          mv -- "${TX_STAGES[i]}/old" "${TX_TARGETS[i]}" || echo "[INSTALL] Rollback failed: ${TX_TARGETS[i]} (backup ${TX_STAGES[i]}/old)" >&2
        fi
      fi
    done
    echo '[INSTALL] Installation failed; prior installation restored where possible' >&2
  fi
  for ((i=0; i<${#TX_STAGES[@]}; ++i)); do
    # On success old backups are obsolete; on failure never discard an unrestored backup.
    if (( COMMITTED )) || [[ ! -e "${TX_STAGES[i]}/old" && ! -L "${TX_STAGES[i]}/old" ]]; then
      if ! rm -rf -- "${TX_STAGES[i]}"; then
        echo "[INSTALL] Transaction cleanup failed; remove ${TX_STAGES[i]} after inspection" >&2
        status=1
      fi
    fi
  done
  exit "$status"
}
trap rollback_install EXIT
prepare_target() {
  local target="$1" stage
  stage="$(mktemp -d -- "$(dirname "$target")/.srpss-install.XXXXXXXX")"
  TX_TARGETS+=("$target") TX_STAGES+=("$stage") TX_APPLIED+=(0) TX_HAD_OLD+=(0) TX_DELETE+=(0)
  PREPARED="$stage/new"
}
prepare_target "$PREFIX"
cp -a -- "$HERE" "$PREPARED"
prepare_target "$BIN/$APP"
ln -s -- "$PREFIX/$APP" "$PREPARED"
if (( REPLACE_PRESETS )); then
  prepare_target "$DATA/SRPSS/presets/visualizer_modes"
  cp -a -- "$HERE/presets/visualizer_modes" "$PREPARED"
fi
prepare_target "$DATA/SRPSS/themes"
mkdir -- "$PREPARED"
if [[ -d "$DATA/SRPSS/themes" ]]; then
  cp -a -- "$DATA/SRPSS/themes/." "$PREPARED/"
  rm -f -- "$PREPARED"/*.srappearance
fi
cp -a -- "$HERE/themes/." "$PREPARED/"
for sound in tutuogg.ogg jedimodeyall.mp3; do
  prepare_target "$DATA/SRPSS/sounds/$sound"
  cp -a -- "$HERE/resources/$sound" "$PREPARED"
done
for entry in "$APP:$APP_LABEL:/s" "$APP-settings:$APP_LABEL Settings:/c"; do
  IFS=: read -r id name mode <<<"$entry"
  prepare_target "$APPS/$id.desktop"
  cat >"$PREPARED" <<EOF
[Desktop Entry]
Type=Application
Name=$name
Exec=$PREFIX/$APP $mode
Icon=$PREFIX/srpss.png
Categories=Graphics;Settings;
Terminal=false
EOF
done
# Remove obsolete install-ID launchers transactionally; never remove the newly prepared canonical launchers.
if [[ "$INSTALL_ID" != "$APP" ]]; then
  for stale in "$BIN/$INSTALL_ID" "$APPS/$INSTALL_ID.desktop" "$APPS/$INSTALL_ID-settings.desktop"; do
    prepare_target "$stale"
    TX_DELETE[${#TX_DELETE[@]}-1]=1
  done
fi
if [[ "$APP" == "srpss-dashboard" && -d "$LEGACY_DASHBOARD" ]]; then
  for stale in "$BIN/srpss-mc" "$APPS/srpss-mc.desktop" "$APPS/srpss-mc-settings.desktop"; do
    prepare_target "$stale"
    TX_DELETE[${#TX_DELETE[@]}-1]=1
  done
fi
# Only after every copy and launcher is prepared, publish each replacement. EXIT restores all prior paths on failure.
for ((i=0; i<${#TX_TARGETS[@]}; ++i)); do
  target="${TX_TARGETS[i]}" stage="${TX_STAGES[i]}"
  if [[ -e "$target" || -L "$target" ]]; then
    mv -- "$target" "$stage/old"
    TX_HAD_OLD[i]=1
  fi
  TX_APPLIED[i]=1
  if [[ "${TX_DELETE[i]}" == 0 ]]; then
    mv -- "$stage/new" "$target"
  fi
done
COMMITTED=1
if [[ "$APP" == "srpss-dashboard" && -d "$LEGACY_DASHBOARD" ]]; then
  if ! rm -rf "$LEGACY_DASHBOARD"; then
    echo "[INSTALL] New $APP is installed, but legacy cleanup is needed: $LEGACY_DASHBOARD" >&2
    exit 1
  fi
fi
echo "[INSTALL] Installed $APP to $PREFIX; run '$APP /c' for Settings or '$APP /s' for the main window."
"""


def package_runtime_paths(binary: str = BINARY) -> tuple[PurePosixPath, PurePosixPath, PurePosixPath]:
    """Canonical root-relative launcher, deployment owner and compiled executable for system stages (an older
    Screensaver package's, for the shared-data ownership check, when ``binary`` names it)."""
    library = PurePosixPath("usr/lib") / binary
    return PurePosixPath("usr/bin") / binary, library / "deploy.sh", library / "payload" / binary


def install_script(payload_relative: str = ".") -> str:
    if payload_relative not in (".", "payload"):
        raise ValueError("payload_relative must be canonical internal . or payload")
    label = "SRPSS Dashboard"
    return (INSTALL_SH.replace("__PAYLOAD_RELATIVE__", payload_relative)
            .replace("__APP_BINARY__", BINARY)
            .replace("__APP_LABEL__", label)
            .replace("__INSTALL_ID__", INSTALL_ID)
            .replace("__LEGACY_SCREENSAVER_ID__", LEGACY_SCREENSAVER_ID)
            .replace("__PEER_SYSTEM_FILES__",
                     " ".join(f'"/{path}"' for path in package_runtime_paths(LEGACY_SCREENSAVER_BINARY))))


def _write_payload_extras(dist: Path) -> None:
    from PIL import Image

    (dist / "install.sh").write_text(install_script(), encoding="utf-8")
    (dist / "install.sh").chmod(0o755)
    with Image.open(REPO / "SRPSS.ico") as icon:
        icon.save(dist / "srpss.png")


def bundle_bzip_runtime(dist: Path, *, runner=subprocess.run,
                        distribution_reader=platform.freedesktop_os_release,
                        checksum_root: Path = Path("/")) -> dict:
    """Bundle the explicit package-owned BZip provider, alias and owned license.

    This runtime input is independently attributed; compiled/native product
    identities remain untouched. No host lookup fallback or dependency guess.
    """
    from rendering.native.elf_check import parse_elf
    from tools.linux_native_inventory import facts_record, glibc_problems

    distribution = distribution_reader()
    if not distribution.get("ID") or not distribution.get("VERSION_ID"):
        raise ValueError("BZip runtime source requires explicit distribution/version context")
    package = "libbz2-1.0:amd64"
    commands = []

    def query(*arguments):
        command = ["dpkg-query", *arguments]
        commands.append(command)
        return runner(command, check=True, capture_output=True, text=True, timeout=30).stdout

    fields = query("-W", "-f=${binary:Package}\t${Version}\t${Architecture}\t${source:Package}\t${source:Version}\t${db:Status-Status}", package).strip().split("\t")
    if (len(fields) != 6 or fields[0].split(":")[0] != "libbz2-1.0" or fields[2] != "amd64"
            or fields[3] != "bzip2" or fields[5] != "installed" or not fields[1] or not fields[4]):
        raise ValueError("BZip input requires installed amd64 libbz2-1.0 with source package/version metadata")
    listing = [Path(line) for line in query("-L", package).splitlines() if Path(line).is_absolute()]
    candidates = {path.resolve(strict=True) for path in listing
                  if re.fullmatch(r"libbz2\.so\.[0-9.]+", path.name) and path.is_file()}
    licenses = [path for path in listing if path.name == "copyright" and path.is_file()]
    if len(candidates) != 1 or len(licenses) != 1:
        raise ValueError("BZip package must provide one unique library and one copyright file")
    library = candidates.pop()
    # Query registered lexical paths; merged-/usr canonicalization must not
    # turn a package-owned alias into an unregistered guessed filename.
    registered = next(path for path in listing if path.is_file() and path.resolve() == library)
    copyright_path = licenses[0]
    for path in (registered, copyright_path):
        owners = query("-S", str(path)).strip().splitlines()
        if len(owners) != 1 or owners[0].split(": ", 1) != [fields[0], str(path)]:
            raise ValueError(f"BZip package ownership is ambiguous: {path}")
    sums = []
    for line in query("--control-show", package, "md5sums").splitlines():
        digest, separator, relative = line.partition("  ")
        if not separator or not re.fullmatch(r"[0-9a-f]{32}", digest) or Path(relative).is_absolute() or ".." in Path(relative).parts:
            raise ValueError("malformed BZip package checksum metadata")
        sums.append((digest, checksum_root / relative))

    def verified_bytes(path):
        data = path.read_bytes()
        checksums = [digest for digest, registered_path in sums if registered_path.resolve() == path.resolve()]
        if len(checksums) != 1 or hashlib.md5(data, usedforsecurity=False).hexdigest() != checksums[0]:
            raise ValueError(f"BZip installed bytes differ from package checksums: {path}")
        return data

    data, copyright_bytes = verified_bytes(library), verified_bytes(copyright_path)
    if not copyright_bytes.strip():
        raise ValueError("BZip package copyright/license is empty")
    def checked_facts(content):
        facts = parse_elf(content)  # Enforces ELF64 little-endian amd64.
        problems = glibc_problems(facts, (2, 35))
        if facts.soname != "libbz2.so.1.0" or set(facts.needed) - {"libc.so.6"} or problems:
            raise ValueError(f"unsupported BZip ELF input: SONAME={facts.soname}; needed={facts.needed}; {problems}")
        return facts

    facts = checked_facts(data)
    dist = dist.resolve(strict=True)
    canonical = dist / "libbz2.so.1.0"
    if canonical.is_symlink() or (canonical.exists() and not canonical.is_file()):
        raise ValueError(f"refusing nonregular BZip canonical output: {canonical}")
    previous = canonical.read_bytes() if canonical.exists() else None
    refresh = previous is not None and previous != data
    if refresh:
        checked_facts(previous)  # Deliberate refresh only of a valid canonical BZip image.
    digest = hashlib.sha256(data).hexdigest()
    receipt = {"schema_version": 1, "kind": "linux_runtime_input", "runtime": "bzip2",
               "distribution": {"id": distribution["ID"], "version": distribution["VERSION_ID"]},
               "binary_package": fields[0], "binary_version": fields[1], "architecture": fields[2],
               "source_package": fields[3], "source_version": fields[4],
               "source_library": str(library), "sha256": digest, "package_md5_verified": True,
               "previous_canonical_sha256": hashlib.sha256(previous).hexdigest() if refresh else None,
               "elf": facts_record(facts), "maximum_glibc": "2.35",
               "bundled_files": {"libbz2.so.1.0": digest},
               "copyright_source": str(copyright_path),
               "copyright_sha256": hashlib.sha256(copyright_bytes).hexdigest(), "commands": commands}
    outputs = {dist / name: data for name in receipt["bundled_files"]}
    outputs[dist / "runtime_inputs/bzip2/copyright"] = copyright_bytes
    outputs[dist / "runtime_inputs/bzip2/receipt.json"] = (json.dumps(receipt, indent=2) + "\n").encode()
    for path, content in outputs.items():
        if path == canonical and refresh:
            continue
        if (not path.resolve().is_relative_to(dist) or path.is_symlink()
                or (path.exists() and (not path.is_file() or path.read_bytes() != content))):
            raise ValueError(f"refusing conflicting BZip payload output: {path}")
    created = []
    created_directories = []
    replacement = None
    try:
        for path, content in outputs.items():
            if path == canonical and refresh:
                continue  # Replace last, after every other output was written successfully.
            if path.exists():
                continue  # Exact same package-attributed bytes already present.
            missing = []
            parent = path.parent
            while not parent.exists():
                missing.append(parent)
                parent = parent.parent
            for directory in reversed(missing):
                directory.mkdir()
                created_directories.append(directory)
            with path.open("xb") as stream:
                created.append(path)
                stream.write(content)
            path.chmod(0o644)
        if refresh:
            handle, replacement_name = tempfile.mkstemp(prefix=".libbz2-refresh-", dir=dist)   # in-place atomic staging
            replacement = Path(replacement_name)       # unlinked on any failure below, replaced into place otherwise
            with os.fdopen(handle, "wb") as stream:
                stream.write(data)
            replacement.chmod(0o644)
            if canonical.is_symlink() or canonical.read_bytes() != previous:
                raise ValueError("BZip canonical bytes changed during runtime refresh")
            os.replace(replacement, canonical)
            replacement = None
    except (OSError, ValueError):
        if replacement is not None:
            replacement.unlink(missing_ok=True)
        for path in reversed(created):
            path.unlink()
        for directory in reversed(created_directories):
            directory.rmdir()
        raise
    if refresh:
        print(f"[LINUX-BUILD] refreshed unpublished BZip canonical: previous sha256={receipt['previous_canonical_sha256']}; verified package sha256={digest}", flush=True)
    print(f"[LINUX-BUILD] bundled BZip {fields[1]} ({fields[2]}), sha256={digest}; license and runtime input receipt retained", flush=True)
    return receipt


NATIVE_PAYLOAD_PREFIX = "release/linux/native_module/"


def stage_native_payload(native_artifact: Path, native_dest: Path) -> list[Path]:
    """Copy every file the native module's manifest lists under its payload folder into the dist's ``rendering/native``:
    the extension module, its shader packs and the upscaler runtimes and licences the core loads from its own folder
    (``Docs/Guides/Upscalers_DLSS_FSR.md``). The manifest is the one list, the same one ``linux_product_proof`` checks
    byte for byte, so a runtime the module gains ships without a change here. A listed file that is missing refuses."""
    manifest = json.loads((native_artifact / "remote_build_manifest.json").read_text(encoding="utf-8"))
    placed = []
    for name in sorted(manifest.get("files", {})):
        if not name.startswith(NATIVE_PAYLOAD_PREFIX):
            continue  # Build logs are provenance, not shipped runtime files.
        relative = Path(name.removeprefix(NATIVE_PAYLOAD_PREFIX))
        if relative.is_absolute() or ".." in relative.parts:
            raise SystemExit(f"[LINUX-BUILD] Unsafe native payload manifest path: {name}")
        source = native_artifact / name
        if not source.is_file():
            raise SystemExit(f"[LINUX-BUILD] The native manifest lists {name} but the artifact lacks it")
        destination = native_dest / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        placed.append(Path(shutil.copy2(source, destination)))
    if not any(path.name == "_srpss_native_core.abi3.so" for path in placed):
        raise SystemExit("[LINUX-BUILD] The native manifest does not list the extension module")
    return placed


def app_sound_payload(repo: Path, product_commit: str) -> Path:
    """The placed module that plays the app's own sounds (``github_remote_build.py place-sound`` has validated the audio
    workflow's artifact), refused unless its manifest beside it is of this commit and lists these bytes."""
    from tools.linux_product_proof import APP_SOUND_PREFIX

    source = repo / APP_SOUND_PREFIX
    try:
        manifest = json.loads((source / "remote_build_manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"[LINUX-BUILD] The module for the app's own sounds is not placed in {source}: {exc}") from exc
    if manifest.get("target") != "audio_module_linux" or manifest.get("commit") != product_commit:
        raise SystemExit(f"[LINUX-BUILD] {source} holds {manifest.get('target')} of {manifest.get('commit')}, "
                         f"not this commit's module ({product_commit})")
    module = source / "_srpss_app_sound.abi3.so"
    listed = manifest.get("files", {}).get(APP_SOUND_PREFIX + module.name, {}).get("sha256")
    if not module.is_file() or hashlib.sha256(module.read_bytes()).hexdigest() != listed:
        raise SystemExit(f"[LINUX-BUILD] {module} is not the build its manifest lists")
    return source


def stage_app_sound(source: Path, dist: Path) -> None:
    """Placed where ``core/audio/core_module.py`` looks in a product, with the manifest that ``linux_product_proof``
    compares it with. Its licence texts are the notices' part."""
    destination = dist / "core" / "audio"
    destination.mkdir(parents=True, exist_ok=True)
    for name in ("_srpss_app_sound.abi3.so", "remote_build_manifest.json"):
        shutil.copy2(source / name, destination / name)


def build(output: Path, jobs: int, dry_run: bool, *,
          native_artifact: Path | None = None, native_run_id: str = "", native_run_attempt: str = "", native_run_receipt: Path | None = None,
          product_commit: str = "") -> Path:
    binary = BINARY
    version = _app_version()
    build_dir = output / "build" / PRODUCT
    dist = output / f"SRPSS-{version}-linux-{PRODUCT}-x86_64"
    args = nuitka_arguments(build_dir, jobs)
    print("[LINUX-BUILD] " + " ".join([sys.executable, *args]), flush=True)
    if dry_run:
        return dist
    if native_artifact is None or native_run_receipt is None:
        raise SystemExit("[LINUX-BUILD] Explicit validated native artifact is required")
    from tools.github_remote_build import validate_linux_product_native
    identity = validate_linux_product_native(REPO, native_artifact, product_commit, native_run_id, native_run_attempt, native_run_receipt)
    app_sound = app_sound_payload(REPO, product_commit)
    subprocess.run([sys.executable, str(REPO / "tools" / "regen_qrc.py"), "--python", sys.executable], cwd=REPO, check=True)
    subprocess.run([sys.executable, *args], cwd=REPO, check=True)
    from tools.frozen_build_audit import refuse_player
    refuse_player(nuitka_report_path(build_dir))
    # Nuitka's standalone folder follows the source entrypoint (main/main_dashboard), not necessarily --output-filename.
    candidates = [folder for folder in build_dir.glob("*.dist") if (folder / binary).is_file()]
    if len(candidates) != 1:
        raise SystemExit(f"[LINUX-BUILD] Expected exactly one {binary} standalone dist in {build_dir}, got {candidates}")
    produced = candidates[0]
    if dist.exists():
        shutil.rmtree(dist)
    produced.rename(dist)
    native_dest = dist / "rendering" / "native"
    native_dest.mkdir(parents=True, exist_ok=True)
    stage_native_payload(native_artifact, native_dest)
    shutil.copy2(native_artifact / "remote_build_manifest.json", native_dest)
    (native_dest / "product_native_identity.json").write_text(json.dumps(identity, indent=2) + "\n", encoding="utf-8")
    stage_app_sound(app_sound, dist)
    _write_payload_extras(dist)
    bundle_bzip_runtime(dist)
    write_product_notices(dist, build_dir, version)
    # Test this executable's actual Nuitka import/origin layout before publishing
    # any format. The unshown probe does not open a GPU or alter a user profile.
    from tools.linux_product_proof import run_probe
    from tools import artifact_paths
    proof = artifact_paths.evidence_dir("build", "linux_product_native", artifact_paths.run_label(PRODUCT))
    assert_payload_contract(dist, proof / "payload_inventory.json")
    run_probe(dist / binary, proof / "native.json")
    archive = dist.with_name(dist.name + ".tar.gz")
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(dist, arcname=dist.name)
    print(f"[LINUX-BUILD] product: {dist}\n[LINUX-BUILD] archive: {archive}", flush=True)
    return dist


def main() -> int:
    if not sys.platform.startswith("linux"):
        raise SystemExit("Linux only (from Windows use scripts/linux/build_from_windows.ps1)")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, default=REPO / "release" / "linux")
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    parser.add_argument("--dry-run", action="store_true", help="print the Nuitka command only")
    
    parser.add_argument("--native-artifact", type=Path, help="downloaded exact native run artifact")
    parser.add_argument("--native-run-id", default="", help="explicit GitHub native workflow run ID")
    parser.add_argument("--native-run-attempt", default="", help="verified GitHub native run attempt")
    parser.add_argument("--native-run-receipt", type=Path, help="GitHub API run identity receipt")
    parser.add_argument("--product-commit", default="", help="full product source commit")
    args = parser.parse_args()
    build(args.output.resolve(), args.jobs, args.dry_run, native_artifact=args.native_artifact,
          native_run_id=args.native_run_id, native_run_attempt=args.native_run_attempt,
          native_run_receipt=args.native_run_receipt, product_commit=args.product_commit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
