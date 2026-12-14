"""Where the columns of a pair sit (`parallel.column_position`), how large an interleaved
translation is (`parallel.interleaved.translation_size`), and the links a PDF can carry
(`markers.scan_links.symbol`, `markers.skip_link`), in every PDF engine."""

import unittest

from opensiddur.tests.exporter.engine_helpers import (
    EngineTestCase,
    document,
    words_text,
)

_FS = (
    '<tei:fs type="opensiddur:override"><tei:f name="brit-milah">'
    '<tei:binary value="true"/></tei:f></tei:fs>'
)


def _pair(left: str, right: str) -> str:
    return (
        '<p:parallel column-order="primary_first">'
        f'<p:parallelItem role="primary" xml:lang="en"><tei:p>{left}</tei:p>'
        "</p:parallelItem>"
        f'<p:parallelItem role="parallel" xml:lang="en"><tei:p>{right}</tei:p>'
        "</p:parallelItem></p:parallel>"
    )


_PAIR = document(
    f"<tei:p>{words_text('b', 80)}</tei:p>"
    + _pair(words_text("l", 80), words_text("r", 80))
)


def _edges(words, prefix):
    ws = [w for w in words if w.text.startswith(prefix) and w.text[1:].isdigit()]
    return min(w.x0 for w in ws), max(w.x1 for w in ws)


class TestColumnPosition(EngineTestCase):
    def test_the_columns_share_out_the_spare_width(self):
        # The text block less the two columns is split before, between and after them:
        # left 0 : 2/3 : 1/3, center 1/4 : 1/2 : 1/4, right 1/3 : 2/3 : 0.
        shares = {
            "left": (0, 2 / 3, 1 / 3),
            "center": (1 / 4, 1 / 2, 1 / 4),
            "right": (1 / 3, 2 / 3, 0),
        }
        for engine in self.engines():
            for position, (before, between, after) in shares.items():
                with self.subTest(engine=engine, position=position):
                    words = self.render(
                        _PAIR, {"parallel": {"column_position": position}}, engine
                    )
                    b0, b1 = _edges(words, "b")
                    l0, l1 = _edges(words, "l")
                    r0, r1 = _edges(words, "r")
                    spare = (b1 - b0) - (l1 - l0) - (r1 - r0)
                    self.assertAlmostEqual(l0 - b0, before * spare, delta=2)
                    self.assertAlmostEqual(r0 - l1, between * spare, delta=2)
                    self.assertAlmostEqual(b1 - r1, after * spare, delta=2)


class TestTranslationSize(EngineTestCase):
    def test_the_translation_is_set_at_the_size(self):
        book = document(_pair(words_text("p", 30), words_text("t", 30)))
        # Named sizes of the 11pt class, as fractions of its 10.95pt normal size.
        sizes = {"small": 10 / 10.95, "x-small": 9 / 10.95, "8pt": 8 / 10.95}
        for engine in self.engines():
            for size, ratio in sizes.items():
                with self.subTest(engine=engine, size=size):
                    words = self.render(
                        book,
                        {
                            "parallel": {
                                "layout": "interleaved",
                                "interleaved": {"translation_size": size},
                            }
                        },
                        engine,
                    )
                    p = [w for w in words if w.text == "p0"][0]
                    t = [w for w in words if w.text == "t0"][0]
                    self.assertAlmostEqual(t.height / p.height, ratio, delta=0.03)


def _skip_book() -> str:
    return document(
        f"<tei:p>{words_text('a', 20)}</tei:p>"
        '<j:conditional xml:id="c1"><tei:note type="instruction">Onholidaysadd:'
        f"</tei:note>{_FS}</j:conditional>"
        f"<tei:p>{words_text('s', 300)}</tei:p>"
        '<j:endConditional target="#c1"/>'
        f"<tei:p>{words_text('z', 20)}</tei:p>"
    )


class TestSkipLink(EngineTestCase):
    def test_off_in_a_pdf_by_default(self):
        for engine in self.engines():
            with self.subTest(engine=engine):
                words = self.render(_skip_book(), None, engine)
                self.assertFalse([w for w in words if "↓" in w.text])

    def test_the_rubric_links_past_the_passage(self):
        for engine in self.engines():
            for symbol in ("↓", "⇩"):
                with self.subTest(engine=engine, symbol=symbol):
                    words, links = self.render(
                        _skip_book(),
                        {"markers": {"skip_link": {"enabled": True, "symbol": symbol}}},
                        engine,
                        links=True,
                    )
                    mark = next(w for w in words if w.text.endswith(symbol))
                    rubric = next(w for w in words if "Onholidaysadd" in w.text)
                    self.assertAlmostEqual(mark.y1, rubric.y1, delta=2)
                    link = next(
                        k
                        for k in links
                        if k.page == mark.page
                        and k.x0 - 1 <= (mark.x0 + mark.x1) / 2 <= k.x1 + 1
                        and k.y0 - 2 <= (mark.y0 + mark.y1) / 2 <= k.y1 + 2
                    )
                    last = next(w for w in words if w.text == "s299")
                    after = next(w for w in words if w.text == "z0")
                    self.assertEqual(link.dest_page, last.page)
                    if link.dest_y is not None:
                        self.assertGreater(link.dest_y, last.y0 - 2)
                        self.assertLess(link.dest_y, after.y1)


class TestScanLinkSymbol(EngineTestCase):
    def test_the_symbol_is_set(self):
        pb = '<tei:pb n="1" ed="1" facs="https://scan.example/page1"/>'
        book = document(
            f"<tei:p>{words_text('a', 10)} {pb}{words_text('b', 10)}</tei:p>"
        )
        for engine in self.engines():
            for symbol in ("↗", "※"):
                with self.subTest(engine=engine, symbol=symbol):
                    words, links = self.render(
                        book,
                        {
                            "markers": {
                                "scan_links": {"placement": "inline", "symbol": symbol}
                            }
                        },
                        engine,
                        links=True,
                    )
                    self.assertTrue([w for w in words if symbol in w.text])
                    self.assertIn(
                        "https://scan.example/page1", [k.uri for k in links if k.uri]
                    )


if __name__ == "__main__":
    unittest.main()
