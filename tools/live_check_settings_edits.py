"""Edits during a Settings session, and their gates (``--settings-session edit=NAME[+NAME]``, ``expect=live|close-apply|
rebuild``; driver: ``tools/live_check_settings_session.py``).

The session driver opens the real Settings dialog; this module is what it does INSIDE the open session when the spec
names edits, and how the recorded cycle is judged.

**The edits** (``EDIT_NAMES``): each is a planner that reads the real ``SettingsManager``, derives ONE new value from the
STORED one (a toggle, a nudge, another option: never a preset, a default or a theme value) and ``make_edit`` writes it
through the manager's normal ``set`` (one committed change set) and states what it did (key, old, new, the keys the
store's observer saw, the store revisions it moved). ``revert`` is not a write: it calls the product's
``engine.settings_session.revert_session`` for the open session.

* ``family``: the ``color`` leaf of the first enabled ordinary family (clock, media, weather, reddit, gmail).
* ``chrome``: ``widgets.global.widget_opacity_adjust`` (a global card chrome value; the border width when absent).
* ``dimming``: ``accessibility.dimming.opacity``.
* ``look``: a float look leaf of the CURRENT Visualizer mode (``widgets.spotify_visualizer.mode``).
* ``otherlook``: the same for another registered mode.
* ``mode``: another admitted mode written to ``widgets.spotify_visualizer.mode``.
* ``modepill``: the operator's own path (8 Dec: "select another visualizer while in settings ... make sure it loads into
  the correct mode and geometry placement"): the dialog visits the Visualizers tab (its entry rule runs), the entry page
  and preset row are recorded against the stored mode and preset, and another admitted mode's pill is clicked. The
  click writes nothing (looking at a page chooses nothing); the close on that page stores the mode. Gates
  ``entry_view`` (the visit opened the stored mode's page on its stored preset; a later cycle's stored mode is the
  earlier cycle's choice) and ``placement`` (after the close the Visualizer runs on the same display with the same card
  geometry as before the session), beside ``close``'s renewed-mode check.
* ``unknown``: a boolean leaf of the Clock section that has a runtime consumer and that the live classifier does not name
  (chosen by asking ``engine.settings_live_apply.classify_changes`` and ``keys_needing_runtime_rebuild`` themselves).
* ``revert``: always last, whatever its place in the spec.

**The gates** (``analyse_edit_session``), per completed cycle, each ``pass`` / ``fail`` / ``not_proven`` (a gate that
cannot be evaluated is "not proven" and fails the run, it never passes):

* ``edits_made``: every named edit wrote exactly one change (value moved, one store revision, an error is a failure).
* ``while_open``: after the drain, family and dimming edits are presented by the session (``presented`` and not
  outstanding, ``live_applies`` at least one, no ``live_failed``); look, otherlook and unknown edits are NOT (held in
  ``live_outstanding``, no apply for them); chrome is recorded as ``applied``, ``failed`` (the apply refused, the close
  rebuilds) or ``held``, never asserted.
* ``visualizer_parked``: no unpaused edge (``DisplayManager.apply_pause_state``) and no activation request while the dialog is open,
  and the frame trace shows no Visualizer work in the open window (``_gate_visualizer_park``).
* ``revert`` (only with ``revert``): the product's revert reported success with nothing unrestored, the drain after it
  left nothing outstanding and no apply failed.
* ``close``: the close decision and the identities against ``expect`` (below).
* ``stills``: a still taken while open after the drain and one after the close, read back and saved (``still=0`` skips).
  A SAVED-ONLY gate: each still is a readback of the Visualizer scene alone, with no widget and no dimming in it, so a
  pass proves a file was written and nothing about what a widget or dimming edit shows. The pixel proof of those is
  ``tests/test_settings_live_pixels_l2.py`` (a composed display, offscreen).

Every kept close is the gentle partial rebuild (operator, 6 Dec): the compositor's identities and the generation are
kept, the Visualizer owner is a new one admitted from the store, and nothing is activated on an owner at the close.
``expect=live`` and ``expect=close-apply`` both judge that; ``close-apply`` with ``mode`` also requires the renewed
owner to run the edited mode. ``expect=rebuild``: decision rebuild with the edited key among its reasons and the
generation replaced. A cycle with ``revert`` is judged as ``live`` whatever ``expect`` says.
"""
from __future__ import annotations

from typing import Any

EDIT_NAMES = ("family", "chrome", "dimming", "look", "otherlook", "capability", "mode", "modepill", "unknown", "revert")
EDIT_EXPECTS = ("live", "close-apply", "rebuild")
LIVE_NAMES = frozenset({"family", "chrome", "dimming"})
HELD_NAMES = frozenset({"look", "otherlook", "capability", "mode", "modepill", "unknown"})
#: How long the runner waits (``_later``) for the queued drain after the edits and after the revert.
DEFAULT_DRAIN_MS = 400

_FAMILY_ORDER = ("clock", "media", "weather", "reddit", "gmail")
_CHROME_KEYS = (("widgets.global.widget_opacity_adjust", None, 0.1), ("widgets.global.card_border_width_px", (0, 12), 1))
_VISUALIZER = "widgets.spotify_visualizer"
_UNKNOWN_SECTION = "widgets.clock"


class EditUnavailable(Exception):
    """The edit cannot be made on this profile (no enabled family, no suitable leaf); the cycle records it as an error."""


# -- spec ----------------------------------------------------------------------------------------------------------------

def parse_edit_names(text: str) -> list[str]:
    """``family+chrome+revert`` -> ``["family", "chrome", "revert"]`` (``revert`` moved last, no repeats)."""
    names: list[str] = []
    for part in str(text or "").split("+"):
        name = part.strip()
        if not name:
            continue
        if name not in EDIT_NAMES:
            raise ValueError(f"--settings-session edit takes {'+'.join(EDIT_NAMES)}, got {name!r}")
        if name in names:
            raise ValueError(f"--settings-session edit names {name!r} twice")
        names.append(name)
    if "revert" in names:
        names.remove("revert")
        names.append("revert")
    return names


def check_edit_spec(spec: dict) -> None:
    """The edits and ``expect`` must agree (the spec is one cycle script: it either proves one outcome or is refused)."""
    names = parse_edit_names(spec.get("edit", ""))
    expect = spec.get("expect")
    if expect in EDIT_EXPECTS and not names:
        raise ValueError(f"--settings-session expect={expect} needs edit=NAME[+NAME] ({'+'.join(EDIT_NAMES)})")
    if not names:
        return
    if expect not in EDIT_EXPECTS:
        raise ValueError(f"--settings-session edit needs expect={'|'.join(EDIT_EXPECTS)}, not {expect!r}")
    if spec.get("negative"):
        raise ValueError("--settings-session edit cannot be combined with negative=")
    if int(spec.get("exit", 0) or 0) or spec.get("variant") or int(spec.get("control", 0) or 0):
        raise ValueError("--settings-session edit cannot be combined with exit, variant or control")
    if names == ["revert"]:
        raise ValueError("--settings-session edit=revert needs another edit to revert")
    others = [name for name in names if name != "revert"]
    if "unknown" in others and len(others) > 1:
        raise ValueError("--settings-session edit=unknown stands alone (it blocks every later edit); only revert may follow")
    reverted = "revert" in names
    if expect == "live" and not reverted and any(name in HELD_NAMES for name in others):
        raise ValueError("--settings-session expect=live takes family, chrome, dimming (look, otherlook, mode, capability, unknown "
                         "need expect=close-apply or rebuild, or a revert)")
    if expect == "close-apply" and not reverted and (not others or any(name not in {"look", "otherlook", "mode", "modepill", "capability"} for name in others)):
        raise ValueError("--settings-session expect=close-apply takes look, otherlook, mode, modepill and capability")
    if expect == "rebuild" and (reverted or others != ["unknown"]):
        raise ValueError("--settings-session expect=rebuild takes edit=unknown alone")


# -- values --------------------------------------------------------------------------------------------------------------

def derive_value(old: Any, *, options=None, bounds=None, delta=None) -> Any:
    """A new value from the stored one: bool toggled; a colour (a list of numbers) with its first channel moved by 40 modulo
    256; a number moved by ``delta`` (1 for an int, 0.1 for a float) up, or down when that leaves ``bounds``; a string
    replaced by the next of ``options``. Raises ``EditUnavailable`` for anything else."""
    if isinstance(old, bool):
        return not old
    if isinstance(old, (list, tuple)) and old and all(isinstance(c, (int, float)) and not isinstance(c, bool) for c in old):
        moved = list(old)
        first = moved[0]
        moved[0] = (int(first) + 40) % 256 if isinstance(first, int) else round((float(first) + 0.4) % 1.0, 3)
        return moved
    if isinstance(old, (int, float)):
        step = delta if delta is not None else (1 if isinstance(old, int) else 0.1)
        up, down = old + step, old - step
        low, high = bounds if bounds else (None, None)
        value = up if (high is None or up <= high) else down
        if low is not None and value < low:
            value = up
        return round(value, 4) if isinstance(old, float) else int(value)
    if isinstance(old, str) and options:
        others = [option for option in options if option != old]
        if others:
            return others[0]
    raise EditUnavailable(f"no way to derive a new value from {old!r}")


def _read(manager, key: str, default=None):
    try:
        return manager.get(key, default)
    except Exception:
        return default


def _section(manager, key: str) -> dict:
    """The stored section over the canonical one (a profile written by an older build may lack leaves)."""
    from core.settings.default_contract import require_canonical_default

    stored = _read(manager, key, None)
    return {**dict(require_canonical_default(key)), **(dict(stored) if isinstance(stored, dict) else {})}


def _plan(key: str, old: Any, new: Any, note: str) -> dict:
    return {"key": key, "old": old, "new": new, "note": note}


def plan_family(manager) -> dict:
    for family in _FAMILY_ORDER:
        enabled = _read(manager, f"widgets.{family}.enabled", None)
        colour = _read(manager, f"widgets.{family}.color", None)
        if enabled is True and isinstance(colour, (list, tuple)) and len(colour) >= 3:
            key = f"widgets.{family}.color"
            return _plan(key, list(colour), derive_value(list(colour)), f"{family} colour (an enabled ordinary family)")
    raise EditUnavailable("no enabled ordinary family with a colour leaf")


def plan_chrome(manager) -> dict:
    for key, bounds, delta in _CHROME_KEYS:
        old = _read(manager, key, None)
        if isinstance(old, (int, float)) and not isinstance(old, bool):
            return _plan(key, old, derive_value(old, bounds=bounds, delta=delta), "global card chrome value")
    raise EditUnavailable("no global chrome leaf readable")


def plan_dimming(manager) -> dict:
    key = "accessibility.dimming.opacity"
    old = _read(manager, key, None)
    if not isinstance(old, (int, float)) or isinstance(old, bool):
        raise EditUnavailable("accessibility.dimming.opacity is not readable")
    return _plan(key, old, derive_value(old, bounds=(0, 100), delta=10), "dimming")


def _registered_modes() -> list[str]:
    from core.settings.visualizer_mode_registry import iter_all_visualizer_mode_descriptors

    return [str(descriptor.mode_id) for descriptor in iter_all_visualizer_mode_descriptors()]


def _look_leaf(manager, mode_id: str, exclude_mode: str | None = None) -> dict | None:
    from engine.settings_live_apply import visualizer_leaf_belongs_to_mode

    section = _section(manager, _VISUALIZER)
    candidates = []
    for leaf in sorted(section):
        value = section[leaf]
        if isinstance(value, bool) or not isinstance(value, float):
            continue
        if not visualizer_leaf_belongs_to_mode(leaf, mode_id):
            continue
        if exclude_mode and visualizer_leaf_belongs_to_mode(leaf, exclude_mode):
            continue
        candidates.append((0 if 0.0 <= value < 1.0 else 1, leaf, value))
    if not candidates:
        return None
    _rank, leaf, value = sorted(candidates)[0]
    new = derive_value(value, bounds=(0.0, 1.0) if 0.0 <= value <= 1.0 else None, delta=0.1)
    return _plan(f"{_VISUALIZER}.{leaf}", value, new, f"look leaf of mode {mode_id}")


def plan_look(manager) -> dict:
    mode = _read(manager, f"{_VISUALIZER}.mode", None)
    if not isinstance(mode, str) or not mode:
        raise EditUnavailable("the current Visualizer mode is not readable")
    plan = _look_leaf(manager, mode)
    if plan is None:
        raise EditUnavailable(f"mode {mode} has no float look leaf")
    plan["note"] += " (the current mode)"
    plan["mode"] = mode
    return plan


def plan_otherlook(manager) -> dict:
    current = _read(manager, f"{_VISUALIZER}.mode", None)
    for mode in _registered_modes():
        if mode == current:
            continue
        plan = _look_leaf(manager, mode, exclude_mode=str(current) if current else None)
        if plan is not None:
            plan["note"] += f" (not the current mode {current})"
            plan["mode"] = mode
            return plan
    raise EditUnavailable("no other registered mode has a float look leaf")


def plan_unknown(manager) -> dict:
    from core.settings.session_changes import keys_needing_runtime_rebuild
    from engine.settings_live_apply import FAMILY_LEAVES, classify_changes

    if not keys_needing_runtime_rebuild([_UNKNOWN_SECTION]):
        raise EditUnavailable(f"{_UNKNOWN_SECTION} has no runtime consumer for the session to count")
    section = _section(manager, _UNKNOWN_SECTION)
    for leaf in sorted(section):
        value = section[leaf]
        if not isinstance(value, bool) or leaf in FAMILY_LEAVES or leaf == "enabled":
            continue
        moved = {**section, leaf: not value}
        plan, _why = classify_changes({_UNKNOWN_SECTION: (section, moved)})
        if plan is None:
            return _plan(f"{_UNKNOWN_SECTION}.{leaf}", value, not value,
                         "a Clock content leaf: a runtime consumer the live classifier does not name")
    raise EditUnavailable("no Clock leaf is both consumed at runtime and unknown to the live classifier")


def plan_capability(manager) -> dict:
    key = "widgets.family_activation.clocks"
    old = _read(manager, key, None)
    if not isinstance(old, bool):
        raise EditUnavailable(f"{key} is not a readable boolean")
    return _plan(key, old, not old, "canonical Clocks family capability")


def plan_mode(manager) -> dict:
    from core.settings.visualizer_mode_registry import resolve_admissible_enabled_modes, is_mode_available_on_backend

    key = f"{_VISUALIZER}.mode"
    old = _read(manager, key, None)
    activation = _read(manager, f"{_VISUALIZER}.mode_activation", None)
    for mode in resolve_admissible_enabled_modes(activation):
        if mode != old and is_mode_available_on_backend(mode):
            return {**_plan(key, old, mode, "another admitted mode on the active renderer backend"), "mode": mode}
    raise EditUnavailable("no other admitted Visualizer mode has a renderer on the active backend")


PLANNERS = {"family": plan_family, "chrome": plan_chrome, "dimming": plan_dimming, "look": plan_look,
            "otherlook": plan_otherlook, "capability": plan_capability, "mode": plan_mode, "unknown": plan_unknown}


def make_edit(name: str, manager) -> dict:
    """Make the named edit through ``manager.set`` and say what happened. Never raises: an edit that cannot be made, or a
    write that does not move the stored value, is in the record (``error`` / ``changed`` False)."""
    record: dict = {"name": name}
    try:
        plan = PLANNERS[name](manager)
    except EditUnavailable as exc:
        record["error"] = str(exc)
        return record
    except Exception as exc:                                  # pragma: no cover - a planner bug is a failed edit
        record["error"] = f"{type(exc).__name__}: {exc}"
        return record
    record.update(plan)
    seen: list[list[str]] = []
    remove = None
    try:
        observe = getattr(manager, "observe_store_changes", None)
        remove = observe(lambda keys, _previous=None: seen.append(sorted(str(k) for k in keys))) if callable(observe) else None
        marker = getattr(manager, "_store_state_revision", lambda: None)()
        manager.set(plan["key"], plan["new"])
        after = getattr(manager, "_store_state_revision", lambda: None)()
    except Exception as exc:
        record["error"] = f"the write failed: {type(exc).__name__}: {exc}"
        return record
    finally:
        if callable(remove):
            remove()
    from core.settings.stored_values import same_stored_value

    stored = _read(manager, plan["key"], None)
    record["stored_after"] = stored
    record["changed"] = not same_stored_value(plan["old"], stored)
    record["observed_keys"] = sorted({key for keys in seen for key in keys})
    record["write_batches"] = len(seen)
    record["revisions_moved"] = (after[0] - marker[0]) if marker is not None and after is not None else None
    return record


def _stored_preset(manager, mode_id: str) -> int | None:
    from core.settings.visualizer_preset_indices import resolve_preset_index_from_mapping

    try:
        return int(resolve_preset_index_from_mapping(mode_id, _section(manager, _VISUALIZER)))
    except Exception:
        return None


def make_pill_edit(dialog, manager, prefer: str = "") -> dict:
    """``modepill``: the Visualizers tab's real visit, its entry view recorded, then another admitted mode's pill clicked
    (``looked``: its page shows and nothing of the Visualizers was written; the close on that page stores the mode):
    ``prefer`` (``pill=MODE``) when given, else the first. Never raises; what could not be done is the record's
    ``error``."""
    from core.settings.stored_values import same_stored_value
    from core.settings.visualizer_mode_registry import is_mode_available_on_backend

    key = f"{_VISUALIZER}.mode"
    record: dict = {"name": "modepill", "key": key}
    if dialog is None:
        record["error"] = "no open Settings dialog to visit"
        return record
    seen: list[list[str]] = []
    remove = None
    try:
        old = _read(manager, key, None)
        index = dialog._tab_index_for_key("visualizers")
        dialog._switch_tab(index)                                # a visit: the tab's entry rule chooses its page
        tab = dialog.visualizers_tab
        view = tab.get_view_state()
        shown = str(view.get("mode_id") or "")
        slider = tab._get_visualizer_preset_slider(shown) if shown else None
        record["entry"] = {"stored_mode": old, "stored_preset": _stored_preset(manager, str(old)),
                           "view": dict(view), "preset_row": slider.preset_index() if slider is not None else None}
        choices = [mode for mode in tab._mode_pills if mode != old and mode in tab._vis_body_host.enabled_modes
                   and mode not in tab._modes_without_renderer and is_mode_available_on_backend(mode)]
        if not choices:
            record["error"] = "no other admitted Visualizer mode has a pill and a renderer"
            return record
        if prefer and prefer not in choices:
            record["error"] = f"pill={prefer} is not another admitted Visualizer mode with a pill and a renderer"
            return record
        target = prefer or choices[0]
        record.update(old=old, new=target, mode=target, note="the Visualizers tab's pill (stored at the close)")
        observe = getattr(manager, "observe_store_changes", None)
        remove = observe(lambda keys, _previous=None: seen.append(sorted(str(k) for k in keys))) if callable(observe) else None
        tab._mode_pills[target].click()
        tab.flush_pending_changes()
        record["view_after"] = tab.get_view_state()
    except Exception as exc:
        record["error"] = f"{type(exc).__name__}: {exc}"
        return record
    finally:
        if callable(remove):
            remove()
    record["stored_after"] = _read(manager, key, None)
    record["observed_keys"] = sorted({k for keys in seen for k in keys})
    record["looked"] = (record["view_after"] == {"page": "mode", "mode_id": target}
                        and same_stored_value(record["old"], record["stored_after"])
                        and not any(k.startswith(("widgets", "visualizer_custom_presets")) for k in record["observed_keys"]))
    return record


def revert_edit(engine) -> dict:
    """The product's revert for the open session (``engine.settings_session.revert_session``), as a record."""
    record: dict = {"name": "revert"}
    try:
        from engine.settings_session import revert_session

        result = revert_session(engine)
        record.update(reverted=bool(result.reverted), reason=str(result.reason), unrestored=list(result.unrestored))
    except Exception as exc:
        record["error"] = f"{type(exc).__name__}: {exc}"
    return record


# -- what the session looks like ----------------------------------------------------------------------------------------

def session_view(engine) -> dict:
    """The open session's per-edit bookkeeping (``engine/settings_session.py``, ``engine/settings_live_edit.py``) as plain data."""
    session = getattr(engine, "_settings_session", None)
    if session is None:
        return {"session": None}
    blocked = getattr(session, "live_blocked", None)
    return {"session": True, "state": str(getattr(session, "state", "")), "live_applies": int(getattr(session, "live_applies", 0)),
            "live_failed": str(getattr(session, "live_failed", "")), "live_disabled": str(getattr(session, "live_disabled", "")),
            "presented": sorted(str(k) for k in getattr(session, "presented", {})),
            "outstanding": sorted(str(k) for k in getattr(session, "live_outstanding", ())),
            "blocked": blocked[0] if blocked else None,
            "journal": sorted(str(k) for k in getattr(session, "journal", {})),
            "revert_blocker": str(getattr(session, "revert_blocker", ""))}


def _covers(change_key: str, edit: dict) -> bool:
    keys = list(edit.get("observed_keys") or ()) or [edit.get("key", "")]
    return any(change_key == key or key.startswith(change_key + ".") or change_key.startswith(key + ".") for key in keys)


def edit_state(view: dict, edit: dict) -> str:
    """Where one edit stands in a session view: ``presented`` (the display shows it), ``held`` (outstanding), ``failed``
    (a live apply failed or the per-edit path stopped), or ``unknown`` (the session records nothing for it)."""
    if not view or not view.get("session"):
        return "unknown"
    if view.get("live_failed"):
        return "failed"                  # the display may hold part of a failed apply; the close rebuilds
    if any(_covers(key, edit) for key in view.get("outstanding", ())):
        return "held"
    if any(_covers(key, edit) for key in view.get("presented", ())):
        return "presented"
    return "unknown"


# -- judging -------------------------------------------------------------------------------------------------------------

PASS, FAIL, NOT_PROVEN = "pass", "fail", "not_proven"


class _Gates:
    """Collects ``(gate, cycle, status, evidence)``; the verdict of a gate is the worst of its rows."""

    def __init__(self) -> None:
        self.rows: list[tuple[str, int | None, str, str]] = []

    def add(self, gate: str, cycle: int | None, status: str, evidence: str) -> None:
        self.rows.append((gate, cycle, status, evidence))

    def verdicts(self) -> dict:
        result: dict = {}
        for gate, cycle, status, evidence in self.rows:
            entry = result.setdefault(gate, {"status": PASS, "evidence": []})
            entry["evidence"].append({"cycle": cycle, "status": status, "detail": evidence})
            if status == FAIL or (status == NOT_PROVEN and entry["status"] != FAIL):
                entry["status"] = status
        return result

    def failures(self) -> list[str]:
        prefix = {FAIL: "FAIL", NOT_PROVEN: "NOT PROVEN"}
        return [f"{prefix[status]} {gate}" + (f" cycle {cycle}" if cycle is not None else "") + f": {evidence}"
                for gate, cycle, status, evidence in self.rows if status in prefix]


def _chrome_outcome(view: dict, edit: dict) -> str:
    state = edit_state(view, edit)
    return {"presented": "applied", "failed": "failed (the apply refused; the close rebuilds)",
            "held": "held (for the close)"}.get(state, "unknown")


def _judge_edits_made(gates: _Gates, index: int, record: dict) -> bool:
    made = record.get("made") or []
    names = record.get("names") or []
    wanted = [name for name in names if name != "revert"]
    if [m.get("name") for m in made] != wanted:
        gates.add("edits_made", index, NOT_PROVEN, f"edits made {[m.get('name') for m in made]} for the script {wanted}")
        return False
    ok = True
    for edit in made:
        if edit.get("error"):
            gates.add("edits_made", index, FAIL, f"{edit['name']}: {edit['error']}")
            ok = False
        elif edit["name"] == "modepill":
            looked = bool(edit.get("looked"))
            gates.add("edits_made", index, PASS if looked else FAIL, f"modepill: {edit.get('new')!r} clicked over "
                      f"{edit.get('old')!r}, page {edit.get('view_after')}, stored {edit.get('stored_after')!r}, written "
                      f"{edit.get('observed_keys')}" + ("" if looked else ": the click must show the page and write nothing"))
            ok = ok and looked
        elif not edit.get("changed"):
            gates.add("edits_made", index, FAIL, f"{edit['name']}: the stored value did not move ({edit.get('key')}: "
                                                 f"{edit.get('old')!r} written {edit.get('new')!r}, stored {edit.get('stored_after')!r})")
            ok = False
        elif edit.get("revisions_moved") not in (1, None) or edit.get("write_batches") not in (1, None):
            gates.add("edits_made", index, FAIL, f"{edit['name']}: not one change set (revisions {edit.get('revisions_moved')}, "
                                                 f"observer batches {edit.get('write_batches')})")
            ok = False
        else:
            gates.add("edits_made", index, PASS, f"{edit['name']} {edit['key']}: {edit['old']!r} -> {edit['new']!r}")
    return ok


def _judge_while_open(gates: _Gates, index: int, record: dict) -> dict:
    """Judge the view after the drain; returns ``{"chrome": outcome or None}`` for the close judgement."""
    view = record.get("after_drain") or {}
    made = [m for m in (record.get("made") or []) if not m.get("error")]
    chrome = None
    if not view.get("session"):
        gates.add("while_open", index, NOT_PROVEN, "no session view was recorded after the drain")
        return {"chrome": None}
    live_edits = [m for m in made if m["name"] in LIVE_NAMES - {"chrome"}]
    for edit in made:
        state = edit_state(view, edit)
        name = edit["name"]
        if name == "chrome":
            chrome = _chrome_outcome(view, edit)
            gates.add("while_open", index, NOT_PROVEN if state == "unknown" else PASS,
                      f"chrome {edit['key']}: {chrome} (live_applies {view.get('live_applies')}, live_failed "
                      f"{view.get('live_failed')!r})")
        elif name in LIVE_NAMES:
            if state == "presented" and view.get("live_applies", 0) >= 1:
                gates.add("while_open", index, PASS, f"{name} {edit['key']} presented live (live_applies {view['live_applies']})")
            elif state in ("held", "failed"):
                gates.add("while_open", index, FAIL, f"{name} {edit['key']} was {state} instead of applied while open "
                                                     f"(live_failed {view.get('live_failed')!r}, outstanding {view.get('outstanding')})")
            else:
                gates.add("while_open", index, NOT_PROVEN, f"{name}: the session records neither a presented nor a held key "
                                                           f"(the drain did not run?) {view.get('presented')}")
        elif name == "modepill":                                 # nothing was written, so nothing may stand for it
            if state == "unknown" or (state == "held" and len(made) > 1):
                gates.add("while_open", index, PASS, "modepill: the session has nothing to hold for a page that is looked at")
            else:
                gates.add("while_open", index, FAIL, f"modepill: {edit['key']} was {state} while the dialog was open")
        else:                                                    # look, otherlook, unknown
            if state == "held":
                gates.add("while_open", index, PASS, f"{name} {edit['key']} held, nothing applied for it")
            elif state == "presented":
                gates.add("while_open", index, FAIL, f"{name} {edit['key']} was applied while the dialog was open")
            elif state == "failed":
                gates.add("while_open", index, FAIL, f"{name}: a live apply failed ({view.get('live_failed')!r})")
            else:
                gates.add("while_open", index, NOT_PROVEN, f"{name}: the session records nothing for {edit['key']} "
                                                           f"(outstanding {view.get('outstanding')})")
    if made and not live_edits and not any(m["name"] == "chrome" for m in made) and view.get("live_applies", 0) != 0:
        gates.add("while_open", index, FAIL, f"live_applies is {view['live_applies']} with only held edits")
    return {"chrome": chrome}


def _judge_parked(gates: _Gates, index: int, record: dict) -> None:
    parks = [c for c in (record.get("park_calls") or []) if c.get("phase") == "open" and c.get("parked") is False]
    acts = [c for c in (record.get("activation_calls") or []) if c.get("phase") == "open"]
    if record.get("park_calls") is None:
        gates.add("visualizer_parked", index, NOT_PROVEN, "no park calls were recorded (the driver's observer was not installed)")
    elif parks or acts:
        gates.add("visualizer_parked", index, FAIL, f"the Visualizer was unparked ({len(parks)}) or activated ({len(acts)}) while open")
    else:
        gates.add("visualizer_parked", index, PASS, f"no unpark and no activation while open ({len(record['park_calls'])} park call(s))")


def _judge_revert(gates: _Gates, index: int, record: dict, chrome: str | None) -> None:
    revert = record.get("revert")
    after = record.get("after_revert") or {}
    if revert is None or not after.get("session"):
        gates.add("revert", index, NOT_PROVEN, "the revert or the session view after its drain was not recorded")
        return
    problems = []
    if revert.get("error"):
        problems.append(f"the revert raised {revert['error']}")
    elif not revert.get("reverted"):
        problems.append(f"the revert refused: {revert.get('reason')!r}")
    if revert.get("unrestored"):
        problems.append(f"unrestored {revert['unrestored']}")
    stopped = bool(chrome and chrome.startswith("failed"))       # the per-edit path ended earlier: the close rebuilds
    if after.get("outstanding") and not stopped:
        problems.append(f"still outstanding after the revert's drain {after['outstanding']}")
    if after.get("live_failed") and not stopped:
        problems.append(f"a live apply failed ({after['live_failed']!r})")
    if problems:
        gates.add("revert", index, FAIL, "; ".join(problems))
    else:
        gates.add("revert", index, PASS, f"reverted, nothing outstanding (live_applies {after.get('live_applies')})")


def _generation(snapshot: dict) -> Any:
    return (snapshot.get("counters") or {}).get("engine_runtime_generation")


def _judge_close(gates: _Gates, index: int, cycle: dict, record: dict, expect: str, chrome: str | None) -> None:
    from tools.live_check_settings_session import identities_equal, visualizer_renewed

    decision = cycle.get("close_decision")
    if not decision:
        gates.add("close", index, NOT_PROVEN, "no close decision was recorded")
        return
    before, after = cycle["before"], cycle["after"]
    same, differences = identities_equal(before, after, renewal=True)
    renewed, renewal_differences = visualizer_renewed(before, after)
    generation = (_generation(before), _generation(after))
    names = [n for n in record.get("names", []) if n != "revert"]
    made = {m["name"]: m for m in record.get("made") or ()}
    activations = [c for c in (record.get("activation_calls") or []) if c.get("phase") in ("closing", "settled")
                   and c.get("layer") == "owner"]
    admitted = [c for c in activations if c.get("result")]
    reasons = decision.get("reasons") or []
    rebuilt = decision.get("decision") == "rebuild"
    evidence = (f"decision {decision.get('decision')} reasons {reasons[:4]}, generation {generation[0]} -> {generation[1]}, "
                f"identities {'kept' if same else 'replaced'}, activations at close {len(activations)} "
                f"(admitted {len(admitted)})")
    reverted = "revert" in record.get("names", [])
    effective = "live" if reverted else expect
    if chrome and chrome != "applied" and effective == "live":
        # Chrome held or refused: the product's own rule decides (a failed apply rebuilds), so only consistency is judged.
        if rebuilt == same:
            gates.add("close", index, FAIL, f"decision {decision.get('decision')} does not match the display "
                                            f"({'kept' if same else 'replaced'}); {evidence}")
        elif chrome.startswith("failed") and not rebuilt:
            gates.add("close", index, FAIL, f"a failed live apply must rebuild at the close; {evidence}")
        else:
            gates.add("close", index, PASS, f"chrome {chrome}: {evidence}")
        return
    if effective == "rebuild":
        key = made["unknown"]["key"] if "unknown" in made else ""
        root = ".".join(key.split(".")[:2])
        problems = []
        if not rebuilt:
            problems.append("the close decided to keep")
        elif not any(str(r).startswith(root) for r in reasons):
            problems.append(f"no reason names {root}")
        if same or generation[0] == generation[1]:
            problems.append("the generation was not replaced")
        gates.add("close", index, FAIL if problems else PASS, ("; ".join(problems) + "; " if problems else "") + evidence)
        return
    problems = []
    if rebuilt:
        problems.append("the close rebuilt")
    if not same:
        problems.append(f"display identities changed {differences[:3]}")
    if not renewed:
        problems.append(f"the close did not renew the Visualizer {renewal_differences[:3]}")
    if generation[0] != generation[1]:
        problems.append("the generation changed")
    if activations:
        problems.append(f"{len(activations)} activation(s) on an owner at the close, none expected (the renewal "
                        "admits a fresh owner)")
    mode_edit = made.get("mode") or made.get("modepill")
    if effective == "close-apply" and mode_edit:
        running = {(row.get("render_identity") or {}).get("mode_id") for row in after.get("displays", ())
                   if row.get("visualizer_owner")} - {None}
        if not running:
            gates.add("close", index, NOT_PROVEN, "the renewed owner's mode was not recorded; " + evidence)
            return
        if running != {mode_edit["new"]}:
            problems.append(f"the renewed Visualizer runs {sorted(map(str, running))}, expected {mode_edit['new']!r}")
    gates.add("close", index, FAIL if problems else PASS, ("; ".join(problems) + "; " if problems else "") + evidence)


def _judge_entry_view(gates: _Gates, index: int, record: dict, previous_choice: str | None) -> None:
    """``modepill``: the visit opened the stored mode's page with its preset row on the stored preset; a cycle after an
    earlier choice finds that choice stored (the renewal kept it) and opened on it."""
    edit = next((m for m in record.get("made") or () if m.get("name") == "modepill"), None)
    entry = (edit or {}).get("entry")
    if not entry:
        gates.add("entry_view", index, NOT_PROVEN, f"no entry view was recorded ({(edit or {}).get('error')})")
        return
    stored, view = entry.get("stored_mode"), entry.get("view") or {}
    problems = []
    if view != {"page": "mode", "mode_id": stored}:
        problems.append(f"the visit opened {view}, the stored mode is {stored!r}")
    if entry.get("preset_row") != entry.get("stored_preset"):
        problems.append(f"the preset row shows {entry.get('preset_row')}, the stored preset is {entry.get('stored_preset')}")
    if previous_choice is not None and stored != previous_choice:
        problems.append(f"the stored mode is {stored!r}, the previous cycle chose {previous_choice!r}")
    detail = f"opened {view} over stored {stored!r} preset {entry.get('stored_preset')}" + (
        f", after the previous cycle chose {previous_choice!r}" if previous_choice is not None else "")
    gates.add("entry_view", index, FAIL if problems else PASS, "; ".join(problems) if problems else detail)


def _visualizer_placement(snapshot: dict) -> list:
    return [(row.get("screen_index"), (row.get("visualizer_card") or {}).get("geometry"))
            for row in snapshot.get("displays", ()) if row.get("visualizer_owner")]


def _judge_placement(gates: _Gates, index: int, cycle: dict) -> None:
    """``modepill``: after the close the Visualizer runs on the display it ran on before the session, at the same card
    geometry (the Custom Layout rect the scene's loader takes, display-local)."""
    before, after = _visualizer_placement(cycle.get("before") or {}), _visualizer_placement(cycle.get("after") or {})
    if not before or not after or any(geometry is None for _screen, geometry in before + after):
        gates.add("placement", index, NOT_PROVEN, f"the Visualizer's placement was not recorded (before {before}, after {after})")
    elif before != after:
        gates.add("placement", index, FAIL, f"before the session {before}, after the close {after}")
    else:
        gates.add("placement", index, PASS, f"display and card geometry kept {after}")


def _judge_stills(gates: _Gates, index: int, record: dict, stills: list, wanted: bool) -> None:
    if not wanted:
        return
    entries = record.get("stills") or {}
    for label in ("open", "after"):
        entry = entries.get(label)
        if not entry:
            gates.add("stills", index, NOT_PROVEN, f"no {label} still was requested")
            continue
        if entry.get("error"):
            gates.add("stills", index, FAIL, f"{label} still: {entry['error']}")
            continue
        found = next((s for s in stills if abs(float(s.get("at", -1)) - float(entry["at"])) < 1e-6), None)
        if found is None or not found.get("saved"):
            gates.add("stills", index, NOT_PROVEN, f"{label} still {entry.get('file')} was not read back and saved "
                                                   f"({(found or {}).get('error') or 'no record'})")
        else:
            gates.add("stills", index, PASS, f"{label} still {entry.get('file')} {found.get('size')} saved (Visualizer scene only: "
                                           "no widgets or dimming in it, so it proves nothing about them)")


def analyse_edit_session(state: dict, spec: dict, completed: list, trace_events, samples, failures: list) -> dict:
    """Gate verdicts of an ``edit=`` run (see the module docstring). ``failures`` already holds the run's general ones."""
    from tools.live_check_settings_session import _gate_visualizer_park

    expect = spec["expect"]
    gates = _Gates()
    rows = []
    wanted_stills = bool(int(spec.get("still", 1) or 0))
    stills = list(state.get("stills") or [])
    previous_choice = None
    for cycle in completed:
        index = cycle["index"]
        record = cycle.get("edits")
        if not record:
            gates.add("edits_made", index, NOT_PROVEN, "the cycle recorded no edit script")
            continue
        # The park edges and activation requests the driver observed in this cycle belong to the same record.
        record = {**record, "park_calls": cycle.get("park_calls"), "activation_calls": cycle.get("activation_calls") or []}
        made_ok = _judge_edits_made(gates, index, record)
        verdict = _judge_while_open(gates, index, record) if made_ok else {"chrome": None}
        _judge_parked(gates, index, record)
        if "revert" in record.get("names", []):
            _judge_revert(gates, index, record, verdict["chrome"])
        if made_ok:
            _judge_close(gates, index, cycle, record, expect, verdict["chrome"])
        else:
            gates.add("close", index, NOT_PROVEN, "the edits were not made, so the close cannot be judged")
        if "modepill" in record.get("names", []):
            _judge_entry_view(gates, index, record, previous_choice)
            _judge_placement(gates, index, cycle)
            pill = next((m for m in record.get("made") or () if m.get("name") == "modepill"), {})
            previous_choice = pill.get("new") if pill.get("looked") else None
        _judge_stills(gates, index, record, stills, wanted_stills)
        rows.append({"index": index, "names": record.get("names"), "edits": [
            {k: m.get(k) for k in ("name", "key", "old", "new", "changed", "looked", "observed_keys", "revisions_moved", "error", "note",
                                   "entry", "view_after")}
            for m in record.get("made") or ()],
                     "after_drain": record.get("after_drain"), "revert": record.get("revert"),
                     "after_revert": record.get("after_revert"), "chrome_outcome": verdict["chrome"],
                     "close_decision": cycle.get("close_decision"),
                     "generation": (_generation(cycle["before"]), _generation(cycle["after"])),
                     "park_calls": record.get("park_calls"), "activation_calls": record.get("activation_calls"),
                     "stills": record.get("stills")})
    trace_gates: dict = {"A1": {}}
    trace_failures: list[str] = []
    if trace_events is None:
        gates.add("visualizer_parked", None, NOT_PROVEN, "no frame trace: Visualizer work in the open window could not be judged")
    else:
        _gate_visualizer_park(completed, trace_events, samples, trace_gates, trace_failures.append)
        for failure in trace_failures:
            gates.add("visualizer_parked", None, FAIL, failure)
        if not trace_failures:
            gates.add("visualizer_parked", None, PASS, "no Visualizer work in the frame trace while the dialog was open")
    verdicts = gates.verdicts()
    failures = failures + gates.failures()
    return {"cycles": rows, "gates": {"verdicts": verdicts, "trace": trace_gates["A1"].get("visualizer_while_open")},
            "failures": failures, "expect": expect,
            "edit": spec.get("edit"), "stills": stills}


def print_edit_session(summary: dict) -> None:
    for row in summary["cycles"]:
        edits = ", ".join(f"{e['name']} {e['key']} {e['old']!r}->{e['new']!r}" for e in row["edits"] if not e.get("error"))
        close = row.get("close_decision") or {}
        print(f"settings session edit cycle {row['index']} ({'+'.join(row['names'] or [])}): {edits}; chrome={row['chrome_outcome']}; "
              f"close={close.get('decision')} generation {row['generation'][0]}->{row['generation'][1]}")
    for gate, entry in summary["gates"]["verdicts"].items():
        print(f"settings session ({summary['expect']}) gate {gate}: {entry['status']}")
    for failure in summary["failures"]:
        print(f"FAIL settings session: {failure}")
