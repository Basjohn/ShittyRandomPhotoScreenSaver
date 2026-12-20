#!/bin/bash
# Build libamd_fidelityfx_loader_vk.so without CMake (the Debian WSL2 lane has none) from the same source list
# native/core/ffx_loader/CMakeLists.txt compiles, then run its smoke on this machine's Vulkan device: dlopen as the core
# does, ffxQuery GET_VERSIONS, an FSR upscale context made and destroyed (Upscalers_DLSS_FSR.md, "Linux: FSR built from AMD's source").
#   scripts/linux/ffx_loader_smoke.sh --prefix <SDK prefix> --out <build folder> [--jobs N]
# The prefix holds upscalers/fsr (tools/native_sdk_fetch.py's Linux FSR pins) and upscalers/fsr/permutations
# (tools/ffx_shader_permutations.py). Vulkan headers and loader: the system's (libvulkan-dev).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
PREFIX="" OUT="" JOBS="$(nproc)"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --prefix) PREFIX="$2"; shift 2 ;;
    --out) OUT="$2"; shift 2 ;;
    --jobs) JOBS="$2"; shift 2 ;;
    *) echo "[FFX-SMOKE] unknown argument $1" >&2; exit 2 ;;
  esac
done
[[ -n $PREFIX && -n $OUT ]] || { echo "[FFX-SMOKE] --prefix and --out are required" >&2; exit 2; }
LOADER="$REPO/native/core/ffx_loader"
FFX="$PREFIX/upscalers/fsr/Kits/FidelityFX"
PERMUTATIONS="$PREFIX/upscalers/fsr/permutations"
[[ -f $FFX/backend/vk/ffx_vk.cpp ]] || { echo "[FFX-SMOKE] no FSR source under $FFX" >&2; exit 1; }
[[ -f $PERMUTATIONS/ffx_fsr3upscaler_accumulate_pass_permutations.h ]] || { echo "[FFX-SMOKE] no permutations in $PERMUTATIONS" >&2; exit 1; }
mkdir -p "$OUT/obj"
# The one source list: CMakeLists.txt's set(_ffx_sources ...).
mapfile -t SOURCES < <(awk '/^set\(_ffx_sources/{f=1; next} f&&/^\)/{f=0} f{gsub(/^[ \t]+|[ \t]+$/, ""); print}' "$LOADER/CMakeLists.txt")
[[ ${#SOURCES[@]} -gt 0 ]] || { echo "[FFX-SMOKE] read no sources from $LOADER/CMakeLists.txt" >&2; exit 1; }
FLAGS=(-std=c++20 -O2 -fPIC -fvisibility=hidden -fvisibility-inlines-hidden -DFFX_UPSCALER=1
       -include "$LOADER/srpss_ffx_compat.h" -I"$LOADER" -I"$FFX" -I"$FFX/api/include" -I"$FFX/upscalers/include"
       -I"$PERMUTATIONS")
echo "[FFX-SMOKE] g++ $(g++ -dumpfullversion), ${#SOURCES[@]} AMD sources + srpss_ffx_providers.cpp, $JOBS jobs"
start=$(date +%s)
objects=() running=0 failed=0
compile() {  # source, object, extra flags...
  local source="$1" object="$2"; shift 2
  g++ "${FLAGS[@]}" "$@" -c "$source" -o "$object" || { echo "[FFX-SMOKE] compile failed: $source" >&2; return 1; }
}
reap() {     # one finished compile, its status kept
  local status=0
  wait -n || status=$?
  running=$((running - 1))
  [[ $status -eq 0 ]] || failed=1
}
for source in "${SOURCES[@]}"; do
  object="$OUT/obj/$(echo "$source" | tr '/' '_').o"
  objects+=("$object")
  compile "$FFX/$source" "$object" -w &   # AMD's code, compiled as published (as CMake's COMPILE_OPTIONS -w)
  running=$((running + 1))
  if [[ $running -ge $JOBS ]]; then reap; fi
done
objects+=("$OUT/obj/srpss_ffx_providers.o")
compile "$LOADER/srpss_ffx_providers.cpp" "$OUT/obj/srpss_ffx_providers.o" &
running=$((running + 1))
while [[ $running -gt 0 ]]; do reap; done
[[ $failed -eq 0 ]] || exit 1
g++ -shared -o "$OUT/libamd_fidelityfx_loader_vk.so" "${objects[@]}" -static-libstdc++ -static-libgcc \
  -Wl,--exclude-libs,ALL -Wl,--no-undefined -lvulkan
echo "[FFX-SMOKE] built $OUT/libamd_fidelityfx_loader_vk.so ($(stat -c %s "$OUT/libamd_fidelityfx_loader_vk.so") bytes) in $(( $(date +%s) - start )) s"
echo "[FFX-SMOKE] exports: $(nm -D --defined-only "$OUT/libamd_fidelityfx_loader_vk.so" | awk '$2 ~ /[TW]/ {print $3}' | tr '\n' ' ')"
echo "[FFX-SMOKE] needed: $(readelf -d "$OUT/libamd_fidelityfx_loader_vk.so" | awk '/NEEDED/ {print $5}' | tr '\n' ' ')"
g++ -std=c++17 -O1 -I"$FFX/api/include" -I"$FFX/upscalers/include" "$LOADER/smoke/ffx_loader_smoke.cpp" \
  -o "$OUT/ffx_loader_smoke" -lvulkan -ldl
exec "$OUT/ffx_loader_smoke" "$OUT/libamd_fidelityfx_loader_vk.so"
