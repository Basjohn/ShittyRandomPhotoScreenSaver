"""``tools/overhead_baseline.py`` compares only what can be compared, and says so."""
import json

import pytest

from tools import overhead_baseline as bench


def _record(**cases):
    return {"commit": "x", "date": "d", "size": "1x1", "renderer": "r", "transitions": cases}


def _native(rel, noise=0.01):
    return {"native_rel": rel, "native_ms": rel, "native_noise": noise}


def test_a_slower_case_is_flagged_and_a_steady_one_is_not(capsys):
    old, new = _record(a=_native(1.0), b=_native(1.0)), _record(a=_native(1.5), b=_native(1.05))
    assert bench.compare(old, new) == 1
    assert "SLOWER" in capsys.readouterr().out


def test_a_noisy_case_is_judged_by_its_own_noise():
    assert bench.compare(_record(a=_native(1.0, 0.4)), _record(a=_native(1.5))) == 0


def test_every_stored_baseline_of_the_old_renderers_is_named_not_comparable(capsys):
    stored = sorted(bench.OUT.glob("*.json"))
    assert stored
    for path in stored:
        old = json.loads(path.read_text(encoding="utf-8"))
        cases = {key: _native(1.0) for key in old.get("transitions", {})} or {"a": _native(1.0)}
        if any("native_rel" in row for row in old.get("transitions", {}).values()):
            continue
        assert bench.compare(old, _record(**cases)) == bench.NOT_COMPARABLE, path.name
        assert "NOTHING COMPARED" in capsys.readouterr().out


def test_a_name_no_transition_has_is_refused():
    with pytest.raises(SystemExit, match="no transition"):
        bench.measure_transitions(None, 1, 1, "extruded_bubble")
