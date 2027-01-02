"""Static guards for lifecycle defects found by the Settings exit census (6 Dec) and the full run (7 Dec).

Source scans only: no Qt, no windows. Each allowlist entry carries its reason; a new instance fails here.

1. Raw ``QTimer.singleShot`` with a delay (Spec AC-10: delayed runtime callbacks go through
   ``ThreadManager.single_shot``; raw is for 0 ms deferrals only).
2. Whole-tree ``findChildren`` (R-270: PySide re-parents every returned wrapper under the walked one, so a walk from a
   long-lived root or over a child awaiting ``deleteLater`` keeps wrappers of deleted objects; use
   ``engine.runtime_destruction.qobject_descendants``).
3. A token-fenced ``ThreadManager.single_shot`` whose handle is dropped (a fenced deadline stays pending, one more
   QTimer per Settings exit, because that exit renews widgets inside one generation and never runs the generation's
   cancel edge; keep the handle and cancel it where the token is bumped).
4. ``.screen()`` anywhere in the product (R-278: PySide gives the returned ``QScreen`` wrapper, shared by every holder
   of that screen, to the object it was called on; deleting a dialog, popup or the Studio kills the display windows'
   bound screen and the display manager's monitor list, and deleting a retired generation's display window kills
   the next generation's, which binds the same wrapper: 14 Dec). ``ui.widget_screen`` finds the screen by geometry;
   a display window's callers read its ``bound_screen``.
5. ``getattr`` with a default on a private name of the Visualizer's owner (a rename would silently change its answer).
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRODUCT_DIRS = ("core", "engine", "rendering", "widgets", "ui")

# --- 1. raw QTimer.singleShot with a delay -------------------------------------------------------------------------
RAW_SINGLE_SHOT_ALLOWED = {
    # Opt-in A/B/C perf harness driver (started from main.py by a perf flag, never a product path); its injected
    # ``schedule`` is the seam and the default is a bounded one-shot with no owner generation to join.
    "core/performance/visualizer_switch_abc_driver.py",
}

# --- 2. whole-tree findChildren -------------------------------------------------------------------------------------
# Typed walks from a short-lived Settings dialog scope (widget types, never QObject) are the accepted shape in ``ui``;
# ``findChildren(QObject)`` is not accepted anywhere. Outside ``ui`` nothing may walk a tree unnamed.
NAMELESS_WALK_ALLOWED_DIRS = ("ui",)
# The destruction barriers and generation replacement: ``qobject_descendants`` is the rule, no findChildren at all.
QOBJECT_DESCENDANTS_RULE = (
    "engine/runtime_destruction.py",
    "engine/display_manager.py",
    "engine/settings_session.py",
    "engine/engine_handlers.py",
)

# --- 3. discarded single_shot handle beside a token bump ------------------------------------------------------------
DISCARDED_HANDLE_ALLOWED = {
    # Sub-second debounces: the fenced timer pends for at most 80-300 ms, so no exit accumulates them.
    ("widgets/media_runtime.py", "_schedule_timeline_flush"),
    ("widgets/media_volume_runtime.py", "set_volume_optimistic"),
}


def _product_files():
    for directory in PRODUCT_DIRS:
        for path in sorted((ROOT / directory).rglob("*.py")):
            yield path, path.relative_to(ROOT).as_posix()


def _tree(path: Path) -> ast.AST:
    return ast.parse(path.read_bytes().decode("utf-8"), filename=str(path))


def _is_zero(node: ast.AST) -> bool:
    return isinstance(node, ast.Constant) and node.value == 0


def _calls(tree: ast.AST, attr: str):
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == attr:
            yield node


def test_no_raw_qtimer_single_shot_with_a_delay_in_product_code() -> None:
    offenders = []
    for path, rel in _product_files():
        if rel in RAW_SINGLE_SHOT_ALLOWED:
            continue
        for call in _calls(_tree(path), "singleShot"):
            if call.args and not _is_zero(call.args[0]):
                offenders.append(f"{rel}:{call.lineno}")
    assert not offenders, (
        "QTimer.singleShot with a delay (AC-10: use ThreadManager.single_shot, keep the handle where a token fences it): "
        + ", ".join(offenders)
    )


def test_raw_single_shot_allowlist_has_no_stale_entries() -> None:
    for rel in RAW_SINGLE_SHOT_ALLOWED:
        calls = [c for c in _calls(_tree(ROOT / rel), "singleShot") if c.args and not _is_zero(c.args[0])]
        assert calls, f"{rel} no longer uses a delayed QTimer.singleShot: drop it from the allowlist"


def _is_unnamed_walk(call: ast.Call) -> bool:
    named = len(call.args) >= 2 or any(kw.arg == "name" for kw in call.keywords)
    return not named


def _mentions_qobject(call: ast.Call) -> bool:
    return bool(call.args) and isinstance(call.args[0], ast.Name) and call.args[0].id == "QObject"


def test_no_whole_tree_find_children_in_product_code() -> None:
    offenders = []
    for path, rel in _product_files():
        in_allowed_dir = rel.split("/", 1)[0] in NAMELESS_WALK_ALLOWED_DIRS
        for call in _calls(_tree(path), "findChildren"):
            if _mentions_qobject(call) or (_is_unnamed_walk(call) and not in_allowed_dir):
                offenders.append(f"{rel}:{call.lineno}")
    assert not offenders, (
        "unnamed findChildren re-parents every wrapper it returns (R-270); walk with "
        "engine.runtime_destruction.qobject_descendants: " + ", ".join(offenders)
    )


def test_destruction_barriers_walk_with_qobject_descendants_only() -> None:
    for rel in QOBJECT_DESCENDANTS_RULE:
        tree = _tree(ROOT / rel)
        names = [c.lineno for c in _calls(tree, "findChildren")] + [c.lineno for c in _calls(tree, "findChild")]
        assert not names, f"{rel}:{names} uses findChild(ren); the barriers and replacement walk with qobject_descendants"


def _is_token_bump(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.AugAssign)
        and isinstance(node.target, ast.Attribute)
        and node.target.attr.endswith("_token")
    )


def _is_discarded_single_shot(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Call)
        and isinstance(node.value.func, ast.Attribute)
        and node.value.func.attr == "single_shot"
        and not (node.value.args and _is_zero(node.value.args[0]))
    )


def _discarded_handles_beside_token_bumps():
    found = set()
    for path, rel in _product_files():
        for fn in ast.walk(_tree(path)):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            body = list(ast.walk(fn))
            if any(_is_token_bump(n) for n in body) and any(_is_discarded_single_shot(n) for n in body):
                found.add((rel, fn.name))
    return found


def test_token_fenced_single_shot_keeps_its_handle() -> None:
    offenders = sorted(_discarded_handles_beside_token_bumps() - DISCARDED_HANDLE_ALLOWED)
    assert not offenders, (
        "a token-fenced ThreadManager.single_shot whose handle is discarded stays pending after the token is bumped; "
        "keep the handle and cancel it where the token changes: " + ", ".join(f"{r}:{f}" for r, f in offenders)
    )


def test_discarded_handle_allowlist_has_no_stale_entries() -> None:
    stale = sorted(DISCARDED_HANDLE_ALLOWED - _discarded_handles_beside_token_bumps())
    assert not stale, f"allowlisted but no longer matching: {stale}"


# --- 4. .screen() anywhere in the product, the tests or the tools ----------------------------------------------------
# Everything in ``ui`` (Settings, its popups, the Studio) dies inside a display generation, and a retired generation's
# display windows die after the next generation has bound the same screen wrapper (14 Dec, R-278's residual).
# Tests and tools too (16 Dec): a test's hidden window that was asked owned the wrapper, and its deletion killed it for
# the next test in the same process, an order-dependent red that read as a product defect.
#: The one test that asks on purpose (its negative control).
SCREEN_CALL_ALLOWED = {("tests/test_qtquick_visualizer_roundtrip_lifetime.py", "window")}


def _screen_callers():
    yield from _product_files()
    for directory in ("tests", "tools"):
        for path in sorted((ROOT / directory).rglob("*.py")):
            yield path, path.relative_to(ROOT).as_posix()


def test_no_screen_call_anywhere() -> None:
    offenders = [f"{rel}:{call.lineno}" for path, rel in _screen_callers()
                 for call in _calls(_tree(path), "screen") if not call.args and not call.keywords
                 and (rel, getattr(call.func.value, "id", None)) not in SCREEN_CALL_ALLOWED]
    assert not offenders, (
        "a .screen() call gives the shared QScreen wrapper to the object it was called on, whose deletion kills it for "
        "every other holder (R-278); use ui.widget_screen or a display window's bound_screen: " + ", ".join(offenders))


# The Settings live checks measure lifecycles: a walk that re-parents wrappers creates what they measure (R-270: the
# census's own walk read as ~1,340 retained objects per exit). They walk with ``qobject_descendants`` only.
MEASURING_TOOLS = ("tools/live_check_settings_session.py", "tools/live_check_settings_roundtrip.py")


def test_the_settings_live_checks_never_walk_with_find_children() -> None:
    offenders = [f"{rel}:{call.lineno}" for rel in MEASURING_TOOLS
                 for attr in ("findChildren", "findChild") for call in _calls(_tree(ROOT / rel), attr)]
    assert not offenders, "a measuring walk must not re-parent wrappers (R-270); use qobject_descendants: " + ", ".join(
        offenders)


# --- 5. a default for a private name of the Visualizer's owner -------------------------------------------------------
# What it is asked for by another file it says by a name of its own (``is_settled``). A private one asked with a default
# answers for ever with that default once it is renamed: Edit would have saved in the middle of a change of mode.
#: These say ``owner`` and mean another one.
ANOTHER_OWNER = {
    "core/threading/manager.py": "whoever's delayed call it is: each may say which display generation it belongs to",
    "rendering/widget_descriptors.py": "the Settings dialog whose section was read",
    "tools/godzip_foundry.py": "its own window",
    "widgets/spotify_visualizer/spectrum_solid_hysteresis.py": "the state of Spectrum's bars",
}


def _defaulted_private_names(tree: ast.AST):
    """Each ``getattr(<the Visualizer's owner>, "_name"...)``."""
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and getattr(node.func, "id", "") == "getattr" and len(node.args) > 1):
            continue
        asked, name = node.args[0], getattr(node.args[1], "value", None)
        who = getattr(asked, "attr", getattr(asked, "id", ""))
        if (who in ("owner", "visualizer", "mode_change") and isinstance(name, str) and name.startswith("_")
                and not name.startswith("__")):
            yield node


def test_nobody_asks_the_visualizers_owner_for_a_private_name_with_a_default() -> None:
    asks = re.compile(rb"getattr\([^,]*\b(owner|visualizer|mode_change)\s*,\s*[\"']_")     # a glance before the whole tree
    offenders = {f"{rel}:{node.lineno}" for path, rel in _screen_callers()
                 if rel not in ANOTHER_OWNER and asks.search(path.read_bytes())
                 for node in _defaulted_private_names(_tree(path))}
    assert not offenders, "ask it by a public name, without a default: " + ", ".join(sorted(offenders))
    assert all(any(_defaulted_private_names(_tree(ROOT / rel))) for rel in ANOTHER_OWNER), "one of them no longer asks"


def test_a_private_name_with_a_default_is_seen() -> None:
    """The control: what Edit asked until 2 Jan, and what it asks now."""
    was = ast.parse('phase = getattr(owner, "_mode_transition_phase", "idle") if owner is not None else "idle"')
    assert len(list(_defaulted_private_names(was))) == 1
    assert not list(_defaulted_private_names(ast.parse("settled = owner is None or owner.is_settled")))
