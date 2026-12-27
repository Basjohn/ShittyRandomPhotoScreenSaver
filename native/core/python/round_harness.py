"""What a small GPU harness of named rounds shares: one still program on a hidden host and what it left in its targets
(``Run``), and the run itself (one child process an API, side by side, Vulkan under the validation layer, a summary and a
verdict line). ``spared_work_check`` and ``shadow_map_check`` are their rounds and shaders alone.
"""
from __future__ import annotations

import argparse
import copy
import json
import subprocess
import sys
import tempfile
import time
import traceback
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for _path in (str(HERE), str(ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import vk_validation  # noqa: E402
import host_check  # noqa: E402
import post_stage_check as psc  # noqa: E402
import scene_target_check as stc  # noqa: E402

APIS = ("vulkan", "opengl")
CHILD_TIMEOUT_S = 600
CARD = (640, 384)
_ALLOWED_ENV: set[str] = set()


def equal(a, b) -> bool:
    import numpy as np

    return a.shape == b.shape and a.dtype == b.dtype and np.array_equal(a.view(np.uint8), b.view(np.uint8))


def same(first: dict, second: dict, *, only=None) -> dict:
    """Every texture both readbacks hold (and the frame), byte for byte; the names that differ."""
    names = [n for n in first if n in second and (only is None or n in only)]
    return {"compared": len(names), "differ": [n for n in names if not equal(first[n]["array"], second[n]["array"])]}


class Bench:
    """What every round is given: the core, its engine and app, the baked packs, the API and a folder for pictures."""

    def __init__(self, core, engine, app, packs, vulkan: bool, out: Path) -> None:
        self.core, self.engine, self.app, self.packs, self.vulkan, self.out = core, engine, app, packs, vulkan, out

    def live(self, key: str) -> float:
        return self.core.composite_live()[key]


class Run:
    """One still program on a host: its targets, its frame, its counts."""

    def __init__(self, bench: Bench, passes, targets, settings, *, card=CARD, meshes=(), buffers=(),
                 images=()) -> None:
        self.bench, self.card = bench, card
        self.host = psc._host(bench.core, card)
        try:
            self.scene = stc.Scene(bench.core, bench.engine, self.host, card, 1.0, bench.packs, passes=passes,
                                   targets=targets, settings=settings, buffers=buffers, images=images)
        except Exception:                     # a program refused: a host left open kept the child from ever ending
            self.host.close()
            raise
        for name, vertices, layout, options in meshes:
            self.scene.mode.mesh(name, vertices, layout, **options)

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.scene.close(self.bench.app)
        self.host.frames(2)
        self.host.close()
        host_check._flush_deletes(self.bench.app)

    def read(self, settings=None) -> dict:
        if settings is not None:
            self.scene.mode.settings(settings)
        got = self.scene.targets(self.bench.app)
        got["frame"] = {"array": psc._frame(self.host, self.card)}
        return got

    @property
    def state(self) -> dict:
        return self.scene.mode.state()


def forced(declared, **fields):
    """A declaration the Python side would not make, for the core's own answer."""
    made = copy.copy(declared)
    for name, value in fields.items():
        object.__setattr__(made, name, value)
    return made


def drawn_reason(bench: Bench, passes, targets, settings) -> str:
    """Why a program that parses is not drawn ("" when it is)."""
    with Run(bench, passes, targets, settings) as run:
        try:
            run.read()
        except RuntimeError:
            run.host.frames(3)
        state = run.state
    return "" if not state.get("content_failing") else str(state.get("content_failure") or "failing")


def verdict(checks: dict, facts: dict) -> dict:
    return {"pass": bool(checks) and all(checks.values()), "checks": checks, "facts": facts}


@dataclass(frozen=True)
class Harness:
    """``rounds``: name -> (what runs it with the bench, the APIs it runs on). ``bake``: (folder, the rounds asked for) ->
    the packs by name. ``evidence``: the folder under ``.artifacts/evidence/native_core``. ``title``: the verdict's.
    ``reported``: round -> the fault it makes on purpose (``vk_validation.HARNESS_ARTEFACTS``); under the layer it passes
    only if the layer says so."""

    script: Path
    doc: str
    title: str
    evidence: str
    rounds: Mapping[str, tuple[Callable, tuple[str, ...]]]
    bake: Callable[[Path, tuple[str, ...]], dict]
    reported: Mapping[str, str] = field(default_factory=dict)


def _child(harness: Harness, args) -> dict:
    # In the harness's own order, whatever order they were asked for in: a round may need a process that is still new.
    names = [name for name, (_runs, apis) in harness.rounds.items() if name in args.rounds and args.api in apis]
    record: dict = {"api": args.api, "rounds": names, "module_loaded": False, "instance_created": False}
    vulkan = args.api == "vulkan"
    if vulkan:
        from PySide6.QtQuick import QQuickWindow, QSGRendererInterface

        QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.Vulkan)
        from PySide6.QtGui import QGuiApplication

        app = QGuiApplication([sys.argv[0]])
    else:
        from rendering.quick.bootstrap import configure_quick_graphics

        configure_quick_graphics(backend="opengl", reason=harness.evidence)
        from PySide6.QtWidgets import QApplication

        app = QApplication([sys.argv[0]])
    from PySide6.QtQml import QQmlEngine
    from rendering.native import NativeCoreUnavailable, load

    try:
        core = load((ROOT / args.module_dir) if not Path(args.module_dir).is_absolute() else Path(args.module_dir))
    except NativeCoreUnavailable as exc:
        return {**record, "error": f"the module did not load: {exc.reason}"}
    record["module_loaded"] = True
    from tools.tool_backend import keep_pipelines_in_scratch

    keep_pipelines_in_scratch(core)
    if vulkan:
        # The layer looks for a barrier missing before a shader's read only when asked; a clean run without that proves
        # nothing of the barriers, so under the layer it is needed.
        record["instance"] = core.vulkan_instance(validation=True, shader_accesses=True)
        if not record["instance"].get("ok"):
            return {**record, "error": "the Vulkan instance failed"}
        told = record["instance"].get("instance") or {}
        if told.get("validation_layer_loaded") and not told.get("synchronisation_shader_accesses"):
            return {**record, "error": "the layer's shader-access checks are off: "
                                       f"{told.get('synchronisation_shader_accesses_note')}"}
        record["instance_created"] = True
    engine = QQmlEngine()
    with tempfile.TemporaryDirectory(prefix=f"srpss_{harness.evidence}_") as scratch:
        bench = Bench(core, engine, app, harness.bake(Path(scratch), tuple(names)), vulkan, args.child_json.parent)
        try:
            for name in names:
                if vulkan:
                    core.set_vulkan_phase(f"{harness.evidence} {name}")
                started = time.monotonic()
                try:
                    record[name] = harness.rounds[name][0](bench)
                except Exception:
                    record[name] = {"pass": False, "error": traceback.format_exc()}
                record[name]["seconds"] = round(time.monotonic() - started, 1)
        finally:
            host_check._flush_deletes(app)
            record["live_hosts_at_end"] = core.live_hosts()
            record["composites_at_end"] = core.composite_live()
            if vulkan:
                teardown = core.destroy_vulkan_instance()
                messages = teardown.pop("messages", {}) if isinstance(teardown, dict) else {}
                summary = vk_validation.validation_summary(messages)
                record["instance_teardown"] = teardown
                record["validation"] = {"layer_loaded": bool(record["instance"].get("validation_layer_loaded")),
                                        "per_phase": messages.get("per_phase"),
                                        **{k: v for k, v in summary.items() if k != "groups"},
                                        "attribution": summary["groups"]}
                for name, fault in harness.reported.items():
                    if name in names and record["validation"]["layer_loaded"] and record[name].get("checks"):
                        seen = any(g["qt_defect"] == fault and g["phase"] == f"{harness.evidence} {name}"
                                   and g["id"].startswith("SYNC-HAZARD") for g in summary["groups"])
                        record[name]["checks"]["the_layer_reports_it"] = seen
                        record[name]["pass"] = record[name]["pass"] and seen
            del engine
    return record


def main(harness: Harness, argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=harness.doc, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--module-dir", default="release/native_module")
    parser.add_argument("--apis", nargs="+", default=list(APIS), choices=APIS)
    parser.add_argument("--rounds", nargs="+", default=list(harness.rounds), choices=list(harness.rounds))
    parser.add_argument("--label", default=harness.evidence)
    parser.add_argument("--layer-path", type=Path, default=None, help="the folder of the Vulkan validation layer")
    parser.add_argument("--require-validation", action="store_true",
                        help="a Vulkan run whose validation layer did not load is a FAIL")
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--api", choices=APIS, help=argparse.SUPPRESS)
    parser.add_argument("--child-json", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.child:
        try:
            record = _child(harness, args)
        except Exception:
            record = {"api": args.api, "rounds": list(args.rounds), "error": traceback.format_exc()}
        args.child_json.write_text(json.dumps(record, indent=2, default=str), encoding="utf-8")
        return 0

    vk_validation.use_layer_path(args.layer_path, _ALLOWED_ENV)
    from tools import artifact_paths

    out = artifact_paths.evidence_dir("native_core", harness.evidence, args.label)
    out.mkdir(parents=True, exist_ok=True)
    running = {}
    apis = [api for api in args.apis if any(api in harness.rounds[name][1] for name in args.rounds)]
    for api in apis:                          # side by side: each is mostly one process's own work
        path = out / f"child_{api}.json"
        path.unlink(missing_ok=True)
        running[api] = (path, subprocess.Popen(
            [sys.executable, str(harness.script), "--child", "--api", api, "--module-dir", args.module_dir,
             "--child-json", str(path), "--rounds", *args.rounds], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            text=True, cwd=str(ROOT)))
    results, failed = {}, []
    if not running:
        failed.append("no round asked for runs on an API asked for")
    for api, (path, process) in running.items():
        try:
            _out, stderr = process.communicate(timeout=CHILD_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            process.kill()
            _out, stderr = process.communicate()
        record = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {
            "api": api, "rounds": list(args.rounds), "error": "the child process ended without a record"}
        path.unlink(missing_ok=True)
        record["exit_code"] = process.returncode
        if process.returncode or record.get("error"):
            record["stderr_tail"] = (stderr or "")[-4000:]
        results[api] = record
        if process.returncode:
            failed.append(f"{api}: child process failed ({process.returncode})")
        failed += host_check.api_verdict(api, record, args.require_validation)[1]
        for name in record["rounds"]:
            entry = record.get(name) or {}
            bad = [k for k, ok in (entry.get("checks") or {}).items() if not ok]
            print(f"{api:7} {name:8} {'pass' if entry.get('pass') else 'FAIL'} {len(entry.get('checks') or {})} checks "
                  f"in {entry.get('seconds')} s{' ' + ', '.join(bad) if bad else ''}")
            if entry.get("error"):
                print(entry["error"][-1500:])
    (out / "summary.json").write_text(json.dumps({"results": results, "failed": failed}, indent=2, default=str),
                                      encoding="utf-8")
    print(f"{harness.title} VERDICT " + ("PASS" if not failed else "FAIL: " + "; ".join(f[:600] for f in failed)))
    return 1 if failed else 0


__all__ = ["APIS", "Bench", "CARD", "Harness", "ROOT", "Run", "drawn_reason", "equal", "forced", "main", "same",
           "verdict"]
