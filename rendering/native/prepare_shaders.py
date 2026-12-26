"""The preparer's process (``--prepare-shaders``): the core, a device and the lists; it compiles what is on them, one after
the other below normal priority, before anyone waits for it (``core/shader_preparation/preparer.py``).

    SRPSS_Dashboard.exe --prepare-shaders [--program NAME] [--order JSON]
    python -m rendering.native.prepare_shaders ...

No window, no Qt Quick, no settings, no sound, no log file of a start. It ends when the lists are done, when it is told to
(``ending``), with its parent, or killed. Each line it prints is the progress as JSON.

A driver keeps what it compiled by the file name of the program, so ``--program`` says whom it is for, and under another
name of its own it prepares nothing. Exit codes: 0 done or told to end; 2 it may not or cannot.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import logging
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="--prepare-shaders", description=__doc__)
    parser.add_argument("--program", default="", help="the file name of the program it prepares for")
    parser.add_argument("--order", default="{}", help="what goes first (core.shader_preparation.order.Order), as JSON")
    options = parser.parse_args(argv)
    from core.process.worker_lifetime import die_with_parent

    die_with_parent()                                  # Linux; on Windows the parent holds it (WorkerTree)
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(levelname)s %(name)s: %(message)s")
    log = logging.getLogger(__name__)
    from core.shader_preparation.program import program_name

    program = program_name()
    if options.program and options.program.lower() != program.lower():
        log.error("[SHADERS] What %s compiles is of no use to %s: nothing is prepared", program, options.program)
        return 2
    _below_normal()
    from PySide6.QtGui import QGuiApplication

    from versioning import APP_EXE_NAME

    app = QGuiApplication([sys.argv[0]])               # a device needs it (Linux: the display's connection)
    app.setApplicationName(APP_EXE_NAME)               # the two name the folder of the core's cache files, as in the app
    app.setOrganizationName("ShittyRandomPhotoScreenSaver")
    from core.shader_preparation.order import Order
    from rendering.quick.bootstrap import load_native_core

    try:
        core = load_native_core()
        made = core.vulkan_instance()
        if not made.get("ok"):
            raise RuntimeError(made.get("error") or "no Vulkan instance")
        try:
            return prepare(core, Order.from_text(options.order), log)
        finally:
            core.destroy_vulkan_instance()
    except Exception as error:
        log.error("[SHADERS] Nothing is prepared: %s", error)
        return 2


def prepare(core: Any, order: Any, log: logging.Logger) -> int:
    from core import process_end
    from core.shader_preparation import ending, lists
    from core.shader_preparation.preparer import Preparation
    from core.shader_preparation.shader_index import ShaderIndex
    from rendering.quick.shader_notes import store_of

    store = store_of(core)
    index = ShaderIndex.shipped(core.pipelines.core_shader_names().values())
    with core.pipelines.preparer() as compiler:
        elsewhere = store.draws_elsewhere(compiler.head)
        if elsewhere:
            log.error("[SHADERS] %s draws on %s, not on %s: nothing is prepared", store.program, elsewhere,
                      compiler.head.get("device_name"))
            return 2
        preparation = Preparation(compiler, store, index, say=_say)

        def told() -> None:
            preparation.told_to_end()
            process_end.end_now(0)                     # in the middle of a compile, which nobody waits for

        if not ending.listen(store.folder, told):
            log.info("[SHADERS] Another preparer is at these lists")
            return 0
        entries = lists.drawable(lists.join(lists.shipped(), store.noted()), index)
        counts = preparation.run(order.arrange(entries))
    log.info("[SHADERS] Prepared for %s on %s: %s", store.program, compiler.head.get("device_name"), counts)
    return 0


def _say(progress: Any) -> None:
    if sys.stdout is None:                             # a windowed build nobody reads
        return
    try:
        print(json.dumps(dataclasses.asdict(progress)), flush=True)
    except OSError:                                    # its reader is gone; the work is still wanted
        sys.stdout = None


def _below_normal() -> None:
    import psutil

    process = psutil.Process()
    if sys.platform == "win32":
        process.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    else:
        process.nice(max(10, process.nice()))


if __name__ == "__main__":
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    raise SystemExit(main(sys.argv[1:]))
