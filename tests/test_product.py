"""Our products are described once, in ``core/product.py``: how one is recognised, that nothing passes for the Screensaver
unsaid, and that no other place compares a product's name (Docs/Contracts.md, "Products")."""
from __future__ import annotations

import ast
from dataclasses import MISSING, fields
from pathlib import Path
import sys

import pytest

from core import product as products
from core.product import DASHBOARD, PLAYER, PRODUCTS, SCREENSAVER, Product, UnknownProduct, current_product, product_named
from core.settings import json_store
from core.settings.default_contract import defaults_profile, get_canonical_default
from core.settings.default_profile_overrides import PROFILE_DEFAULT_OVERRIDES
from core.settings.settings_manager import SettingsManager
from core.settings.storage_paths import resolve_app_data_dir
from tests._products import run_as

ROOT = Path(__file__).resolve().parents[1]
OWNER = ROOT / "core" / "product.py"


# Which product runs -----------------------------------------------------------------------------------------------------
def _started(monkeypatch, program: str, main_file: str | None) -> Product:
    monkeypatch.setattr(sys, "argv", [program, "/s"])
    if main_file is None:
        monkeypatch.delattr(sys.modules["__main__"], "__file__", raising=False)
    else:
        monkeypatch.setattr(sys.modules["__main__"], "__file__", main_file, raising=False)
    return current_product()


@pytest.mark.parametrize("program, main_file, product", [
    (r"F:\repo\main.py", r"F:\repo\main.py", SCREENSAVER),
    (r"F:\repo\main_diagnostic.py", r"F:\repo\main_diagnostic.py", SCREENSAVER),     # a flavour, no product
    (r"C:\Windows\System32\SRPSS_Screensaver.scr", r"C:\dist\main.py", SCREENSAVER),
    (r"C:\Windows\System32\SRPSS_~1.SCR", r"C:\dist\main.py", SCREENSAVER),           # Windows' own short name
    (r"C:\Downloads\photos (1).scr", None, SCREENSAVER),
    (r"F:\venv\pytest\__main__.py", r"F:\venv\pytest\__main__.py", SCREENSAVER),
    ("/home/u/projects/srpss-dashboard/src/main.py", "/home/u/projects/srpss-dashboard/src/main.py", SCREENSAVER),
    (r"C:\ProgramData\SRPSS\SRPSS_RedditHelper.exe", r"C:\dist\reddit_helper_worker.py", SCREENSAVER),
    (r"F:\main_dashboard_old\main.py", r"F:\main_dashboard_old\main.py", SCREENSAVER),   # a folder is no main file
    ("/home/u/main_dashboard.git/main.py", "/home/u/main_dashboard.git/main.py", SCREENSAVER),
    (r"F:\repo\main_dashboard.py", r"F:\repo\main_dashboard.py", DASHBOARD),
    (r"C:\Program Files\SRPSS\SRPSS_Dashboard.exe", r"C:\dist\main_dashboard.py", DASHBOARD),
    (r"C:\Downloads\SRPSS_Dashboard (1).exe", None, DASHBOARD),
    ("/home/u/.local/opt/srpss-dashboard/srpss-dashboard", "/srv/runtime/app", DASHBOARD),
    (r"C:\renamed.exe", r"C:\dist\main_dashboard.pyc", DASHBOARD),
    (r"C:\renamed.exe", "main_dashboard", DASHBOARD),       # once the Dashboard's windows on the Screensaver's settings
    (r"F:\repo\main_player.py", r"F:\repo\main_player.py", PLAYER),
    (r"C:\Users\u\srpss_player_backup.scr", r"C:\dist\main.py", SCREENSAVER),    # a renamed saver is no player
    (r"C:\Downloads\main_player.scr", r"C:\dist\main.py", SCREENSAVER),            # not by our own file's name either
    (r"C:\Downloads\main_player.v2.scr", None, SCREENSAVER),
    ("/home/u/main_player", "/srv/runtime/main.py", SCREENSAVER),
    (r"C:\smp\SRPSS_Dashboard.exe", r"C:\dist\main_dashboard.py", DASHBOARD),
    ("", "", SCREENSAVER),
])
def test_a_product_is_known_by_its_program_and_its_main_file(monkeypatch, program, main_file, product) -> None:
    assert _started(monkeypatch, program, main_file) is product


def test_a_process_without_arguments_or_a_main_module_is_no_error(monkeypatch) -> None:
    monkeypatch.setattr(sys, "argv", [])
    monkeypatch.delitem(sys.modules, "__main__")
    assert current_product() is SCREENSAVER


@pytest.mark.parametrize("program, main_file", [
    (r"F:\repo\main_kiosk.py", r"F:\repo\main_kiosk.py"), (r"C:\SRPSS_Kiosk.exe", r"C:\dist\main_kiosk.py"),
    ("main_kiosk.py", None),
])
def test_an_entry_point_no_product_lists_does_not_pass_for_the_screensaver(monkeypatch, program, main_file) -> None:
    with pytest.raises(UnknownProduct, match="main_kiosk.py"):
        _started(monkeypatch, program, main_file)


def test_every_entry_point_of_ours_belongs_to_one_product() -> None:
    listed = [f"{name}.py" for product in PRODUCTS for name in product.main_files]
    assert sorted(listed) == sorted(path.name for path in ROOT.glob("main*.py"))


# What a product and a profile are -----------------------------------------------------------------------------------------
def test_a_product_answers_every_question_and_shares_nothing_that_is_its_own() -> None:
    assert [field.name for field in fields(Product) if field.default is not MISSING or field.default_factory is not MISSING] == []
    assert set(PROFILE_DEFAULT_OVERRIDES) == {product.name for product in PRODUCTS}
    for own in (lambda product: (product.name, *product.earlier_names),
                lambda product: (product.settings_folder, *product.earlier_settings_folders),
                lambda product: product.main_files):
        said = [word.casefold() for product in PRODUCTS for word in own(product)]
        assert len(said) == len(set(said))


def test_a_name_that_is_no_products_is_a_profile_of_its_own_and_the_log_says_so(tmp_path, caplog) -> None:
    for name in ("Player", "screensaver", "Screensaver_MC", "", None):
        assert product_named(name) is None
    caplog.set_level("INFO")
    path = json_store.determine_storage_path("Player", base_dir=tmp_path)
    assert path == (tmp_path / "SRPSS_profiles" / "Player" / "settings_v3.json").resolve()
    assert "'Player' is no product's profile" in caplog.text
    assert resolve_app_data_dir("Player") != resolve_app_data_dir(SCREENSAVER.name)
    assert len({resolve_app_data_dir(product.name) for product in PRODUCTS}) == 1     # what is no setting is there once
    assert defaults_profile("Player") == SCREENSAVER.name                       # said where the rule stands, once
    caplog.clear()
    for product in PRODUCTS:
        assert json_store.determine_storage_path(product.name, base_dir=tmp_path).parent.name == product.settings_folder
        assert defaults_profile(product.name) == product.name
    assert "no product's profile" not in caplog.text


def test_a_manager_opens_the_running_products_settings_unless_it_names_another_profile(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(json_store, "_default_appdata_dir", lambda: tmp_path)
    for running in PRODUCTS:
        run_as(monkeypatch, running)
        assert SettingsManager().get_application_name() == running.name
        assert SettingsManager(application=DASHBOARD.name).get_application_name() == DASHBOARD.name
        assert SettingsManager(storage_base_dir=tmp_path / "own").get_application_name() == SCREENSAVER.name
    assert get_canonical_default("input.interaction_mode", DASHBOARD.name) is True


# Nobody else compares a product's name ------------------------------------------------------------------------------------
#: Not ``SRPSS``, which is also the data folder of all products, nor the Screensaver's main files, which name no product.
_NAMES = {word for product in PRODUCTS for word in (
    product.name, product.settings_folder, *product.earlier_names, *product.earlier_settings_folders, *product.main_files)
} - {SCREENSAVER.settings_folder, *SCREENSAVER.main_files}
_CONSTANTS = {name for name, value in vars(products).items() if isinstance(value, Product)} | {"DASHBOARD_PROFILE", "NORMAL_PROFILE"}
_FOLDING = {"lower", "casefold", "upper"}
_WORDS = {"startswith", "endswith"}
#: Data under the products' names, and the word by which main.py is told its entry point, for its log.
_DATA = {"core/settings/default_profile_overrides.py"}
_ENTRY_POINT_NAMES = {"main.py": {"main_dashboard"}}


def _says_a_product(node: ast.AST | None, allowed: set[str], *, folded: bool = False) -> bool:
    """Whether an expression is a product's name, or a product: written out, one of several, or by its constant."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        said = {name.casefold() for name in _NAMES} if folded else _NAMES
        return (node.value.casefold() if folded else node.value) in said and node.value not in allowed
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        return any(_says_a_product(item, allowed, folded=folded) for item in node.elts)
    if isinstance(node, ast.Call) and getattr(node.func, "id", "") in {"frozenset", "set", "tuple"}:
        return any(_says_a_product(item, allowed, folded=folded) for item in node.args)
    if isinstance(node, ast.Attribute):
        return node.attr in _CONSTANTS or node.attr == "name" and _says_a_product(node.value, allowed)
    if isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", "")) == "current_product":
        return True
    return isinstance(node, ast.Name) and node.id in _CONSTANTS


def _comparisons_with_a_product(source: str, allowed: set[str] = frozenset()) -> list[int]:
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Compare):
            sides = [node.left, *node.comparators]
            folded = any(isinstance(side, ast.Call) and getattr(side.func, "attr", "") in _FOLDING for side in sides)
            hit = any(_says_a_product(side, allowed, folded=folded) for side in sides)
        elif isinstance(node, ast.Call) and getattr(node.func, "attr", "") in _WORDS:
            hit = any(_says_a_product(item, allowed) for item in node.args)
        elif isinstance(node, ast.Dict):                                        # a table beside the description
            hit = any(_says_a_product(key, allowed) for key in node.keys)
        elif isinstance(node, ast.MatchValue):
            hit = _says_a_product(node.value, allowed)
        else:
            hit = False
        if hit:
            found.append(node.lineno)
    return found


def _product_code() -> list[Path]:
    folders = ("core", "engine", "helpers", "rendering", "smp", "sources", "ui", "utils", "weather", "widgets")
    return [*ROOT.glob("*.py"), *(path for folder in folders for path in (ROOT / folder).rglob("*.py"))]


def test_no_other_place_compares_a_products_name() -> None:
    """Ask for what you mean (``current_product().stays_after_link``); a new question is a new field of ``Product``."""
    offenders = []
    for path in _product_code():
        name = path.relative_to(ROOT).as_posix()
        if path != OWNER and name not in _DATA:
            offenders += [f"{name}:{line}" for line in _comparisons_with_a_product(
                path.read_text(encoding="utf-8"), _ENTRY_POINT_NAMES.get(name, frozenset()))]
    assert offenders == []


@pytest.mark.parametrize("fault", [
    'if name == "Dashboard": pass', 'if "Screensaver" != name: pass', 'if name in ("Screensaver", "Dashboard"): pass',
    'if name in frozenset({"Dashboard"}): pass', 'if name.lower() == "dashboard": pass', 'if name.startswith("SRPSS_Dashboard"): pass',
    'folder = {"Dashboard": "SRPSS_Dashboard"}[name]', 'if current_product() is DASHBOARD: pass',
    'if current_product().name == name: pass', 'if name == product.DASHBOARD.name: pass', 'if name == DASHBOARD_PROFILE: pass',
    'match name:\n    case "Dashboard": pass', 'if stored == "Screensaver_MC": pass', 'if main_file == "main_dashboard": pass',
])
def test_the_guard_sees_a_comparison_however_it_is_written(fault) -> None:
    assert _comparisons_with_a_product(fault) != []


@pytest.mark.parametrize("fine", [
    'if current_product().stays_after_link: pass', 'RunningApps(current_product().name)', 'apps.is_running(SCREENSAVER.name)',
    'if "dashboard" not in result: pass', 'label = "Dashboard"', 'if product.name == other: pass',
])
def test_the_guard_leaves_the_right_question_alone(fine) -> None:
    assert _comparisons_with_a_product(fine) == []


# What the link helper takes along -----------------------------------------------------------------------------------------
def test_the_description_imports_nothing_but_the_standard_library() -> None:
    """The link helper is frozen into a program of its own with it."""
    taken = {name.split(".")[0] for node in ast.walk(ast.parse(OWNER.read_text(encoding="utf-8")))
             for name in ([alias.name for alias in node.names] if isinstance(node, ast.Import)
                          else [node.module] if isinstance(node, ast.ImportFrom) else [])}
    assert taken <= set(sys.stdlib_module_names)
