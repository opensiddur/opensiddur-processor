"""Row, lesson and block builders for scans 313–356, on invented recipes."""

import io
import json
import tempfile
import unicodedata
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from lxml import etree

from opensiddur.importer.marmorstein_rosh_hashanah_2 import BOOK, PROJECTS, rows
from opensiddur.importer.marmorstein_rosh_hashanah_2.rows import BATCH, Builder
from opensiddur.importer.scan.authoring import normalized_xml
from opensiddur.importer.scan.roundtrip import serialization_only

NS = {
    "t": "http://www.tei-c.org/ns/1.0",
    "j": "http://jewishliturgy.org/ns/jlptei/2",
    "xml": "http://www.w3.org/XML/1998/namespace",
}
URN = "urn:x-opensiddur:text:siddur:invented"
FOLIOS = {10: "1", 11: "2", 12: "3"}


def body_div(root):
    return root.find("t:text/t:body/t:div", NS)


def local(node):
    name = etree.QName(node).localname
    return f"{name}:{node.get('unit')}" if node.get("unit") else name


class RowTests(unittest.TestCase):
    def setUp(self):
        self.builder = Builder(FOLIOS)

    def module(self, rows_, **fields):
        return {
            "stem": "invented",
            "urn": URN,
            "title": {"he": "ב", "en": "T"},
            "rows": rows_,
            **fields,
        }

    def test_alignment_row_has_its_part_page_and_words(self):
        module = self.module(
            [
                {
                    "part": "part_1",
                    "he": [{"scan": 10, "text": "אב גד"}],
                    "en": [{"scan": 11, "text": "ab"}],
                }
            ]
        )
        root = self.builder.module(module, "he")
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
        self.assertIsNone(
            self.builder.module(
                self.module([{"he": [{"scan": 10, "text": "א"}]}]), "en"
            )
        )

    def test_notes_roles_and_a_maqaf_join(self):
        module = self.module(
            [
                {
                    "he": [
                        {
                            "scan": 10,
                            "note": "בלחש",
                            "type": "instruction",
                            "language": "he",
                        }
                    ]
                },
                {"he": [{"scan": 10, "role": "ח׳"}, {"scan": 10, "role": "חזן"}]},
                {"he": [{"scan": 10, "text": "אב־"}, {"scan": 11, "text": "גד"}]},
                {
                    "en": [
                        {
                            "scan": 11,
                            "note": "Say שמע aloud",
                            "type": "instruction",
                            "language": "en",
                        }
                    ]
                },
            ]
        )
        div = body_div(self.builder.module(module, "he"))
        note, abbreviated, label, paragraph = div
        self.assertEqual(local(note[0]), "pb")
        self.assertEqual(note[0].tail, "בלחש")
        self.assertEqual(abbreviated.get("corresp"), rows.ROLE + "reader")
        self.assertEqual(abbreviated.find("t:choice/t:expan", NS).text, "חזן")
        self.assertEqual(label.find("t:pb", NS).tail, "חזן")
        self.assertIsNone(label.find("t:choice", NS))
        self.assertEqual(paragraph.find("t:seg", NS).tail, "")
        self.assertEqual(len(paragraph.findall("t:pb", NS)), 2)
        english = body_div(self.builder.module(module, "en")).find("t:note", NS)
        self.assertEqual(english.find("t:foreign", NS).text, "שמע")

    def test_citation_is_a_standoff_note_on_the_next_quotation(self):
        source = "urn:x-opensiddur:text:bible:psalms/146/10"
        module = self.module(
            [
                {"he": [{"scan": 12, "cite": "קמ״ו", "source": source}]},
                {
                    "part": "part_2",
                    "he": [{"scan": 12, "quote": "ימלך", "source": source}],
                    "en": [{"scan": 12, "text": "x"}],
                },
            ]
        )
        root = self.builder.module(module, "he")
        verse = f"{URN}/part_2/s12/quotation/psalms/146_v10/10"
        note = root.find("t:standOff/t:note", NS)
        self.assertEqual(note.get("target"), verse)
        self.assertEqual(note.find("t:p/t:ref", NS).get("target"), source)
        quotation = body_div(root).find(".//t:seg[@type='quotation']", NS)
        self.assertEqual(
            quotation.find("t:milestone[@unit='verse']", NS).get("corresp"), verse
        )

    def test_stanzas_close_at_the_end_of_their_paragraph(self):
        module = self.module(
            [
                {
                    "he": [
                        {"scan": 10, "stanza": "אב", "corresp": URN + "/1"},
                        {"scan": 10, "stanza": "גד", "corresp": URN + "/2"},
                    ]
                }
            ],
        )
        paragraph = body_div(self.builder.module(module, "he")).find("t:p", NS)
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

    def test_a_citation_needs_a_quotation_after_it(self):
        source = "urn:x-opensiddur:text:bible:psalms/146/10"
        module = self.module([{"he": [{"scan": 12, "cite": "קמ״ו", "source": source}]}])
        with self.assertRaisesRegex(ValueError, "no quotation after it"):
            self.builder.module(module, "he")


class LessonTests(unittest.TestCase):
    def test_lesson_with_aliyah_page_turn_and_notes(self):
        lesson = {
            "stem": "lesson",
            "urn": URN,
            "title": {"he": "ק"},
            "book": "joel",
            "verses": [
                [2, 15, [[10, "אב"]]],
                [2, 16, [[10, "גד"], [11, "הו"]]],
                [3, 1, [[11, "זח"]]],
            ],
            "aliyot": {"16": "שני."},
            "textual_notes": [[2, 16, "יתיר ו׳."]],
            "citation": "יואל ב׳",
        }
        root = Builder(FOLIOS).lesson(lesson)
        div = body_div(root)
        first, note, second = div
        self.assertEqual(note.text, "שני.")
        self.assertEqual(local(first[-1]), "milestone:verse")
        self.assertEqual(
            [local(child) for child in second],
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
        seg = second.find("t:seg", NS)
        self.assertEqual(seg.text, "גד ")
        self.assertEqual(seg.find("t:pb", NS).tail, "הו ")
        textual, citation = root.find("t:standOff", NS)
        self.assertEqual(textual.get("target"), f"{URN}/quotation/joel/2/16")
        self.assertEqual(citation.get("target"), URN)
        self.assertEqual(
            citation.find("t:p/t:ref", NS).get("target"),
            "urn:x-opensiddur:text:bible:joel/2/15",
        )


class BlockTests(unittest.TestCase):
    def test_condition_rows_and_readings(self):
        module = {
            "stem": "shema",
            "urn": URN,
            "title": {"he": "ש"},
            "blocks": [
                {
                    "condition": "alone",
                    "negate": True,
                    "conditions": [
                        {"type": "opensiddur:quorum", "features": {"minyan": True}}
                    ],
                },
                {"row": [{"scan": 10, "text": "אל מלך נאמן:"}]},
                {"end_condition": "alone"},
                {
                    "reading": {
                        "book": "numbers",
                        "chapter": 15,
                        "scan": 11,
                        "chapter_corresp": URN + "/reading/numbers/15",
                        "verses": [
                            [37, [[11, "וַיֹּאמֶר"]]],
                            [38, [[11, "דַּבֵּר "], [12, "אֶל"]]],
                        ],
                        "citation": "במדבר טו:לז",
                    }
                },
            ],
        }
        root = Builder(FOLIOS).blocks(module)
        conditional, paragraph, end, reading = body_div(root)
        self.assertEqual(
            conditional.find("j:none/t:fs", NS).get("type"), "opensiddur:quorum"
        )
        self.assertEqual(end.get("target"), "#alone")
        segs = reading.findall("t:seg", NS)
        self.assertEqual(segs[1].text, "דַּבֵּר ")
        self.assertEqual(segs[1].find("t:pb", NS).tail, "אֶל")
        note = root.find("t:standOff/t:note", NS)
        self.assertEqual(note.get("target"), URN + "/reading/numbers/15/37")


class CheckTests(unittest.TestCase):
    def test_serialization_only_differences(self):
        built = '<a xmlns="x"><b>בְּ</b><c><d/><d/></c></a>'
        unnormalized = '<a xmlns="x"><b>בְּ</b><c><d/><d/></c></a>'
        self.assertNotEqual(unicodedata.normalize("NFKD", unnormalized), unnormalized)
        self.assertEqual(
            serialization_only(normalized := built, unnormalized), "unicode"
        )
        indented = '<a xmlns="x"><b>בְּ</b><c>\n <d/>\n <d/>\n</c></a>'
        self.assertIn(
            serialization_only(normalized, indented), ("unicode", "whitespace")
        )
        self.assertIsNone(
            serialization_only(normalized, '<a xmlns="x"><b>ג</b><c/></a>')
        )
        # A word space and a compatibility character are real differences.
        spaced = '<p xmlns="x">x<s>a</s> <s>b</s></p>'
        self.assertIsNone(
            serialization_only(spaced, '<p xmlns="x">x<s>a</s><s>b</s></p>')
        )
        self.assertIsNone(
            serialization_only('<a xmlns="x">אל</a>', '<a xmlns="x">\ufb4f</a>')
        )

    def test_check_builds_every_module_of_an_invented_recipe(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "sources"
            batch = source / BOOK / "batches" / BATCH
            batch.mkdir(parents=True)
            (batch / "inventory_candidate.json").write_text(
                json.dumps([{"scan_page": 10, "printed_page": "1"}]), encoding="utf-8"
            )
            recipe = {
                "row_modules": [
                    {
                        "stem": "invented",
                        "urn": URN,
                        "title": {"he": "ב"},
                        "rows": [{"he": [{"scan": 10, "text": "אב גד"}]}],
                    }
                ],
                "corrections": [
                    {
                        "id": "c",
                        "file": PROJECTS["he"] + "/invented.xml",
                        "before": "אב ",
                        "sic": "גד",
                        "corr": "דג",
                    }
                ],
            }
            (batch / "production_recipe.json").write_text(
                json.dumps(recipe), encoding="utf-8"
            )
            projects = Path(directory) / "project"
            [(_, path, root)] = rows.documents(source / BOOK, projects)
            self.assertEqual(root.find(".//t:choice/t:corr", NS).text, "דג")
            arguments = [
                "--source-root",
                str(source),
                "--project-directory",
                str(projects),
                "--check",
            ]
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(rows.main(arguments), 1)
            self.assertIn("missing", output.getvalue())
            path.parent.mkdir(parents=True)
            path.write_text(normalized_xml(root), encoding="utf-8")
            with redirect_stdout(io.StringIO()):
                self.assertEqual(rows.main(arguments), 0)


if __name__ == "__main__":
    unittest.main()
