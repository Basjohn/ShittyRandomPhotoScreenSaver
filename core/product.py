"""Our products, each described once: the Screensaver, the Dashboard, and the music player in development.

A product is a program of ours with settings of its own. Nobody asks for its name to decide something: who needs to know
what it does asks for that (``current_product().stays_after_link``), and a new product answers every question in its one
entry here. ``tests/test_product.py`` refuses a comparison with a product's name anywhere else.

Not products: the diagnostic build is a flavour of the Screensaver (``core.build_profile``), and a settings profile whose
name is no product's is a profile of its own (a test's, a tool's, the theme preview's): its own folder under
``SRPSS_profiles``, its own data root, the Screensaver's defaults.

Imports nothing of ours: the link helper is frozen into a program of its own, and this goes with it.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import re
import sys


@dataclass(frozen=True, kw_only=True)
class Product:
    """What there is to know about one product. No answer has a default: a new product gives every one of them."""

    #: Its settings profile's name, its entry in ``default_profile_overrides``, and what it calls itself to our other
    #: apps (``core.running_apps``).
    name: str
    #: The profile's folder. Everything that is no setting lies in one folder for all products (``storage_paths``).
    settings_folder: str
    #: What the profile and its folder were called before: read, and moved once, never written.
    earlier_names: tuple[str, ...]
    earlier_settings_folders: tuple[str, ...]

    #: How it is started, in small letters: its main files without ``.py``, what stands somewhere in its program's path,
    #: and whole names of its program (on Linux a folder may be called the same).
    main_files: tuple[str, ...]
    program_marks: tuple[str, ...]
    program_names: tuple[str, ...]

    #: Interaction Mode is on whatever is stored, and its switches are locked.
    interaction_mode_forced: bool
    #: It keeps running when a card's link opens; the others leave, so that the browser can be seen.
    stays_after_link: bool
    #: It has to leave the link to the helper on the user's desktop, so the helper is started with it.
    needs_link_helper: bool
    #: Its displays are tool windows, on top by the user's choice; otherwise they cover the screen as a saver does.
    has_tool_windows: bool
    #: It pauses while the Screensaver runs: one Visualizer and one listener at a time.
    pauses_for_the_screensaver: bool
    #: It may start the music's process and keeps it while one of its windows is there. The others only steer what plays
    #: (``core.music_link``).
    starts_the_music: bool


SCREENSAVER = Product(
    name="Screensaver", settings_folder="SRPSS", earlier_names=(), earlier_settings_folders=(),
    main_files=("main", "main_diagnostic"), program_marks=(), program_names=(),
    interaction_mode_forced=False, stays_after_link=False, needs_link_helper=True, has_tool_windows=False,
    pauses_for_the_screensaver=False, starts_the_music=False,
)
DASHBOARD = Product(
    name="Dashboard", settings_folder="SRPSS_Dashboard",
    earlier_names=("Screensaver_MC",), earlier_settings_folders=("SRPSS_MC",),
    main_files=("main_dashboard",), program_marks=("srpss_dashboard",),
    program_names=("srpss-dashboard", "srpss-dashboard.exe"),
    interaction_mode_forced=True, stays_after_link=True, needs_link_helper=False, has_tool_windows=True,
    pauses_for_the_screensaver=True, starts_the_music=True,
)
#: In development: ``main_player.py`` starts from source with ``--smp`` only (``core/smp.py``), and no build of the other
#: two contains it. No mark and no program name until the player has a build of its own: they are looked for in the whole
#: path, and a Screensaver somebody renamed would pass for the player.
PLAYER = Product(
    name="SMP", settings_folder="SRPSS_SMP", earlier_names=(), earlier_settings_folders=(),
    main_files=("main_player",), program_marks=(), program_names=(),
    interaction_mode_forced=True, stays_after_link=True, needs_link_helper=False, has_tool_windows=False,
    pauses_for_the_screensaver=True, starts_the_music=True,
)
PRODUCTS = (SCREENSAVER, DASHBOARD, PLAYER)

_BY_NAME = {product.name: product for product in PRODUCTS}


class UnknownProduct(RuntimeError):
    """An entry point of ours that no product lists."""


def product_named(name: str | None) -> Product | None:
    """The product whose settings profile is called ``name``. None: a profile of its own, no product's."""
    return _BY_NAME.get(name)


def current_product() -> Product:
    """The product this process is: its program's name and its main file say so. Opens nothing, builds nothing."""
    program = (getattr(sys, "argv", None) or [""])[0]
    main_file = getattr(sys.modules.get("__main__"), "__file__", None)
    return _started_by(str(program or "").lower(), str(main_file or "").lower())


def running_profile(name: str) -> str:
    """The settings profile this process opens when ``name`` is asked for: the Screensaver's name, which a settings manager
    has by default, means the running product's; any other name means itself."""
    return current_product().name if name == SCREENSAVER.name else name


def effective_interaction_mode(stored: object) -> bool:
    """Interaction Mode as it runs: on where the product keeps it on, otherwise the stored choice."""
    return current_product().interaction_mode_forced or bool(stored)


@lru_cache(maxsize=64)
def _started_by(program: str, main_file: str) -> Product:
    """What names no product is the Screensaver: Windows starts a saver by its short name (``SRPSS_~1.SCR``), anyone may
    rename one, and a test or a tool is none. But a main file made like ours (``main_kiosk.py``) is a product somebody
    forgot to describe, and that is refused rather than run on the Screensaver's settings."""
    for product in PRODUCTS:
        if product is not SCREENSAVER and _names(product, program, main_file):
            return product
    for path in (program, main_file):
        name, _, suffix = Path(path).name.rpartition(".")
        if suffix == "py" and name.startswith("main_") and name not in SCREENSAVER.main_files:
            raise UnknownProduct(f"{name}.py starts no product that core/product.py describes")
    return SCREENSAVER


def _names(product: Product, program: str, main_file: str) -> bool:
    """A program counts as a main file only while it is one: anyone may call a built Screensaver ``main_player.scr``."""
    main_files = (main_file, program) if program.endswith(".py") else (main_file,)
    return (Path(program).name in product.program_names
            or any(mark in program or mark in main_file for mark in product.program_marks)
            or any(_stem(path) in product.main_files for path in main_files))


def _stem(path: str) -> str:
    """The file's own name without its suffix, on either system: a folder on the way to it says nothing."""
    return re.split(r"[\\/]", path)[-1].partition(".")[0]


__all__ = ["DASHBOARD", "PLAYER", "PRODUCTS", "Product", "SCREENSAVER", "UnknownProduct", "current_product",
           "effective_interaction_mode", "product_named", "running_profile"]
