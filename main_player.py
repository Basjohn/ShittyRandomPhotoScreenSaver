"""The entry point of the music player in development (ShittyMusicPlayer, SMP): ``python main_player.py --smp``.

It opens the player's own settings (``core.product.PLAYER``) and makes the application kernel
(``Docs/Architecture/Application_Kernel.md``), never the screensaver engine. There is no window yet, so it ends again at
once instead of staying behind unseen; the window comes with step 9 of the plan
(``Docs/Future_Work/ShittyMusicPlayer/Hosts.md``, 8.1), and with it what ``main.py`` sets up for drawing.

``main`` is never imported here: its module level loads the engine. And nothing of ours is imported before the gate
(``core/smp.py``) has answered: a closed gate reads and writes no file, and a worker process, which runs this module
before its own work, loads nothing for it.

With ``--music`` as well it is the music's process (``smp/host``), which an app of ours starts and nobody else
(``core/music_link``). That is answered before anything of Qt, the settings or the kernel is loaded.
"""
from __future__ import annotations

import sys


def main() -> int:
    from core.smp import SMP_FLAG, is_smp_enabled

    if not is_smp_enabled():
        print(f"The player is in development: it starts from source with {SMP_FLAG} only.", file=sys.stderr)
        return 2
    from core.music_link.words import START_FLAG

    if START_FLAG in sys.argv:                  # the process that holds the music: no window, no settings, no kernel
        from smp.host.process import run

        return run(sys.argv)
    from core.native_threads import configure_native_thread_pools

    configure_native_thread_pools()             # before anything imports numpy
    _start_logging()
    from core.logging.logger import flush_and_close_logging, get_logger
    from core.network.bounded_dns import close_network_admission

    code = 1
    try:
        _run()
        code = 0
    except Exception:
        get_logger(__name__).exception("[LIFECYCLE] The player could not start")
    finally:
        close_network_admission()
        if not _settings_are_saved():
            code = 1
        flush_and_close_logging()
    return code


def _settings_are_saved() -> bool:
    """Close the settings' writer. False, with an error in the log: what was changed last is not on the disk."""
    from core.logging.logger import get_logger
    from core.settings.persistence import flush_and_close_settings_persistence, terminal_settings_durability_state

    metrics = flush_and_close_settings_persistence(timeout=5.0)
    if terminal_settings_durability_state(metrics) != "failed":
        return True
    get_logger(__name__).error("[SETTINGS_PERSIST] The player's settings could not be saved: %r", metrics)
    return False


def _start_logging() -> None:
    """In a folder of its own, so that the player and a Screensaver or Dashboard run from source at the same time write
    no file together and ``--fresh`` of one never takes the other's logs."""
    from core.diagnostics.experiment_flags import parse_experiment_flags
    from core.logging.logger import get_log_dir, resolve_logging_bootstrap_profile, set_forced_log_dir, setup_logging

    set_forced_log_dir(parse_experiment_flags(sys.argv).log_dir or get_log_dir() / "player")
    asked = resolve_logging_bootstrap_profile(sys.argv[1:])
    setup_logging(debug=asked.debug, verbose=asked.verbose, settings_trace=asked.settings_trace, lifecycle=asked.lifecycle)


def _run() -> None:
    from PySide6.QtWidgets import QApplication

    from core.logging.logger import get_logger
    from core.settings.settings_manager import SettingsManager
    from engine.application_kernel import ApplicationKernel

    app = QApplication(sys.argv[:1])
    kernel = ApplicationKernel(SettingsManager())
    try:
        kernel.start()
        get_logger(__name__).info("[LIFECYCLE] The player runs as %s and has no window yet: it ends again",
                                  kernel.settings_manager.get_application_name())
    finally:
        kernel.end(reason="nothing_to_show_yet")
        del app


if __name__ == "__main__":
    sys.exit(main())
