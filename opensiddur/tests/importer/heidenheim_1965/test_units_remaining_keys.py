"""The opt-in unit keys of the last Yom Kippur day modules: a poem's own line group,
divisions at a depth, a bare wrapping division, a chapter that is the module, and the
smaller interpretations of the remaining passages (Names beside printings, printings'
own pages, conditions, anchors, notes and corrections)."""

import unittest

from lxml import etree

from opensiddur.tests.importer.heidenheim_1965.test_units_excerpt_keys import (
    NS,
    fragment,
    render,
)

POEM = "urn:x-opensiddur:text:poem:invented"
CHAPTER = "urn:x-opensiddur:text:bible:psalms/121"


def skeleton(root):
    """(depth, tag, corresp) of every div and lg in the body."""
    out = []

    def walk(node, depth):
        for child in node:
            if not isinstance(child.tag, str):
                continue
            name = etree.QName(child).localname
            if name in ("div", "lg"):
                out.append((depth, name, child.get("corresp")))
                walk(child, depth + 1)
            else:
                walk(child, depth)

    walk(root.find(".//t:body", NS), 0)
    return out


def line(n, **fields):
    return {"paragraph": n, "fragments": [fragment("אב")], **fields}


class LineGroupTests(unittest.TestCase):
    def test_the_line_group_names_the_poem(self):
        root = render(line(1, line_group_corresp=POEM), line(2), poetry={"he": True})
        self.assertEqual(POEM, root.find(".//t:lg", NS).get("corresp"))
        self.assertEqual(2, len(root.findall(".//t:lg/t:l", NS)))

    def test_only_the_opening_line_names_it(self):
        with self.assertRaises(ValueError):
            render(line(1), line(2, line_group_corresp=POEM), poetry={"he": True})


class DivisionTests(unittest.TestCase):
    def test_divisions_at_a_depth(self):
        root = render(
            line(1, division={"inner": {}}),
            line(2, division={"corresp": POEM + "/stanza_2", "depth": 2}),
            line(3, division={"depth": 2}),
        )
        self.assertEqual(
            [
                (1, "div", None),
                (2, "div", None),
                (2, "div", POEM + "/stanza_2"),
                (2, "div", None),
            ],
            skeleton(root)[1:],
        )

    def test_a_depth_needs_an_open_division(self):
        with self.assertRaises(ValueError):
            render(line(1, division={"depth": 2}))

    def test_the_first_subdivision_opens_an_outer_division(self):
        root = render(
            line(1, division={"corresp": POEM + "/row_1", "outer": {}}),
            line(2, division={"corresp": POEM + "/row_2", "depth": 2}),
        )
        self.assertEqual(
            [
                (1, "div", None),
                (2, "div", POEM + "/row_1"),
                (2, "div", POEM + "/row_2"),
            ],
            skeleton(root)[1:],
        )


class WrapperTests(unittest.TestCase):
    def test_bare_wrapper(self):
        root = render(line(1), bare_wrapper={"he": True})
        self.assertEqual(
            [(0, "div", None), (1, "div", "urn:x-opensiddur:text:prayer:invented")],
            skeleton(root),
        )


class ChapterDivisionTests(unittest.TestCase):
    def verse(self, n):
        return {
            "paragraph": 1,
            "corresp": f"{CHAPTER}/{n}",
            "fragments": [fragment("אב ")],
        }

    def test_the_division_is_the_chapter(self):
        root = render(
            self.verse(1),
            self.verse(2),
            urn=CHAPTER,
            map_root=True,
            chapter_division=True,
        )
        self.assertEqual([(0, "div", CHAPTER)], skeleton(root))
        units = [m.get("unit") for m in root.iter("{*}milestone")]
        self.assertNotIn("chapter", units)
        self.assertEqual(
            [f"{CHAPTER}/1", f"{CHAPTER}/2"],
            [m.get("corresp") for m in root.iter("{*}milestone") if m.get("corresp")],
        )


VARIANT = "urn:x-opensiddur:condition:prayer:invented/printing"
CONDITIONS = [{"type": "opensiddur:variant", "features": {VARIANT: True}}]


class ConditionTests(unittest.TestCase):
    def scope(self, root):
        return root.find(".//j:conditional", NS)

    def test_marked_in_one_language(self):
        root = render(line(1), conditions=CONDITIONS, marked={"he": True})
        self.assertEqual("marked", self.scope(root).get("type"))
        root = render(line(1), conditions=CONDITIONS, marked={"en": True})
        self.assertIsNone(self.scope(root).get("type"))

    def test_one_scope_over_following_segments(self):
        root = render(
            line(1, conditions=CONDITIONS, condition_following_segments=1),
            line(1),
        )
        self.assertEqual(1, len(root.findall(".//j:conditional", NS)))


class FragmentTests(unittest.TestCase):
    def test_a_reviewed_name(self):
        root = render(line(1, fragments=[fragment("אֵל", divine_name=True)]))
        self.assertEqual(["אֵל"], [n.text for n in root.iter("{*}divineName")])

    def test_an_empty_correction(self):
        root = render(line(1, fragments=[fragment("אב", corr="")]))
        choice = root.find(".//t:choice", NS)
        self.assertEqual("אב", choice.find("t:sic", NS).text)
        self.assertIsNotNone(choice.find("t:corr", NS))

    def test_anchors_side_by_side(self):
        root = render(line(1, anchor=["first", "second"]))
        self.assertEqual(
            ["first", "second"],
            [
                a.get("{http://www.w3.org/XML/1998/namespace}id")
                for a in root.iter("{*}anchor")
            ],
        )

    def test_a_printing_wording_on_its_own_page(self):
        reading = {
            "corresp": VARIANT,
            "seg": True,
            "seg_after": 0,
            "parts": [
                {
                    "text": "גד",
                    "page": {
                        "scan": "s12",
                        "printed_page": "6",
                        "printing": "elsewhere",
                    },
                }
            ],
        }
        alternative = {
            "printed": "אב",
            "readings": [{"text": "אב", "corresp": VARIANT + "_1"}, reading],
        }
        root = render(line(1, fragments=[fragment("אב", alternatives=[alternative])]))
        options = root.findall(".//j:option", NS)
        self.assertEqual(2, len(options))
        page = options[1].find("t:seg/t:pb", NS)
        self.assertEqual("1965 elsewhere", page.get("ed"))
        self.assertEqual("6", page.get("n"))


class HeaderTests(unittest.TestCase):
    def scopes(self, root):
        return root.findall(".//t:sourceDesc/t:bibl/t:biblScope", NS)

    def test_a_stated_page_range(self):
        root = render(line(1), page_range={"he": ["4", "7"]})
        self.assertEqual(
            ("4", "7"),
            (self.scopes(root)[0].get("from"), self.scopes(root)[0].get("to")),
        )

    def test_no_stated_pages(self):
        self.assertEqual(
            [], self.scopes(render(line(1), page_range={"he": [None, None]}))
        )


class QuotationTests(unittest.TestCase):
    def test_the_verse_names_its_source(self):
        source = "urn:x-opensiddur:text:bible:exodus/15/16"
        root = render(
            line(
                1,
                source=source + "/a",
                source_type="quotation",
                source_reference=source,
                source_reference_corresp="urn:x-opensiddur:text:prayer:invented/verse",
                source_reference_part={
                    "unit": "half-verse",
                    "n": "a",
                    "corresp": source + "/a",
                },
                verse_source=True,
            )
        )
        verse = [m for m in root.iter("{*}milestone") if m.get("unit") == "verse"][0]
        self.assertEqual(source, verse.get("source"))
        half = [m for m in root.iter("{*}milestone") if m.get("unit") == "half-verse"][
            0
        ]
        self.assertEqual(source + "/a", half.get("corresp"))


class NoteTests(unittest.TestCase):
    def citation(self, **fields):
        return {
            "he": [{"scan": "s10", "text": "הערה", "note_type": "commentary", **fields}]
        }

    def test_a_call_sign(self):
        root = render(line(1), citations=self.citation(n="*)"))
        self.assertEqual("*)", root.find(".//t:standOff/t:note", NS).get("n"))

    def test_words_without_a_paragraph(self):
        root = render(line(1), citations=self.citation(without_paragraph=True))
        note = root.find(".//t:standOff/t:note", NS)
        self.assertIsNone(note.find("t:p", NS))
        self.assertEqual("הערה", "".join(note.itertext()).strip())


class LeavingTheInnerLineGroupTests(unittest.TestCase):
    def test_lines_after_the_inner_line_group(self):
        root = render(
            line(1, inner_line_group=POEM),
            line(2),
            line(3, after_inner_line_group=True),
            poetry={"he": True},
        )
        outer = root.find(".//t:body//t:lg", NS)
        inner = outer.find("t:lg", NS)
        self.assertEqual(2, len(inner.findall("t:l", NS)))
        self.assertEqual(1, len(outer.findall("t:l", NS)))
        self.assertEqual("lg", etree.QName(outer[0]).localname)

    def test_no_inner_line_group_to_leave(self):
        with self.assertRaises(ValueError):
            render(line(1), line(2, after_inner_line_group=True), poetry={"he": True})


class ReferenceAnchorTests(unittest.TestCase):
    def test_an_anchor_inside_the_reference(self):
        root = render(
            line(
                1,
                corresp=POEM + "/part_1",
                end_reference=True,
                end_anchor=[
                    {"id": "inside", "inside_reference": True},
                    {"id": "after"},
                ],
            )
        )
        p = root.find(".//t:body//t:p", NS)
        names = [
            etree.QName(e).localname
            + ("=" + e.get("{http://www.w3.org/XML/1998/namespace}id", ""))
            * (etree.QName(e).localname == "anchor")
            for e in p
        ]
        self.assertEqual(
            ["milestone", "anchor=inside", "milestone", "anchor=after"], names
        )


class OptionNameTests(unittest.TestCase):
    def test_a_name_in_a_printing_wording(self):
        reading = {
            "corresp": VARIANT,
            "parts": [{"text": "אֵל", "divine_name": True}, {"text": " רַחוּם"}],
        }
        alternative = {
            "printed": "אב",
            "readings": [{"text": "אב", "corresp": VARIANT + "_1"}, reading],
        }
        root = render(line(1, fragments=[fragment("אב", alternatives=[alternative])]))
        option = root.findall(".//j:option", NS)[1]
        self.assertEqual(["אֵל"], [n.text for n in option.iter("{*}divineName")])
        self.assertEqual("אֵל רַחוּם", "".join(option.itertext()))


class PagesAfterReferenceTests(unittest.TestCase):
    def test_printings_pages_follow_the_row_and_part(self):
        pages = [
            {"scan": "s10", "printed_page": "5", "printing": "here"},
            {
                "scan": "s20",
                "printed_page": "9",
                "printing": "there",
                "after_reference": True,
            },
        ]
        root = render(
            line(
                1,
                row=POEM + "/row_1",
                corresp=POEM + "/row_1/part_1",
                fragments=[fragment("אב", printing_pages=pages)],
            )
        )
        p = root.find(".//t:body//t:p", NS)
        sequence = [
            e.get("ed") if etree.QName(e).localname == "pb" else e.get("unit")
            for e in p
            if etree.QName(e).localname in ("pb", "milestone")
        ]
        # The page that the extractor found after the milestones stays after them.
        self.assertEqual(
            ["1965 here", "row", "prayer-part", "1965 there"], sequence[:4]
        )


if __name__ == "__main__":
    unittest.main()
