"""Opt-in precise pytest phase totals; human duration output is diagnostic only."""
from __future__ import annotations

import json
from pathlib import Path
import sys

import pytest


def pytest_addoption(parser):
    parser.addoption('--test-timings-report', default=None, help='Write precise phase totals for this pytest session')


def pytest_configure(config):
    path = config.getoption('--test-timings-report')
    if path is not None:
        config.pluginmanager.register(_Reporter(Path(path)), 'srpss-test-timings-reporter')


class _Reporter:
    def __init__(self, path):
        self.path = path
        self.totals = {}
        self.finished = 0
        self.deselected = 0

    def pytest_deselected(self, items):
        self.deselected += len(items)

    def pytest_runtest_logreport(self, report):
        self.totals[report.nodeid] = self.totals.get(report.nodeid, 0.0) + report.duration
        if report.when == 'teardown':
            self.finished += 1

    @pytest.hookimpl(trylast=True)
    def pytest_sessionfinish(self, session, exitstatus):
        report = dict(version=1, complete=int(session.exitstatus) in (0, 1, 5)
                      and self.finished == len(self.totals) == session.testscollected,
                      collected=session.testscollected, finished=self.finished, deselected=self.deselected,
                      per_test=self.totals)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(report), encoding='utf-8')
        except OSError as exc:
            sys.stderr.write(f'WARNING: test timings unavailable at {self.path}: {exc}\n')
