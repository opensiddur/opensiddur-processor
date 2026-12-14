"""Line numbers do what typography.line_numbers says, in every PDF engine.

A long single text is numbered every `increment` lines from `first`, in the margin
`margin` names (outer and inner by the binding, left and right as they are), `separation`
from the text, in arabic or Hebrew numerals, counted again on each page (`unit: page`) or
on through the book (`unit: section`).
"""

import unittest
from unittest.mock import patch

from opensiddur.tests.exporter.engine_helpers import (
    EngineTestCase,
    document,
    words_text,
)

_LONG = document(f"<tei:div><tei:p>{words_text('w', 1400)}</tei:p></tei:div>")

_HEBREW_NUMERALS = {5: "ה", 10: "י", 15: "טו", 20: "כ"}


def _text_edges(words, page):
    ws = [w for w in words if w.page == page and w.text.startswith("w")]
    return min(w.x0 for w in ws), max(w.x1 for w in ws)


def _numbers(words, page, edges):
    """The words in the margins of a page, beside its text: (text, x0, x1)."""
    left, right = edges
    return [
        w
        for w in words
        if w.page == page
        and (w.x1 <= left - 1 or w.x0 >= right + 1)
        and not w.text.startswith("w")
        and 60 < w.y0 < 700
    ]


class TestLineNumbers(EngineTestCase):
    def test_every_fifth_line_is_numbered_in_the_outer_margin(self):
        for engine in self.engines():
            with self.subTest(engine=engine):
                words = self.render(_LONG, None, engine)
                for page in (1, 2):
                    edges = _text_edges(words, page)
                    nums = _numbers(words, page, edges)
                    self.assertEqual(
                        [w.text for w in nums][:4], ["5", "10", "15", "20"], page
                    )
                    # Default binding is right: page 1 (a recto) has its outer margin
                    # at the left, page 2 at the right.
                    outer_left = page == 1
                    self.assertTrue(
                        all((w.x1 < edges[0]) == outer_left for w in nums), page
                    )

    def test_left_and_right_are_physical(self):
        for engine in self.engines():
            for margin in ("left", "right"):
                with self.subTest(engine=engine, margin=margin):
                    words = self.render(
                        _LONG, {"line_numbers": {"margin": margin}}, engine
                    )
                    for page in (1, 2):
                        edges = _text_edges(words, page)
                        nums = _numbers(words, page, edges)
                        self.assertTrue(nums)
                        self.assertTrue(
                            all((w.x1 < edges[0]) == (margin == "left") for w in nums)
                        )

    def test_separation_is_the_gap_to_the_text(self):
        for engine in self.engines():
            with self.subTest(engine=engine):
                gaps = []
                for sep in ("1em", "3em"):
                    words = self.render(
                        _LONG,
                        {"line_numbers": {"margin": "left", "separation": sep}},
                        engine,
                    )
                    edges = _text_edges(words, 1)
                    nums = _numbers(words, 1, edges)
                    gaps.append(min(edges[0] - w.x1 for w in nums))
                # 2em at 10.95pt more, within a point.
                self.assertAlmostEqual(
                    gaps[1] - gaps[0], 2 * 10.95 * 72 / 72.27, delta=1
                )

    def test_section_counts_on_over_the_page(self):
        for engine in self.engines():
            with self.subTest(engine=engine):
                words = self.render(
                    _LONG, {"line_numbers": {"unit": "section"}}, engine
                )
                first = [w.text for w in _numbers(words, 1, _text_edges(words, 1))]
                second = [w.text for w in _numbers(words, 2, _text_edges(words, 2))]
                self.assertEqual(int(second[0]), int(first[-1]) + 5)

    def test_section_counts_on_across_typst_windows(self):
        # A long Typst book is set in windows of print.typst.window blocks, cut where a
        # block starts a page; a section's count carries from one window into the next.
        if "typst" not in self.engines():
            self.skipTest("requires typst")
        from opensiddur.exporter.typst import build

        book = document(
            "<tei:div>"
            + "".join(f"<tei:p>{words_text('w', 25)}</tei:p>" for _ in range(160))
            + "</tei:div>"
        )
        windows = set()
        compile_window = build.compile_window

        def counted(work, name, *args, **kwargs):
            windows.add(name)
            return compile_window(work, name, *args, **kwargs)

        with patch.object(build, "compile_window", counted):
            words = self.render(
                book,
                {"line_numbers": {"unit": "section"}},
                "typst",
                settings={"print": {"engine": "typst", "typst": {"window": 20}}},
            )
        self.assertGreater(len(windows), 2)
        pages = sorted({w.page for w in words if w.text.startswith("w")})
        shown = []
        for page in pages:
            shown += [
                int(w.text)
                for w in _numbers(words, page, _text_edges(words, page))
                if w.text.isdigit()
            ]
        self.assertEqual(shown, list(range(5, 5 * len(shown) + 1, 5)))

    def test_hebrew_numerals(self):
        for engine in self.engines():
            with self.subTest(engine=engine):
                words = self.render(
                    _LONG, {"line_numbers": {"numerals": "hebrew"}}, engine
                )
                nums = [w.text for w in _numbers(words, 1, _text_edges(words, 1))]
                # pdftotext -bbox gives a word's letters in the order the PDF stores
                # them: logical in LuaLaTeX's, left to right in Typst's.
                for got, want in zip(nums[:4], _HEBREW_NUMERALS.values(), strict=True):
                    self.assertIn(got, (want, want[::-1]))

    def test_disabled_prints_none(self):
        for engine in self.engines():
            with self.subTest(engine=engine):
                words = self.render(_LONG, {"line_numbers": {"enabled": False}}, engine)
                self.assertEqual(_numbers(words, 1, _text_edges(words, 1)), [])


if __name__ == "__main__":
    unittest.main()
