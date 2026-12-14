"""Labelled lists, in every PDF engine: each label on a line of its own above its item,
and the item's lines indented on both sides by `typography.lists.item_indent`."""

import unittest

from opensiddur.tests.exporter.engine_helpers import (
    EngineTestCase,
    document,
    words_text,
)

_LIST = document(
    f"<tei:div><tei:p>{words_text('b', 60)}</tei:p>"
    "<tei:list><tei:label>Firstlabel</tei:label>"
    f"<tei:item><tei:p>{words_text('i', 60)}</tei:p></tei:item>"
    "<tei:label>Secondlabel</tei:label>"
    f"<tei:item><tei:p>{words_text('j', 60)}</tei:p></tei:item></tei:list>"
    f"<tei:p>{words_text('c', 60)}</tei:p></tei:div>"
)


def _edges(words, prefix):
    ws = [w for w in words if w.text.startswith(prefix) and w.text[1:].isdigit()]
    return min(w.x0 for w in ws), max(w.x1 for w in ws)


class TestLists(EngineTestCase):
    def test_items_are_indented_by_the_setting(self):
        for engine in self.engines():
            for indent in ("2em", "4em"):
                with self.subTest(engine=engine, indent=indent):
                    words = self.render(
                        _LIST, {"lists": {"item_indent": indent}}, engine
                    )
                    body = _edges(words, "b")
                    em = float(indent[:-2]) * 10.95 * 72 / 72.27
                    for prefix in ("i", "j"):
                        item = _edges(words, prefix)
                        self.assertAlmostEqual(item[0] - body[0], em, delta=1)
                        self.assertAlmostEqual(body[1] - item[1], em, delta=3)
                    after = _edges(words, "c")
                    self.assertAlmostEqual(after[0], body[0], delta=1)

    def test_each_label_is_on_its_own_line_above_its_item(self):
        for engine in self.engines():
            with self.subTest(engine=engine):
                words = self.render(_LIST, None, engine)
                for label, prefix in (("Firstlabel", "i0"), ("Secondlabel", "j0")):
                    lw = next(w for w in words if label.lower() in w.text.lower())
                    first = next(w for w in words if w.text == prefix)
                    self.assertLess(lw.y1, first.y1 - 8)
                    same_line = [
                        w
                        for w in words
                        if w is not lw and w.page == lw.page and abs(w.y1 - lw.y1) < 2
                    ]
                    self.assertEqual(same_line, [])


if __name__ == "__main__":
    unittest.main()
