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


_TWO_PARAGRAPHS = document(
    f"<tei:div><tei:p>{words_text('a', 60)}</tei:p>"
    f"<tei:p>{words_text('b', 60)}</tei:p></tei:div>"
)


class TestParagraphIndentAndAlignment(EngineTestCase):
    def _lines(self, words, prefix):
        """The left and right ends of each line of the words starting with prefix."""
        lines = {}
        for w in words:
            if w.text.startswith(prefix) and w.text[len(prefix) :].isdigit():
                key = (w.page, round(w.y1))
                x0, x1 = lines.get(key, (w.x0, w.x1))
                lines[key] = (min(x0, w.x0), max(x1, w.x1))
        return [lines[k] for k in sorted(lines)]

    def test_indent_moves_each_paragraphs_first_line(self):
        for engine in self.engines():
            with self.subTest(engine=engine):
                words = self.render(
                    _TWO_PARAGRAPHS, {"paragraphs": {"indent": "2em"}}, engine
                )
                for prefix in ("a", "b"):
                    lines = self._lines(words, prefix)
                    # 2em at 10.95pt, in PDF points.
                    self.assertAlmostEqual(
                        lines[0][0] - lines[1][0], 2 * 10.95 * 72 / 72.27, delta=1.0
                    )

    def test_justified_lines_fill_the_measure_and_ragged_ones_do_not(self):
        for engine in self.engines():
            with self.subTest(engine=engine):
                justified = self._lines(self.render(_PARAGRAPH, None, engine), "w")
                right = max(x1 for _, x1 in justified[:-1])
                self.assertTrue(all(abs(x1 - right) < 1 for _, x1 in justified[:-1]))
                for alignment in ("left", "right", "center"):
                    lines = self._lines(
                        self.render(
                            _PARAGRAPH,
                            {"paragraphs": {"alignment": alignment}},
                            engine,
                        ),
                        "w",
                    )[:-1]
                    lefts = {round(x0) for x0, _ in lines}
                    rights = {round(x1) for _, x1 in lines}
                    centres = {round((x0 + x1) / 2) for x0, x1 in lines}
                    with self.subTest(alignment=alignment):
                        if alignment == "left":
                            self.assertEqual(len(lefts), 1)
                            self.assertGreater(len(rights), 1)
                        elif alignment == "right":
                            self.assertEqual(len(rights), 1)
                            self.assertGreater(len(lefts), 1)
                        else:
                            self.assertLessEqual(max(centres) - min(centres), 1)
                            self.assertGreater(len(lefts), 1)


if __name__ == "__main__":
    unittest.main()
