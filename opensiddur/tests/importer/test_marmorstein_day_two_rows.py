"""Row, lesson, block and reprint builders for scans 313–356, on invented recipes."""

import io
import json
import tempfile
import unicodedata
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from lxml import etree

from opensiddur.importer.marmorstein_rosh_hashanah_2 import BOOK, PROJECTS, rows
from opensiddur.importer.marmorstein_rosh_hashanah_2.rows import (
    BATCH,
    Builder,
    remapped,
)
from opensiddur.importer.scan.authoring import element, normalized_xml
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


def donor():
    """A first-day module as its importer writes it, on first-day page 153."""
    tei, xml = "{%s}" % NS["t"], "{%s}" % NS["xml"]
    root = etree.Element(tei + "TEI", nsmap={"tei": NS["t"], "j": NS["j"]})
    root.set(xml + "lang", "he")
    description = element(element(root, "teiHeader"), "fileDesc")
    element(
        element(description, "editionStmt"),
        "edition",
        "Recorded in sources/marmorstein_rosh_hashanah_1/.",
    )
    publication = element(description, "publicationStmt")
    element(publication, "idno", f"{URN}@{rows.DAY_ONE_PROJECT}", type="urn")
    bibl = element(element(description, "sourceDesc"), "bibl")
    element(bibl, "ptr", target=f"/{rows.DAY_ONE_PROJECT}/index#project_source_bibl")
    element(bibl, "biblScope", unit="pages", **{"from": "153", "to": "153"})
    div = element(element(element(root, "text"), "body"), "div", corresp=URN)
    paragraph = element(div, "p")
    day_one = "https://archive.org/download/x-day-one-y/page/n322.jpg"
    element(paragraph, "pb", ed="1965", n="153", facs=day_one)
    element(paragraph, "seg", "עֵינֵי כֹל", source=URN + "/a")
    return root


class RemapTests(unittest.TestCase):
    def test_reprint_takes_this_volumes_pages_project_and_readings(self):
        spec = {
            "stem": "reprint",
            "donor": "x",
            "scans": {"323": 11},
            "urn": URN + "_reprint",
            "readings": [{"first_day": "עֵינֵי", "printed": "עֵֽינֵי"}],
        }
        root = remapped(donor(), spec, FOLIOS)
        self.assertIn(
            "marmorstein_rosh_hashanah_2", root.findtext(".//t:edition", namespaces=NS)
        )
        self.assertTrue(
            root.findtext(".//t:idno", namespaces=NS).endswith("@" + PROJECTS["he"])
        )
        self.assertIn("#day_two_source_bibl", root.find(".//t:ptr", NS).get("target"))
        self.assertEqual(root.find(".//t:biblScope", NS).get("from"), "2")
        pb = root.find(".//t:p/t:pb", NS)
        self.assertEqual(pb.get("n"), "2")
        self.assertIn("/n10.jpg", pb.get("facs"))
        self.assertNotIn("day-one", pb.get("facs"))
        self.assertEqual(body_div(root).get("corresp"), URN + "_reprint")
        self.assertEqual(root.find(".//t:seg", NS).get("source"), URN + "_reprint/a")
        seg = root.find(".//t:seg", NS)
        self.assertIn(unicodedata.normalize("NFKD", "עֵֽינֵי"), seg.text)
        self.assertEqual(local(body_div(root)[0]), "pb")

    def test_renaming_touches_only_the_urn_and_its_descendants(self):
        root = donor()
        seg = root.find(".//t:seg", NS)
        seg.set("corresp", URN + "_other")
        seg.set("next", "#" + URN + "/a")
        spec = {
            "stem": "r",
            "donor": "x",
            "scans": {"323": 11},
            "urn": URN + "/reprint",
        }
        built = remapped(root, spec, FOLIOS)
        seg = built.find(".//t:seg", NS)
        self.assertEqual(seg.get("corresp"), URN + "_other")
        self.assertEqual(seg.get("next"), "#" + URN + "/reprint/a")
        self.assertEqual(seg.get("source"), URN + "/reprint/a")
        self.assertTrue(
            built.findtext(".//t:idno", namespaces=NS).startswith(URN + "/reprint@")
        )

    def test_page_breaks_moved_into_the_paragraph_keep_their_order(self):
        root = donor()
        div = body_div(root)
        paragraph = div.find("t:p", NS)
        paragraph.remove(paragraph.find("t:pb", NS))
        paragraph.text = "פתח"
        for leaf in (322, 323):
            pb = etree.Element("{%s}pb" % NS["t"], ed="1965", n="x")
            pb.set("facs", f"https://archive.org/download/x-day-one-y/page/n{leaf}.jpg")
            div.insert(list(div).index(paragraph), pb)
        spec = {
            "stem": "r",
            "donor": "x",
            "scans": {"323": 11, "324": 12},
            "pages_in_paragraph": True,
        }
        built = body_div(remapped(root, spec, FOLIOS)).find("t:p", NS)
        breaks = built.findall("t:pb", NS)
        self.assertEqual([pb.get("n") for pb in breaks], ["2", "3"])
        self.assertIsNone(built.text)
        self.assertTrue(breaks[-1].tail.startswith("פתח"))

    def test_a_pin_to_a_reprinted_urn_points_at_the_reprint(self):
        root = donor()
        paragraph = body_div(root).find("t:p", NS)
        psalm = "urn:x-opensiddur:text:bible:psalms/24"
        for target in (URN + "/b", psalm, psalm + "/5"):
            transclude = etree.SubElement(paragraph, "{%s}transclude" % NS["j"])
            transclude.set("target", f"{target}@{rows.DAY_ONE_PROJECT}")
        spec = {"stem": "r", "donor": "x", "scans": {"323": 11}, "opening_page": False}
        built = remapped(root, spec, FOLIOS, reprinted=frozenset({URN + "/b", psalm}))
        reprint, chapter, verse = built.findall(".//j:transclude", NS)
        self.assertEqual(reprint.get("target"), f"{URN}/b@{PROJECTS['he']}")
        self.assertEqual(chapter.get("target"), f"{psalm}@{PROJECTS['he']}")
        # A verse of a reprinted chapter may have its home elsewhere.
        self.assertTrue(verse.get("target").endswith("@" + rows.DAY_ONE_PROJECT))

    def test_without_an_opening_page_no_break_is_added(self):
        root = donor()
        paragraph = body_div(root).find("t:p", NS)
        paragraph.remove(paragraph.find("t:pb", NS))
        spec = {"stem": "r", "donor": "x", "scans": {"323": 11}, "opening_page": False}
        self.assertIsNone(remapped(root, spec, FOLIOS).find(".//t:pb", NS))
        spec["opening_page"] = True
        self.assertEqual(local(body_div(remapped(donor(), spec, FOLIOS))[0]), "pb")

    def test_a_reading_must_occur_once(self):
        spec = {
            "stem": "reprint",
            "donor": "x",
            "scans": {"323": 11},
            "readings": [{"first_day": "פּוֹתֵחַ", "printed": "x"}],
        }
        with self.assertRaisesRegex(ValueError, "must occur once"):
            remapped(donor(), spec, FOLIOS)


class FolioTests(unittest.TestCase):
    def test_page_records_fill_and_must_agree_with_pages_json(self):
        with tempfile.TemporaryDirectory() as directory:
            book = Path(directory)
            (book / "pages.json").write_text(
                json.dumps(
                    {
                        "pages": [
                            {"scan_page": 1, "printed_page": "a"},
                            {"scan_page": 2, "printed_page": None},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            evidence = book / "batches" / "appendices_s357_s385" / "scan_evidence.json"
            evidence.parent.mkdir(parents=True)
            evidence.write_text(
                json.dumps({"2": {"scan_page": 2, "printed_page": "b"}}),
                encoding="utf-8",
            )
            self.assertEqual(rows.folios(book), {1: "a", 2: "b"})
            evidence.write_text(
                json.dumps({"1": {"scan_page": 1, "printed_page": "z"}}),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "Scan 1"):
                rows.folios(book)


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


class PlacedReprintTests(unittest.TestCase):
    """A reprint printed in place is built apart from the files (#451)."""

    def test_in_place_reprints_are_built_only_when_asked(self):
        from types import SimpleNamespace

        from opensiddur.importer.marmorstein_rosh_hashanah_2.rows import (
            batch_documents,
        )

        donor = etree.fromstring(
            '<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader/><text><body>'
            '<div corresp="urn:x-opensiddur:text:siddur:invented"><p>א</p></div>'
            "</body></text></TEI>"
        )
        recipe = {
            "remapped_modules": [
                {"stem": "filed", "donor": "d", "scans": {}, "opening_page": False},
                {
                    "stem": "placed",
                    "donor": "d",
                    "scans": {},
                    "opening_page": False,
                    "in_place": True,
                },
            ]
        }
        builder = SimpleNamespace(folios={})
        stems = {
            placed: [
                Path(key).stem
                for key in batch_documents(
                    recipe, builder, {"d": donor}, Path("p"), placed=placed
                )
            ]
            for placed in (False, True)
        }
        self.assertEqual(stems, {False: ["filed"], True: ["placed"]})
