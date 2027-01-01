"""Opt-in, Qt-free evidence of tests skipped for an absent native module.

The runner passes a unique sidecar path to each attempt. Human stdout, nested pytest output and collection
preflights are not evidence of executed test cases. These reasons are audited skip guards, not fuzzy matches.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

import pytest


_MISSING = frozenset({
    "the native core is not built in this checkout",
    "the native core is not built in this checkout: no release/native_module",
    "no release/native_module in this checkout",
    "the GitHub-built native module is not installed",
    "the built native module is required for the GPU-free admission oracle",
    "the built native core is required for this GPU-free native oracle",
    "the built native module is required for GPU-free schema admission",
    "prepared packing requires the built Windows native module",
    "the native core is not built in this checkout: no release/native_module/_srpss_native_core.pyd (only GitHub builds it)",
})
_PLATFORM_OR_MISSING = frozenset({
    "the native core module is not built here",
    "the native core is not built in this checkout: no release/native_module/_srpss_native_core.pyd",
})


def _skip_kind(report):
    if not report.skipped or getattr(report, "wasxfail", None) is not None:
        return None
    if not isinstance(report.longrepr, tuple) or len(report.longrepr) != 3:
        return None
    reason = str(report.longrepr[2]).removeprefix("Skipped: ")
    # Read only an already loaded helper: reporting must not import native/bootstrap/Qt itself.
    canonical = getattr(sys.modules.get("tests._native_module"), "NOT_BUILT", None)
    if reason in _MISSING or (canonical is not None and reason == canonical):
        return "missing"
    if reason in _PLATFORM_OR_MISSING:
        return "missing" if sys.platform == "win32" else "ambiguous"
    return None


def pytest_addoption(parser):
    parser.addoption("--native-coverage-report", default=None,
                     help="Write missing-native-module skip evidence for this pytest session")


def pytest_configure(config):
    path = config.getoption("--native-coverage-report")
    if path is not None:
        config.pluginmanager.register(_Reporter(Path(path)), "srpss-native-coverage-reporter")


class _Reporter:
    def __init__(self, path):
        self.path = path
        self.nodes = {key: set() for key in ("missing", "ambiguous", "collection_missing", "collection_ambiguous")}

    def pytest_runtest_logreport(self, report):
        kind = _skip_kind(report)
        if kind:
            self.nodes[kind].add(report.nodeid)

    def pytest_collectreport(self, report):
        kind = _skip_kind(report)
        if kind:
            self.nodes["collection_" + kind].add(report.nodeid)

    @pytest.hookimpl(trylast=True)
    def pytest_sessionfinish(self, session, exitstatus):
        report = {key: sorted(value) for key, value in self.nodes.items()}
        report.update(version=1, complete=int(session.exitstatus) in (0, 1, 5))
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        except OSError as exc:
            # Reporting failure must be visible without changing the test result (including -W error runs).
            sys.stderr.write(f"WARNING: native coverage report unavailable at {self.path}: {exc}\n")
