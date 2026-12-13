"""Run the repository's rendering tests against Typst through shim.py.

TYPST=... uv run python spikes/typst/run_regression.py [module ...] > report.md
"""

from __future__ import annotations

import importlib
import sys
import traceback
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shim  # noqa: E402

MODULES = [
    "test_parallel_column_geometry",
    "test_pdf_column_marks",
    "test_single_stream_mark_geometry",
    "test_facing_pages_geometry",
    "test_line_number_geometry",
    "test_interleaved_geometry",
    "test_hidden_line_number_notes_geometry",
    "test_keep_together_geometry",
    "test_unpaired_heading_geometry",
    "test_silent_fragment_rubric_geometry",
    "test_export_boundary_geometry",
    "test_cross_language_rubric_geometry",
    "test_hebrew_script_stream",
    "test_toc_direction_geometry",
    "test_unpaired_passage_geometry",
    "test_scan_link_geometry",
    "test_scan_link_placement",
    "test_pdf_page_anchors",
    "test_font_glyph_fallback",
    "test_font_normal_sizes",
]


class Result(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.rows = []

    def addSuccess(self, test):
        self.rows.append((test, "pass", ""))

    def addFailure(self, test, err):
        self.rows.append((test, "fail", _short(err)))

    def addError(self, test, err):
        kind = "not portable" if err[0] is shim.NotPortable else "error"
        self.rows.append((test, kind, _short(err)))

    def addSkip(self, test, reason):
        self.rows.append((test, "skip", reason))

    def addExpectedFailure(self, test, err):
        self.rows.append((test, "pass", "expected failure"))


def _short(err):
    lines = (
        "".join(traceback.format_exception_only(err[0], err[1])).strip().splitlines()
    )
    return (lines[-1] if lines else "")[:240].replace("|", "/")


def main(names):
    print("| Test | Result | Detail |\n| --- | --- | --- |")
    totals = {}
    for name in names or MODULES:
        mod = importlib.import_module(f"opensiddur.tests.exporter.{name}")
        shim.install(mod)
        suite = unittest.defaultTestLoader.loadTestsFromModule(mod)
        res = Result()
        try:
            suite.run(res)
        except shim.NotPortable as e:
            res.rows.append((name, "not portable", str(e)))
        for test, kind, detail in res.rows:
            tid = (test.id() if hasattr(test, "id") else str(test)).replace(
                "opensiddur.tests.exporter.", ""
            )
            print(f"| `{tid}` | {kind} | {detail} |", flush=True)
            totals[kind] = totals.get(kind, 0) + 1
    print("\n" + ", ".join(f"{k}: {v}" for k, v in sorted(totals.items())))


if __name__ == "__main__":
    main(sys.argv[1:])
