"""The entry point of the music player in development (ShittyMusicPlayer, SMP): ``python main_player.py --smp``.

It opens the player's own settings (``core.product.PLAYER``) and makes the application kernel
(``Docs/Architecture/Application_Kernel.md``), never the screensaver engine. There is no window yet, so it ends again at
once instead of staying behind unseen; the window is the next piece of the plan
(``Docs/Future_Work/ShittyMusicPlayer/Hosts.md``, 8.1). What it needs for drawing stands already: start and end are the
ones of the Screensaver and the Dashboard (``engine/app_start.py``).

``main`` is never imported here: its module level loads the engine. And nothing of ours is imported before the gate
(``core/smp.py``) has answered: a closed gate reads and writes no file, and a worker process, which runs this module
before its own work, loads nothing for it.

With ``--music`` as well it is the music's process (``smp/host``), which an app of ours starts and nobody else
(``core/music_link``). That is answered before anything of Qt, the settings or the kernel is loaded.
"""
from __future__ import annotations

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from engine.app_start import AppStart


def main() -> int:
    from core.smp import SMP_FLAG, is_smp_enabled

    if not is_smp_enabled():
        print(f"The player is in development: it starts from source with {SMP_FLAG} only.", file=sys.stderr)
        return 2
    from core.music_link.words import START_FLAG

    if START_FLAG in sys.argv:                  # the process that holds the music: no window, no settings, no kernel
        from smp.host.process import run

        return run(sys.argv)
    from engine.app_start import AppStart, before_qt

    before_qt()
    # Logs in a folder of its own, so that the player and a Screensaver or Dashboard run from source at the same time
    # write no file together and ``--fresh`` of one never takes the other's logs.
    start = AppStart(sys.argv, name="ShittyMusicPlayer", log_folder="player")
    from core.logging.logger import get_logger

    code = 1
    try:
        _run(start)
        code = 0
    except Exception:
        get_logger(__name__).exception("[LIFECYCLE] The player could not start")
    finally:
        code = start.end(code, unsaved_code=1)              # whoever started it learns from the code what is not saved
    return code


def _run(start: AppStart) -> None:
    start.announce("main_player", "run")
    start.make_application()
    start.smooth_timer()
    from core.logging.logger import get_logger
    from core.settings.settings_manager import SettingsManager
    from engine.application_kernel import ApplicationKernel

    # ``start_app_backend`` belongs here, before the first window and never without one (rendering/quick/bootstrap.py).
    kernel = ApplicationKernel(SettingsManager())
    try:
        kernel.start()
        get_logger(__name__).info("[LIFECYCLE] The player runs as %s and has no window yet: it ends again",
                                  kernel.settings_manager.get_application_name())
    finally:
        kernel.end(reason="nothing_to_show_yet")


if __name__ == "__main__":
    sys.exit(main())
