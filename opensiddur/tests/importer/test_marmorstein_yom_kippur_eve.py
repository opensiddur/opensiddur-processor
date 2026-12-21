import unittest
from pathlib import Path

from lxml import etree

from opensiddur.importer.marmorstein_yom_kippur_eve import (
    IDENTIFIER,
    PROJECTS,
    ROOT_URN,
)
from opensiddur.importer.marmorstein_yom_kippur_eve.index import opening_document
from opensiddur.importer.scan.authoring import append_words, normalized_xml

TEI = "http://www.tei-c.org/ns/1.0"
J = "http://jewishliturgy.org/ns/jlptei/2"
NS = {"tei": TEI, "j": J}


class TestOpeningWitness(unittest.TestCase):
    def test_both_editions_keep_the_physical_front_in_order(self):
        pages = [
            {
                "scan_page": 1,
                "kind": "cover",
                "language": "en",
                "lines": ["Cover", "כותרת"],
                "line_languages": {"1": "he"},
            },
            {
                "scan_page": 2,
                "kind": "title",
                "language": "he",
                "lines": ["כותרת", "עורך", "דפוס"],
            },
            {
                "scan_page": 3,
                "kind": "copyright",
                "language": "en",
                "lines": ["Imprint line one", "Imprint line two"],
            },
        ]
        layout = {"2": {"main": [0], "bylines": [[1]], "imprint": [2]}}
        for lang, project in PROJECTS.items():
            with self.subTest(lang=lang):
                root = opening_document(lang, pages, layout)
                self.assertEqual(
                    root.xpath("//tei:pb/@facs", namespaces=NS),
                    [
                        f"https://archive.org/download/{IDENTIFIER}/page/n{i}_medium.jpg"
                        for i in range(3)
                    ],
                )
                self.assertEqual(root.xpath("//tei:pb/@n", namespaces=NS), [])
                self.assertEqual(
                    root.xpath("//tei:foreign/@xml:lang", namespaces=NS), ["he"]
                )
                self.assertEqual(
                    root.xpath('//tei:idno[@type="urn"]/text()', namespaces=NS),
                    [f"{ROOT_URN}@{project}"],
                )
                self.assertEqual(root.xpath("//tei:body//tei:p", namespaces=NS), [])
                self.assertEqual(
                    root.xpath("//j:endConditional/@target", namespaces=NS),
                    ["#eve_front_s1", "#eve_front_s2", "#eve_front_s3"],
                )

    def test_layout_cannot_drop_or_duplicate_printed_lines(self):
        page = {
            "scan_page": 1,
            "kind": "title",
            "language": "en",
            "lines": ["Title", "Credit", "Imprint"],
        }
        layout = {"1": {"main": [0], "bylines": [[0]], "imprint": [2]}}
        with self.assertRaisesRegex(ValueError, "cover each printed line once"):
            opening_document("en", [page], layout)


class TestPreparationEncoding(unittest.TestCase):
    def test_names_are_marked_by_the_shared_marker_when_written(self):
        node = etree.Element(f"{{{TEI}}}p", nsmap=NS)
        node.set("{http://www.w3.org/XML/1998/namespace}lang", "he")
        words = "אֶל־יְיָ לַייָ חַיִּים"
        append_words(node, words)
        written = etree.fromstring(normalized_xml(node, normalize_unicode=False))
        self.assertEqual(words, "".join(written.itertext()))
        self.assertEqual(
            ["יְיָ", "ייָ"], written.xpath("j:divineName/text()", namespaces=NS)
        )


class TestTextNames(unittest.TestCase):
    def test_the_shipped_table_names_every_passage_by_a_text_urn(self):
        from opensiddur.importer.heidenheim_1965.text_urns import load_names
        from opensiddur.importer.marmorstein_yom_kippur_eve.modules import NAMES_FILE

        names = load_names(NAMES_FILE)
        for old, new in names.items():
            self.assertTrue(old.startswith("yom_kippur/eve/"), old)
            self.assertTrue(
                new.lstrip("+>").startswith(("prayer:", "poem:"))
                or new == "siddur:" + old,
                new,
            )

    def test_passages_are_renamed_and_their_places_kept(self):
        import tempfile

        from opensiddur.importer.marmorstein_yom_kippur_eve.modules import text_names

        s = "urn:x-opensiddur:text:siddur:yom_kippur/eve/"
        p = "urn:x-opensiddur:text:prayer:"
        root = etree.fromstring(
            f'<TEI xmlns="{TEI}" xmlns:j="{J}"><text><body>'
            f'<div corresp="{s}arvit/confession/anenu">'
            f'<milestone unit="prayer-part" corresp="{s}arvit/confession/anenu/petition_01"/>'
            f'<j:transclude target="{s}minchah/sarnu@{PROJECTS["he"]}"/>'
            f'<j:transclude target="{s}minchah/sarnu@another-project-he"/>'
            "</div></body></text></TEI>"
        )
        with tempfile.TemporaryDirectory() as directory:
            table = Path(directory) / "names.tsv"
            table.write_text(
                "yom_kippur/eve/arvit/confession/anenu\t>prayer:anenu/arvit_leil_yom_kippur\n"
                "yom_kippur/eve/minchah/sarnu\tprayer:sarnu/minchah_erev_yom_kippur\n",
                encoding="utf-8",
            )
            text_names([(table.with_name("file.xml"), root)], table)
        div = root.find(f".//{{{TEI}}}div")
        self.assertEqual(div.get("corresp"), s + "arvit/confession/anenu")
        self.assertEqual(
            div[0].get("corresp"), p + "anenu/arvit_leil_yom_kippur/petition_01"
        )
        self.assertEqual(
            div[1].get("target"),
            p + f"sarnu/minchah_erev_yom_kippur@{PROJECTS['he']}",
        )
        self.assertEqual(div[2].get("target"), s + "minchah/sarnu@another-project-he")
