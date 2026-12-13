import io
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from opensiddur.exporter.html.measure import main, measure, report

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


if __name__ == "__main__":
    unittest.main()
