"""The morning's conditional helper, kept for code that imports it."""

import unittest

from lxml import etree

from opensiddur.importer.marmorstein_rosh_hashanah_2.morning import conditional
from opensiddur.importer.scan.authoring import TEI, XML

T = "{" + TEI + "}"


class TestMorningConditional(unittest.TestCase):
    def test_bilingual_condition_label_is_one_note_before_expression(self):
        parent = etree.Element(T + "div")
        node = conditional(
            parent, "selected", "shabbat", label={"he": "בשבת", "en": "On Shabbat"}
        )
        self.assertEqual([etree.QName(n).localname for n in node], ["note", "all"])
        self.assertEqual([n.get(XML + "lang") for n in node[0]], ["he", "en"])

    def test_not_german_negates_the_rite(self):
        node = conditional(etree.Element(T + "div"), "rite", "not_german")
        self.assertEqual(etree.QName(node[0]).localname, "none")

    def test_gender_is_a_symbol_of_the_person(self):
        node = conditional(etree.Element(T + "div"), "person", "female")
        fs = node[0][0]
        self.assertEqual(fs.get("type"), "opensiddur:person")
        self.assertEqual(fs[0].get("name"), "gender")
        self.assertEqual(etree.QName(fs[0][0]).localname, "symbol")
        self.assertEqual(fs[0][0].get("value"), "female")


if __name__ == "__main__":
    unittest.main()
