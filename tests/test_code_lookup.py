"""``tools/code_lookup.py``: one call gives a name's definition, what it calls, its uses, tests and docs; a path gives an
outline. On a throwaway repository, so nothing here depends on this repo's own names."""
from __future__ import annotations

import subprocess

import pytest

from tools import code_lookup

FILES = {
    "core/shape.py": '''"""Shapes."""
LIMIT = 3


def measure(value):
    """How big it is."""
    return value * LIMIT


class Shape:
    """A shape."""

    def area(self, scale):
        return measure(scale)

    @property
    def wide(self):
        return self.area(2) > 1
''',
    "core/use.py": '''from core.shape import Shape, measure


def total(shapes):
    area = 0                                  # the plain word, not the method
    return sum(s.area(1) for s in shapes) + measure(area)
''',
    "tests/test_shape.py": "from core.shape import measure\n\n\ndef test_measure():\n    assert measure(1) == 3\n",
    "native/pack.cpp": "#include <x>\nint packSize(int count)\n{\n    if (count) {\n        return 2;\n    }\n    return 1;\n}\n"
                       "int twice() { return packSize(2); }\n",
    "shaders/land.py": 'LAND = """\nfloat landHeight(vec2 p) {\n    return p.x;\n}\nfloat land(vec2 p) { return landHeight(p); }\n"""\n',
    "Docs/Shape.md": "# Shape\n\n`measure` says how big it is.\n",
}


@pytest.fixture()
def repo(tmp_path):
    for name, text in FILES.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    return tmp_path


def _look(repo, name, body=70, uses=24):
    return "\n".join(code_lookup.lookup(repo, name, body, uses))


def test_a_function_comes_with_its_source_its_uses_its_tests_and_its_docs(repo):
    said = _look(repo, "measure")
    assert "DEFINED core/shape.py:5-7" in said and "return value * LIMIT" in said
    uses, tests = said.split("USES")[1].split("TESTS")
    assert "core/use.py:6  [total]" in uses and "core/shape.py:14  [Shape.area]" in uses
    assert "tests/test_shape.py:5" in tests and "Docs/Shape.md:3" in tests.split("DOCS")[1]
    assert "IMPORTED BY (2)" in said


def test_a_method_shows_what_it_calls_and_only_where_it_is_used_as_a_member(repo):
    said = _look(repo, "Shape.area")
    assert "DEFINED core/shape.py:13-14  Shape.area" in said
    assert "core/shape.py:5  def measure(value):" in said.split("CALLS")[1].split("USES")[0]
    assert "core/use.py:6" in said and "core/use.py:5" not in said


def test_a_constant_and_a_decorated_member_are_definitions(repo):
    assert "DEFINED core/shape.py:2-2  LIMIT" in _look(repo, "LIMIT")
    assert "DEFINED core/shape.py:16-18  Shape.wide" in _look(repo, "wide")


def test_native_code_and_shaders_inside_python_are_found_whole(repo):
    native = _look(repo, "packSize")
    assert "DEFINED native/pack.cpp:2-8" in native and "native/pack.cpp:9" in native.split("USES")[1]
    land = _look(repo, "landHeight")
    assert "DEFINED shaders/land.py:2-4" in land and "shaders/land.py:5" in land.split("USES")[1]


def test_a_long_definition_says_how_to_see_the_rest_and_a_long_class_gives_its_outline(repo):
    (repo / "core/long.py").write_text("def long_one():\n" + "    x = 1\n" * 90, encoding="utf-8")
    assert "... to line 91" in _look(repo, "long_one", body=10)
    said = _look(repo, "Shape", body=4)
    assert "def area(self, scale):" in said and "return self.area(2) > 1" not in said


def test_a_path_gives_an_outline_and_not_the_file(repo):
    said = "\n".join(code_lookup.outline(repo, repo / "core/shape.py"))
    assert "5-7  def measure(value):  # How big it is." in said and "return value" not in said


def test_an_unknown_name_says_so(repo):
    assert "not found" in _look(repo, "nowhere_at_all")
