"""The normal flow of text, in every PDF engine: nothing is lost, doubled or reordered.

These are the regression checks that hold whatever the engine: every word of a long text
is set once and in order across its pages; a note is printed once, on the page that holds
its mark; two texts in parallel columns are both set in full, side by side; and a passage
with no counterpart is set across the page, with the columns resuming after it (#194).

Every word names its block and side: ``L2w7`` is the eighth word of block 2's first text.
"""

import re
import unittest

from opensiddur.tests.exporter.engine_helpers import (
    EngineTestCase,
    document,
    words_text,
)

_LONG = document(
    "<tei:div>"
    + "".join(f"<tei:p>{words_text(f'p{n}w', 120)}</tei:p>" for n in range(12))
    + "</tei:div>"
)

_NOTES = document(
    "<tei:div>"
    + "".join(
        f"<tei:p>{words_text(f'p{n}w', 100)} Anchor{n}"
        f"<tei:note>Notetext{n}</tei:note> {words_text(f'q{n}w', 20)}</tei:p>"
        for n in range(8)
    )
    + "</tei:div>"
)


def _pair(left: str, right: str) -> str:
    return f"""
    <p:parallel column-order="primary_first">
      <p:parallelItem role="primary" xml:lang="en">{left}</p:parallelItem>
      <p:parallelItem role="parallel" xml:lang="en">{right}</p:parallelItem>
    </p:parallel>"""


def _p(prefix: str, count: int = 80) -> str:
    return f"<tei:p>{words_text(prefix, count)}</tei:p>"


_PAIRS = document(
    _pair(_p("L1w"), _p("R1w"))
    + _pair(
        _p("L2w"),
        '<tei:p><tei:milestone unit="prayer-part" corresp="urn:x-opensiddur:text:t/2"/>'
        '<tei:anchor xml:id="a2"><tei:note>Lonenote</tei:note></tei:anchor></tei:p>',
    )
    + _pair(_p("L3w"), _p("R3w"))
)

_NUMBERED = re.compile(r"([a-zA-Z]+\d*w)(\d+)$")


def _sequence(words, prefix):
    """The numbers of the words named ``<prefix><n>``, in reading order."""
    out = []
    for w in words:
        m = _NUMBERED.match(w.text)
        if m and m.group(1) == prefix:
            out.append(int(m.group(2)))
    return out


class TestFlow(EngineTestCase):
    def test_a_long_text_is_set_whole_and_in_order(self):
        for engine in self.engines():
            with self.subTest(engine=engine):
                words = self.render(_LONG, None, engine)
                self.assertGreater(max(w.page for w in words), 1)
                for n in range(12):
                    self.assertEqual(_sequence(words, f"p{n}w"), list(range(120)))
                firsts = [
                    next(i for i, w in enumerate(words) if w.text == f"p{n}w0")
                    for n in range(12)
                ]
                self.assertEqual(firsts, sorted(firsts))

    def test_each_note_is_printed_once_on_its_marks_page(self):
        for engine in self.engines():
            with self.subTest(engine=engine):
                words = self.render(_NOTES, None, engine)
                for n in range(8):
                    # The entry's number may run into its first word ("1Notetext0").
                    notes = [w for w in words if w.text.endswith(f"Notetext{n}")]
                    self.assertEqual(len(notes), 1, f"note {n}")
                    anchor = next(w for w in words if w.text.startswith(f"Anchor{n}"))
                    self.assertEqual(notes[0].page, anchor.page, f"note {n}")
                    self.assertGreater(notes[0].y0, anchor.y1, f"note {n}")


class TestParallelColumns(EngineTestCase):
    @classmethod
    def setUpClass(cls):
        cls.words = {}

    def _words(self, engine):
        if engine not in self.words:
            self.words[engine] = self.render(
                _PAIRS, {"parallel": {"layout": "pairs"}}, engine
            )
        return self.words[engine]

    def _span(self, words, prefix):
        xs = [w for w in words if w.text.startswith(prefix)]
        self.assertTrue(xs, f"no {prefix} words were set")
        return max(w.x1 for w in xs) - min(w.x0 for w in xs)

    def test_both_texts_are_set_whole_side_by_side(self):
        for engine in self.engines():
            with self.subTest(engine=engine):
                words = self._words(engine)
                for prefix in ("L1w", "R1w", "L2w", "L3w", "R3w"):
                    self.assertEqual(_sequence(words, prefix), list(range(80)), prefix)
                left = max(w.x1 for w in words if w.text.startswith("L1w"))
                right = min(w.x0 for w in words if w.text.startswith("R1w"))
                self.assertLess(left, right)

    def test_a_passage_with_no_counterpart_is_set_across_the_page(self):
        for engine in self.engines():
            with self.subTest(engine=engine):
                words = self._words(engine)
                column = max(self._span(words, "L1w"), self._span(words, "R1w"))
                self.assertGreater(self._span(words, "L2w"), 1.5 * column)
                self.assertLess(
                    self._span(words, "L3w"), 0.6 * self._span(words, "L2w")
                )
                self.assertEqual(
                    1, sum(1 for w in words if "Lonenote" in w.text), "note once"
                )


if __name__ == "__main__":
    unittest.main()
