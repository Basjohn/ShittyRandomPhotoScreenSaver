# R-277 | Debian 13 refused the native core through two load checks

**Status:** fixed 7 Dec 2026 (`2f3caddaa`, `09dcd5512`). Owners: `rendering/native/elf_check.py` (`parse_elf`, the GNU
version-definition walk) and `rendering/native/linux_runtime.py` (`mapped_libraries`). Regression bars:
`tests/test_native_core_elf_check.py` (a shared definition chain parses once; a shared chain of another length and every
other overlap still refuse) and `tests/test_linux_native_dependency_origins.py` (an executable anonymous memory file is
judged by its mapped bytes; an ELF header or unreadable bytes still refuse).

## Symptom

On Debian 13 (WSL2, Mesa 25 llvmpipe) the native render core never loaded: the Linux test lane ran every display window
without its core, so every native-hosted test failed or was refused, and a Linux build on that distribution would have
had no core either. Nothing pointed at the distribution; the checks refused quietly as a malformed or untrusted mapping.

## Cause

Two separate load checks were stricter than the files they judge.

- The ELF check refused any reuse of a GNU version-definition auxiliary chain as an overlap. Debian 13's Mesa
  `libgallium` points its base definition and its version node at one name record, which the linker allows. Every
  process that mapped that Mesa refused the core.
- The mapped-library check treated every executable mapping without a readable file as a refusal. Qt's QML JIT maps
  executable code from an anonymous memory file (`/memfd:JITCode:QtQml (deleted)`), so the core was refused whenever
  QML had run before it loaded.

## Fix

A shared definition chain is read once, by its start and length; a shared chain of another length and any other reuse
or overlap still refuse, so the walk stays bounded by the file. An executable anonymous memory file is judged by its
mapped bytes like unavailable data: an ELF header or unreadable bytes still refuse, and other executable mappings stay
strict.

## Lesson

A load-time safety check must be tested against the distributions it ships to, not only against the files it was
written for. Each refusal should log which rule refused which mapping, so a distribution-specific refusal is visible
instead of looking like a missing core.
