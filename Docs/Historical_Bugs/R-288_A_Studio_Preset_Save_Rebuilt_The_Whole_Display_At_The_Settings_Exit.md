# R-288: A Studio preset save rebuilt the whole display at the Settings exit

Status: Fixed 12 Dec.

## Symptom

Every Settings exit after a Studio's Save To Preset (and after Save Preset As or a preset import) tore the whole display
down and rebuilt it (`[LIFECYCLE] Full display teardown started reason=settings`) instead of the gentle partial rebuild
every other kept exit takes. The operator's 12 Dec log shows it at each Studio session's close (21:13, 21:21, 21:23,
21:24, 21:31, 21:34), each one `outcome=rebuild reason=a reason other than a changed store key: visualizer preset
catalogue replaced: <mode>
<index>`; a session that only opened the Studio and saved a preset (21:34, `written=0`) rebuilt too.

## Cause

A preset write is state outside the store: it notes itself (`note_runtime_state_changed_outside_store`), and the close
treated every such note as a reason the in-place plan cannot cover (`_plan_appearance`: "a reason other than a changed
store key"), so it took the full rebuild. Nothing about the catalogue needed it. Both the rebuild and the renewal read
the same in-process preset catalogue (neither reads the preset folder), and the renewal already re-admits the Visualizer
from the store at every kept exit, where it resolves its activation (and the Expanded takeover its preset name) from
that catalogue, as a rebuilt Visualizer would. The rebuild replaced the compositor for nothing.

## Fix

A note says whether the exit's renewal carries it
(`note_runtime_state_changed_outside_store(..., renewal_carries=True)`, `core/settings/session_changes.py`); the four
Visualizer preset writes say so (the loose-file import, `import_visualizer_preset_json_files`, made no note at all; it
now makes one). The session records the position of the latest note the renewal does not carry, so the decision holds
past the 16 kept reasons (`outside_store_changes_renewal_carries`). At the close the carried notes are set aside like a
resolved Widget theme change (`engine/settings_session.py` `_plan_appearance`): alone they plan the empty renewal,
beside appearance keys they plan with them, and any note without `renewal_carries` still takes the logged rebuild. The
rule's owner is `Docs/Contracts.md` ("Physical presentation").

## Bar

`tests/test_settings_live_apply_l2b.py`: preset writes alone (more than the kept reasons) keep the generation with the
renewal; beside an appearance change they keep it; one note the renewal does not carry among carried ones still rebuilds
(the two keep tests fail with the carried count forced to 0). `tests/test_settings_session_l1.py` and
`tests/test_visualizer_preset_transfer.py`: each of the four writes is carried; a note the renewal does not carry,
pushed out of the kept reasons by carried ones, still refuses.
