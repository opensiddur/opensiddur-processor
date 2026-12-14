"""Which side of a parallel text gives the headings, the instructions and the bookmarks
(`typography.headings.from`, `instructions.from`, `bookmarks.from`), in every PDF engine,
for parallel columns and for interleaved text."""

import unittest

from opensiddur.tests.exporter.engine_helpers import (
    EngineTestCase,
    document,
    words_text,
)


def _pair(left: str, right: str) -> str:
    return (
        '<p:parallel column-order="primary_first">'
        f'<p:parallelItem role="primary" xml:lang="en">{left}</p:parallelItem>'
        f'<p:parallelItem role="parallel" xml:lang="en">{right}</p:parallelItem>'
        "</p:parallel>"
    )


def _div(head: str, body: str) -> str:
    return f"<tei:div><tei:head>{head}</tei:head><tei:p>{body}</tei:p></tei:div>"


def _rubric_p(prefix: str, rubric: str) -> str:
    return (
        f"<tei:p>{words_text(prefix + 'a', 20)}"
        f'<tei:note type="instruction">{rubric}</tei:note> '
        f"{words_text(prefix + 'b', 20)}</tei:p>"
    )


_BOOK = document(
    _pair(_div("Same", words_text("p", 40)), _div("Same", words_text("q", 40)))
    + _pair(
        _div("Lefthead", words_text("r", 40)), _div("Righthead", words_text("s", 40))
    )
    + _pair(_rubric_p("t", "Lrubric"), _rubric_p("u", "Rrubric"))
)

_MARKS = ("Same", "Lefthead", "Righthead", "Lrubric", "Rrubric")
_LAYOUTS = ("pairs", "interleaved")


def _found(words) -> list[str]:
    """The headings and rubrics on the first page, in reading order."""
    return [w.text for w in words if w.text in _MARKS and w.page == 1 and w.y1 > 80]


class TestHeadingSources(EngineTestCase):
    def _render(self, engine, layout, key, value, extra=None):
        typography = {"parallel": {"layout": layout}, key: {"from": value}}
        typography.update(extra or {})
        return self.render(_BOOK, typography, engine)

    def test_headings_from(self):
        expected = {
            "combined": {"Same": 1, "Lefthead": 1, "Righthead": 1},
            "primary": {"Same": 1, "Lefthead": 1, "Righthead": 0},
            "alt": {"Same": 1, "Lefthead": 0, "Righthead": 1},
            "both": {"Same": 2, "Lefthead": 1, "Righthead": 1},
        }
        for engine in self.engines():
            for layout in _LAYOUTS:
                for value, counts in expected.items():
                    with self.subTest(engine=engine, layout=layout, value=value):
                        found = _found(self._render(engine, layout, "headings", value))
                        for head, n in counts.items():
                            self.assertEqual(found.count(head), n, found)

    def test_differing_headings_combined_are_stacked_left_first(self):
        for engine in self.engines():
            for layout in _LAYOUTS:
                with self.subTest(engine=engine, layout=layout):
                    words = self._render(engine, layout, "headings", "combined")
                    body = [w for w in words if w.page == 1 and w.y1 > 80]
                    left = next(w for w in body if w.text == "Lefthead")
                    right = next(w for w in body if w.text == "Righthead")
                    self.assertLess(left.y1, right.y1)

    def test_headings_from_both_puts_each_heading_with_its_text(self):
        for engine in self.engines():
            words = self._render(engine, "pairs", "headings", "both")
            with self.subTest(engine=engine):
                body = [w for w in words if w.page == 1 and w.y1 > 80]
                left = next(w for w in body if w.text == "Lefthead")
                right = next(w for w in body if w.text == "Righthead")
                r0 = next(w for w in words if w.text == "r0")
                s0 = next(w for w in words if w.text == "s0")
                self.assertAlmostEqual(left.y1, right.y1, delta=2)
                self.assertLess(abs(left.x0 - r0.x0), abs(left.x0 - s0.x0))
                self.assertLess(abs(right.x0 - s0.x0), abs(right.x0 - r0.x0))

    def test_headings_from_on_facing_pages(self):
        # Each page keeps its own headings; combined is both.
        expected = {
            "combined": ("Lefthead", "Righthead"),
            "both": ("Lefthead", "Righthead"),
            "primary": ("Lefthead",),
            "alt": ("Righthead",),
        }
        for engine in self.engines():
            for value, heads in expected.items():
                with self.subTest(engine=engine, value=value):
                    words = self._render(engine, "pages", "headings", value)
                    found = {
                        w.text: w.page
                        for w in words
                        if w.text in ("Lefthead", "Righthead") and w.y1 > 80
                    }
                    self.assertEqual(tuple(sorted(found)), heads)
                    if len(found) == 2:
                        self.assertEqual(found["Righthead"], found["Lefthead"] + 1)

    def test_instructions_from(self):
        expected = {
            "combined": ("Lrubric", "Rrubric"),
            "both": ("Lrubric", "Rrubric"),
            "primary": ("Lrubric",),
            "alt": ("Rrubric",),
        }
        for engine in self.engines():
            for layout in _LAYOUTS:
                for value, rubrics in expected.items():
                    with self.subTest(engine=engine, layout=layout, value=value):
                        found = _found(
                            self._render(engine, layout, "instructions", value)
                        )
                        shown = tuple(r for r in ("Lrubric", "Rrubric") if r in found)
                        self.assertEqual(shown, rubrics)

    def test_bookmarks_from_in_the_table_of_contents(self):
        expected = {
            "combined": "Lefthead · Righthead",
            "primary": "Lefthead",
            "alt": "Righthead",
        }
        for engine in self.engines():
            for value, title in expected.items():
                with self.subTest(engine=engine, value=value):
                    words = self._render(
                        engine,
                        "pairs",
                        "bookmarks",
                        value,
                        {"table_of_contents": {"enabled": True}},
                    )
                    toc_page = min(
                        w.page for w in words if w.text.lower() == "contents"
                    )
                    # Leader dots can run into the last word of an entry.
                    line_words = [
                        w.text.rstrip(".")
                        for w in words
                        if w.page == toc_page
                        and w.text.rstrip(".") in ("Lefthead", "Righthead", "·")
                    ]
                    self.assertEqual(" ".join(line_words), title)


_TWO_HEADS = document(
    "<tei:div><tei:head>Firsthead</tei:head><tei:head>Secondhead</tei:head>"
    f"<tei:p>{words_text('w', 60)}</tei:p></tei:div>"
)
_NESTED = document(
    f"<tei:div><tei:head>Outerhead</tei:head><tei:p>{words_text('a', 30)}</tei:p>"
    f"<tei:div><tei:head>Innerhead</tei:head><tei:p>{words_text('w', 60)}</tei:p>"
    "</tei:div></tei:div>"
)


def _clean(text: str) -> str:
    return text.replace("\u200e", "").rstrip(".")


class TestHeadingsInOneText(EngineTestCase):
    def test_a_second_head_is_the_translated_title_under_the_first(self):
        for engine in self.engines():
            with self.subTest(engine=engine):
                words = self.render(
                    _TWO_HEADS, {"table_of_contents": {"enabled": True}}, engine
                )
                body = max(w.page for w in words if w.text == "w0")
                # The heading, not the running head that repeats it.
                first = max(
                    (w for w in words if w.page == body and w.text == "Firsthead"),
                    key=lambda w: w.height,
                )
                second = next(
                    w
                    for w in words
                    if w.page == body and w.text == "Secondhead" and w.y1 > first.y1
                )
                w0 = next(w for w in words if w.text == "w0")
                self.assertLess(first.y1, second.y1)
                self.assertLess(second.y1, w0.y1)
                self.assertLess(second.height, first.height * 0.8)
                # One entry in the contents, naming the section in both languages.
                toc = [
                    w
                    for w in words
                    if w.page < body and _clean(w.text) in ("Firsthead", "Secondhead")
                ]
                self.assertEqual(
                    [_clean(w.text) for w in toc], ["Firsthead", "Secondhead"]
                )
                self.assertAlmostEqual(toc[0].y1, toc[1].y1, delta=1)

    def test_a_nested_division_without_a_level_is_a_level_down(self):
        for engine in self.engines():
            with self.subTest(engine=engine):
                words = self.render(
                    _NESTED, {"table_of_contents": {"enabled": True}}, engine
                )
                body = max(w.page for w in words if w.text == "w0")
                outer = max(
                    (w for w in words if w.page == body and w.text == "Outerhead"),
                    key=lambda w: w.height,
                )
                inner = max(
                    (w for w in words if w.page == body and w.text == "Innerhead"),
                    key=lambda w: w.height,
                )
                self.assertLess(inner.height, outer.height * 0.95)
                toc = {
                    _clean(w.text): w
                    for w in words
                    if w.page < body and _clean(w.text) in ("Outerhead", "Innerhead")
                }
                self.assertGreater(toc["Innerhead"].x0, toc["Outerhead"].x0 + 5)


if __name__ == "__main__":
    unittest.main()
