"""The opt-in unit keys of the Yom Kippur eve modules (scans 44–216), on invented units."""

import unittest

from lxml import etree

from opensiddur.importer.heidenheim_1965 import modules, units
from opensiddur.importer.scan.authoring import TEI, XML
from opensiddur.tests.importer.heidenheim_1965.test_units_excerpt_keys import (
    DOCUMENTARY,
    NS,
    fragment,
    paragraph,
    render,
)

PRAYER = "urn:x-opensiddur:text:prayer:invented"


def local(node):
    return etree.QName(node).localname


class FragmentKeyTests(unittest.TestCase):
    def test_a_correction_keeps_the_printed_text_as_the_sic(self):
        p = paragraph(
            render({"paragraph": 1, "fragments": [fragment("אבג", corr="אבד")]})
        )
        choice = p.find("t:choice", NS)
        self.assertEqual("אבג", "".join(choice.find("t:sic", NS).itertext()))
        self.assertEqual("אבד", "".join(choice.find("t:corr", NS).itertext()))


class AnchorKeyTests(unittest.TestCase):
    def test_an_anchor_carries_its_call_sign(self):
        p = paragraph(
            render(
                {
                    "paragraph": 1,
                    "anchor": "note_one",
                    "anchor_n": "*",
                    "fragments": [fragment("אב")],
                }
            )
        )
        anchor = p.find("t:anchor", NS)
        self.assertEqual(("note_one", "*"), (anchor.get(XML + "id"), anchor.get("n")))

    def test_end_anchors_follow_the_words_in_order(self):
        p = paragraph(
            render(
                {
                    "paragraph": 1,
                    "end_anchor": [{"id": "first", "n": "1"}, {"id": "second"}],
                    "fragments": [fragment("אב")],
                }
            )
        )
        self.assertEqual("anchor", local(p[-1]))
        anchors = p.findall("t:anchor", NS)
        self.assertEqual(["first", "second"], [a.get(XML + "id") for a in anchors])
        self.assertEqual(["1", None], [a.get("n") for a in anchors])


class SourceKeyTests(unittest.TestCase):
    def test_unit_source_head_resp_and_author(self):
        root = render(
            {"paragraph": 1, "fragments": [fragment("אב")]},
            source=PRAYER + "/original",
            head={"he": "כותרת"},
            head_resp="#encoder",
            authors={"he": "המחבר"},
        )
        div = root.find(".//t:body/t:div", NS)
        self.assertEqual(PRAYER + "/original", div.get("source"))
        self.assertEqual("#encoder", div.find("t:head", NS).get("resp"))
        title_stmt = root.find(".//t:titleStmt", NS)
        self.assertEqual("author", local(title_stmt[1]))
        self.assertEqual("המחבר", title_stmt[1].text)

    def test_paragraph_source(self):
        p = paragraph(
            render(
                {
                    "paragraph": 1,
                    "paragraph_source": PRAYER + "/stanza",
                    "fragments": [fragment("אב")],
                }
            )
        )
        self.assertEqual(PRAYER + "/stanza", p.get("source"))

    def test_wrap_source_holds_the_rest_of_the_paragraph(self):
        p = paragraph(
            render(
                {"paragraph": 1, "fragments": [fragment("אב")]},
                {
                    "paragraph": 1,
                    "wrap_source": {"type": "quotation", "source": PRAYER + "/q"},
                    "fragments": [fragment("גד")],
                },
                {"paragraph": 1, "fragments": [fragment("הו")]},
            )
        )
        seg = p.find("t:seg", NS)
        self.assertEqual(
            ("quotation", PRAYER + "/q"), (seg.get("type"), seg.get("source"))
        )
        self.assertIn("גד", "".join(seg.itertext()))
        self.assertIn("הו", "".join(seg.itertext()))
        self.assertNotIn("אב", "".join(seg.itertext()))

    def test_a_condition_cannot_begin_inside_a_wrapped_span(self):
        with self.assertRaises(ValueError):
            render(
                {
                    "paragraph": 1,
                    "wrap_source": {"type": "quotation", "source": PRAYER + "/q"},
                    "fragments": [fragment("אב")],
                },
                {
                    "paragraph": 1,
                    "conditions": DOCUMENTARY,
                    "fragments": [fragment("גד")],
                },
            )

    def test_a_division_prints_its_heading(self):
        root = render(
            {
                "division": {"corresp": PRAYER + "/part", "head": "חלק"},
                "paragraph": 1,
                "fragments": [fragment("אב")],
            }
        )
        div = root.find(".//t:body/t:div/t:div", NS)
        self.assertEqual(PRAYER + "/part", div.get("corresp"))
        self.assertEqual("חלק", div.find("t:head", NS).text)


class ConditionKeyTests(unittest.TestCase):
    def conditional(self, **fields):
        root = render(
            {
                "paragraph": 1,
                "conditions": DOCUMENTARY,
                "fragments": [fragment("אב")],
                **fields,
            }
        )
        return root.find(".//j:conditional", NS)

    def test_marked_words_need_no_parentheses(self):
        self.assertEqual("marked", self.conditional(marked_words=True).get("type"))

    def test_condition_operator(self):
        conditional = self.conditional(condition_operator="any")
        self.assertIsNotNone(conditional.find("j:any", NS))
        with self.assertRaises(ValueError):
            self.conditional(condition_operator="some")


class IdentityKeyTests(unittest.TestCase):
    def test_a_whole_text_spans_its_rows(self):
        root = render(
            {
                "paragraph": 1,
                "begin_identity": {"unit": "poem", "corresp": PRAYER + "/poem"},
                "corresp": PRAYER + "/poem/line_1",
                "fragments": [fragment("אב")],
            },
            {
                "paragraph": 1,
                "corresp": PRAYER + "/poem/line_2",
                "end_identity": "poem",
                "fragments": [fragment("גד")],
            },
        )
        milestones = [
            (m.get("unit"), m.get("corresp"))
            for m in root.iterfind(".//t:milestone", NS)
            if m.get("unit") == "poem"
        ]
        self.assertEqual([("poem", PRAYER + "/poem"), ("poem", None)], milestones)
        p = paragraph(root)
        # The whole text closes after its last row's own reference.
        self.assertEqual(("milestone", "poem"), (local(p[-1]), p[-1].get("unit")))

    def test_end_identity_before_a_segment(self):
        p = paragraph(
            render(
                {"paragraph": 1, "fragments": [fragment("אב")]},
                {
                    "paragraph": 1,
                    "end_identity_before": "poem",
                    "fragments": [fragment("גד")],
                },
            )
        )
        units_ = [m.get("unit") for m in p.findall("t:milestone", NS)]
        self.assertIn("poem", units_)


class CloseReferenceTests(unittest.TestCase):
    def test_the_reference_ends_and_its_chapter_stays_open(self):
        root = render(
            {
                "paragraph": 1,
                "corresp": PRAYER + "/reading/psalms/7/1",
                "reference_unit": "verse",
                "source": "urn:x-opensiddur:text:bible:psalms/7/1",
                "chapter_corresp": PRAYER + "/reading/psalms/7",
                "close_reference": True,
                "fragments": [fragment("אב")],
            },
            {
                "paragraph": 2,
                "instructions": [{"language": "he", "text": "שני."}],
                "corresp": PRAYER + "/reading/psalms/7/2",
                "reference_unit": "verse",
                "source": "urn:x-opensiddur:text:bible:psalms/7/2",
                "end_reference": True,
                "fragments": [fragment("גד")],
            },
        )
        first, second = root.findall(".//t:body//t:p", NS)
        self.assertEqual(
            [("verse", None)],
            [
                (m.get("unit"), m.get("corresp"))
                for m in first.findall("t:milestone", NS)
            ][-1:],
        )
        # One chapter, opened once: the rubric falls between the verses, inside it.
        chapters = root.findall('.//t:milestone[@unit="chapter"]', NS)
        self.assertEqual(
            [PRAYER + "/reading/psalms/7", None], [m.get("corresp") for m in chapters]
        )
        self.assertEqual("note", local(second[0]))


class NavigationKeyTests(unittest.TestCase):
    def test_a_printed_page_reference(self):
        p = paragraph(
            render(
                {
                    "paragraph": 1,
                    "navigation": {
                        "text": "Continue",
                        "before": "on page ",
                        "target": PRAYER + "/later",
                        "after": ".",
                    },
                    "fragments": [fragment("אב")],
                }
            )
        )
        note = p.find("t:note", NS)
        self.assertEqual(
            ("instruction", "en"), (note.get("type"), note.get(XML + "lang"))
        )
        ref = note.find(".//t:ref", NS)
        self.assertEqual(PRAYER + "/later@invented-he", ref.get("target"))


class NoteTests(unittest.TestCase):
    def test_note_parts(self):
        note = etree.Element(f"{{{TEI}}}note")
        units.note_parts(
            note,
            [
                {
                    "text": "See",
                    "speaker": {"label": "Reader", "role": "reader", "language": "en"},
                },
                {"ref": {"text": "here", "target": "#there"}},
                {
                    "verse": {
                        "source_reference": "urn:x-opensiddur:text:bible:psalms/7/3",
                        "chapter_corresp": "urn:x-opensiddur:text:bible:psalms/7",
                        "source_reference_corresp": "urn:x-opensiddur:text:bible:psalms/7/3",
                        "text": "words",
                    }
                },
            ],
            "en",
        )
        self.assertEqual(
            ["note", "ref", "milestone", "milestone", "seg", "milestone", "milestone"],
            [local(child) for child in note],
        )
        self.assertEqual(units.ROLE + "reader", note[0].get("corresp"))
        self.assertEqual(
            [("chapter", "7"), ("verse", "3")],
            [(m.get("unit"), m.get("n")) for m in note.findall("t:milestone", NS)[:2]],
        )

    def test_an_unknown_speaker_role_is_an_error(self):
        with self.assertRaises(ValueError):
            units.speaker_note(etree.Element("x"), {"label": "x", "role": "nobody"})

    def test_anchored_notes_find_their_anchor(self):
        root = render(
            {"paragraph": 1, "anchor": "called", "fragments": [fragment("אב")]}
        )
        modules.anchored_notes(
            {"invented.xml": root},
            [
                {"id": "skipped", "anchor": "called", "file": "other.xml"},
                {
                    "id": "n1",
                    "existing_anchor": True,
                    "file": "invented.xml",
                    "anchor": "called",
                    "type": "comment",
                    "text": "A note",
                },
            ],
        )
        note = root.find("t:standOff/t:note", NS)
        self.assertEqual(("comment", "#called"), (note.get("type"), note.get("target")))
        self.assertEqual("A note", "".join(note.itertext()).strip())

    def test_anchored_notes_need_the_anchor(self):
        root = render({"paragraph": 1, "fragments": [fragment("אב")]})
        with self.assertRaises(ValueError):
            modules.anchored_notes(
                {"invented.xml": root},
                [
                    {
                        "id": "n",
                        "existing_anchor": True,
                        "file": "invented.xml",
                        "anchor": "x",
                        "text": "y",
                    }
                ],
            )


if __name__ == "__main__":
    unittest.main()
