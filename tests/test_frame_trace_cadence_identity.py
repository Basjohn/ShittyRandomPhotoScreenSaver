"""Logical native companion coverage must be exact, including dropped/ambiguous negative controls."""
import pytest

from tools import frame_trace_cadence as cadence


def _rows():
    rows = []
    for cycle, revision in enumerate((10, 10, 20), 1):
        ts = 1_000_000_000 + cycle * 10_000_000
        logical = revision * 1_000_000
        if cycle != 2:
            rows.append((ts, 1, 1, revision, logical, 5))
        rows.extend([(ts + 1_000_000, 84, 1, cycle, 0, 5),
                     (ts + 1_000_000, 86, 1, revision, logical, 5),
                     (ts + 2_000_000, 85, 1, cycle, 0, 5),
                     (ts + 2_000_000, 87, 1, revision, logical, 5)])
    return rows


def test_exact_native_companions_measure_repeats_and_first_swap_without_double_counting(capsys):
    rows = _rows()
    resolved = cadence._native_identities(rows)
    assert len(resolved) == 6
    cadence.per_second(rows, verbose=True)
    cadence.fresh_presentation(rows, {})
    output = capsys.readouterr().out
    assert "   2    3    1    0" in output
    assert "fresh native screen=1 unavailable: capture coverage unknown; observed logical companions=3/3" in output
    assert "observed native screen=1 n=2 publish->swap median=2.00ms" in output


@pytest.mark.parametrize("corrupt", ["missing_draw", "missing_swap", "duplicate_draw", "duplicate_swap",
                                     "foreign_runtime", "foreign_screen", "wrong_cycle", "wrong_revision",
                                     "wrong_logical", "wrong_timestamp"])
def test_missing_duplicate_or_mismatched_companions_refuse_native_freshness(corrupt, capsys):
    rows = _rows()
    index = next(i for i, row in enumerate(rows) if row[1] == (86 if corrupt.endswith("draw") else 87))
    if corrupt.startswith("missing"):
        del rows[index]
    elif corrupt.startswith("duplicate"):
        rows.append(rows[index])
    else:
        row = list(rows[index])
        field = {"foreign_runtime": 5, "foreign_screen": 2, "wrong_revision": 3,
                 "wrong_logical": 4, "wrong_timestamp": 0, "wrong_cycle": 3}[corrupt]
        if corrupt == "wrong_cycle":
            index = next(i for i, item in enumerate(rows) if item[1] == 85)
            row = list(rows[index])
        row[field] += 1
        rows[index] = tuple(row)
    cadence.fresh_presentation(sorted(rows), {})
    output = capsys.readouterr().out
    assert "fresh native screen=1 unavailable" in output
    assert "publish->swap median=" not in output


def test_missing_draw_companion_makes_repeat_metrics_unavailable(capsys):
    rows = [row for row in _rows() if row[1] != 86]
    rows.extend((1_000_000_000 + i * 10_000, 1, 1, 100 + i, i, 5) for i in range(60))
    cadence.per_second(sorted(rows), verbose=False)
    assert "repeats/s=unavailable(native revision missing)" in capsys.readouterr().out


def test_conflicting_logical_publication_does_not_invent_publish_age(capsys):
    rows = _rows()
    rows.extend((ts + 1, event, screen, revision, logical, aux)
                for ts, event, screen, revision, logical, aux in list(rows) if event == 1)
    cadence.fresh_presentation(sorted(rows), {})
    assert "publish->swap median=" not in capsys.readouterr().out


def test_single_fresh_sample_reports_age_without_inventing_spacing(capsys):
    cadence.fresh_presentation(_rows()[:5], {})
    output = capsys.readouterr().out
    assert "observed native screen=1 n=1 publish->swap median=2.00ms" in output
    assert "spacing error vs logical unavailable" in output


def test_draw_without_swap_is_explicitly_unavailable(capsys):
    cadence.fresh_presentation([row for row in _rows() if row[1] not in (85, 87)], {})
    assert "fresh native screen=1 unavailable" in capsys.readouterr().out


def test_an_unknown_earlier_draw_cannot_make_later_repeat_counts_look_complete(capsys):
    rows = _rows()
    rows = [row for row in rows if not (row[1] == 86 and row[3] == 20)]
    rows.extend([(3_025_000_000, 84, 1, 11, 0, 5), (3_025_000_000, 86, 1, 10, 10_000_000, 5)])
    rows.extend((3_020_000_000 + i * 10_000, 1, 1, 100 + i, i, 5) for i in range(60))
    cadence.per_second(sorted(rows), verbose=False)
    assert "repeats/s=unavailable(native revision missing)" in capsys.readouterr().out


@pytest.mark.parametrize("lost_cycle", [None, 1])
def test_unknown_capture_health_or_whole_pair_loss_never_claims_complete_native_freshness(lost_cycle, capsys):
    rows = _rows()
    if lost_cycle is not None:
        # A sink dropping both records, or an omitted rolling segment, leaves no unmatched companion to detect.
        times = {row[0] for row in rows if row[1] in (84, 85) and row[3] == lost_cycle}
        rows = [row for row in rows if row[0] not in times]
    cadence.fresh_presentation(rows, {})
    output = capsys.readouterr().out
    assert "fresh native screen=1 unavailable: capture coverage unknown" in output
    assert "observed native screen=1" in output
    assert "fresh screen=1" not in output


def test_mailbox_revision_restart_inside_one_runtime_cannot_invent_repeat_counts(capsys):
    rows = _rows()
    # A replacement worker/mailbox can restart revision 10 within runtime 5 and a new full activation identity.
    # That full identity is absent from the binary publication event: its distinct stamp makes the key ambiguous.
    rows.extend([(1_050_000_000, 1, 1, 10, 10_000_000, 5),
                 (1_051_000_000, 84, 1, 4, 0, 5), (1_051_000_000, 86, 1, 10, 10_000_000, 5)])
    rows.extend((1_000_000_000 + i * 10_000, 1, 1, 100 + i, i, 5) for i in range(60))
    cadence.per_second(sorted(rows), verbose=False)
    assert "observed_repeats/s=unavailable(native revision missing)" in capsys.readouterr().out
