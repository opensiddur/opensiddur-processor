"""The volume source record, with invented values."""

import unittest

from lxml import etree

from opensiddur.importer.heidenheim_1965.header import source_bibl
from opensiddur.importer.scan.authoring import TEI, XML

T = "{" + TEI + "}"


class SourceBiblTest(unittest.TestCase):
    def test_the_record_names_the_edition_the_item_and_its_notes(self):
        source = etree.Element(T + "sourceDesc")
        bibl = source_bibl(
            source,
            xml_id="sample_bibl",
            title="A Volume",
            identifier="sample_item",
            accessed="2000-01-02",
            record="https://example.org/record",
            notes=[("Untyped.", None), ("Typed.", "encoding")],
        )
        self.assertIs(bibl.getparent(), source)
        self.assertEqual(bibl.get(XML + "id"), "sample_bibl")
        self.assertEqual(
            [etree.QName(c).localname for c in bibl],
            [
                "title",
                "editor",
                "editor",
                "publisher",
                "pubPlace",
                "date",
                "idno",
                "idno",
                "date",
                "ref",
                "note",
                "note",
            ],
        )
        self.assertEqual(bibl.find(T + "title").text, "A Volume")
        self.assertEqual(
            [(e.text, e.get("role")) for e in bibl.iter(T + "editor")],
            [("Wolf Heidenheim", "arranger"), ("Jenny Marmorstein", "translator")],
        )
        self.assertEqual(
            [(i.get("type"), i.text) for i in bibl.iter(T + "idno")],
            [
                ("url", "https://archive.org/details/sample_item"),
                ("internet_archive", "sample_item"),
            ],
        )
        accessed = bibl.findall(T + "date")[1]
        self.assertEqual(
            (accessed.text, accessed.get("type"), accessed.get("when")),
            ("2000-01-02", "accessed", "2000-01-02"),
        )
        self.assertEqual(
            bibl.find(T + "ref").get("target"), "https://example.org/record"
        )
        self.assertEqual(
            [(n.text, n.get("type")) for n in bibl.iter(T + "note")],
            [("Untyped.", None), ("Typed.", "encoding")],
        )


if __name__ == "__main__":
    unittest.main()
