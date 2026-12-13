import io
import json
import re
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from opensiddur.exporter.html.measure import HELD, WINDOW, main, measure, report
from opensiddur.tests.exporter.js_engine import ASSETS

BOOK = """<!DOCTYPE html>
<html><head><title>T</title><style>p {}</style></head>
<body><main>
<p>front</p>
<h1>Book</h1>
<h2>Morning <span>service</span></h2>
<p>a</p><p>b</p>
<h3>Readings</h3>
<div><p>c</p><p>d</p></div>
<h2>Evening</h2>
<p>e</p>
</main></body></html>
"""


class TestMeasure(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.book = Path(self.directory.name) / "book.html"
        self.book.write_text(BOOK, encoding="utf-8")

    def test_counts_every_element(self):
        m = measure(self.book)
        # html head title style body main p h1 h2 span p p h3 div p p h2 p
        self.assertEqual(m.elements, 18)
        self.assertEqual(m.bytes, len(BOOK.encode()))
        self.assertGreater(m.gzip_bytes, 0)

    def test_sections_run_to_the_next_heading_of_their_level(self):
        sections = {s.title: s for s in measure(self.book).sections}
        self.assertEqual(sections["Morning service"].elements, 8)
        self.assertEqual(sections["Readings"].elements, 4)
        self.assertEqual(sections["Evening"].elements, 2)
        self.assertEqual(sections["Book"].elements, 11)

    def test_section_level_limits_the_headings(self):
        titles = [s.title for s in measure(self.book, section_level=2).sections]
        self.assertEqual(titles, ["Book", "Morning service", "Evening"])

    def test_report_marks_a_book_over_the_budget(self):
        out = io.StringIO()
        self.assertFalse(report([measure(self.book)], 10, top=2, out=out))
        self.assertIn("OVER the budget of 10", out.getvalue())
        self.assertTrue(report([measure(self.book)], 100, top=2, out=io.StringIO()))

    def test_main_exit_status(self):
        with unittest.mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(main([str(self.book), "--max-elements", "100"]), 0)
            self.assertEqual(main([str(self.book), "--max-elements", "10"]), 1)
            self.assertEqual(
                main([str(self.book), "--json", "--max-elements", "10"]), 1
            )


def _parts_book(parts: list[int]) -> str:
    """A book in parts: the first part in the page, every part's size in the outline."""
    data = {"parts": [], "outline": [{"elements": n, "headings": []} for n in parts]}
    first = "<p>x</p>" * parts[0]
    return (
        "<!DOCTYPE html><html><head><title>T</title></head><body>"
        f'<main><div class="os-part" data-part="0">{first}</div></main>'
        f'<script type="application/json" id="os-parts">{json.dumps(data)}</script>'
        "</body></html>"
    )


class TestMeasureParts(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.book = Path(self.directory.name) / "parts.html"
        self.book.write_text(_parts_book([5, 10, 40, 20, 30, 1, 1, 1, 1]), "utf-8")

    def test_reading_costs_the_page_and_the_heaviest_run_of_parts(self):
        m = measure(self.book)
        # html head title body main div script, and the first part's 5
        self.assertEqual(m.elements, 12)
        self.assertEqual(m.parts, [5, 10, 40, 20, 30, 1, 1, 1, 1])
        self.assertEqual(m.window_elements, 7 + 90)
        self.assertEqual(m.held_elements, 7 + 106)

    def test_the_budget_applies_to_reading(self):
        out = io.StringIO()
        self.assertFalse(report([measure(self.book)], 50, top=0, out=out))
        self.assertIn("in 9 parts of at most 40 elements", out.getvalue())
        self.assertTrue(report([measure(self.book)], 100, top=0, out=io.StringIO()))

    def test_a_whole_book_has_no_parts(self):
        book = Path(self.directory.name) / "whole.html"
        book.write_text(BOOK, encoding="utf-8")
        m = measure(book)
        self.assertEqual(m.parts, [])
        self.assertIsNone(m.window_elements)

    def test_windows_agree_with_parts_js(self):
        script = (ASSETS / "parts.js").read_text(encoding="utf-8")
        self.assertEqual(
            int(re.search(r"var MAX_BUILT = (\d+);", script).group(1)), WINDOW
        )
        self.assertEqual(
            int(re.search(r"var MAX_HELD = (\d+);", script).group(1)), HELD
        )


if __name__ == "__main__":
    unittest.main()
