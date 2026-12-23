"""No product module stands in the tree that no way into the product loads.

The scan reads the source and imports nothing: from each entry point it follows every import, inside functions too, and
every module named as a string. A package's ``__init__`` does not load a module by passing its names on: that counts
only for a name somebody takes from the package (four modules hid behind such lines until 24 Dec).

A module named here is deleted with its tests, moved to ``tests/`` or ``tools/`` if only they need it, or, if it stays,
listed in ``KEPT`` with its reason.
"""
from __future__ import annotations

import ast
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: What the product's own programs start with (``main*.py`` and the Reddit helper's worker).
ENTRY_POINTS = ("main", "main_dashboard", "main_diagnostic", "helpers.reddit_helper_worker")
PRODUCT = ("core", "engine", "helpers", "rendering", "smp", "sources", "ui", "utils", "weather", "widgets")

#: Modules that no entry point loads and that stay, by reason.
KEPT: dict[str, tuple[str, ...]] = {
    "the drawing kit's Python stages, which only tools and tests run: batch 2 of the code audit (C2) moves them": (
        "rendering.quick.offscreen_target",
        "rendering.quick.scene3d.defocus", "rendering.quick.scene3d.floor_give", "rendering.quick.scene3d.fog_volume",
        "rendering.quick.scene3d.grid", "rendering.quick.scene3d.heightfield", "rendering.quick.scene3d.probe",
        "rendering.quick.scene3d.pulse_rim", "rendering.quick.scene3d.reflection", "rendering.quick.scene3d.ribbon",
        "rendering.quick.scene3d.ribbon_bursts", "rendering.quick.scene3d.shadows", "rendering.quick.scene3d.shafts",
        "rendering.quick.scene3d.target", "rendering.quick.scene3d.waveform",
        "rendering.quick.scene3d.waveform_field",
        "rendering.gl_programs.lighting",
    ),
    "a tool or a build step runs it by name": (
        "core.build_qml_contract", "core.scene_geometry", "core.settings.defaults_authority_audit",
        "core.settings.defaults_snapshot_builder", "core.steam.games_followed_news_probe",
    ),
    "started as its own process (python -m, ``ui/studio/engine_answers.py``)": (
        "ui.studio.devcurve_recorded_inputs", "ui.studio.extruded_spectrum_recorded_inputs",
        "ui.studio.spectrum_recorded_inputs",
    ),
    "the rule in Python that the native core's copy is checked against": (
        "widgets.spotify_visualizer.spectrum_display_bar_count",
    ),
    "parked by the operator, and to be taken up again": ("core.smoke_flow", "rendering.gl_programs.smoke_flow"),
    "ShittyMusicPlayer, gated until its own release (its own folder, ``smp``, is not judged until then)": ("core.smp",),
}

_DOTTED = re.compile(r"\.{0,3}[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+|\.{1,3}[A-Za-z_]\w*")


class _Module:
    """One module's imports as written, resolved against the tree it stands in."""

    def __init__(self, name: str, path: Path, known) -> None:
        self.name = name
        self.is_package = path.name == "__init__.py"
        self.package = name if self.is_package else name.rpartition(".")[0]
        #: (module, name or None, the name it is bound to here)
        self.taken: list[tuple[str, str | None, str]] = []
        self.strings: set[str] = set()
        self.names_read: set[str] = set()
        self.attributes: set[str] = set()
        #: A package's own table of names it hands on when asked: ``"Name": ("module", "attribute")``.
        self.table: dict[str, str] = {}
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.taken.append((alias.name, None, alias.asname or alias.name.partition(".")[0]))
            elif isinstance(node, ast.ImportFrom):
                base = node.module or ""
                if node.level:
                    base = ".".join(filter(None, (self._up(node.level), node.module)))
                for alias in node.names:
                    self.taken.append((base, alias.name, alias.asname or alias.name))
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                named = self._module_in(node.value, known)
                if named:
                    self.strings.add(named)
            elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                self.names_read.add(node.id)
            elif isinstance(node, ast.Attribute):
                self.attributes.add(node.attr)
            elif self.is_package and isinstance(node, ast.Dict):
                for key, value in zip(node.keys, node.values):
                    if isinstance(key, ast.Constant) and isinstance(key.value, str):
                        for part in ast.walk(value):
                            if isinstance(part, ast.Constant) and isinstance(part.value, str):
                                named = self._module_in(part.value, known)
                                if named:
                                    self.table[key.value] = named

    def _up(self, level: int) -> str:
        parts = self.package.split(".")
        return ".".join(parts[: len(parts) - level + 1])

    def _module_in(self, text: str, known) -> str | None:
        """The module a string names (``"pkg.module"``, ``"pkg.module:function"``, ``".module"``), or None."""
        text = text.partition(":")[0]
        if len(text) > 120 or not _DOTTED.fullmatch(text):
            return None
        dots = len(text) - len(text.lstrip("."))
        if dots:
            text = ".".join(filter(None, (self._up(dots), text[dots:])))
        return text if text in known else None


def modules_nobody_loads(root: Path, entry_points, product) -> set[str]:
    files: dict[str, Path] = {}
    for path in (*root.glob("*.py"), *(p for top in product for p in (root / top).rglob("*.py"))):
        parts = path.relative_to(root).with_suffix("").parts
        files[".".join(parts[:-1] if parts[-1] == "__init__" else parts)] = path
    modules = {name: _Module(name, path, files) for name, path in files.items()}

    def handed_on(package: str, name: str) -> set[str]:
        """Where a package's own ``__init__`` takes a name from that somebody asks the package for."""
        held = modules[package]
        found = {held.table[name]} if name in held.table else set()
        for source, original, bound in held.taken:
            if source in modules and (bound == name or original == "*"):
                found.add(source)
                if original and f"{source}.{original}" in modules:
                    found.add(f"{source}.{original}")
                elif original and source != package and modules[source].is_package:
                    found |= handed_on(source, original)
        return found

    loads: dict[str, set[str]] = defaultdict(set)
    for name, module in modules.items():
        for source, original, bound in module.taken:
            target = f"{source}.{original}" if original else source
            if target not in modules:
                target = source
            own = module.is_package and target.startswith(f"{name}.")
            if own and bound not in module.names_read:
                continue                                    # only passed on: see ``handed_on``
            if target in modules:
                loads[name].add(target)
                if modules[target].is_package:
                    asked = {original} if original and target == source else module.attributes
                    for wanted in asked:
                        loads[name] |= handed_on(target, wanted)
        loads[name] |= {named for named in module.strings
                        if not (module.is_package and named in module.table.values())}

    seen: set[str] = set()
    waiting = [name for name in entry_points if name in modules]
    while waiting:
        name = waiting.pop()
        while name and name not in seen:
            seen.add(name)
            waiting.extend(loads[name] - seen)
            name = name.rpartition(".")[0]                  # loading a module runs its packages
            if name not in modules:
                break
    return {name for name in modules if name.partition(".")[0] in product and name not in seen}


def test_every_product_module_is_loaded_or_kept_for_a_stated_reason() -> None:
    kept = {name for names in KEPT.values() for name in names}
    nobody = modules_nobody_loads(ROOT, ENTRY_POINTS, PRODUCT)
    # A package without code of its own is no module to delete.
    nobody = {name for name in nobody if name.partition(".")[0] != "smp" and not (
        (ROOT / Path(*name.split(".")) / "__init__.py").is_file()
        and not ast.parse((ROOT / Path(*name.split(".")) / "__init__.py").read_text(encoding="utf-8-sig")).body[1:])}
    assert nobody - kept == set(), "nothing in the product loads these: delete them, move them, or list them in KEPT"
    assert kept - nobody == set(), "listed in KEPT, but loaded again or gone: take them off the list"


def test_the_scan_names_a_module_that_only_stands_there(tmp_path) -> None:
    """A control: each way to load a module counts, and a module that is only passed on, or only named by itself or by
    another nobody loads, is found."""
    tree = {
        "main.py": "import core.used\ndef later():\n    from core import inner\n    from core.kit import Wanted, Lazy\n",
        "core/__init__.py": "",
        "core/used.py": "WORKER = 'core.worker:run'\n",
        "core/worker.py": "from . import helper\n",
        "core/helper.py": "",
        "core/inner.py": "from core import kit\nkit.by_attribute()\n",
        "core/orphan.py": "import core.orphans_friend\nNAME = 'core.orphan'\n",
        "core/orphans_friend.py": "",
        "core/kit/__init__.py": (
            "from core.kit.wanted import Wanted\nfrom .unwanted import Unwanted\nfrom .attribute import by_attribute\n"
            "from .own import START\nVALUE = START\n"
            "_TABLE = {'Lazy': ('core.kit.lazy', 'Lazy'), 'Never': ('core.kit.never', 'Never')}\n"
            "__all__ = ['Wanted', 'Unwanted', 'by_attribute']\n"),
        **{f"core/kit/{name}.py": "" for name in ("wanted", "unwanted", "attribute", "own", "lazy", "never")},
    }
    for name, text in tree.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    assert modules_nobody_loads(tmp_path, ("main",), ("core",)) == {
        "core.orphan", "core.orphans_friend", "core.kit.unwanted", "core.kit.never"}
