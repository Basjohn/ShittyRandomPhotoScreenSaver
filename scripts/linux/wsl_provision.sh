#!/bin/bash
# Provision the operator's Debian WSL2 test lane (Docs/Guides/Linux_Guide.md section 10), as root:
#   wsl.exe -d Debian -u root -- bash /mnt/f/<checkout>/scripts/linux/wsl_provision.sh
# Idempotent: each step checks before it acts, so it re-runs safely after a restore (20 Dec 2026: a Windows reinstall
# left a fresh Debian, and the GPU route lived only in the guide's prose).
#
# 1. apt: setup.sh's runtime, headless and build packages, the GPU check tools, gnome-keyring (the native credential
#    gate, operator's yes 7 Dec) and pipx (for uv, which installs CPython 3.14 for setup.sh).
# 2. Vulkan on the GPU: Mesa's dozen (microsoft-experimental) built from Debian's own mesa source into /opt/mesa-dzn,
#    registered by /etc/vulkan/icd.d/dzn_icd.json (Debian's mesa-vulkan-drivers does not build dozen).
# 3. OpenGL on the GPU: /etc/profile.d/srpss-wsl-gpu.sh exports GALLIUM_DRIVER=d3d12 for login shells where /dev/dxg
#    exists, unless the caller set it.
# Nothing here touches .wslconfig, the default distro or Windows. The user's part (uv, CPython 3.14, .venv-linux) is
# scripts/linux/setup.sh, run as the Debian user from the checkout.
set -euo pipefail

if [[ $(id -u) -ne 0 ]]; then
  echo "[PROVISION] run as root: wsl.exe -d Debian -u root -- bash $0" >&2
  exit 2
fi
HERE="$(cd "$(dirname "$0")" && pwd)"
export DEBIAN_FRONTEND=noninteractive

# setup.sh's package lists are the one owner of what the product needs; read them rather than repeat them.
# shellcheck disable=SC1090
source <(awk '/^APT_(RUNTIME|HEADLESS|BUILD)=\(/{f=1} f{print} f&&/\)$/{f=0}' "$HERE/setup.sh")
PACKAGES="${APT_RUNTIME[*]} ${APT_HEADLESS[*]} ${APT_BUILD[*]}"
# git: the suite reads its checkout (artifact paths, worktree and build tools); a stage is a clone of a bundle.
PACKAGES="$PACKAGES vulkan-tools mesa-utils gnome-keyring dbus-user-session pipx curl ca-certificates git"

SOURCES=/etc/apt/sources.list.d/0000debian.sources
if [[ -f $SOURCES ]] && ! grep -q "deb-src" "$SOURCES"; then
  echo "[PROVISION] enabling deb-src (mesa's source for dozen)"
  sed -i 's/^Types: deb$/Types: deb deb-src/' "$SOURCES"
fi
echo "[PROVISION] apt-get install $PACKAGES"
apt-get update -q
# shellcheck disable=SC2086
apt-get install -y -q $PACKAGES

DZN=/opt/mesa-dzn
ICD=/etc/vulkan/icd.d/dzn_icd.json
MESA_VERSION="$(dpkg-query -W -f='${Version}' libgl1-mesa-dri)"
if [[ -f $DZN/.debian-mesa-version && "$(cat $DZN/.debian-mesa-version)" == "$MESA_VERSION" && -f $ICD ]]; then
  echo "[PROVISION] dozen already built from mesa $MESA_VERSION"
else
  echo "[PROVISION] building dozen from mesa $MESA_VERSION"
  apt-get build-dep -y -q "mesa=$MESA_VERSION"   # the installed version: backports carries a newer mesa source whose build-deps trixie lacks
  apt-get install -y -q meson ninja-build
  WORK="$(mktemp -d /var/tmp/mesa-dzn.XXXXXX)"
  cd "$WORK"
  apt-get source -q "mesa=$MESA_VERSION"
  SRC="$(find "$WORK" -maxdepth 1 -mindepth 1 -type d -name 'mesa-*' | head -1)"
  meson setup "$SRC/build-dzn" "$SRC" --prefix="$DZN" --buildtype=release -Dvulkan-drivers=microsoft-experimental \
    -Dgallium-drivers= -Dplatforms=x11,wayland -Dglx=disabled -Degl=disabled -Dgbm=disabled -Dllvm=disabled \
    -Dvideo-codecs= -Dbuild-tests=false
  ninja -C "$SRC/build-dzn"
  ninja -C "$SRC/build-dzn" install
  BUILT="$(find "$DZN" -name 'dzn_icd*.json' | head -1)"
  LIB="$(find "$DZN" -name 'libvulkan_dzn.so' | head -1)"
  [[ -n $BUILT && -n $LIB ]] || { echo "[PROVISION] dozen built no ICD or library under $DZN" >&2; exit 1; }
  mkdir -p "$(dirname "$ICD")"
  sed "s#\"library_path\": *\"[^\"]*\"#\"library_path\": \"$LIB\"#" "$BUILT" > "$ICD"
  echo "$MESA_VERSION" > "$DZN/.debian-mesa-version"
  cd /
  rm -rf "$WORK"
fi

PROFILE=/etc/profile.d/srpss-wsl-gpu.sh
cat > "$PROFILE" <<'GPU'
# SRPSS WSL2 GPU route (Docs/Guides/Linux_Guide.md section 10): Mesa's d3d12 Gallium driver for OpenGL where WSLg
# exposes the GPU as /dev/dxg (no DRI render node, so Mesa would otherwise fall back to llvmpipe).
if [ -e /dev/dxg ] && [ -z "${GALLIUM_DRIVER-}" ]; then
  export GALLIUM_DRIVER=d3d12
fi
GPU
chmod 0644 "$PROFILE"
echo "[PROVISION] done: packages, dozen ($ICD), $PROFILE"
