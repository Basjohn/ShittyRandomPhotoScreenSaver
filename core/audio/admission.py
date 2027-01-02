"""Whether this process may play the app's own sounds (``app_sounds.py``). ``main.main()`` asks once, behind the return of every
worker. Nobody else does, so a worker, a tool, a test, and a test that calls an entry point, are silent.

Nobody is to hear a run that is not theirs: the sounds are for whoever has started the app and sits in front of it.

- A product has them, unless whoever starts it says ``--app-sounds=off``, as our tools do.
- A run from source has them only if a person has typed ``--app-sounds=on``. No tool, script or test of ours does
  (``tests/test_smp_no_sound_here.py``).
- On one of our own hidden desktops nobody has them. Windows' own, ``Screen-saver`` among them, where the real screensaver
  runs when the password is asked for on return, are not ours.
"""
from __future__ import annotations

from core.build_profile import is_compiled_runtime
from core.diagnostics.experiment_flags import APP_SOUNDS_FLAG, active_experiment_flags
from core.logging.logger import get_logger
from core.windows.desktop_context import is_our_hidden_desktop

logger = get_logger(__name__)

_refusal: str | None = "nobody has admitted this process"


def hushed(*, desktop: str, wish: bool | None) -> str | None:
    """Why nobody is to hear anything of a program of ours, its sounds or its music; None: a listener may. Decided once for a
    process, when it starts. ``wish`` is what ``--app-sounds`` says, if it is there."""
    if wish is False:
        return f"it was started with {APP_SOUNDS_FLAG}=off"
    if is_our_hidden_desktop(desktop):
        return f"it runs on {desktop}, a desktop of our own that nobody sees"
    return None


def refusal(*, compiled: bool, desktop: str, wish: bool | None) -> str | None:
    """Why such a process has no sounds of its own; None: it has them."""
    if why := hushed(desktop=desktop, wish=wish):
        return why
    if not compiled and not wish:
        return f"from source they need {APP_SOUNDS_FLAG}=on when the app is started"
    return None


def admit(desktop: str) -> None:
    """Decide it for this process, whose desktop has this name, for good."""
    global _refusal
    _refusal = refusal(compiled=is_compiled_runtime(), desktop=desktop, wish=active_experiment_flags().app_sounds)
    logger.info("[APP_SOUNDS] %s", "on" if _refusal is None else f"off: {_refusal}")


def refused() -> str | None:
    """Why this process has no sounds of its own; None: it has them."""
    return _refusal
