import json
import unittest

from lxml import html as lxml_html

from opensiddur.exporter.html.parts import (
    _REF,
    NEEDS_SCRIPTS,
    REF_OPEN,
    REPEAT_SOURCES,
    cut,
    expand,
    layout_main,
    pack,
    parts_json,
    store_repeats,
    unpack,
)


def _row(n: int) -> str:
    return (
        f'<div class="par r{n}"><div class="col col-primary"><p id="v{n}">א{n}</p></div>'
        f'<div class="col col-parallel"><p>a{n}</p></div></div>'
    )


def _book(sections: int = 4, rows: int = 10) -> str:
    body = ""
    n = 0
    for s in range(sections):
        body += f'<section class="div c{s}" id="s{s}"><h2>Section {s}</h2>'
        body += '<div class="tr c9">'
        for _ in range(rows):
            body += _row(n)
            n += 1
        body += "</div></section>"
    return f'<main class="os-book" lang="he"><div class="text">{body}</div></main>'


def _text(html: str) -> str:
    return lxml_html.fragment_fromstring(html, create_parent="div").text_content()


class TestCut(unittest.TestCase):
    def test_parts_hold_every_unit_in_order(self):
        main = _book()
        shell, parts = cut(main, target=40)
        self.assertGreater(len(parts), 1)
        self.assertEqual(
            _text("".join(p.html for p in parts)),
            lxml_html.fragment_fromstring(main).text_content(),
        )
        self.assertEqual(shell, '<main class="os-book" lang="he"></main>')

    def test_parts_start_at_headings(self):
        _, parts = cut(_book(), target=40)
        for part in parts:
            first = lxml_html.fragment_fromstring(part.html, create_parent="div")
            heading = next(first.iter("h2"), None)
            self.assertIsNotNone(heading)
            self.assertTrue(_text(part.html).startswith(heading.text_content()))

    def test_rows_are_never_divided(self):
        _, parts = cut(_book(sections=1, rows=30), target=20)
        for part in parts:
            root = lxml_html.fragment_fromstring(part.html, create_parent="div")
            for row in root.find_class("par"):
                self.assertEqual(len(row.find_class("col")), 2)

    def test_wrappers_are_rebuilt_with_their_classes_and_one_id(self):
        # One section too large for one part: its rows go to several, each inside a copy
        # of the section and of its transclusion.
        _, parts = cut(_book(sections=1, rows=60), target=40)
        self.assertGreater(len(parts), 1)
        ids = []
        for part in parts:
            root = lxml_html.fragment_fromstring(part.html, create_parent="div")
            self.assertTrue(root.find_class("c0"))
            self.assertTrue(root.find_class("c9"))
            ids += [e.get("id") for e in root.iter() if e.get("id") == "s0"]
        self.assertEqual(ids, ["s0"])

    def test_outline_names_headings_and_ids(self):
        _, parts = cut(_book(), target=40)
        headings = [h for p in parts for h in p.headings]
        self.assertEqual([h.text for h in headings], [f"Section {s}" for s in range(4)])
        self.assertTrue(all(h.id for h in headings))
        self.assertIn("c1", headings[1].classes)
        self.assertIn("v0", parts[0].ids)

    def test_covers_name_the_conditions_hiding_every_block(self):
        book = (
            '<main class="os-book"><div class="text">'
            '<div class="tr c1"><div class="par r1"><p>a</p></div></div>'
            '<section class="div"><div class="cm m2"><span class="cm-br"></span></div>'
            '<div class="tr c2 c3"><p>b</p></div></section>'
            "</div></main>"
        )
        _, parts = cut(book, target=1000)
        self.assertEqual(parts[0].covers, [["c1"], ["c2", "c3"]])

    def test_covers_are_empty_when_a_block_always_shows(self):
        book = (
            '<main class="os-book"><div class="text">'
            '<div class="tr c1"><p>a</p></div><p>always</p>'
            "</div></main>"
        )
        _, parts = cut(book, target=1000)
        self.assertEqual(parts[0].covers, [])

    def test_parts_json(self):
        _, parts = cut(_book(), target=40)
        data = parts_json(parts)
        self.assertEqual(unpack(data["parts"][0]), parts[0].html)
        ids = json.loads(unpack(data["ids"]))
        self.assertEqual(ids["v0"], 0)
        self.assertEqual(ids["s3"], len(parts) - 1)
        self.assertEqual(len(data["outline"]), len(parts))

    def test_layout_main_writes_the_first_part_and_a_notice(self):
        shell, parts = cut(_book(), target=40)
        main = layout_main(shell, parts)
        self.assertTrue(main.startswith('<main class="os-book" lang="he">'))
        self.assertIn(f'<div class="os-part" data-part="0">{parts[0].html}</div>', main)
        self.assertTrue(main.endswith(NEEDS_SCRIPTS + "</main>"))

    def test_pack_round_trips(self):
        self.assertEqual(unpack(pack("שלום <p>")), "שלום <p>")


def _verse(n: int) -> str:
    return (
        f'<div class="col col-primary"><section class="div"><p><span class="v">{n}</span>'
        f"{f'וַיְדַבֵּר{n} ' * 20}</p></section></div>"
    )


def _reading(row: int, verses: range) -> str:
    """A reading as an occasion holds it: its own rows (each with its own class) around
    verses that other occasions read too."""
    return "".join(
        f'<div class="par r{row + i}">{_verse(v)}</div>' for i, v in enumerate(verses)
    )


class TestRepeats(unittest.TestCase):
    def test_a_repeated_reading_is_stored_once(self):
        texts = [
            "<h2>Shabbat</h2>" + _reading(0, range(1, 30)),
            "<h2>Monday</h2>" + _reading(100, range(1, 10)),
            "<h2>Thursday</h2>" + _reading(200, range(5, 20)),
        ]
        stored = store_repeats(texts)
        self.assertEqual(stored[0], texts[0])
        for number, text in enumerate(texts):
            self.assertEqual(expand(stored, number), text)
        self.assertLess(len(stored[1]), len(texts[1]) // 4)
        self.assertLess(len(stored[2]), len(texts[2]) // 4)
        # Each occasion keeps its own heading.
        self.assertIn("<h2>Thursday</h2>", stored[2])

    def test_references_name_plain_text_of_earlier_parts(self):
        texts = [_reading(0, range(1, 10))]
        texts += [_reading(100 * n, range(1, 10)) for n in range(1, 5)]
        stored = store_repeats(texts)
        for number, text in enumerate(stored):
            for match in _REF.finditer(text):
                part, start, length = (int(g) for g in match.groups())
                self.assertLess(part, number)
                self.assertNotIn(REF_OPEN, stored[part][start : start + length])

    def test_a_part_refers_to_few_earlier_parts(self):
        texts = [_reading(100 * n, range(10 * n, 10 * n + 5)) for n in range(8)]
        texts.append(_reading(1000, range(80)))
        stored = store_repeats(texts)
        self.assertEqual(expand(stored, 8), texts[8])
        sources = {m.group(1) for m in _REF.finditer(stored[8])}
        self.assertEqual(len(sources), REPEAT_SOURCES)

    def test_text_holding_the_reference_marks_is_stored_as_it_is(self):
        texts = [_reading(0, range(1, 5)) + REF_OPEN, _reading(10, range(1, 5))]
        self.assertEqual(store_repeats(texts), texts)

    def test_parts_json_stores_repeats(self):
        book = _book().replace("</div></main>", "")
        repeated = '<section class="div" id="again"><h2>Again</h2>'
        repeated += "".join(_verse(v) for v in range(1, 30)) + "</section>"
        book += repeated + repeated.replace("again", "more") + "</div></main>"
        _, parts = cut(book, target=40)
        data = parts_json(parts)
        stored = [unpack(p) for p in data["parts"]]
        self.assertTrue(any(REF_OPEN in text for text in stored))
        for number, part in enumerate(parts):
            self.assertEqual(expand(stored, number), part.html)


if __name__ == "__main__":
    unittest.main()
