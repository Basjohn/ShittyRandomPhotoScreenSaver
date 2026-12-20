"""The ``native_core`` fixtures fail, never skip, when the core they need does not load: both lanes hold one."""
from __future__ import annotations

import pytest
from _pytest.outcomes import Failed


@pytest.mark.parametrize("name", ["native_core", "native_core_loaded"])
def test_a_core_that_does_not_load_fails_the_fixture(name, monkeypatch) -> None:
    from rendering.quick import bootstrap

    def broken(*args, **kwargs):
        raise RuntimeError("the module is not built")

    monkeypatch.setattr(bootstrap, "native_core", broken)
    import tests.conftest as conftest

    fixture = getattr(conftest, name)
    function = getattr(fixture, "__wrapped__", None) or fixture._get_wrapped_function()
    generator = function()
    with pytest.raises(Failed, match="expected on this lane"):
        next(generator)
