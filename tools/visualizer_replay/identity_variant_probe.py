"""Print the program variant an identity run records for Extruded Bubble's variant b (hidden, a short run), under the backend ``--backend`` names: the proof that the run starts Vulkan and draws a Vulkan-only
control at its stored value (the variant's third part is the Atmosphere switch).

    .venv\\Scripts\\python.exe tools/visualizer_replay/identity_variant_probe.py --backend vulkan --out <evidence dir>
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import artifact_paths  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--backend", choices=("vulkan", "opengl"), default="vulkan")
    parser.add_argument("--seconds", type=float, default=2.0)
    parser.add_argument("--out", type=artifact_paths.evidence_arg, required=True)
    args = parser.parse_args(argv)
    from PySide6.QtWidgets import QApplication
    from rendering.quick.bootstrap import configure_quick_graphics

    configure_quick_graphics(backend=args.backend, reason="identity-variant-probe")
    app = QApplication(["identity-variant-probe"])
    from tools.visualizer_replay import native_record_identity as identity

    module_dir = (ROOT / "release" / "native_module").resolve()
    if args.backend == "vulkan":
        identity.start_identity_backend(module_dir)
    seen = []
    original = identity.IdentityMirror._native

    def spy(self, *a, **k):
        out = original(self, *a, **k)
        if out.get("drawn") and not seen:
            seen.append({"variant": out.get("variant")})
        return out

    identity.IdentityMirror._native = spy
    try:
        report = identity.run("extruded_bubble", seconds=args.seconds, variant="b", out=args.out, module_dir=module_dir)
    finally:
        identity.IdentityMirror._native = original
    from rendering.quick import bootstrap

    result = {"backend": args.backend, "api": bootstrap.quick_backend_api(), "first_drawn": seen[:1],
              "complete": bool(report["complete"])}
    print(json.dumps(result))
    (args.out / "variant_b.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    del app
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
