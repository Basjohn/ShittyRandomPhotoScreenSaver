# Third-Party Notices

Every frozen SRPSS product carries a plain `third_party_notices/` folder: the licences and notices of the
third-party software that build contains. It is files only. No installer page, prompt or UI shows it, and nothing
in it touches user settings, presets or images.

## Where it lands

| Product | Folder |
| --- | --- |
| Windows Dashboard | `{app}\third_party_notices\` (part of the onedir payload the installer copies) |
| Windows Screensaver | `{app}\third_party_notices\` (the SCR itself goes to System32; the installer has its own `[Files]` line) |
| Linux tarball, DEB, AppImage | `payload/third_party_notices/` inside each, e.g. `/usr/lib/srpss-dashboard/payload/third_party_notices/` for the DEB |
| DEB only | `/usr/share/doc/<package>/copyright`: SRPSS's MIT licence and a pointer to the folder above |

## What writes it

`tools/third_party_notices.py` runs inside each build, after the payload checks and before publishing:

- Windows Dashboard: `scripts/venv/build_nuitka_dashboard_onedir.ps1`, into the onedir folder;
- Windows Screensaver: `scripts/venv/build_nuitka.ps1`, into the package folder beside the SCR;
- Linux: `tools/linux_build.py` (`write_product_notices`), into the payload before `assert_payload_contract`.

It reads the build's own Nuitka compilation report (`--report`, which every Nuitka build writes) and traces each
shipped module, extension, DLL/shared object and data file to its owner:

- under `site-packages`: the installed distribution whose RECORD lists the file (its `.dist-info` licence files, or
  the licence files beside a shipped file when the wheel has none in `.dist-info`, or its licence metadata);
- under the interpreter's prefix: Python (its `LICENSE.txt` is always included, as are Nuitka's licence, runtime
  library exception and notice, plus Nuitka's inline zstd licence for onefile builds);
- under the repository: SRPSS itself (`SRPSS/LICENSE.txt`). The module that plays the app's own sounds
  (`_srpss_app_sound`) has seven libraries compiled in, which no file of the product tells of: FLAC, libogg, libvorbis,
  Opus, WavPack, minimp3 and libxaac's tables. Each gets its folder, by the table they are built from
  (`native/audio/libraries.json`), with the licence that the build placed beside the module;
- on Linux, any other absolute file: the Debian/Ubuntu package `dpkg-query -S` names, with its
  `/usr/share/doc/<package>/copyright`. The Linux build also adds the bzip2 runtime's copyright.

Qt for Python's wheels name `LicenseRef-Qt-Commercial.txt` as their only licence file; that placeholder is skipped.
Each Qt wheel folder gets `NOTICE-SRPSS.txt` instead: used under LGPL-3.0, with the shared texts and Qt's
licences-used page and source pointers.
The LGPL-2.1, LGPL-3.0 and GPL-3.0 texts are vendored in `resources/licenses/` and copied into `licenses/`.

## What it refuses

The build fails, naming the cause, when the notices cannot describe it honestly:

- the report was written by another Python than the one generating the notices;
- a shipped file has no owner (on Windows: outside every distribution, Python and the repository);
- an owner's installed version differs from the version the report names;
- an owner declares no licence at all;
- a library of FFmpeg is shipped: nothing of the app needs one since its sounds have a module of their own;
- that module's table names a library the notices do not know, or a licence of its seven is missing;
- a vendored licence text or SRPSS's `LICENSE` is missing, or the folder already exists.

`assert_notices` then refuses a product folder that ships FFmpeg, or Qt or the sounds' module without their notices.

## Keeping it true

- The LGPL libraries stay separate shared libraries (never static, never patched), so a user can replace them.
- SRPSS's full source and build scripts are public, which lets anyone rebuild against modified LGPL libraries; the
  README says so.
- Tests: `tests/test_third_party_notices.py` (owners, refusals, no FFmpeg, the build and installer wiring, no
  `LicenseFile` wizard page), plus the Linux stage and build-order tests.

## Proof so far

- Locally against the 8 Dec Dashboard and Screensaver reports: 31 owners plus FFmpeg 9.0.2 (LGPL 2.1+), 475 KB.
- Linux: Build Runner run 48204590916 (a72944bd5). The tarball and DEB each carry 125 entries: Python 3.14.10,
  Nuitka, the shipped wheels (PySide6_Essentials, PySide6_Addons and shiboken6 only), FFmpeg 9.0.2 with its Linux
  configure line, and six Ubuntu packages through `dpkg` (libbz2-1.0, libffi8, liblzma5, libssl3, libuuid1,
  libzstd1). The DEB's copyright names the payload folder; the AppImage is assembled from the same stage, which
  requires the folder.
- Windows installers: checked at the next build worth making (the [frozen release
  gate](../Tasks/Watchlist.md#frozen-release-gate-operator-scheduled)), not a build of its own.
- Not covered: the Reddit helper (PyInstaller, installed to `{commonappdata}\SRPSS\helper`) writes no Nuitka report,
  so it ships Python, requests, urllib3, certifi (MPL-2.0), idna and charset-normalizer without notices
  ([Hygiene](../Tasks/Hygiene.md), Item 6).
