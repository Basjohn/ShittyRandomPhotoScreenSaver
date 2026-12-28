"""The product's shape does not slide back (operator, 28 Dec; ``Docs/Guardrails.md``, "The shape only gets better").

1. No giant files. The display manager grew by a thousand lines in ten days of December and nobody noticed; it is a
   seventh of that now. A product file over ``LIMIT`` lines stands in ``LARGE`` with 100 to 200 lines of room, for a fix
   or a small addition where it belongs; what is new and large gets a module of its own. No other file may pass ``LIMIT``.
2. ``core`` is what everything else stands on. What it still asks of the parts above it stands in ``REACHES_UP``, and
   that only gets less.

(3, one declaration for a widget's settings: ``tests/test_settings_one_declaration.py``.)

Facts are counted here, never words, and nothing is imported. When one of these fails, look first whether the code
belongs elsewhere. If it belongs where it is, no design is bent to satisfy a number: say so in the report and leave this
red; the lead raises it, with the reason beside it. When a file has become much smaller, its number follows it down.
"""
from __future__ import annotations

import ast
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = ("core", "engine", "helpers", "rendering", "smp", "sources", "ui", "utils", "weather", "widgets")

LIMIT = 1500
#: How far a file may lie under its number before that has to follow it down.
SLACK = 500
#: Every setting's default stands in this one file, so it grows with every setting: a table, no code.
TABLES = {"core/settings/default_settings.py"}
LARGE = {
    "core/logging/logger.py": 3500,
    "core/media/media_controller.py": 1800,
    "core/process/supervisor.py": 1900,
    "core/settings/settings_manager.py": 2800,
    "core/settings/visualizer_mode_settings.py": 2700,
    "core/threading/manager.py": 2000,
    "core/waveform_ribbon_dynamics.py": 2400,
    "engine/image_pipeline.py": 2600,
    "engine/screensaver_engine.py": 2700,
    "native/core/src/host_adapter.cpp": 1700,
    "native/core/src/job_service.cpp": 2500,
    "native/core/src/mode_content.cpp": 6000,
    "native/core/src/mode_program.cpp": 5300,
    "native/core/src/module.cpp": 5000,
    "native/core/src/post_stages.cpp": 2000,
    "native/core/src/scene_targets.cpp": 2100,
    "native/core/src/upscalers.cpp": 2100,
    "native/core/src/vulkan_context.cpp": 2400,
    "rendering/gl_programs/neon_lake_basin_program.py": 2300,
    "rendering/quick/custom_layout_owner.py": 4200,
    "rendering/quick/qml/AchievementPulsePresentation.qml": 1700,
    "rendering/quick/qml/CustomLayoutOverlay.qml": 4200,
    "rendering/quick/scene_controller.py": 4400,
    "rendering/quick/visualizer/native_route.py": 3000,
    "rendering/quick/widgets/media.py": 1800,
    "rendering/widget_descriptors.py": 2500,
    "ui/settings_dialog.py": 3200,
    "ui/studio/controller.py": 2700,
    "ui/studio/qml/StudioShell.qml": 3500,
    "ui/tabs/shared_styles.py": 2500,
    "ui/tabs/transitions_tab.py": 2000,
    "ui/tabs/widgets_tab_steam.py": 2500,
    "widgets/feed_runtime.py": 1700,
    "widgets/media_runtime.py": 1900,
    "widgets/spotify_visualizer/beat_engine.py": 2200,
    "widgets/spotify_visualizer/bubble_simulation.py": 3200,
    "widgets/spotify_visualizer/extruded_bubble_simulation.py": 2200,
    "widgets/spotify_visualizer/quick_display_visualizer_owner.py": 2800,
    "widgets/spotify_visualizer/sphere_frame_runtime.py": 2100,
}

ABOVE_CORE = ("engine", "rendering", "sources", "ui", "widgets")
#: One for each Visualizer: it names that Visualizer's own values, so a new one brings its own.
A_MODES_OWN = ("core/visualizer_engine/", "_native_schema.py")
#: file: how many different modules above ``core`` it asks. ``core/visualizer_engine`` is the engine worker's program and
#: stands in the wrong folder (Docs/Tasks/DeadCode.md, "What the shape guards still list").
REACHES_UP = {
    "core/performance/resource_metrics.py": 1,
    "core/performance/visualizer_switch_abc_driver.py": 1,
    "core/performance/widget_profiler.py": 1,
    "core/process/workers/image_worker.py": 4,
    "core/settings/capability_activation.py": 1,
    "core/settings/display_selection.py": 1,
    "core/settings/fullscreen_overlays.py": 1,
    "core/settings/graphics_abilities.py": 1,
    "core/settings/models/_visualizer_helpers.py": 1,
    "core/settings/models/visualizer/shockwave_grid.py": 2,
    "core/settings/monitor_routes.py": 1,
    "core/settings/neon_lake_camera.py": 2,
    "core/settings/resample_filter_input_compat.py": 1,
    "core/settings/scene3d_quality.py": 1,
    "core/settings/settings_manager.py": 3,
    "core/settings/sst_io.py": 2,
    "core/settings/transition_retired.py": 1,
    "core/settings/visualizer_mode_activation.py": 1,
    "core/settings/visualizer_mode_settings.py": 4,
    "core/shader_preparation/helpings.py": 1,
    "core/shader_preparation/preparer.py": 1,
    "core/sources/image_bans.py": 1,
    "core/sources/readiness.py": 1,
    "core/visualizer_engine/engine_worker.py": 8,
    "core/visualizer_engine/frame_capacity.py": 2,
    "core/visualizer_engine/frame_codec.py": 1,
    "core/visualizer_engine/packet_mailbox.py": 1,
}


def product_files(root: Path):
    yield from root.glob("main*.py")
    for package in PACKAGES:
        yield from (root / package).rglob("*.py")
        yield from (root / package).rglob("*.qml")
    for suffix in ("*.cpp", "*.h"):
        yield from (path for source in root.glob("native/*/src") for path in source.rglob(suffix))


def lines_of(root: Path) -> dict[str, int]:
    return {path.relative_to(root).as_posix(): path.read_bytes().count(b"\n") for path in product_files(root)}


def size_faults(lines: dict[str, int], large: dict[str, int]) -> list[str]:
    faults = []
    for name, count in sorted(lines.items()):
        if name in TABLES:
            continue
        if count > large.get(name, LIMIT):
            faults.append(f"{name}: {count} lines, at most {large.get(name, LIMIT)}: does what is new belong in a module of its own? If not, tell the lead why")
        elif name in large and (count <= LIMIT or count < large[name] - SLACK):
            faults.append(f"{name}: only {count} lines now: " + ("take it out of LARGE" if count <= LIMIT else "lower its number"))
    return faults + [f"{name}: gone, take it out of LARGE" for name in sorted(large.keys() - lines.keys())]


def _asked(node: ast.AST, package: list[str]) -> list[str]:
    """The modules one line of a file in ``package`` asks for, also a relative one and one asked for by its text."""
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if isinstance(node, ast.ImportFrom):
        above = package[:len(package) - node.level + 1] if node.level else []
        asked = above + (node.module.split(".") if node.module else [])
        return [".".join(asked)] if asked else [alias.name for alias in node.names]        # from ... import widgets
    called = getattr(node.func, "attr", getattr(node.func, "id", "")) if isinstance(node, ast.Call) else ""
    if called in ("import_module", "__import__") and node.args and isinstance(node.args[0], ast.Constant):
        return [str(node.args[0].value)]
    return []


def asked_above_core(root: Path) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for path in (root / "core").rglob("*.py"):
        name = path.relative_to(root).as_posix()
        if name.startswith(A_MODES_OWN[0]) and name.endswith(A_MODES_OWN[1]):
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
            modules = _asked(node, name.split("/")[:-1])
            found.setdefault(name, set()).update(one for one in modules if one.split(".")[0] in ABOVE_CORE)
    return {name: modules for name, modules in found.items() if modules}


def reach_faults(found: dict[str, set[str]], allowed: dict[str, int]) -> list[str]:
    more = [f"{name} asks {len(modules)} modules above core, at most {allowed.get(name, 0)}: {', '.join(sorted(modules))}"
            for name, modules in sorted(found.items()) if len(modules) > allowed.get(name, 0)]
    return more + [f"{name}: only {len(found.get(name, ()))} now: lower its number in REACHES_UP, or take it out"
                   for name, count in sorted(allowed.items()) if len(found.get(name, ())) < count]


def test_no_product_file_grows_into_a_giant() -> None:
    assert size_faults(lines_of(ROOT), LARGE) == []


def test_core_asks_no_more_of_what_stands_on_it() -> None:
    assert reach_faults(asked_above_core(ROOT), REACHES_UP) == []


def test_no_file_holds_what_an_unfinished_merge_left() -> None:
    """A page was committed with a merge's marks in it (28 Dec), and every test passed."""
    left = subprocess.run(["git", "grep", "-nE", "^(<{7}|>{7}) ", "--", "*.md", "*.py", "*.qml", "*.cpp", "*.h", "*.json", "*.yml"],
                          cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    assert left.returncode == 1 and not left.stdout, left.stdout or left.stderr


def test_the_scans_see_what_they_are_for(tmp_path) -> None:
    for name, text in {
        "engine/new.py": "x = 1\n" * (LIMIT + 1), "engine/held.py": "x = 1\n" * 2000, "engine/grown.py": "x = 1\n" * 2001,
        "engine/cut.py": "x = 1\n" * 1600, "native/core/src/new.cpp": "\n" * (LIMIT + 1), "ui/new.qml": "\n" * (LIMIT + 1),
        "core/a.py": "def later():\n    from widgets.clock import x\n    import rendering.y, core.b\n",
        "core/fewer.py": "from utils import x\nfrom .ui import y\n",
        "core/deep/round.py": "from ...widgets.clock import x\nfrom ... import engine\nfrom ..b import y\nfrom . import ui\n"
                              "import importlib\nz = importlib.import_module('ui.tabs')\n", "core/visualizer_engine/new_native_schema.py": "import widgets.z\n",
    }.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    large = {"engine/held.py": 2000, "engine/grown.py": 2000, "engine/cut.py": 1600 + SLACK + 1, "engine/gone.py": 1600}
    assert [fault.split(":")[0] for fault in size_faults(lines_of(tmp_path), large)] == [
        "engine/cut.py", "engine/grown.py", "engine/new.py", "native/core/src/new.cpp", "ui/new.qml", "engine/gone.py"]
    assert reach_faults(asked_above_core(tmp_path), {"core/a.py": 1, "core/fewer.py": 1}) == [
        "core/a.py asks 2 modules above core, at most 1: rendering.y, widgets.clock",
        "core/deep/round.py asks 3 modules above core, at most 0: engine, ui.tabs, widgets.clock",
        "core/fewer.py: only 0 now: lower its number in REACHES_UP, or take it out"]
