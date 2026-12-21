"""The opt-in unit keys of the Yom Kippur day passages with one-off shapes: pages
restated, lines directly in the division, parts that overlap a reference or lie
inside a quoted verse, anchors and conditions inside a verse, a quoted part with no
verse milestone, a context chapter's source, a rubric that is a whole reference,
citations of several references and quotations in a printing's wording."""

import unittest

from lxml import etree

from opensiddur.tests.importer.heidenheim_1965.test_units_excerpt_keys import (
    NS,
    fragment,
    render,
)

XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
EXODUS = "urn:x-opensiddur:text:bible:exodus/34/"
PSALM = "urn:x-opensiddur:text:bible:psalms/29/"
HERE = "urn:x-opensiddur:text:prayer:invented"
VARIANT = "urn:x-opensiddur:condition:siddur:invented/printing"


def line(n, **fields):
    return {"paragraph": n, "fragments": [fragment("אב")], **fields}


def names(parent):
    """Local names of `parent`'s descendants (milestones with their unit)."""
    out = []
    for e in parent.iter():
        if not isinstance(e.tag, str) or e is parent:
            continue
        name = etree.QName(e).localname
        if name == "milestone":
            name += ":" + e.get("unit") + ("+" if e.get("corresp") else "")
        out.append(name)
    return out


def quoted(text, **fields):
    """A verse quoted inside a part, with its words as the segment's fragments."""
    return {
        "paragraph": 1,
        "fragments": text,
        "source_reference": PSALM + "10",
        "chapter_corresp": HERE + "/chapter",
        **fields,
    }


class PageTests(unittest.TestCase):
    def test_a_page_restated_on_the_same_scan(self):
        root = render(
            line(1),
            line(2, fragments=[fragment("גד", repeat_page=True)]),
        )
        self.assertEqual(2, len(root.findall(".//t:body//t:pb", NS)))

    def test_the_same_page_is_otherwise_not_restated(self):
        root = render(line(1), line(2, fragments=[fragment("גד")]))
        self.assertEqual(1, len(root.findall(".//t:body//t:pb", NS)))


class LinesInDivisionTests(unittest.TestCase):
    def test_lines_without_a_line_group(self):
        root = render(
            line(1), line(2), poetry={"he": True}, lines_in_division={"he": True}
        )
        self.assertIsNone(root.find(".//t:body//t:lg", NS))
        self.assertEqual(2, len(root.findall(".//t:body/t:div/t:l", NS)))


class OverlappingPartTests(unittest.TestCase):
    def test_a_verse_part_across_a_half_verse(self):
        part = {"unit": "verse-part", "corresp": EXODUS + "6/adonai_adonai"}
        root = render(
            line(1, corresp=EXODUS + "6/a"),
            {
                "paragraph": 1,
                "corresp": EXODUS + "6/b",
                "fragments": [fragment("אב", milestones=[part])],
                "end_milestones": ["verse-part"],
                "end_reference": True,
            },
        )
        p = root.find(".//t:body//t:p", NS)
        sequence = names(p)
        self.assertIn("milestone:verse-part+", sequence)
        # The part ends before the reference does.
        self.assertLess(
            sequence.index("milestone:verse-part"),
            sequence.index("milestone:half-verse"),
        )

    def test_parts_of_a_quoted_verse_inside_its_quotation(self):
        first = {"unit": "verse-part", "corresp": PSALM + "10/one"}
        second = {"unit": "verse-part", "corresp": PSALM + "10/two"}
        root = render(
            quoted(
                [
                    fragment("אב ", milestones=[first]),
                    fragment("גד", milestones=[second]),
                ],
                source=PSALM + "10",
                source_type="quotation",
                continuous_source=True,
                end_milestones=["verse-part"],
            )
        )
        span = root.find(".//t:seg[@type='quotation']", NS)
        self.assertEqual(
            [PSALM + "10/two"],
            [m.get("corresp") for m in span.findall("t:milestone", NS)],
        )
        closers = [
            m.get("unit") for m in root.iter("{*}milestone") if m.get("corresp") is None
        ]
        self.assertEqual(["verse-part", "verse", "chapter"], closers)


class QuotedPartTests(unittest.TestCase):
    def test_a_part_without_its_verse_milestone(self):
        root = render(
            quoted(
                [fragment("אב")],
                source_reference_part={
                    "unit": "half-verse",
                    "n": "b",
                    "corresp": PSALM + "10/b",
                },
                part_without_verse=True,
            )
        )
        units = [m.get("unit") for m in root.iter("{*}milestone")]
        self.assertEqual(["chapter", "half-verse", "half-verse", "chapter"], units)


class InsideAVerseTests(unittest.TestCase):
    def test_an_anchor_between_the_verse_words(self):
        root = render(
            quoted(
                [
                    fragment("אב", join_next=True),
                    fragment(" גד", anchor={"id": "note_1", "n": "*"}),
                ]
            )
        )
        anchor = root.find(".//t:anchor", NS)
        self.assertEqual(("note_1", "*"), (anchor.get(XML_ID), anchor.get("n")))
        self.assertEqual(
            2, len([m for m in root.iter("{*}milestone") if m.get("unit") == "verse"])
        )

    def test_a_condition_on_words_in_a_quotation(self):
        gate = {
            "conditions": [{"type": "opensiddur:variant", "features": {VARIANT: True}}],
            "marked": True,
        }
        root = render(
            quoted(
                [
                    fragment("אב "),
                    fragment("גד", condition=gate, end_condition=True),
                    fragment(" הו"),
                ],
                source=PSALM + "10",
                source_type="quotation",
                continuous_source=True,
            )
        )
        span = root.find(".//t:seg[@type='quotation']", NS)
        condition = span.find("j:conditional", NS)
        self.assertEqual("marked", condition.get("type"))
        end = span.find("j:endConditional", NS)
        self.assertEqual("#" + condition.get(XML_ID), end.get("target"))
        self.assertEqual("גד", condition.tail)

    def test_a_condition_ends_with_its_fragment(self):
        gate = {
            "conditions": [{"type": "opensiddur:variant", "features": {VARIANT: True}}]
        }
        with self.assertRaises(ValueError):
            render(quoted([fragment("גד", condition=gate)]))


class ContextChapterSourceTests(unittest.TestCase):
    def test_the_context_chapter_names_the_quoted_chapter(self):
        root = render(
            line(
                1,
                corresp=PSALM + "3",
                chapter_context=HERE + "/chapter",
                chapter_context_source="urn:x-opensiddur:text:bible:psalms/29",
            )
        )
        chapter = [m for m in root.iter("{*}milestone") if m.get("unit") == "chapter"][
            0
        ]
        self.assertEqual(
            (HERE + "/chapter", "urn:x-opensiddur:text:bible:psalms/29"),
            (chapter.get("corresp"), chapter.get("source")),
        )


class RubricReferenceTests(unittest.TestCase):
    def test_a_cue_inside_its_reference(self):
        root = render(
            line(
                1,
                fragments=[fragment("", page_start=False)],
                corresp=HERE + "/navigation",
                reference_unit="navigation",
                instructions=[
                    {"text": "ועל כלם וכו׳.", "reference": HERE + "/refrain"}
                ],
                instructions_in_reference=True,
                close_reference=True,
            )
        )
        p = root.find(".//t:body//t:p", NS)
        self.assertEqual(
            ["milestone:navigation+", "note", "ref", "milestone:navigation"],
            names(p),
        )
        self.assertEqual(HERE + "/refrain", p.find("t:note/t:ref", NS).get("target"))


class CitationReferencesTests(unittest.TestCase):
    def test_several_references_with_words_between(self):
        citation = {
            "scan": "s10",
            "text": "",
            "note_type": "citation",
            "references": [
                {"text": "Jes. 57", "target": EXODUS + "1"},
                {"text": "; "},
                {"text": "58", "target": EXODUS + "2"},
            ],
        }
        root = render(line(1), citations={"he": [citation]})
        p = root.find(".//t:standOff/t:note/t:p", NS)
        self.assertEqual(
            [EXODUS + "1", EXODUS + "2"],
            [r.get("target") for r in p.findall("t:ref", NS)],
        )
        self.assertEqual("Jes. 57; 58", "".join(p.itertext()))


class OptionQuotationTests(unittest.TestCase):
    def test_a_quotation_in_a_printing_wording(self):
        reading = {
            "corresp": VARIANT,
            "parts": [
                {"text": "אב "},
                {
                    "text": "גד הו",
                    "quotation": {
                        "source": PSALM + "10",
                        "type": "quotation",
                        "chapter_corresp": HERE + "/chapter",
                        "verse_corresp": HERE + "/verse",
                    },
                    "parts": [{"text": "גד", "divine_name": True}, {"text": " הו"}],
                },
            ],
        }
        alternative = {
            "printed": "אב",
            "readings": [{"text": "אב", "corresp": VARIANT + "_1"}, reading],
        }
        root = render(line(1, fragments=[fragment("אב", alternatives=[alternative])]))
        span = root.findall(".//j:option", NS)[1].find("t:seg", NS)
        self.assertEqual(PSALM + "10", span.get("source"))
        self.assertEqual(
            [
                "milestone:chapter+",
                "milestone:verse+",
                "divineName",
                "milestone:verse",
                "milestone:chapter",
            ],
            names(span),
        )
        self.assertEqual("גד הו", "".join(span.itertext()))


if __name__ == "__main__":
    unittest.main()
