# R-276 | A retiring card's own teardown signal reflowed onto its retired host

**Status:** fixed 7 Dec 2026 (this entry's commit). Owner: `rendering/quick/display_presenter.py`
(`QuickDisplayPresenter.retire_live_custom_layout_item`, `_retiring_widget_ids`, honoured by
`_record_authored_geometry`, `_apply_binding_geometry` and `_reflow_non_custom_layout`). Regression bar:
`tests/test_custom_layout_live_commit_l3g.py::test_the_retiring_cards_own_teardown_signal_reaches_no_observer_sink_or_reflow`
with its negative control
`test_negative_control_unfenced_the_teardown_signal_reaches_the_observer_and_the_retired_cards_sink`. Guide corrected:
`Docs/Guides/10_WIDGET_GUIDELINES.md` §6 (stale fencing).

## Symptom

The L3-g live-commit tests (the three-item Edit Save and its control) failed with "Exceptions caught in Qt event loop:
RuntimeError: retained overlay widget has retired" when they ran after `tests/test_settings_theme_page_visit.py`; on
their own they passed. The traceback began at the geometry binding's QML callback (`geometry_resolver.py`, the
preferred-size lambda) and ended in the retired card's `set_geometry`.

In the product: when Edit's Save closes an ordinary card live (the live retirement, no rebuild), the exception left the
rest of that reflow pass unapplied and the authored-layout observer (the Visualizer following Media's rectangle) was
handed the detached card's preferred size.

## Cause

`RetainedOverlayWidget._retire` drops its item reference, then detaches the item (`setParentItem(None)`). The detach
changes the card's preferred size (155 to 120 px high in the rig) and Qt emits the signal synchronously, while the
card's own geometry binding is still connected: the presenter disconnects it only after the family's retirement
returns. The binding re-applied, the presenter told its observer and ran a reflow, and the reflow called the card's
still-registered sink whenever stacking had placed the card off its binding's own rectangle (an obstacle or a
neighbour; in the failing order, the state the earlier test left). The sink reached the retired host.

## Why it hid

- The sink call needs a displaced card: undisplaced, the reflow's placement equals the binding's cached rectangle and
  nothing is sent. Only a particular stacking state exposed it, hence the order dependence.
- PySide reports a slot's exception from the slot down, so the traceback looked like a later event-loop callback, not
  one inside the retirement.
- The Widget Guidelines said "Model retirement makes later callbacks harmless", which is true of callbacks after the
  retirement and false of those during it.
- A first fix that only removed the card's sink before the retirement passed the failing pair but still let the signal
  reach the observer; a simulated sibling signal never reproduced the path. Both were dropped once the real emitter
  was captured (a stack at the raise, the old order restored in a temporary plugin).

## Fix

The presenter fences the retiring card for the length of its family's retirement: its own preferred-size signals
record no authored geometry, reach neither the observer nor its sink nor a reflow, and a reflow from a sibling skips
it. Nothing is removed before the retirement, so a refusal leaves every record as it was; the binding is disconnected
and the records dropped after it, as before.

## Lessons

- Before deciding whether a callback came during or after a teardown, take the stack at the raise: a slot's traceback
  does not show its caller.
- Reproduce with the real emitter (here the detach itself, with the card displaced), not a stand-in signal.
- A retirement fences what comes after it; whatever the teardown itself emits must be fenced by the owner for the
  retirement's length.
