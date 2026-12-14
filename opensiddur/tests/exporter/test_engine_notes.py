"""Where notes are printed and how they are marked, in every PDF engine.

`typography.notes.placement`: footnote (at the foot of the mark's page), endnote (after
the text, under a heading) or none (dropped, mark and all). `typography.notes.mark`: the
series the marks are drawn from (numeric, alpha, roman, symbol).
"""

import unittest

from opensiddur.tests.exporter.engine_helpers import (
    EngineTestCase,
    document,
    words_text,
)

_NOTED = document(
    "<tei:div>"
    + "".join(
        f"<tei:p>{words_text(f'p{n}w', 200)} Anchor{n}"
        f"<tei:note>Notetext{n}</tei:note> {words_text(f'q{n}w', 20)}</tei:p>"
        for n in range(3)
    )
    + "</tei:div>"
)


def _note(words, n):
    return [w for w in words if w.text.endswith(f"Notetext{n}")]


def _mark_before(words, word):
    """The nearest word ending left of ``word``, on its line (a raised mark included)."""
    near = [
        w
        for w in words
        if w.page == word.page
        and -8 < w.y1 - word.y1 < 1
        and w.x1 <= word.x0 + 1
        and w is not word
    ]
    return max(near, key=lambda w: w.x1).text


class TestNotePlacement(EngineTestCase):
    def test_endnotes_follow_the_text(self):
        for engine in self.engines():
            with self.subTest(engine=engine):
                words = self.render(_NOTED, {"notes": {"placement": "endnote"}}, engine)
                last = max(
                    (i for i, w in enumerate(words) if w.text.startswith("q2w")),
                )
                heading = next(
                    i for i, w in enumerate(words) if w.text == "Notes" and i > last
                )
                for n in range(3):
                    notes = _note(words, n)
                    self.assertEqual(len(notes), 1, f"note {n}")
                    self.assertGreater(words.index(notes[0]), heading)

    def test_no_notes_drops_the_notes_and_their_marks(self):
        for engine in self.engines():
            with self.subTest(engine=engine):
                words = self.render(_NOTED, {"notes": {"placement": "none"}}, engine)
                self.assertFalse(any("Notetext" in w.text for w in words))
                anchor = next(w for w in words if w.text.startswith("Anchor0"))
                after = next(w for w in words if w.text == "q0w0")
                # Nothing between the anchored word and the next.
                self.assertFalse(
                    any(
                        w.page == anchor.page
                        and abs(w.y1 - anchor.y1) < 15
                        and anchor.x1 < w.x0 < after.x0
                        for w in words
                    )
                )


class TestNoteMarks(EngineTestCase):
    def test_each_series_marks_the_notes(self):
        expected = {
            "numeric": ["1", "2", "3"],
            "alpha": ["a", "b", "c"],
            "roman": ["i", "ii", "iii"],
            "symbol": ["∗", "†", "‡"],
        }
        for engine in self.engines():
            for series, marks in expected.items():
                with self.subTest(engine=engine, series=series):
                    words = self.render(_NOTED, {"notes": {"mark": series}}, engine)
                    for n, mark in enumerate(marks):
                        note = _note(words, n)
                        self.assertEqual(len(note), 1)
                        # The mark where the note is printed: run into the note's
                        # first word, or the word just before it on its line.
                        text = note[0].text
                        if text == f"Notetext{n}":
                            text = _mark_before(words, note[0])
                        else:
                            text = text[: -len(f"Notetext{n}")]
                        self.assertEqual(text, mark)


if __name__ == "__main__":
    unittest.main()
