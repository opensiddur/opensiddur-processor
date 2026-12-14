"""Line spacing and note anchors do what their settings say, in every PDF engine.

`typography.paragraphs.line_spacing` multiplies the distance between baselines, and
`typography.notes.anchor` decides where a note's mark sits: above the line taking no width
(interlinear), raised beside its word (superscript), or on the baseline (inline).
"""

import unittest

from opensiddur.tests.exporter.engine_helpers import (
    EngineTestCase,
    document,
    median_gap,
    words_text,
)

_PARAGRAPH = document(f"<tei:div><tei:p>{words_text('w', 300)}</tei:p></tei:div>")
_NOTED = document(
    "<tei:div><tei:p>Alpha<tei:note>The note</tei:note> beta gamma delta.</tei:p></tei:div>"
)


class TestLineSpacing(EngineTestCase):
    def test_line_spacing_multiplies_the_distance_between_baselines(self):
        for engine in self.engines():
            with self.subTest(engine=engine):
                single = median_gap(self.render(_PARAGRAPH, None, engine), "w")
                spaced = median_gap(
                    self.render(
                        _PARAGRAPH, {"paragraphs": {"line_spacing": 1.5}}, engine
                    ),
                    "w",
                )
                self.assertAlmostEqual(spaced / single, 1.5, delta=0.03)

    def test_single_spacing_is_the_book_classs_baselineskip(self):
        # 13.6pt at 11pt, as the book class sets it.
        for engine in self.engines():
            with self.subTest(engine=engine):
                gap = median_gap(self.render(_PARAGRAPH, None, engine), "w")
                self.assertAlmostEqual(gap, 13.6, delta=0.3)


class TestNoteAnchor(EngineTestCase):
    def _mark(self, anchor: str, engine: str):
        words = self.render(_NOTED, {"notes": {"anchor": anchor}}, engine)
        alpha = next(w for w in words if w.text == "Alpha")
        beta = next(w for w in words if w.text == "beta")
        gamma = next(w for w in words if w.text == "gamma")
        # The mark in the text: a "1" on Alpha's page, between Alpha and beta.
        mark = next(
            w
            for w in words
            if w.text == "1"
            and w.page == alpha.page
            and alpha.x0 <= (w.x0 + w.x1) / 2 <= beta.x1
            and abs(w.y1 - alpha.y1) < 15
        )
        space = gamma.x0 - beta.x1
        return alpha, beta, mark, space

    def test_an_interlinear_mark_is_above_the_line_and_takes_no_width(self):
        for engine in self.engines():
            with self.subTest(engine=engine):
                alpha, beta, mark, space = self._mark("interlinear", engine)
                self.assertLess((mark.y0 + mark.y1) / 2, alpha.y0 + 1)
                self.assertAlmostEqual(beta.x0 - alpha.x1, space, delta=1.0)

    def test_a_superscript_mark_is_raised_beside_its_word(self):
        for engine in self.engines():
            with self.subTest(engine=engine):
                alpha, beta, mark, space = self._mark("superscript", engine)
                self.assertLess(mark.y1, alpha.y1 - 1.5)
                self.assertGreater((mark.y0 + mark.y1) / 2, alpha.y0 + 1)
                self.assertGreater(beta.x0 - alpha.x1, space + 2)

    def test_an_inline_mark_is_on_the_baseline(self):
        for engine in self.engines():
            with self.subTest(engine=engine):
                alpha, beta, mark, space = self._mark("inline", engine)
                self.assertAlmostEqual(mark.y1, alpha.y1, delta=1.5)
                self.assertGreater(beta.x0 - alpha.x1, space + 2)


if __name__ == "__main__":
    unittest.main()
