"""Alternate entry point for SRPSS Dashboard build.

This launcher forces RUN (/s) mode by default when no explicit
screensaver argument is provided, while still delegating all real
initialisation and mode handling to ``main.main``.

Usage:
- ``SRPSS_Dashboard.exe``            -> runs the screensaver (RUN mode)
- ``SRPSS_Dashboard.exe /c``         -> opens settings (CONFIG mode)
- ``SRPSS_Dashboard.exe --debug /s`` -> runs screensaver with debug logging
"""

from __future__ import annotations

import sys
from main import APP_SOUND_PROBE_FLAG, PREPARE_SHADERS_FLAG, main as core_main, parse_screensaver_args


def _inject_run_mode_arg() -> None:
    """Ensure a screensaver mode argument is present, defaulting to /s.

    If the user has not supplied any of the standard screensaver
    arguments (/s, /c, /p, -c, -p, -s, --s), we append ``/s`` so that
    ``parse_screensaver_args`` inside ``main`` will treat this launch as
    RUN mode.
    """

    lower_args = [str(a).lower() for a in sys.argv[1:]]
    has_ss_arg = any(a in ("/s", "/c", "/p", "-c", "-p", "-s", "--s") for a in lower_args)
    if not has_ss_arg:
        sys.argv.append("/s")


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] in ("--native-core-probe", APP_SOUND_PROBE_FLAG, PREPARE_SHADERS_FLAG):
        return core_main(entrypoint="main_dashboard")
    _inject_run_mode_arg()
    parse_screensaver_args()
    # Interaction Mode needs nothing stored here: ``core.product.effective_interaction_mode`` keeps it on in this
    # build whatever Settings holds.
    return core_main(entrypoint="main_dashboard")


if __name__ == "__main__":  # pragma: no cover - thin wrapper
    sys.exit(main())
