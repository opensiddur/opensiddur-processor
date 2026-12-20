"""The row_witness presentation of scans 313–356, on invented units."""

import json
import tempfile
import unittest
from pathlib import Path

from lxml import etree

from opensiddur.importer.marmorstein_rosh_hashanah_2 import BOOK, PROJECTS
from opensiddur.importer.marmorstein_rosh_hashanah_2.modules import documents
from opensiddur.importer.marmorstein_rosh_hashanah_2.row_witness import (
    ROLE_FORMS,
    row_document,
)
from opensiddur.importer.scan.authoring import ROLE

NS = {
    "t": "http://www.tei-c.org/ns/1.0",
    "j": "http://jewishliturgy.org/ns/jlptei/2",
}
URN = "urn:x-opensiddur:text:siddur:invented"
FOLIOS = {10: "1", 11: "2", 12: "3"}


def body_div(root):
    return root.find("t:text/t:body/t:div", NS)


def local(node):
    name = etree.QName(node).localname
    return f"{name}:{node.get('unit')}" if node.get("unit") else name


def place(scan):
    return {"scan": f"s{scan}", "printed_page": FOLIOS[scan]}


def words(paragraph, scan, text, **fields):
    return {
        "paragraph": paragraph,
        **fields,
        "fragments": [{**place(scan), "text": text}],
    }


def note(paragraph, scan, text, lang="he"):
    return {
        "paragraph": paragraph,
        "instructions": [
            {"type": "instruction", "text": text, "language": lang, **place(scan)}
        ],
        "fragments": [],
    }


def speaker(paragraph, scan, label):
    return {
        "paragraph": paragraph,
        "speaker": {"label": label, **place(scan)},
        "fragments": [],
    }


def unit(he=(), en=(), **fields):
    languages = {lang: list(v) for lang, v in (("he", he), ("en", en)) if v}
    return {
        "stem": "invented",
        "urn": URN,
        "title": {"he": "ב", "en": "T"},
        "languages": languages,
        **fields,
    }


class RowTests(unittest.TestCase):
    def test_alignment_row_has_its_part_page_and_words(self):
        root = row_document(
            unit(
                he=[words(1, 10, "אב גד", prayer_part="part_1")],
                en=[words(1, 11, "ab", prayer_part="part_1")],
            ),
            "he",
        )
        paragraph = body_div(root).find("t:p", NS)
        self.assertEqual(
            [local(child) for child in paragraph],
            ["milestone:prayer-part", "pb", "seg", "milestone:prayer-part"],
        )
        self.assertEqual(paragraph[0].get("corresp"), URN + "/part_1")
        self.assertEqual(paragraph[1].get("n"), "1")
        self.assertEqual(paragraph[2].text, "אב גד")
        scope = root.find(".//t:biblScope", NS)
        self.assertEqual((scope.get("from"), scope.get("to")), ("1", "1"))
        # The page is a page break, never the division's.
        self.assertIsNone(body_div(root).get("facs"))

    def test_notes_roles_and_a_maqaf_join(self):
        module = unit(
            he=[
                note(1, 10, "בלחש"),
                speaker(2, 10, "ח׳"),
                speaker(2, 10, "חזן"),
                words(3, 10, "אב־"),
                words(3, 11, "גד"),
            ],
            en=[note(4, 11, "Say שמע aloud", "en")],
        )
        div = body_div(row_document(module, "he"))
        rubric, abbreviated, label, paragraph = div
        self.assertEqual(local(rubric[0]), "pb")
        self.assertEqual(rubric[0].tail, "בלחש")
        self.assertEqual(abbreviated.get("corresp"), ROLE + "reader")
        self.assertEqual(abbreviated.find("t:choice/t:expan", NS).text, "חזן")
        self.assertEqual(label.find("t:pb", NS).tail, "חזן")
        self.assertIsNone(label.find("t:choice", NS))
        self.assertEqual(paragraph.find("t:seg", NS).tail, "")
        self.assertEqual(len(paragraph.findall("t:pb", NS)), 2)
        english = body_div(row_document(module, "en")).find("t:note", NS)
        self.assertEqual(english.find("t:foreign", NS).text, "שמע")

    def test_every_label_has_a_role(self):
        self.assertTrue(all(len(form) == 2 for form in ROLE_FORMS.values()))
        with self.assertRaises(KeyError):
            row_document(unit(he=[speaker(1, 10, "?")]), "he")

    def test_citation_is_a_standoff_note_on_its_quotation(self):
        source = "urn:x-opensiddur:text:bible:psalms/146/10"
        quotation = words(2, 12, "ימלך", prayer_part="part_2", quotation=source)
        quotation["citations"] = [{**place(12), "text": "קמ״ו", "reference": source}]
        root = row_document(unit(he=[quotation]), "he")
        verse = f"{URN}/part_2/s12/quotation/psalms/146_v10/10"
        citation = root.find("t:standOff/t:note", NS)
        self.assertEqual(citation.get("target"), verse)
        self.assertEqual(citation.find("t:p/t:ref", NS).get("target"), source)
        scope = body_div(root).find(".//t:seg[@type='quotation']", NS)
        self.assertEqual(
            scope.find("t:milestone[@unit='verse']", NS).get("corresp"), verse
        )

    def test_stanzas_close_at_the_end_of_their_paragraph(self):
        module = unit(
            he=[
                words(1, 10, "אב", stanza_corresp=URN + "/1"),
                words(1, 10, "גד", stanza_corresp=URN + "/2"),
            ]
        )
        paragraph = body_div(row_document(module, "he")).find("t:p", NS)
        self.assertEqual(
            [local(child) for child in paragraph],
            [
                "pb",
                "milestone:stanza",
                "seg",
                "milestone:stanza",
                "seg",
                "milestone:stanza",
            ],
        )

    def test_the_division_takes_the_units_source(self):
        root = row_document(unit(he=[words(1, 10, "א")], source=URN + "_s"), "he")
        self.assertEqual(body_div(root).get("source"), URN + "_s")


class LessonTests(unittest.TestCase):
    def test_lesson_with_aliyah_page_turn_and_notes(self):
        bible = "urn:x-opensiddur:text:bible:joel/"
        second = {
            "source": bible + "2/16",
            "instructions": [{"type": "instruction", "text": "שני.", "language": "he"}],
            "fragments": [{**place(10), "text": "גד"}, {**place(11), "text": "הו"}],
        }
        lesson = unit(
            he=[
                {"source": bible + "2/15", "fragments": [{**place(10), "text": "אב"}]},
                second,
                {"source": bible + "3/1", "fragments": [{**place(11), "text": "זח"}]},
            ],
            lesson={"textual_notes": [[2, 16, "יתיר ו׳."]], "citation": "יואל ב׳"},
        )
        root = row_document(lesson, "he")
        first, rubric, rest = body_div(root)
        self.assertEqual(rubric.text, "שני.")
        self.assertEqual(local(first[-1]), "milestone:verse")
        self.assertEqual(
            [local(child) for child in rest],
            [
                "milestone:verse",
                "seg",
                "milestone:verse",
                "milestone:chapter",
                "milestone:chapter",
                "milestone:verse",
                "seg",
                "milestone:verse",
                "milestone:chapter",
            ],
        )
        seg = rest.find("t:seg", NS)
        self.assertEqual(seg.text, "גד ")
        self.assertEqual(seg.find("t:pb", NS).tail, "הו ")
        textual, citation = root.find("t:standOff", NS)
        self.assertEqual(textual.get("target"), f"{URN}/quotation/joel/2/16")
        self.assertEqual(citation.get("target"), URN)
        self.assertEqual(citation.find("t:p/t:ref", NS).get("target"), bible + "2/15")

    def test_an_aliyah_cannot_open_the_reading(self):
        lesson = unit(
            he=[
                {
                    "source": "urn:x-opensiddur:text:bible:joel/2/15",
                    "instructions": [
                        {"type": "instruction", "text": "א", "language": "he"}
                    ],
                    "fragments": [{**place(10), "text": "אב"}],
                }
            ],
            lesson={},
        )
        with self.assertRaisesRegex(ValueError, "opens no reading"):
            row_document(lesson, "he")


class BlockTests(unittest.TestCase):
    def test_condition_rows_and_readings(self):
        bible = "urn:x-opensiddur:text:bible:numbers/15/"
        module = unit(
            he=[
                {
                    "paragraph": 1,
                    "condition": {
                        "id": "alone",
                        "negate": True,
                        "conditions": [
                            {"type": "opensiddur:quorum", "features": {"minyan": True}}
                        ],
                    },
                    "fragments": [],
                },
                words(2, 10, "אל מלך נאמן:"),
                {"paragraph": 3, "end_condition": "alone", "fragments": []},
                {
                    "paragraph": 4,
                    "source": bible + "37",
                    "chapter_corresp": URN + "/reading/numbers/15",
                    "page": place(11),
                    "citations": [{"text": "במדבר טו:לז"}],
                    "fragments": [{**place(11), "text": "וַיֹּאמֶר"}],
                },
                {
                    "paragraph": 4,
                    "source": bible + "38",
                    "fragments": [
                        {**place(11), "text": "דַּבֵּר "},
                        {**place(12), "text": "אֶל"},
                    ],
                },
            ],
            blocks=True,
        )
        root = row_document(module, "he")
        conditional, paragraph, end, reading = body_div(root)
        self.assertEqual(
            conditional.find("j:none/t:fs", NS).get("type"), "opensiddur:quorum"
        )
        self.assertEqual(end.get("target"), "#alone")
        segs = reading.findall("t:seg", NS)
        self.assertEqual(segs[1].text, "דַּבֵּר ")
        self.assertEqual(segs[1].find("t:pb", NS).tail, "אֶל")
        citation = root.find("t:standOff/t:note", NS)
        self.assertEqual(citation.get("target"), URN + "/reading/numbers/15/37")

    def test_a_row_cannot_be_cited(self):
        quotation = words(1, 10, "א", quotation="urn:x-opensiddur:text:bible:a/1/1")
        quotation["citations"] = [{**place(10), "text": "א", "reference": "x"}]
        with self.assertRaisesRegex(ValueError, "cite a reading"):
            row_document(unit(he=[quotation], blocks=True), "he")


class ConventionTests(unittest.TestCase):
    """The modules stage presents a row_witness unit with row_document alone."""

    def build(self, readings):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        source = Path(directory.name) / "sources" / BOOK
        source.mkdir(parents=True)
        (source / "readings.json").write_text(json.dumps(readings), encoding="utf-8")
        return documents(source, Path(directory.name) / "projects")

    def test_a_row_witness_is_built_in_each_of_its_languages(self):
        built = self.build(
            {
                "units": [unit(he=[words(1, 10, "אב")])],
                "module_conventions": {"row_witness": ["invented"]},
            }
        )
        [(path, root)] = built
        self.assertEqual(path.parent.name, PROJECTS["he"])
        self.assertEqual(body_div(root).find("t:p/t:seg", NS).text, "אב")

    def test_a_row_witness_takes_no_other_convention(self):
        with self.assertRaisesRegex(
            ValueError, "row_witness and notes_after_reference"
        ):
            self.build(
                {
                    "units": [unit(he=[words(1, 10, "אב")])],
                    "module_conventions": {
                        "row_witness": ["invented"],
                        "notes_after_reference": ["invented"],
                    },
                }
            )


if __name__ == "__main__":
    unittest.main()
