"""Run by ``tests/test_no_visible_test_windows.py``: where a test run started on the user's desktop ends up."""
import json
import os
from pathlib import Path

import psutil


def test_where_this_runs():
    from core.windows.desktop_context import desktop_name

    family = [psutil.Process()]                         # this process and the pytest processes right above it
    for process in family[0].parents():
        if "pytest" not in process.cmdline():
            break
        family.append(process)
    answer = json.dumps([desktop_name(), len(family)])
    Path(os.environ["SRPSS_PROBE_ANSWER"]).write_text(answer, encoding="utf-8")


def test_that_fails():
    assert False, "on purpose: its failure sets the exit status"
