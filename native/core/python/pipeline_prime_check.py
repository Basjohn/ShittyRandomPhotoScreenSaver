"""Step 6 rung 1 (Current_Plan.md, "First pipeline creates off the render thread"; ``native/core/src/pipeline_prime.h``):
whether a pipeline the driver compiled on one QRhi makes the same pipeline's create on another QRhi of the same device
fast. The job thread's prime (rung 2) relies on that: Qt Quick's QRhi and the job QRhi never share a pipeline cache.

One child process on Vulkan (the module's own instance, no validation: the driver's compile is what is timed, and no
window is made). For each Neon Lake pack pair (a real heavy fragment and its vertex stage) and target form, the core's
probe salts the SPIR-V twice (so no cache has seen either) and times each create alone:
  cold_a_on_job      salt A on the job-form QRhi (queue 1 of Qt's family): the cold compile;
  a_on_window        salt A on the window-form QRhi (queue 0, its own empty pipeline cache): the question;
  cold_b_on_window   salt B on the window-form QRhi: the control;
  b_on_job, a_on_job_again, unsalted_on_window: the other direction, the QRhi's own cache, the shipped pack.
Verdict per case: FEASIBLE when the salt made a cold compile (cold_a_on_job and cold_b_on_window at least
``COLD_MS``) and a_on_window is at most ``CARRY_RATIO`` of cold_b_on_window; NOT CARRIED when it is not; INCONCLUSIVE
when the salt left a create fast (a cache the salt does not reach).

Usage (repository venv, the built module from GitHub):
  python native/core/python/pipeline_prime_check.py --module-dir release/native_module [--label rung1]
Evidence: .artifacts/evidence/native_core/pipeline_prime/<date>_<label>/summary.json. The last line is the verdict
("PRIME VERDICT FEASIBLE", "PRIME VERDICT NOT CARRIED: ..." or "PRIME VERDICT INCONCLUSIVE: ...").
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CHILD_TIMEOUT_S = 600
COLD_MS = 100.0
CARRY_RATIO = 0.1
# (label, vertex pack, fragment pack): Neon Lake's heaviest fragments (the basin surface and its marks, with glow).
CASES = (
    ("basin_surface_glow", ("basin", "surface"), ("basin", "surface")),
    ("basin_marks_glow", ("basin", "marks"), ("basin", "marks")),
)
FORMS = ({"format": "rgba8", "samples": 4}, {"format": "rgba16f", "samples": 4})


def _packs(vertex: tuple[str, str], fragment: tuple[str, str]) -> tuple[bytes, bytes, str, str]:
    from rendering.native.shockwave_grid_shaders import fragment_pack_name, pack, vertex_pack_name

    vertex_name = vertex_pack_name(*vertex, grown=False)
    fragment_name = fragment_pack_name(*fragment, grown=False, emission=True)
    return pack(vertex_name), pack(fragment_name), vertex_name, fragment_name


def verdict(steps: dict[str, float]) -> tuple[str, str]:
    """(FEASIBLE | NOT CARRIED | INCONCLUSIVE, the figures) for one probe's step times (ms)."""
    cold_a, carried, cold_b = steps["cold_a_on_job"], steps["a_on_window"], steps["cold_b_on_window"]
    figures = f"cold {cold_a:.0f} ms on the job form, then {carried:.1f} ms on the window form (control {cold_b:.0f} ms)"
    if cold_a < COLD_MS or cold_b < COLD_MS:
        return "INCONCLUSIVE", f"the salt left a create fast: {figures}"
    if carried <= CARRY_RATIO * cold_b:
        return "FEASIBLE", figures
    return "NOT CARRIED", figures


def child(args) -> dict:
    sys.path.insert(0, str(ROOT))
    from PySide6.QtQuick import QQuickWindow, QSGRendererInterface

    QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.Vulkan)
    from PySide6.QtGui import QGuiApplication

    app = QGuiApplication([sys.argv[0]])
    from rendering.native import NativeCoreUnavailable, load

    record: dict = {"cases": []}
    try:
        core = load(Path(args.module_dir) if Path(args.module_dir).is_absolute() else ROOT / args.module_dir)
    except NativeCoreUnavailable as exc:
        record["error"] = f"the module did not load: {exc.reason}"
        return record
    instance = core.vulkan_instance(validation=False)
    if not instance.get("ok"):
        record["error"] = f"the Vulkan instance failed: {instance.get('instance', {}).get('error')}"
        return record
    with tempfile.TemporaryDirectory(prefix="srpss_prime_") as scratch:
        # The probe's QRhis save nothing; the directory is the run's own all the same, never the user's cache.
        core.pipeline_cache_directory(str(Path(scratch) / "pipeline_cache"))
        for label, vertex, fragment in CASES:
            vqsb, fqsb, vname, fname = _packs(vertex, fragment)
            for form in FORMS:
                result = json.loads(core.module.pipeline_prime_probe(vqsb, fqsb, json.dumps(form)))
                result.update(case=label, vertex_pack=vname, fragment_pack=fname)
                record["cases"].append(result)
        core.pipeline_cache_directory("")
    record["instance_destroy"] = core.destroy_vulkan_instance()
    del app
    return record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--module-dir", default="release/native_module")
    parser.add_argument("--label", default="rung1")
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--result", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.child:
        Path(args.result).write_text(json.dumps(child(args), indent=1), encoding="utf-8")
        return 0
    sys.path.insert(0, str(ROOT))
    from tools import artifact_paths

    out = artifact_paths.evidence_dir("native_core", "pipeline_prime", args.label)
    out.mkdir(parents=True, exist_ok=True)
    result_path = out / "child.json"
    try:
        run = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--child", "--module-dir", args.module_dir,
                              "--result", str(result_path)], cwd=str(ROOT), timeout=CHILD_TIMEOUT_S,
                             capture_output=True, text=True)
    except subprocess.TimeoutExpired:
        print(f"PRIME VERDICT INCONCLUSIVE: the child ran past {CHILD_TIMEOUT_S} s")
        return 0
    if run.returncode != 0 or not result_path.exists():
        (out / "child_stderr.txt").write_text(run.stderr or "", encoding="utf-8")
        print(f"PRIME VERDICT INCONCLUSIVE: the child failed (exit {run.returncode}); see {out}")
        return 0
    record = json.loads(result_path.read_text(encoding="utf-8"))
    if record.get("error"):
        print(f"PRIME VERDICT INCONCLUSIVE: {record['error']}")
        return 0
    verdicts = []
    for case in record["cases"]:
        if not case.get("ok"):
            verdicts.append(("INCONCLUSIVE", f"{case['case']} {case.get('format')}: {case.get('error')}"))
            continue
        steps = {step["step"]: float(step["ms"]) for step in case["steps"] if step.get("ok")}
        if len(steps) != len(case["steps"]):
            verdicts.append(("INCONCLUSIVE", f"{case['case']} {case['format']}: a create failed"))
            continue
        kind, figures = verdict(steps)
        case["verdict"] = kind
        verdicts.append((kind, f"{case['case']} {case['format']} x{case['samples']}: {figures}"))
        print(f"{case['case']:20s} {case['format']:8s} " + "  ".join(f"{k} {v:.1f}" for k, v in steps.items()))
    summary = {"verdicts": [{"verdict": k, "figures": f} for k, f in verdicts], "record": record}
    (out / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    result_path.unlink()
    print(f"evidence: {out}")
    kinds = {k for k, _ in verdicts}
    if kinds == {"FEASIBLE"}:
        print("PRIME VERDICT FEASIBLE")
    elif "NOT CARRIED" in kinds:
        print("PRIME VERDICT NOT CARRIED: " + "; ".join(f for k, f in verdicts if k == "NOT CARRIED"))
    else:
        print("PRIME VERDICT INCONCLUSIVE: " + "; ".join(f for k, f in verdicts if k != "FEASIBLE"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
