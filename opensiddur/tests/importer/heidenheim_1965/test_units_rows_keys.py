"""The opt-in unit keys of the Yom Kippur day Musaf modules (scans 262–485):
documentary rows, nested divisions and line groups, verse contexts and block ids."""

import unittest

from lxml import etree

from opensiddur.importer.scan.authoring import XML
from opensiddur.tests.importer.heidenheim_1965.test_units_excerpt_keys import (
    NS,
    fragment,
    render,
)

POEM = "urn:x-opensiddur:text:poem:invented"


def local(node):
    return etree.QName(node).localname


def milestones(parent):
    return [(m.get("unit"), m.get("corresp")) for m in parent.iter("{*}milestone")]


def row(n, **fields):
    return {
        "paragraph": n,
        "row": f"{POEM}/row_{n}",
        "corresp": f"{POEM}/row_{n}/part_1",
        "fragments": [fragment("אב")],
        **fields,
    }


class RowTests(unittest.TestCase):
    def test_each_row_ends_where_the_next_begins(self):
        root = render(row(1), row(2), poetry={"he": True})
        self.assertEqual(
            [
                ("row", POEM + "/row_1"),
                ("prayer-part", POEM + "/row_1/part_1"),
                ("row", None),
                ("row", POEM + "/row_2"),
                ("prayer-part", POEM + "/row_2/part_1"),
            ],
            milestones(root.find(".//t:body", NS))[:5],
        )

    def test_rows_outside_their_lines(self):
        root = render(
            row(1, row_outside_block=True),
            row(2, row_outside_block=True, end_row=True, end_row_outside_block=True),
            poetry={"he": True},
        )
        lg = root.find(".//t:lg", NS)
        self.assertEqual(
            [
                "milestone",
                "milestone",
                "l",
                "milestone",
                "milestone",
                "milestone",
                "l",
                "milestone",
            ],
            [local(child) for child in lg],
        )
        for line in lg.findall("t:l", NS):
            # Only the unit's closing prayer part, at its very end, is inside.
            self.assertEqual(
                [("prayer-part", None)] if line is lg.findall("t:l", NS)[-1] else [],
                milestones(line),
            )

    def test_a_row_closed_inside_its_line(self):
        root = render(row(1, end_row=True), poetry={"he": True})
        line = root.find(".//t:l", NS)
        self.assertEqual([("row", None), ("prayer-part", None)], milestones(line)[-2:])


class StructureTests(unittest.TestCase):
    def test_an_inner_line_group_holds_the_rest(self):
        root = render(
            {"paragraph": 1, "fragments": [fragment("אב")]},
            {"paragraph": 2, "inner_line_group": POEM, "fragments": [fragment("גד")]},
            {"paragraph": 3, "fragments": [fragment("הו")]},
            poetry={"he": True},
        )
        outer = root.find(".//t:body//t:lg", NS)
        inner = outer.find("t:lg", NS)
        self.assertEqual(POEM, inner.get("corresp"))
        self.assertEqual(1, len(outer.findall("t:l", NS)))
        self.assertEqual(2, len(inner.findall("t:l", NS)))

    def test_a_division_inside_another(self):
        root = render(
            {
                "paragraph": 1,
                "division": {"inner": {"corresp": POEM}},
                "fragments": [fragment("אב")],
            },
        )
        inner = root.find(f'.//t:div[@corresp="{POEM}"]', NS)
        self.assertEqual("div", local(inner.getparent()))
        self.assertIsNone(inner.getparent().get("corresp"))

    def test_a_division_within_the_one_before(self):
        root = render(
            {"paragraph": 1, "division": {}, "fragments": [fragment("אב")]},
            {
                "paragraph": 2,
                "division": {"corresp": POEM, "within": True},
                "fragments": [fragment("גד")],
            },
        )
        inner = root.find(f'.//t:div[@corresp="{POEM}"]', NS)
        self.assertIsNotNone(inner.getparent().find("t:p", NS))

    def test_a_block_id(self):
        root = render(
            {
                "paragraph": 1,
                "block_id": "printed_block_1",
                "fragments": [fragment("אב")],
            }
        )
        self.assertEqual(
            "printed_block_1", root.find(".//t:body//t:p", NS).get(XML + "id")
        )


class VerseContextTests(unittest.TestCase):
    def test_a_half_verse_inside_its_verse_context(self):
        context = "urn:x-opensiddur:text:siddur:invented/verse_context"
        root = render(
            {
                "paragraph": 1,
                "corresp": "urn:x-opensiddur:text:bible:psalms/7/1/a",
                "chapter_context": "urn:x-opensiddur:text:siddur:invented/chapter_context",
                "verse_context": context,
                "end_reference": True,
                "fragments": [fragment("אב")],
            }
        )
        self.assertEqual(
            [
                ("chapter", "urn:x-opensiddur:text:siddur:invented/chapter_context"),
                ("verse", context),
                ("half-verse", "urn:x-opensiddur:text:bible:psalms/7/1/a"),
                ("half-verse", None),
                ("verse", None),
                ("chapter", None),
            ],
            milestones(root.find(".//t:body", NS)),
        )

    def test_a_quoted_chapter_names_its_source(self):
        root = render(
            {
                "paragraph": 1,
                "source": "urn:x-opensiddur:text:bible:psalms/7/1",
                "source_type": "quotation",
                "source_reference": "urn:x-opensiddur:text:bible:psalms/7/1",
                "anonymous_reference": True,
                "chapter_corresp": POEM + "/quote/chapter",
                "chapter_source": "urn:x-opensiddur:text:bible:psalms/7",
                "fragments": [fragment("אב")],
            },
            shallow_quote_contexts=True,
        )
        chapter = root.find('.//t:milestone[@unit="chapter"]', NS)
        self.assertEqual("urn:x-opensiddur:text:bible:psalms/7", chapter.get("source"))


if __name__ == "__main__":
    unittest.main()
